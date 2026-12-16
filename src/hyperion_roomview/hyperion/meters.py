"""
Live level meters of the AudioControl Hyperion APR-16.

The meters are a server-streaming call on the processor's Connect protocol (port 80). One POST opens the
stream and the processor then sends a reading about every 100 ms, each wrapped in an envelope: one flag byte
(bit 0x02 marks the closing message), a 4-byte big-endian length and a protobuf message.

- Request: ``update_rate_ms`` (field 2). Leaving the channel list out asks for every channel. The processor
  doesn't go faster than 100 ms, whatever is asked for.
- Response: ``channel_levels_db`` (field 1, packed), one whole-dB value per output, -96 meaning silence.
  There are 20 values and value N is output N.

The wire format and the reconnect logic come from the ha-hyperion-apr16 Home Assistant integration.
"""

from __future__ import annotations

import asyncio
import logging
import struct
import time
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

_LOG = logging.getLogger(__name__)

OUTPUTS = 20
SILENCE_DB = -96
CLIP_DB = 0  # a reading at full scale counts as a clip
CLIP_HOLD = 2.0  # seconds an output keeps showing a clip, so a single reading isn't missed
UPDATE_MS = 100  # the fastest the processor delivers

_END_OF_STREAM = 0x02


# --------------------------------------------------------------------------- the wire format


def _encode_varint(value: int) -> bytes:
    out = bytearray()
    while True:
        low = value & 0x7F
        value >>= 7
        if value:
            out.append(low | 0x80)
        else:
            out.append(low)
            return bytes(out)


