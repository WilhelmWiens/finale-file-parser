"""The drawn direction of stems, and the signs whose side goes by it."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

from finale_file_parser.enigma.stems import stems_up, with_drawn_sides
from finale_file_parser.ir import Beam, Event, Measure, MidClef, Part, Pitch, Sign, Voice

QUARTER = Fraction(1, 4)
MIDDLE_G = 6 * 1 + 7 * 4
"""B4, on the middle line of a treble staff."""


def _note(*names: str, **kwargs: object) -> Event:
    pitches = tuple(Pitch(name[0], int(name[1]), 0) for name in names)
    return Event(QUARTER, QUARTER, pitches=pitches, **kwargs)  # type: ignore[arg-type]


def _ups(*voices: tuple[Event, ...], **kwargs: object) -> list[bool]:
    measure = Measure(
        number=1,
        voices=tuple(Voice(number=n, events=events) for n, events in enumerate(voices, 1)),
        **kwargs,  # type: ignore[arg-type]
    )
    up = stems_up(measure, MIDDLE_G)
    return [up[id(event)] for events in voices for event in events]


def test_the_note_farthest_from_the_middle_line_decides() -> None:
    assert _ups((_note("A4"), _note("B4"), _note("C5"), _note("G4", "C5"), _note("A4", "C5"))) == [
        True,
        False,
        False,
        True,
        False,
    ]


def test_a_beam_group_has_one_direction() -> None:
    group = (
        _note("C4", beams=(Beam(1, "begin"),)),
        _note("D5", beams=(Beam(1, "end"),)),
        _note("D5"),
    )
    assert _ups(group) == [True, True, False]


def test_a_rest_shown_in_the_other_layer_is_enough() -> None:
    rest = Event(QUARTER, QUARTER, pitches=())
    measure = Measure(1, voices=(Voice(1, (_note("D5"),)), Voice(2, (rest,))))
    unseen = replace(measure, voices=(measure.voices[0], Voice(2, (replace(rest, hidden=True),))))
    assert list(stems_up(measure, MIDDLE_G).values()) == [True]
    assert list(stems_up(unseen, MIDDLE_G).values()) == [False]


def test_two_layers_point_away_from_each_other() -> None:
    assert _ups((_note("D5"),), (_note("C4"),)) == [True, False]


def test_a_layer_of_rests_or_hidden_notes_does_not_count() -> None:
    assert _ups((_note("D5"),), (_note("C4", hidden=True),))[0] is False


def test_a_frozen_stem_and_a_grace_note() -> None:
    assert _ups((_note("C4", stem="down"), _note("D5", is_grace=True))) == [False, True]


def test_a_clef_change_moves_the_middle_line() -> None:
    clefs = (MidClef(QUARTER, "F", 4),)
    assert _ups((_note("C4"), _note("C4")), mid_clefs=clefs) == [True, False]


def test_a_sign_moves_with_the_stem_unless_its_side_is_fixed() -> None:
    signs = (
        Sign("articulation", "accent", placement="below", by_stem="up"),
        Sign("articulation", "strong-accent", placement="below", type="down", by_stem="up"),
        Sign("articulation", "tenuto", placement="below"),
    )
    measure = Measure(
        number=1, clef_sign="G", clef_line=2, voices=(Voice(1, (_note("D5", signs=signs),)),)
    )
    part = with_drawn_sides(Part(id="P1", name="", measures=(measure,)))
    moved = part.measures[0].voices[0].events[0].signs
    assert [(s.placement, s.type) for s in moved] == [("above", ""), ("above", "up"), ("below", "")]
