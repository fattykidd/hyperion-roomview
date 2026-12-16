"""MeterStream and the stream format, against an in-memory stand-in for the processor."""

from __future__ import annotations

import asyncio

import pytest

from hyperion_roomview.hyperion.meters import (
    MeterStatus,
    MeterStream,
    Reading,
    decode_levels,
    encode_request,
    split_envelopes,
)

from .fakes import FakeStream, envelope, quiet, reading, wait_until


class Recorder:
    """Collects what the stream hands on."""

    def __init__(self) -> None:
        self.readings: list[Reading] = []
        self.statuses: list[MeterStatus] = []

    async def on_reading(self, value: Reading) -> None:
        self.readings.append(value)

    async def on_status(self, status: MeterStatus) -> None:
        self.statuses.append(status)


@pytest.fixture
def stream() -> FakeStream:
    return FakeStream()


@pytest.fixture
def seen() -> Recorder:
    return Recorder()


def make_meters(stream: FakeStream, seen: Recorder, **options: float) -> MeterStream:
    options = {"reconnect_min": 0.01, "reconnect_max": 0.02, **options}
    return MeterStream(stream, seen.on_reading, seen.on_status, **options)


# --------------------------------------------------------------------------- the stream format


def test_the_request_asks_for_every_channel_at_100_ms() -> None:
    assert encode_request(100) == b"\x00\x00\x00\x00\x02\x10\x64"


def test_levels_are_read_with_negative_numbers() -> None:
    assert decode_levels(reading([-96, -11, 0, -1])) == [-96, -11, 0, -1]


def test_envelopes_split_across_chunks_are_put_back_together() -> None:
    data = envelope(reading(quiet(ch1=-10))) + envelope(reading(quiet(ch2=-20)))
    buffer = bytearray(data[:7])
    assert list(split_envelopes(buffer)) == []
    buffer.extend(data[7:])
    assert [decode_levels(m)[:2] for _, m in split_envelopes(buffer)] == [[-10, -96], [-96, -20]]
    assert buffer == bytearray()


# --------------------------------------------------------------------------- the meters


async def test_every_reading_is_passed_on_with_all_20_outputs(stream: FakeStream, seen: Recorder) -> None:
    meters = make_meters(stream, seen)
    meters.start()
    await wait_until(lambda: stream.opened)
    stream.send(quiet(ch1=-20, ch20=-30))
    stream.send(quiet(ch1=-25))
    await wait_until(lambda: len(seen.readings) == 2)

    assert seen.readings[0].levels[0] == -20
    assert seen.readings[0].levels[19] == -30
    assert len(seen.readings[1].levels) == 20
    assert seen.statuses[:2] == [MeterStatus.CONNECTING, MeterStatus.LIVE]
    await meters.stop()


async def test_peaks_are_held_until_reset(stream: FakeStream, seen: Recorder) -> None:
    meters = make_meters(stream, seen)
    meters.start()
    await wait_until(lambda: stream.opened)
    stream.send(quiet(ch3=-10))
    stream.send(quiet(ch3=-40))
    await wait_until(lambda: len(seen.readings) == 2)
    assert seen.readings[1].peaks[2] == -10

    meters.reset_peaks()
    stream.send(quiet(ch3=-40))
    await wait_until(lambda: len(seen.readings) == 3)
    assert seen.readings[2].peaks[2] == -40
    await meters.stop()


async def test_a_clip_keeps_showing_for_the_hold_time(stream: FakeStream, seen: Recorder) -> None:
    meters = make_meters(stream, seen, clip_hold=0.2)
    meters.start()
    await wait_until(lambda: stream.opened)
    stream.send(quiet(ch4=0))
    stream.send(quiet(ch4=-30))
    await wait_until(lambda: len(seen.readings) == 2)
    assert seen.readings[0].clipping[3] and seen.readings[1].clipping[3]
    assert not any(seen.readings[1].clipping[:3])

    await asyncio.sleep(0.25)
    stream.send(quiet(ch4=-30))
    await wait_until(lambda: len(seen.readings) == 3)
    assert not seen.readings[2].clipping[3]
    await meters.stop()


async def test_the_stream_reconnects_after_it_ends(stream: FakeStream, seen: Recorder) -> None:
    meters = make_meters(stream, seen)
    meters.start()
    await wait_until(lambda: stream.opened == 1)
    stream.end()
    await wait_until(lambda: stream.opened == 2)
    assert MeterStatus.LOST in seen.statuses
    await meters.stop()
    assert seen.statuses[-1] == MeterStatus.STOPPED


async def test_a_failed_connection_is_retried(stream: FakeStream, seen: Recorder) -> None:
    stream.fail_next = ConnectionError("refused")
    meters = make_meters(stream, seen)
    meters.start()
    await wait_until(lambda: stream.opened == 1)
    assert seen.statuses[:3] == [MeterStatus.CONNECTING, MeterStatus.LOST, MeterStatus.CONNECTING]
    await meters.stop()
