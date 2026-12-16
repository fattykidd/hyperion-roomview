"""Reading what is on each output from the speakers state."""

from __future__ import annotations

from hyperion_roomview.hyperion.outputs import parse_outputs


def speaker(number: int, name: str, kind: str, role: str, *, enabled: bool = True, custom: str = "") -> dict:
    """One entry of the speakers state, as the processor sends it."""
    return {
        "id": number,
        "name": name,
        "type": kind,
        "layout_role": role,
        "enabled": enabled,
        "custom_name": custom,
        "output": 19,
    }


def test_every_output_is_listed_in_order() -> None:
    outputs = parse_outputs({"speakers": [speaker(16, "Sub 3", "SW", "sub"), speaker(1, "Front Left", "FL", "bed")]})
    assert outputs is not None
    assert [o.number for o in outputs] == list(range(1, 21))
    assert outputs[0].name == "Front Left" and outputs[0].role == "bed"
    assert outputs[15].type == "SW"


def test_any_speaker_can_be_on_any_output() -> None:
    outputs = parse_outputs({"speakers": [speaker(19, "Center", "C", "bed")]})
    assert outputs is not None
    assert outputs[18].enabled and outputs[18].type == "C"


def test_disabled_outputs_are_unused() -> None:
    outputs = parse_outputs({"speakers": [speaker(17, "---", "---", "", enabled=False)]})
    assert outputs is not None
    assert not outputs[16].enabled
    assert outputs[16].name == "Output 17"


def test_a_custom_name_wins() -> None:
    outputs = parse_outputs({"speakers": [speaker(9, "Upper Front Left", "TFL", "height", custom="Roof FL")]})
    assert outputs is not None
    assert outputs[8].name == "Roof FL"


def test_a_state_without_speakers_is_ignored() -> None:
    assert parse_outputs({"layout": "7.3.6"}) is None
