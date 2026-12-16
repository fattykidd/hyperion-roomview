"""Start the room view: ``hyperion-roomview --hyperion 192.168.x.x`` or ``python -m hyperion_roomview``."""

from __future__ import annotations

import logging

from aiohttp import web

from . import __version__
from .config import ConfigStore
from .hyperion import Hyperion
from .layout import SPOTS
from .server import RoomView
from .settings import load_settings

_LOG = logging.getLogger("hyperion_roomview")


def main() -> None:
    settings = load_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    if settings.log_level != "debug":
        logging.getLogger("aiohttp.access").setLevel(logging.WARNING)  # one line per request is noise
    _LOG.info("Hyperion Room View %s, following the Hyperion at %s", __version__, settings.hyperion_host)
    _LOG.info("Open http://<this machine's address>:%s in a browser", settings.port)
    store = ConfigStore(settings.data, set(SPOTS))
    _LOG.info("Settings are kept in %s", store.path.resolve())
    room = RoomView(Hyperion(settings.hyperion_host), store)
    web.run_app(room.app(), port=settings.port, print=None)


if __name__ == "__main__":
    main()
