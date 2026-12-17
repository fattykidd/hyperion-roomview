"""
The room view's own settings, made on the setup page and the room view, kept in ``config.json``.

- ``mode``: ``type`` places every speaker from the type the Hyperion reports; ``mapped`` uses ``mapping``
  first and falls back to the type for any output not in it.
- ``mapping``: output number -> spot key (see layout.SPOTS), or ``none`` to leave that output out of the room.
- ``sub_positions``: output number -> (x, y) in % of the room, where a sub was moved to. Used in both modes.
- ``hyperion_host``: the Hyperion's address, as entered on the setup page. An address given in the
  environment or on the command line is used instead, and is never written here.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .hyperion.meters import OUTPUTS

_LOG = logging.getLogger(__name__)

MODES = ("type", "mapped")
NOT_DRAWN = "none"
CONFIG_FILE = "config.json"

# A host name or IPv4 address, with an optional port: "192.168.1.20", "hyperion-02a999.local", "10.0.0.5:80".
_HOST = re.compile(r"^(?=.{1,253}(?::\d{1,5})?$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::\d{1,5})?$")


class ConfigError(ValueError):
    """Settings that can't be used, with a message for whoever sent them."""


@dataclass(slots=True)
class Config:
    mode: str = "type"
    mapping: dict[int, str] = field(default_factory=dict)
    sub_positions: dict[int, tuple[float, float]] = field(default_factory=dict)
    hyperion_host: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "hyperion_host": self.hyperion_host,
            "mode": self.mode,
            "mapping": {str(number): key for number, key in sorted(self.mapping.items())},
            "sub_positions": {str(number): list(xy) for number, xy in sorted(self.sub_positions.items())},
        }


def parse_host(value: Any) -> str:
    """An address as typed, tidied: "http://192.168.1.20/" becomes "192.168.1.20"."""
    if not isinstance(value, str):
        raise ConfigError("the address must be text")
    host = value.strip().removeprefix("http://").removeprefix("https://").rstrip("/")
    if not _HOST.match(host):
        raise ConfigError(f"{value.strip() or 'an empty address'!r} isn't an address, e.g. 192.168.1.20")
    return host


def parse_mode(value: Any) -> str:
    if value not in MODES:
        raise ConfigError(f"mode must be one of {', '.join(MODES)}")
    return value


def parse_mapping(value: Any, spot_keys: set[str]) -> dict[int, str]:
    if not isinstance(value, dict):
        raise ConfigError("mapping must be an object of output number to spot")
    mapping: dict[int, str] = {}
    for number, key in value.items():
        output = _output_number(number)
        if key != NOT_DRAWN and key not in spot_keys:
            raise ConfigError(f"output {output}: unknown spot {key!r}")
        mapping[output] = key
    return mapping


def parse_sub_positions(value: Any) -> dict[int, tuple[float, float]]:
    if not isinstance(value, dict):
        raise ConfigError("sub_positions must be an object of output number to [x, y]")
    positions: dict[int, tuple[float, float]] = {}
    for number, xy in value.items():
        output = _output_number(number)
        if not (isinstance(xy, list | tuple) and len(xy) == 2 and all(_is_number(v) for v in xy)):
            raise ConfigError(f"output {output}: a position is [x, y] in % of the room")
        positions[output] = (_clamp_percent(xy[0]), _clamp_percent(xy[1]))
    return positions


def _output_number(value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ConfigError(f"{value!r} is not an output number") from None
    if not 1 <= number <= OUTPUTS:
        raise ConfigError(f"output {number} doesn't exist (1 to {OUTPUTS})")
    return number


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _clamp_percent(value: float) -> float:
    return round(min(100.0, max(0.0, float(value))), 1)


class ConfigStore:
    """Reads and writes ``config.json`` in the data folder."""

    def __init__(self, folder: Path, spot_keys: set[str]) -> None:
        self.path = folder / CONFIG_FILE
        self._spot_keys = spot_keys

    def load(self) -> Config:
        """The saved settings, or the defaults if there are none. A damaged file is set aside, not lost."""
        if not self.path.exists():
            return Config()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            host = data.get("hyperion_host")
            return Config(
                hyperion_host=parse_host(host) if host else None,
                mode=parse_mode(data.get("mode", "type")),
                mapping=parse_mapping(data.get("mapping", {}), self._spot_keys),
                sub_positions=parse_sub_positions(data.get("sub_positions", {})),
            )
        except (OSError, ValueError, AttributeError) as err:
            kept = self.path.with_suffix(".json.bad")
            _LOG.error("Can't use %s (%s); starting from the defaults and keeping it as %s", self.path, err, kept)
            self.path.replace(kept)
            return Config()

    def save(self, config: Config) -> None:
        """Write the settings so a crash halfway can't leave a half-written file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(config.to_json(), indent=2) + "\n"
        with tempfile.NamedTemporaryFile("w", dir=self.path.parent, delete=False, encoding="utf-8") as tmp:
            tmp.write(text)
        os.replace(tmp.name, self.path)