def _decode_varint(data: bytes, pos: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return result, pos


def _as_signed(value: int) -> int:
    """Negative numbers are sent as 64-bit two's complement."""
    value &= (1 << 64) - 1
    return value - (1 << 64) if value >> 63 else value


def encode_request(update_rate_ms: int) -> bytes:
    """The body of the request that opens the stream: one envelope holding the update rate."""
    message = b"\x10" + _encode_varint(update_rate_ms)
    return b"\x00" + struct.pack(">I", len(message)) + message


def decode_levels(message: bytes) -> list[int]:
    """The ``channel_levels_db`` of one reading (packed, or one value per field)."""
    levels: list[int] = []
    pos = 0
    while pos < len(message):
        key, pos = _decode_varint(message, pos)
        field, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _decode_varint(message, pos)
            if field == 1:
                levels.append(_as_signed(value))
        elif wire == 2:
            length, pos = _decode_varint(message, pos)
            chunk, pos = message[pos : pos + length], pos + length
            if field == 1:
                inner = 0
                while inner < len(chunk):
                    value, inner = _decode_varint(chunk, inner)
                    levels.append(_as_signed(value))
        elif wire == 1:
            pos += 8
        elif wire == 5:
            pos += 4
        else:
            raise ValueError(f"unexpected wire type {wire}")
    return levels


def split_envelopes(buffer: bytearray) -> Iterator[tuple[int, bytes]]:
    """Take every complete (flags, message) out of the buffer, leaving a partial one for next time."""
    while len(buffer) >= 5:
        flags = buffer[0]
        (length,) = struct.unpack(">I", bytes(buffer[1:5]))
        if len(buffer) < 5 + length:
            return
        message = bytes(buffer[5 : 5 + length])
        del buffer[: 5 + length]
        yield flags, message


# --------------------------------------------------------------------------- the meters


class MeterStatus(StrEnum):
    """Where the meter stream is, for the page to show."""

    STOPPED = "stopped"
    CONNECTING = "connecting"
    LIVE = "live"
    LOST = "lost"


@dataclass(frozen=True, slots=True)
class Reading:
    """What the page is sent for one reading: one value per output, output 1 first."""

    levels: list[int]
    peaks: list[int]
    clipping: list[bool]


MeterOpener = Callable[[bytes], Any]  # given the request body, returns the HTTP response's context
ReadingListener = Callable[[Reading], Awaitable[None]]
StatusListener = Callable[[MeterStatus], Awaitable[None]]


class MeterStream:
    """
    Runs the processor's meter stream while it is wanted, and keeps peaks and clips per output.

    Peaks are held until ``reset_peaks``. A clip is a reading at full scale and keeps showing for
    ``clip_hold`` seconds, since a single reading only lasts 100 ms.
    """

    def __init__(
        self,
        open_stream: MeterOpener,
        on_reading: ReadingListener,
        on_status: StatusListener,
        *,
        silence_timeout: float = 10.0,
        reconnect_min: float = 1.0,
        reconnect_max: float = 30.0,
        stable_after: float = 30.0,
        clip_hold: float = CLIP_HOLD,
    ) -> None:
        self._open_stream = open_stream
        self._on_reading = on_reading
        self._on_status = on_status
        self._silence_timeout = silence_timeout
        self._reconnect_min = reconnect_min
        self._reconnect_max = reconnect_max
        self._stable_after = stable_after
        self._clip_hold = clip_hold

        self._peaks = [SILENCE_DB] * OUTPUTS
        self._clipped_at = [float("-inf")] * OUTPUTS
        self._task: asyncio.Task | None = None
        self.status = MeterStatus.STOPPED

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        """Open the stream. Does nothing if it is already running."""
        if not self.running:
            self._task = asyncio.create_task(self._run(), name="hyperion-meters")

    async def stop(self) -> None:
        """Close the stream. Peaks are kept."""
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self._set_status(MeterStatus.STOPPED)

    def reset_peaks(self) -> None:
        """Forget the held peaks and clips. They start again from the next reading."""
        self._peaks = [SILENCE_DB] * OUTPUTS
        self._clipped_at = [float("-inf")] * OUTPUTS

    # ------------------------------------------------------------------

    async def _set_status(self, status: MeterStatus) -> None:
        if status != self.status:
            self.status = status
            await self._on_status(status)

    async def _run(self) -> None:
        """Keep the stream open, reconnecting after every failure."""
        delay = self._reconnect_min
        while True:
            started = time.monotonic()
            await self._set_status(MeterStatus.CONNECTING)
            try:
                await self._follow()
                reason = "the processor closed the stream"
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - whatever went wrong, the answer is to reconnect
                reason = repr(err) if isinstance(err, TimeoutError) else str(err) or type(err).__name__

            if time.monotonic() - started >= self._stable_after:
                delay = self._reconnect_min
            _LOG.warning("Lost the meter stream (%s), retrying in %s s", reason, delay)
            await self._set_status(MeterStatus.LOST)
            await asyncio.sleep(delay)
            delay = min(delay * 2, self._reconnect_max)

    async def _follow(self) -> None:
        """One connection, from opening it until it ends or goes quiet."""
        async with self._open_stream(encode_request(UPDATE_MS)) as response:
            response.raise_for_status()
            _LOG.info("Following the meter stream")

            buffer = bytearray()
            chunks = response.content.iter_any()
            while True:
                async with asyncio.timeout(self._silence_timeout):
                    chunk = await anext(chunks, None)
                if chunk is None:
                    return
                buffer.extend(chunk)
                for flags, message in split_envelopes(buffer):
                    if flags & _END_OF_STREAM:
                        return
                    await self._handle(message)

    async def _handle(self, message: bytes) -> None:
        """Take one reading: update peaks and clips, and pass it on."""
        try:
            levels = decode_levels(message)[:OUTPUTS]
        except (ValueError, IndexError):
            _LOG.debug("Ignoring a reading that can't be decoded")
            return
        if len(levels) < OUTPUTS:
            levels += [SILENCE_DB] * (OUTPUTS - len(levels))

        await self._set_status(MeterStatus.LIVE)
        now = time.monotonic()
        for i, level in enumerate(levels):
            self._peaks[i] = max(self._peaks[i], level)
            if level >= CLIP_DB:
                self._clipped_at[i] = now

        clipping = [now - at < self._clip_hold for at in self._clipped_at]
        await self._on_reading(Reading(levels=levels, peaks=list(self._peaks), clipping=clipping))
