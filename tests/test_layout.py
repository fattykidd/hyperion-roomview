"""Placing speakers in the room by type and role."""

from __future__ import annotations

from hyperion_roomview.config import Config
from hyperion_roomview.hyperion.outputs import Output, unused
from hyperion_roomview.layout import SPOTS, place

BY_TYPE = Config()


def outputs_with(*speakers: tuple[int, str, str]) -> list[Output]:
    """All 20 outputs, with (number, type, role) speakers on some of them."""
    outputs = [unused(number) for number in range(1, 21)]
    for number, kind, role in speakers:
        outputs[number - 1] = Output(number=number, name=kind, type=kind, role=role, enabled=True)
    return outputs


def place_by_type(outputs: list[Output]):
    return place(outputs, BY_TYPE)


def test_a_speaker_is_placed_by_type_whatever_output_it_is_on() -> None:
    placements = place_by_type(outputs_with((19, "C", "bed"), (2, "TBL", "height")))
    assert placements[19].label == "C"
    assert (placements[19].x, placements[19].y) == (SPOTS["C"].x, SPOTS["C"].y)
    assert placements[2].label == "Ltr" and placements[2].kind == "height"


def test_subs_are_numbered_in_output_order_and_spread_out() -> None:
    placements = place_by_type(outputs_with((16, "SW", "sub"), (4, "SW", "sub"), (15, "SW", "sub")))
    assert [placements[n].label for n in (4, 15, 16)] == ["Sub 1", "Sub 2", "Sub 3"]
    assert len({(p.x, p.y) for p in placements.values()}) == 3
    assert all(p.kind == "sub" for p in placements.values())


def test_a_sub_is_known_by_its_role_too() -> None:
    assert place_by_type(outputs_with((7, "XYZ", "sub")))[7].kind == "sub"


def test_two_speakers_of_one_type_dont_overlap() -> None:
    placements = place_by_type(outputs_with((1, "FL", "bed"), (2, "FL", "bed")))
    assert (placements[1].x, placements[1].y) != (placements[2].x, placements[2].y)


def test_unused_and_unknown_outputs_are_not_placed() -> None:
    placements = place_by_type(outputs_with((1, "FL", "bed"), (5, "NEW", "bed")))
    assert set(placements) == {1}


def test_your_7_3_6_layout_places_every_speaker() -> None:
    layout = [
        (1, "FL", "bed"), (2, "FR", "bed"), (3, "C", "bed"), (4, "SW", "sub"), (5, "SL", "bed"), (6, "SR", "bed"),
        (7, "SBL", "bed"), (8, "SBR", "bed"), (9, "TFL", "height"), (10, "TFR", "height"), (11, "TBL", "height"),
        (12, "TMR", "height"), (13, "TML", "height"), (14, "TBR", "height"), (15, "SW", "sub"), (16, "SW", "sub"),
    ]  # fmt: skip
    placements = place_by_type(outputs_with(*layout))
    assert set(placements) == set(range(1, 17))
    assert placements[11].label == "Ltr" and placements[13].label == "Ltm"


def test_mapped_mode_puts_an_output_where_it_was_mapped() -> None:
    config = Config(mode="mapped", mapping={5: "Lw", 1: "none"})
    placements = place(outputs_with((1, "FL", "bed"), (5, "NEW", "bed"), (6, "SR", "bed")), config)
    assert placements[5].label == "Lw"
    assert 1 not in placements  # mapped to "not drawn"
    assert placements[6].label == "Rs"  # not in the mapping: placed by type


def test_the_mapping_is_ignored_by_type() -> None:
    config = Config(mode="type", mapping={1: "Rw"})
    assert place(outputs_with((1, "FL", "bed")), config)[1].label == "L"


def test_moved_subs_stay_where_they_were_put() -> None:
    config = Config(sub_positions={15: (40.0, 80.0)})
    placements = place(outputs_with((4, "SW", "sub"), (15, "SW", "sub")), config)
    assert (placements[15].x, placements[15].y) == (40.0, 80.0)
    assert placements[15].label == "Sub 2"


def test_transducers_are_drawn_under_the_room() -> None:
    config = Config(mode="mapped", mapping={17: "seat1"})
    placements = place(outputs_with((17, "TT", "")), config)
    assert placements[17].kind == "transducer" and placements[17].label == "Seat 1"
