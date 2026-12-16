"""
What is on each of the processor's 20 outputs, from its ``speakers`` state.

Any speaker can be on any output. A speaker's ``id`` is the physical output it is on (1 to 20); its
``output`` field is the processor's internal channel and is not used here. An output with nothing on it is
reported with ``enabled: false``, ``type: "---"`` and an empty ``layout_role``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .meters import OUTPUTS

UNUSED = "---"


@dataclass(frozen=True, slots=True)
class Output:
    """One physical output and the speaker on it."""

    number: int
    name: str
    type: str  # FL, C, SW, TFL ...
    role: str  # bed, sub, height, or "" when unused
    enabled: bool

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def unused(number: int) -> Output:
    return Output(number=number, name=f"Output {number}", type=UNUSED, role="", enabled=False)


def parse_outputs(state: dict[str, Any]) -> list[Output] | None:
    """All 20 outputs, output 1 first, or None when the state has no speaker list."""
    speakers = state.get("speakers")
    if not isinstance(speakers, list):
        return None

    outputs = {number: unused(number) for number in range(1, OUTPUTS + 1)}
    for speaker in speakers:
        if not isinstance(speaker, dict):
            continue
        number = speaker.get("id")
        if not isinstance(number, int) or isinstance(number, bool) or not 1 <= number <= OUTPUTS:
            continue

        kind = str(speaker.get("type") or UNUSED)
        enabled = speaker.get("enabled", kind != UNUSED) is True and kind != UNUSED
        if not enabled:
            continue
        label = str(speaker.get("custom_name") or "").strip() or str(speaker.get("name") or "").strip()
        outputs[number] = Output(
            number=number,
            name=label if label and label != UNUSED else f"Output {number}",
            type=kind,
            role=str(speaker.get("layout_role") or ""),
            enabled=True,
        )
    return [outputs[number] for number in range(1, OUTPUTS + 1)]
