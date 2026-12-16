"""
Where each speaker is drawn in the room.

The room is seen from above with the screen at the top. Positions are percentages of the room's width (x)
and depth (y), so the page can draw it at any size.

A speaker is placed by its type, whatever output it is on. Subs (role ``sub`` or type ``SW``) are spread
around the room in output order, since a type can't say where a sub stands. A type this table doesn't know
is left unplaced: it still has its meter, and its type is logged so the table can learn it.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any

from .hyperion.outputs import Output

_LOG = logging.getLogger(__name__)

SUB_TYPE = "SW"
SUB_ROLE = "sub"

# Hyperion type code -> (short label, x %, y %, overhead). Codes as reported by the processor.
POSITIONS: dict[str, tuple[str, float, float, bool]] = {
    "FL": ("L", 18, 11, False),
    "C": ("C", 50, 9, False),
    "FR": ("R", 82, 11, False),
    "SL": ("Ls", 7, 50, False),
    "SR": ("Rs", 93, 50, False),
    "SBL": ("Lb", 24, 92, False),
    "SBR": ("Rb", 76, 92, False),
    "TFL": ("Ltf", 34, 30, True),
    "TFR": ("Rtf", 66, 30, True),
    "TML": ("Ltm", 34, 50, True),
    "TMR": ("Rtm", 66, 50, True),
    "TBL": ("Ltr", 34, 71, True),
    "TBR": ("Rtr", 66, 71, True),
}

# Where subs go by default, by how many there are: front corners first, then the back.
SUB_SPOTS: list[tuple[float, float]] = [(7, 7), (93, 7), (50, 93), (7, 93), (93, 93), (50, 20)]

NUDGE = 4  # how far a speaker is moved when its spot is already taken


@dataclass(frozen=True, slots=True)
class Placement:
    """One speaker in the room."""

    label: str
    x: float
    y: float
    overhead: bool = False
    sub: bool = False

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


_warned_types: set[str] = set()


def place(outputs: list[Output]) -> dict[int, Placement]:
    """Where each output in use is drawn, by output number. Outputs that can't be placed are left out."""
    placements: dict[int, Placement] = {}
    taken: set[tuple[float, float]] = set()

    subs = [o for o in outputs if o.enabled and (o.role == SUB_ROLE or o.type == SUB_TYPE)]
    for index, output in enumerate(subs):
        x, y = SUB_SPOTS[index % len(SUB_SPOTS)]
        x, y = _free_spot(x, y, taken)
        placements[output.number] = Placement(label=f"Sub {index + 1}", x=x, y=y, sub=True)

    for output in outputs:
        if not output.enabled or output.number in placements:
            continue
        known = POSITIONS.get(output.type)
        if known is None:
            if output.type not in _warned_types:
                _warned_types.add(output.type)
                _LOG.warning("Output %s has a speaker type this app can't place yet: %s", output.number, output.type)
            continue
        label, x, y, overhead = known
        x, y = _free_spot(x, y, taken)
        placements[output.number] = Placement(label=label, x=x, y=y, overhead=overhead)

    return placements


def _free_spot(x: float, y: float, taken: set[tuple[float, float]]) -> tuple[float, float]:
    """The spot itself, or the nearest free one to its right, so two speakers of one type don't overlap."""
    while (x, y) in taken:
        x = min(x + NUDGE, 96)
        if x == 96 and (x, y) in taken:
            y = min(y + NUDGE, 96)
    taken.add((x, y))
    return x, y
