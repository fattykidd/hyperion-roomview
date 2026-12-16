"""Talking to the AudioControl Hyperion APR-16."""

from __future__ import annotations

from typing import Any

import aiohttp

METER_PATH = "/commands.v1.AtlasService/VUMeterStream"
STATE_PATH = "/ws/state"


class Hyperion:
    """
    The processor's two live connections: the state WebSocket and the meter stream (both on port 80).

    ``open`` must be called, from inside the event loop, before either is used; ``close`` ends both.
    """

    def __init__(self, host: str, *, connect_timeout: float = 10.0) -> None:
        self.host = host
        self._connect_timeout = connect_timeout
        self._client: aiohttp.ClientSession | None = None

    async def open(self) -> None:
        if self._client is None:
            self._client = aiohttp.ClientSession()

    async def close(self) -> None:
        session, self._client = self._client, None
        if session is not None:
            await session.close()

    @property
    def _session(self) -> aiohttp.ClientSession:
        if self._client is None:
            raise RuntimeError("Hyperion.open() has not been called")
        return self._client

    async def open_state(self) -> aiohttp.ClientWebSocketResponse:
        """A WebSocket to the processor's live state."""
        return await self._session.ws_connect(f"ws://{self.host}{STATE_PATH}")

    def open_meters(self, body: bytes) -> Any:
        """The meter stream, a server-streaming Connect call. Use the result with ``async with``."""
        return self._session.post(
            f"http://{self.host}{METER_PATH}",
            data=body,
            headers={"Content-Type": "application/connect+proto", "Connect-Protocol-Version": "1"},
            timeout=aiohttp.ClientTimeout(total=None, sock_connect=self._connect_timeout),
        )
