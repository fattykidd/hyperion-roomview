"""Talking to the AudioControl Hyperion APR-16."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any

import aiohttp

METER_PATH = "/commands.v1.AtlasService/VUMeterStream"
STATE_PATH = "/ws/state"
CHECK_TIMEOUT = 5.0
CLOSE_TIMEOUT = 1.0


class NoHost(RuntimeError):
    """The Hyperion's address hasn't been set yet."""


@dataclass(frozen=True, slots=True)
class CheckResult:
    """What a connection test found."""

    ok: bool
    message: str
    layout: str | None = None
    outputs_in_use: int | None = None


class Hyperion:
    """
    The processor's two live connections: the state WebSocket and the meter stream (both on port 80).

    ``open`` must be called, from inside the event loop, before either is used; ``close`` ends both. ``host``
    may be None until it is set on the setup page; connecting without one raises NoHost.
    """

    def __init__(self, host: str | None, *, connect_timeout: float = 10.0) -> None:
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

    def _host(self) -> str:
        if not self.host:
            raise NoHost("no address set for the Hyperion")
        return self.host

    async def open_state(self) -> aiohttp.ClientWebSocketResponse:
        """A WebSocket to the processor's live state."""
        return await self._session.ws_connect(f"ws://{self._host()}{STATE_PATH}")

    def open_meters(self, body: bytes) -> Any:
        """The meter stream, a server-streaming Connect call. Use the result with ``async with``."""
        return self._session.post(
            f"http://{self._host()}{METER_PATH}",
            data=body,
            headers={"Content-Type": "application/connect+proto", "Connect-Protocol-Version": "1"},
            timeout=aiohttp.ClientTimeout(total=None, sock_connect=self._connect_timeout),
        )

    async def check(self, host: str) -> CheckResult:
        """Whether a Hyperion answers at ``host``: asks it for its speakers, as the room view will."""
        try:
            async with asyncio.timeout(CHECK_TIMEOUT):
                ws = await self._session.ws_connect(
                    f"ws://{host}{STATE_PATH}", timeout=aiohttp.ClientWSTimeout(ws_close=CLOSE_TIMEOUT)
                )
            try:
                async with asyncio.timeout(CHECK_TIMEOUT):
                    await ws.send_str(json.dumps({"request": "speakers"}))
                    async for message in ws:
                        if message.type != aiohttp.WSMsgType.TEXT:
                            continue
                        state = _state_of(message.data)
                        if state is not None:
                            return _found(host, state)
            finally:
                await ws.close()  # bounded by CLOSE_TIMEOUT, so a slow goodbye doesn't spoil the answer
        except TimeoutError:
            return CheckResult(False, f"No answer from {host} within {CHECK_TIMEOUT:.0f} seconds.")
        except aiohttp.WSServerHandshakeError:
            return CheckResult(False, f"{host} answered, but it doesn't look like a Hyperion APR-16.")
        except (aiohttp.ClientConnectorError, OSError):
            return CheckResult(False, f"Can't reach {host}. Check the address, and that the Hyperion is on.")
        except aiohttp.ClientError as err:
            return CheckResult(False, f"{host} didn't answer like a Hyperion APR-16 ({type(err).__name__}).")
        return CheckResult(False, f"{host} closed the connection without sending its speakers.")


def _state_of(text: str) -> dict[str, Any] | None:
    try:
        message = json.loads(text)
        state = message.get("state") if isinstance(message, dict) else None
        if isinstance(state, str):
            state = json.loads(state)
    except ValueError:
        return None
    return state if isinstance(state, dict) and isinstance(state.get("speakers"), list) else None


def _found(host: str, state: dict[str, Any]) -> CheckResult:
    in_use = sum(1 for s in state["speakers"] if isinstance(s, dict) and s.get("enabled") and s.get("type") != "---")
    layout = state.get("layout") if isinstance(state.get("layout"), str) else None
    described = f"{layout} layout, " if layout else ""
    return CheckResult(True, f"Found a Hyperion at {host}: {described}{in_use} outputs in use.", layout, in_use)
