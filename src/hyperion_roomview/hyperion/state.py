"""
Live state from the AudioControl Hyperion APR-16.

The processor's own web UI doesn't poll. It opens a WebSocket to ``/ws/state``, sends
``{"request": "<kind>"}`` and is then told about every change. A StateStream does the same for one kind of
state and hands each new state to a callback.

What the processor sends, per connection:

- ``{"request": "<kind>", "state": "<JSON text>"}``  the complete state (JSON inside a string). The first one
  is the current state; a state identical to the last one, apart from its ``timestamp``, is not passed on.
- ``{"heartbeat": true}``  about every 15 seconds, so silence means the connection is dead.

Ported from the ha-hyperion-apr16 Home Assistant integration.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

_LOG = logging.getLogger(__name__)

StateListener = Callable[[dict[str, Any]], Awaitable[None]]
Connector = Callable[[], Awaitable[aiohttp.ClientWebSocketResponse]]

_CLOSED = (
    aiohttp.WSMsgType.CLOSE,
    aiohttp.WSMsgType.CLOSING,
    aiohttp.WSMsgType.CLOSED,
    aiohttp.WSMsgType.ERROR,
)


class StateStream:
    """Follows one kind of processor state and reports each change."""

    def __init__(
        self,
        kind: str,
        connect: Connector,
        on_state: StateListener,
        *,
        connect_timeout: float = 10.0,
        silence_timeout: float = 30.0,
        reconnect_min: float = 1.0,
        reconnect_max: float = 30.0,
        stable_after: float = 30.0,
    ) -> None:
        self.kind = kind
        self._connect = connect
        self._on_state = on_state
        self._connect_timeout = connect_timeout
        self._silence_timeout = silence_timeout
        self._reconnect_min = reconnect_min
        self._reconnect_max = reconnect_max
        self._stable_after = stable_after

        self._task: asyncio.Task | None = None
        self._connected = False
        self._last_seen = 0.0
        self._last_state: dict[str, Any] | None = None

    @property
    def live(self) -> bool:
        """True while connected and the processor has been heard from recently."""
        return self._connected and time.monotonic() - self._last_seen < self._silence_timeout

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name=f"hyperion-state-{self.kind}")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._connected = False

    # ------------------------------------------------------------------

    async def _run(self) -> None:
        delay = self._reconnect_min
        warned = False
        while True:
            started = time.monotonic()
            try:
                await self._follow()
                reason = "the processor closed the connection"
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - whatever went wrong, the answer is to reconnect
                reason = repr(err) if isinstance(err, TimeoutError) else str(err) or type(err).__name__

            if time.monotonic() - started >= self._stable_after:
                delay = self._reconnect_min
                warned = False
            if warned:
                _LOG.debug("The %s state is still down: %s", self.kind, reason)
            else:
                _LOG.warning("Lost the %s state (%s), retrying", self.kind, reason)
                warned = True
            await asyncio.sleep(delay)
            delay = min(delay * 2, self._reconnect_max)

    async def _follow(self) -> None:
        async with asyncio.timeout(self._connect_timeout):
            ws = await self._connect()
        self._last_state = None  # the first state of a connection is passed on even if unchanged
        self._last_seen = time.monotonic()
        self._connected = True
        try:
            await ws.send_str(json.dumps({"request": self.kind}))
            _LOG.info("Following the %s state", self.kind)
            while True:
                message = await ws.receive(timeout=self._silence_timeout)
                if message.type == aiohttp.WSMsgType.TEXT:
                    await self._handle(message.data)
                elif message.type in _CLOSED:
                    return
        finally:
            self._connected = False
            await ws.close()

    async def _handle(self, text: str) -> None:
        try:
            message = json.loads(text)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        self._last_seen = time.monotonic()  # heartbeats count

        state = message.get("state")
        if isinstance(state, str):
            try:
                state = json.loads(state)
            except ValueError:
                state = None
        if not isinstance(state, dict):
            return  # a heartbeat, or something this app doesn't know

        state.pop("timestamp", None)
        if state == self._last_state:
            return
        self._last_state = state
        try:
            await self._on_state(state)
        except Exception:  # noqa: BLE001
            _LOG.exception("Handling a %s update failed", self.kind)
