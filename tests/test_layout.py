"""Placing speakers in the room by type and role."""

from __future__ import annotations

from hyperion_roomview.hyperion.outputs import Output, unused
from hyperion_roomview.layout import POSITIONS, place


def outputs_with(*speakers: tuple[int, str, str]) -> list[Output]:
    """All 20 outputs, with (number, type, role) speakers on some of them."""
    outputs = [unused(number) for number in range(1, 21)]
    for number, kind, role in speakers:
        outputs[number - 1] = Output(number=number, name=kind, type=kind, role=role, enabled=True)
    return outputs


def test_a_speaker_is_placed_by_type_whatever_output_it_is_on() -> None:
    placements = place(outputs_with((19, "C", "bed"), (2, "TBL", "height")))
    assert placements[19].label == "C"
    assert (placements[19].x, placements[19].y) == (POSITIONS["C"][1], POSITIONS["C"][2])
    assert placements[2].label == "Ltr" and placements[2].overhead


def test_subs_are_numbered_in_output_order_and_spread_out() -> None:
    placements = place(outputs_with((16, "SW", "sub"), (4, "SW", "sub"), (15, "SW", "sub")))
    assert [placements[n].label for n in (4, 15, 16)] == ["Sub 1", "Sub 2", "Sub 3"]
    assert len({(p.x, p.y) for p in placements.values()}) == 3
    assert all(p.sub for p in placements.values())


def test_a_sub_is_known_by_its_role_too() -> None:
    assert place(outputs_with((7, "XYZ", "sub")))[7].sub


def test_two_speakers_of_one_type_dont_overlap() -> None:
    placements = place(outputs_with((1, "FL", "bed"), (2, "FL", "bed")))
    assert (placements[1].x, placements[1].y) != (placements[2].x, placements[2].y)


def test_unused_and_unknown_outputs_are_not_placed() -> None:
    placements = place(outputs_with((1, "FL", "bed"), (5, "NEW", "bed")))
    assert set(placements) == {1}


def test_your_7_3_6_layout_places_every_speaker() -> None:
    layout = [
        (1, "FL", "bed"), (2, "FR", "bed"), (3, "C", "bed"), (4, "SW", "sub"), (5, "SL", "bed"), (6, "SR", "bed"),
        (7, "SBL", "bed"), (8, "SBR", "bed"), (9, "TFL", "height"), (10, "TFR", "height"), (11, "TBL", "height"),
        (12, "TMR", "height"), (13, "TML", "height"), (14, "TBR", "height"), (15, "SW", "sub"), (16, "SW", "sub"),
    ]  # fmt: skip
    placements = place(outputs_with(*layout))
    assert set(placements) == set(range(1, 17))
    assert placements[11].label == "Ltr" and placements[13].label == "Ltm"
