"""
The room view's web server.

It serves the room view (``/``) and the setup page (``/setup``), a small JSON API for the settings, and one
WebSocket per open page. Until the Hyperion's address is known, ``/`` leads to the setup page to ask for it. Through it every page gets the outputs (what is on each one and where it is drawn)
when it connects and whenever they change, then every meter reading as it arrives.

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

from .config import ConfigError, ConfigStore, parse_host, parse_mapping, parse_mode, parse_sub_positions
from .hyperion import Hyperion
from .hyperion.meters import OUTPUTS, MeterStatus, MeterStream, Reading
from .hyperion.outputs import Output, parse_outputs, unused
from .hyperion.state import StateStream
from .layout import SPOTS, Placement, auto_spot, place

_LOG = logging.getLogger(__name__)

WEB_DIR = Path(__file__).parent / "web"
SEND_TIMEOUT = 1.0  # a page that can't take a message this quickly misses it rather than holding up others


class RoomView:
    """Connects the processor's streams and the settings to every open page."""

    def __init__(
        self, hyperion: Hyperion, store: ConfigStore, *, host_locked: bool = False, stop_after: float = 5.0
    ) -> None:
        """
        :param host_locked: the address came from the environment or command line, so the setup page shows
            it but can't change it. Otherwise the address saved by the setup page is used.
        """
        self._hyperion = hyperion
        self._store = store
        self._host_locked = host_locked
        self._stop_after = stop_after
        self._pages: set[web.WebSocketResponse] = set()
        self._stop_timer: asyncio.TimerHandle | None = None

        self.config = store.load()
        if not host_locked:
            hyperion.host = self.config.hyperion_host
        self.outputs: list[Output] = [unused(number) for number in range(1, OUTPUTS + 1)]
        self.placements: dict[int, Placement] = {}
        self.meters = MeterStream(hyperion.open_meters, self._on_reading, self._on_meter_status)
        self.speakers = StateStream("speakers", hyperion.open_state, self._on_speakers)

    def app(self) -> web.Application:
        """The web app. The processor is followed from startup until shutdown."""
        app = web.Application()
        app.router.add_get("/", self._room_page)
        app.router.add_get("/setup", self._page("setup.html"))
        app.router.add_get("/ws", self._page_socket)
        app.router.add_get("/api/setup", self._get_setup)
        app.router.add_post("/api/hyperion/check", self._check_hyperion)
        app.router.add_put("/api/hyperion", self._put_hyperion)
        app.router.add_put("/api/placement", self._put_placement)
        app.router.add_put("/api/subs", self._put_subs)
        app.router.add_static("/static", WEB_DIR)
        app.cleanup_ctx.append(self._lifetime)
        return app

    async def _lifetime(self, _app: web.Application) -> AsyncIterator[None]:
        await self._hyperion.open()
        if self._hyperion.host:
            self.speakers.start()
        else:
            _LOG.info("No address for the Hyperion yet: open the room view to set it up")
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

    async def _room_page(self, _request: web.Request) -> web.StreamResponse:
        if not self._hyperion.host:
            raise web.HTTPFound("/setup")
        return web.FileResponse(WEB_DIR / "index.html")

    @staticmethod
    def _page(name: str):
        async def serve(_request: web.Request) -> web.FileResponse:
            return web.FileResponse(WEB_DIR / name)

        return serve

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
        if self._hyperion.host:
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

    # --------------------------------------------------------------- the settings API

    async def _get_setup(self, _request: web.Request) -> web.Response:
        """What the setup page needs: the settings, every output with its automatic spot, and every spot."""
        outputs = [{**output.to_json(), "auto": auto_spot(output)} for output in self.outputs]
        return web.json_response(
            {
                "hyperion": {
                    "host": self._hyperion.host,
                    "locked": self._host_locked,
                    "connected": self.speakers.live,
                },
                "config": self.config.to_json(),
                "outputs": outputs,
                "spots": [spot.to_json() for spot in SPOTS.values()],
            }
        )

    async def _check_hyperion(self, request: web.Request) -> web.Response:
        """Test an address before it is saved: ``{"host": "..."}``."""
        body = await self._json_body(request)
        try:
            host = parse_host(body.get("host"))
        except ConfigError as err:
            return web.json_response({"ok": False, "message": str(err)})
        result = await self._hyperion.check(host)
        return web.json_response({"ok": result.ok, "message": result.message, "host": host})

    async def _put_hyperion(self, request: web.Request) -> web.Response:
        """Use and save a new address: ``{"host": "..."}``."""
        if self._host_locked:
            raise web.HTTPConflict(
                text="The address is set by HYPERION_HOST or --hyperion, so it can't be changed here."
            )
        body = await self._json_body(request)
        try:
            host = parse_host(body.get("host"))
        except ConfigError as err:
            raise web.HTTPBadRequest(text=str(err)) from None
        self.config.hyperion_host = host
        self._store.save(self.config)
        await self._use_host(host)
        return web.json_response(self.config.to_json())

    async def _use_host(self, host: str) -> None:
        """Follow the Hyperion at a new address, from scratch."""
        _LOG.info("Following the Hyperion at %s", host)
        await self.meters.stop()
        await self.speakers.stop()
        self._hyperion.host = host
        self.meters.reset_peaks()
        self.outputs = [unused(number) for number in range(1, OUTPUTS + 1)]
        self.placements = {}
        await self._send_all(self._outputs_message())
        self.speakers.start()
        if self._pages:
            self.meters.start()

    async def _put_placement(self, request: web.Request) -> web.Response:
        """The setup page's choices: ``{"mode": ..., "mapping": {...}}``."""
        body = await self._json_body(request)
        try:
            mode = parse_mode(body.get("mode"))
            mapping = parse_mapping(body.get("mapping", {}), set(SPOTS))
        except ConfigError as err:
            raise web.HTTPBadRequest(text=str(err)) from None
        self.config.mode, self.config.mapping = mode, mapping
        await self._settings_changed()
        return web.json_response(self.config.to_json())

    async def _put_subs(self, request: web.Request) -> web.Response:
        """Where the subs were moved to: ``{"positions": {"4": [x, y], ...}}``. An empty object resets them."""
        body = await self._json_body(request)
        try:
            self.config.sub_positions = parse_sub_positions(body.get("positions", {}))
        except ConfigError as err:
            raise web.HTTPBadRequest(text=str(err)) from None
        await self._settings_changed()
        return web.json_response(self.config.to_json())

    @staticmethod
    async def _json_body(request: web.Request) -> dict[str, Any]:
        try:
            body = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="the body must be JSON") from None
        if not isinstance(body, dict):
            raise web.HTTPBadRequest(text="the body must be a JSON object")
        return body

    async def _settings_changed(self) -> None:
        self._store.save(self.config)
        self.placements = place(self.outputs, self.config)
        await self._send_all(self._outputs_message())

    # --------------------------------------------------------------- the processor

    async def _on_speakers(self, state: dict[str, Any]) -> None:
        outputs = parse_outputs(state)
        if outputs is None or outputs == self.outputs:
            return
        self.outputs = outputs
        self.placements = place(outputs, self.config)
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
        """Every output, and where the ones in use are drawn (``place`` is null for one that isn't drawn)."""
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
