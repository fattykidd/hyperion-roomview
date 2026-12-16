"""
The room view's web server.

It serves the page and keeps one WebSocket per open page. Through it every page gets the outputs (what is on
each one) when it connects and whenever they change, then every meter reading as it arrives.

The meter stream only runs while at least one page is open. It is closed a few seconds after the last page
goes, so a page reload doesn't close and reopen it.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from .hyperion import Hyperion
from .hyperion.meters import OUTPUTS, MeterStatus, MeterStream, Reading
from .hyperion.outputs import Output, parse_outputs, unused
from .hyperion.state import StateStream
from .layout import Placement, place

_LOG = logging.getLogger(__name__)

WEB_DIR = Path(__file__).parent / "web"
SEND_TIMEOUT = 1.0  # a page that can't take a message this quickly misses it rather than holding up others


class RoomView:
    """Connects the processor's streams to every open page."""

    def __init__(self, hyperion: Hyperion, *, stop_after: float = 5.0) -> None:
        self._hyperion = hyperion
        self._stop_after = stop_after
        self._pages: set[web.WebSocketResponse] = set()
        self._stop_timer: asyncio.TimerHandle | None = None

        self.outputs: list[Output] = [unused(number) for number in range(1, OUTPUTS + 1)]
        self.placements: dict[int, Placement] = {}
        self.meters = MeterStream(hyperion.open_meters, self._on_reading, self._on_meter_status)
        self.speakers = StateStream("speakers", hyperion.open_state, self._on_speakers)

    def app(self) -> web.Application:
        """The web app. The processor is followed from startup until shutdown."""
        app = web.Application()
        app.router.add_get("/", self._index)
        app.router.add_get("/ws", self._page_socket)
        app.router.add_static("/static", WEB_DIR)
        app.cleanup_ctx.append(self._lifetime)
        return app

    async def _lifetime(self, _app: web.Application) -> AsyncIterator[None]:
        await self._hyperion.open()
        self.speakers.start()
        try:
            yield
        finally:
            await self._shut_down()

    async def _shut_down(self) -> None:
        if self._stop_timer is not None:
            self._stop_timer.cancel()
            self._stop_timer = None
        for page in list(self._pages):
            await page.close()
        await self.meters.stop()
        await self.speakers.stop()
        await self._hyperion.close()

    # --------------------------------------------------------------- pages

    async def _index(self, _request: web.Request) -> web.FileResponse:
        return web.FileResponse(WEB_DIR / "index.html")

    async def _page_socket(self, request: web.Request) -> web.WebSocketResponse:
        page = web.WebSocketResponse(heartbeat=30)
        await page.prepare(request)

        self._pages.add(page)
        self._page_opened()
        await self._send(page, self._outputs_message())
        await self._send(page, {"type": "status", "meters": self.meters.status})
        try:
            async for message in page:
                if message.type == WSMsgType.TEXT:
                    self._handle_page_message(message.data)
        finally:
            self._pages.discard(page)
            self._page_closed()
        return page

    def _handle_page_message(self, text: str) -> None:
        try:
            message = json.loads(text)
        except ValueError:
            return
        if isinstance(message, dict) and message.get("type") == "reset_peaks":
            self.meters.reset_peaks()

    def _page_opened(self) -> None:
        if self._stop_timer is not None:
            self._stop_timer.cancel()
            self._stop_timer = None
        self.meters.start()

    def _page_closed(self) -> None:
        if self._pages or self._stop_timer is not None:
            return
        loop = asyncio.get_running_loop()
        self._stop_timer = loop.call_later(self._stop_after, self._stop_meters)

    def _stop_meters(self) -> None:
        self._stop_timer = None
        if not self._pages:
            _LOG.info("No page is open, closing the meter stream")
            asyncio.get_running_loop().create_task(self.meters.stop())

    # --------------------------------------------------------------- the processor

    async def _on_speakers(self, state: dict[str, Any]) -> None:
        outputs = parse_outputs(state)
        if outputs is None or outputs == self.outputs:
            return
        self.outputs = outputs
        self.placements = place(outputs)
        _LOG.info("Outputs in use: %s", ", ".join(f"{o.number} {o.name}" for o in outputs if o.enabled) or "none")
        await self._send_all(self._outputs_message())

    async def _on_reading(self, reading: Reading) -> None:
        await self._send_all(
            {"type": "levels", "levels": reading.levels, "peaks": reading.peaks, "clipping": reading.clipping}
        )

    async def _on_meter_status(self, status: MeterStatus) -> None:
        await self._send_all({"type": "status", "meters": status})

    # --------------------------------------------------------------- sending

    def _outputs_message(self) -> dict[str, Any]:
        """Every output, and where the ones in use are drawn (``place`` is null for one that can't be placed)."""
        return {
            "type": "outputs",
            "outputs": [
                {
                    **output.to_json(),
                    "place": placement.to_json() if (placement := self.placements.get(output.number)) else None,
                }
                for output in self.outputs
            ],
        }

    async def _send_all(self, message: dict[str, Any]) -> None:
        if not self._pages:
            return
        text = json.dumps(message)
        await asyncio.gather(*(self._send_text(page, text) for page in list(self._pages)))

    async def _send(self, page: web.WebSocketResponse, message: dict[str, Any]) -> None:
        await self._send_text(page, json.dumps(message))

    @staticmethod
    async def _send_text(page: web.WebSocketResponse, text: str) -> None:
        if page.closed:
            return
        try:
            async with asyncio.timeout(SEND_TIMEOUT):
                await page.send_str(text)
        except (TimeoutError, ConnectionError, RuntimeError):
            pass  # the page is going away, or too slow for this one
