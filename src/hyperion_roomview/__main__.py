"""Start the room view: ``hyperion-roomview --hyperion 192.168.x.x`` or ``python -m hyperion_roomview``."""

from __future__ import annotations

import asyncio
import logging
import webbrowser

from aiohttp import web

from . import __version__
from .config import ConfigStore
from .hyperion import Hyperion
from .layout import SPOTS
from .server import RoomView
from .settings import Settings, load_settings

_LOG = logging.getLogger("hyperion_roomview")


def main() -> None:
    settings = load_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    if settings.log_level != "debug":
        logging.getLogger("aiohttp.access").setLevel(logging.WARNING)  # one line per request is noise
    _LOG.info("Hyperion Room View %s", __version__)
    if settings.hyperion_host:
        _LOG.info("Following the Hyperion at %s (set by HYPERION_HOST or --hyperion)", settings.hyperion_host)
    store = ConfigStore(settings.data, set(SPOTS))
    _LOG.info("Settings are kept in %s", store.path.resolve())
    _LOG.info("Open http://localhost:%s (or this machine's address) in a browser. Ctrl+C stops it.", settings.port)

    room = RoomView(Hyperion(settings.hyperion_host), store, host_locked=bool(settings.hyperion_host))
    app = room.app()
    if settings.open_browser:
        app.on_startup.append(_open_browser_soon(settings))
    web.run_app(app, port=settings.port, print=None)


def _open_browser_soon(settings: Settings):
    """Open the room view in the default browser once the server is up."""

    async def on_startup(_app: web.Application) -> None:
        url = f"http://localhost:{settings.port}/"
        asyncio.get_running_loop().call_later(1.0, webbrowser.open, url)

    return on_startup


if __name__ == "__main__":
    main()
