"""
Where the room view's settings come from.

Each setting can be given on the command line or in the environment (in Docker, the ``.env`` file beside
``compose.yaml``). The command line wins.
"""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PORT = 8780
DEFAULT_DATA = "data"


@dataclass(frozen=True, slots=True)
class Settings:
    hyperion_host: str
    port: int = DEFAULT_PORT
    data: Path = Path(DEFAULT_DATA)
    log_level: str = "info"


def load_settings(argv: list[str] | None = None) -> Settings:
    parser = argparse.ArgumentParser(
        prog="hyperion-roomview",
        description="A live room view of the AudioControl Hyperion APR-16's speaker levels.",
    )
    parser.add_argument(
        "--hyperion",
        default=os.environ.get("HYPERION_HOST"),
        help="the Hyperion's address (or set HYPERION_HOST)",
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
        default=Path(os.environ.get("ROOMVIEW_DATA") or DEFAULT_DATA),
        help=f"the folder the room view keeps its settings in (or set ROOMVIEW_DATA; default ./{DEFAULT_DATA})",
    )
    parser.add_argument(
        "--log-level",
        default=os.environ.get("LOG_LEVEL") or "info",
        choices=["debug", "info", "warning", "error"],
        type=str.lower,
        help="how much to log (or set LOG_LEVEL; default info)",
    )
    args = parser.parse_args(argv)
    if not args.hyperion:
        parser.error("the Hyperion's address is needed: --hyperion 192.168.x.x, or HYPERION_HOST")
    return Settings(hyperion_host=args.hyperion, port=args.port, data=args.data, log_level=args.log_level)
