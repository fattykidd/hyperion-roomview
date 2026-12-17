"""
Where the room view's start-up settings come from.

Each can be given on the command line or in the environment (in Docker, the ``.env`` file beside
``compose.yaml``); the command line wins. All are optional. Without an address for the Hyperion the room
view starts anyway and asks for one on its setup page.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__

APP_NAME = "hyperion-roomview"
DEFAULT_PORT = 8780


def is_packaged() -> bool:
    """True when running as the stand-alone program built by PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def default_data_folder() -> Path:
    """
    ``./data`` when run from the source or in Docker; the user's own settings folder for the packaged
    program, which may sit somewhere it can't write to.
    """
    if not is_packaged():
        return Path("data")
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP_NAME


@dataclass(frozen=True, slots=True)
class Settings:
    hyperion_host: str | None = None  # None: taken from the setup page
    port: int = DEFAULT_PORT
    data: Path = Path("data")
    log_level: str = "info"
    open_browser: bool = False


def load_settings(argv: list[str] | None = None) -> Settings:
    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description="A live room view of the AudioControl Hyperion APR-16's speaker levels.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--hyperion",
        default=os.environ.get("HYPERION_HOST") or None,
        help="the Hyperion's address (or set HYPERION_HOST); when set, the setup page can't change it",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("ROOMVIEW_PORT") or DEFAULT_PORT),
        help=f"the port to serve the room view on (or set ROOMVIEW_PORT; default {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=Path(os.environ["ROOMVIEW_DATA"]) if os.environ.get("ROOMVIEW_DATA") else default_data_folder(),
        help="the folder the room view keeps its settings in (or set ROOMVIEW_DATA)",
    )
    parser.add_argument(
        "--log-level",
        default=os.environ.get("LOG_LEVEL") or "info",
        choices=["debug", "info", "warning", "error"],
        type=str.lower,
        help="how much to log (or set LOG_LEVEL; default info)",
    )
    parser.add_argument(
        "--open-browser",
        action=argparse.BooleanOptionalAction,
        default=is_packaged(),
        help="open the room view in the default browser on start (default: only for the packaged program)",
    )
    args = parser.parse_args(argv)
    return Settings(
        hyperion_host=args.hyperion,
        port=args.port,
        data=args.data,
        log_level=args.log_level,
        open_browser=args.open_browser,
    )
