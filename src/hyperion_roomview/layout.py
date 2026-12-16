"""
Where each speaker is drawn in the room.

The room is seen from above with the screen at the top. Positions are percentages of the room's width (x)
and depth (y), so the page can draw it at any size.

Each output is drawn at a spot. By default the spot comes from the speaker type the Hyperion reports,
whatever output it is on; in mapped mode the setup page's choice comes first. Subs are numbered in output
order and stand at default places until they are moved. Transducers are drawn in a strip under the room.
A type this table doesn't know is left out of the room (its meter is still listed) and logged, so the
table can learn it.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any

from .config import NOT_DRAWN, Config
from .hyperion.outputs import Output

_LOG = logging.getLogger(__name__)

BED, HEIGHT, SUB, TRANSDUCER = "bed", "height", "sub", "transducer"


@dataclass(frozen=True, slots=True)
class Spot:
    """A place a speaker can be drawn."""

    key: str
    label: str  # short, drawn on the speaker
    name: str  # long, for the setup page
    x: float
    y: float
    kind: str  # bed, height, sub or transducer

    def to_json(self) -> dict[str, Any]:
        return {"key": self.key, "label": self.label, "name": self.name, "kind": self.kind}


SPOTS: dict[str, Spot] = {
    spot.key: spot
    for spot in (
        Spot("L", "L", "Front Left", 18, 11, BED),
        Spot("C", "C", "Center", 50, 9, BED),
        Spot("R", "R", "Front Right", 82, 11, BED),
        Spot("Lw", "Lw", "Wide Left", 6, 28, BED),
        Spot("Rw", "Rw", "Wide Right", 94, 28, BED),
        Spot("Ls", "Ls", "Side Left", 7, 50, BED),
        Spot("Rs", "Rs", "Side Right", 93, 50, BED),
        Spot("Lb", "Lb", "Back Left", 24, 92, BED),
        Spot("Rb", "Rb", "Back Right", 76, 92, BED),
        Spot("Ltf", "Ltf", "Top Front Left", 34, 30, HEIGHT),
        Spot("Rtf", "Rtf", "Top Front Right", 66, 30, HEIGHT),
        Spot("Ltm", "Ltm", "Top Middle Left", 34, 50, HEIGHT),
        Spot("Rtm", "Rtm", "Top Middle Right", 66, 50, HEIGHT),
        Spot("Ltr", "Ltr", "Top Rear Left", 34, 71, HEIGHT),
        Spot("Rtr", "Rtr", "Top Rear Right", 66, 71, HEIGHT),
        Spot("sub", "Sub", "Subwoofer", 50, 93, SUB),
        Spot("seat1", "Seat 1", "Transducer, seat 1", 0, 0, TRANSDUCER),
        Spot("seat2", "Seat 2", "Transducer, seat 2", 0, 0, TRANSDUCER),
        Spot("seat3", "Seat 3", "Transducer, seat 3", 0, 0, TRANSDUCER),
        Spot("seat4", "Seat 4", "Transducer, seat 4", 0, 0, TRANSDUCER),
    )
}

# Hyperion type code -> spot. Codes as reported by the processor.
TYPE_SPOTS: dict[str, str] = {
    "FL": "L",
    "C": "C",
    "FR": "R",
    "SL": "Ls",
    "SR": "Rs",
    "SBL": "Lb",
    "SBR": "Rb",
    "TFL": "Ltf",
    "TFR": "Rtf",
    "TML": "Ltm",
    "TMR": "Rtm",
    "TBL": "Ltr",
    "TBR": "Rtr",
    "SW": "sub",
}

# Where subs stand until they are moved, by how many there are: front corners first, then the back.
SUB_SPOTS: list[tuple[float, float]] = [(7, 7), (93, 7), (50, 93), (7, 93), (93, 93), (50, 20)]

NUDGE = 4  # how far a speaker is moved when its spot is already taken


@dataclass(frozen=True, slots=True)
class Placement:
    """One speaker in the room (x and y are unused for a transducer, which is drawn under the room)."""

    label: str
    x: float
    y: float
    kind: str

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


_warned_types: set[str] = set()


def auto_spot(output: Output) -> str | None:
    """The spot the speaker's type gives it, or None for a type this table doesn't know."""
    if output.role == SUB or output.type == "SW":
        return "sub"
    return TYPE_SPOTS.get(output.type)


def place(outputs: list[Output], config: Config) -> dict[int, Placement]:
    """Where each output in use is drawn, by output number. Outputs not drawn are left out."""
    spots: dict[int, str] = {}
    for output in outputs:
        if not output.enabled:
            continue
        key = config.mapping.get(output.number) if config.mode == "mapped" else None
        key = key or auto_spot(output)
        if key is None:
            if output.type not in _warned_types:
                _warned_types.add(output.type)
                _LOG.warning("Output %s has a speaker type this app can't place: %s", output.number, output.type)
            continue
        if key != NOT_DRAWN:
            spots[output.number] = key

    placements: dict[int, Placement] = {}
    taken: set[tuple[float, float]] = set()

    subs = [number for number, key in spots.items() if key == "sub"]
    for index, number in enumerate(subs):
        x, y = config.sub_positions.get(number) or SUB_SPOTS[index % len(SUB_SPOTS)]
        taken.add((x, y))
        placements[number] = Placement(label=f"Sub {index + 1}", x=x, y=y, kind=SUB)

    for number, key in spots.items():
        if key == "sub":
            continue
        spot = SPOTS[key]
        x, y = (spot.x, spot.y) if spot.kind == TRANSDUCER else _free_spot(spot.x, spot.y, taken)
        placements[number] = Placement(label=spot.label, x=x, y=y, kind=spot.kind)

    return dict(sorted(placements.items()))


def _free_spot(x: float, y: float, taken: set[tuple[float, float]]) -> tuple[float, float]:
    """The spot itself, or the nearest free one to its right, so two speakers on one spot don't overlap."""
    while (x, y) in taken:
        x = min(x + NUDGE, 96)
        if x == 96 and (x, y) in taken:
            y = min(y + NUDGE, 96)
    taken.add((x, y))
    return x, y
