"""Which way a stem points on the page."""

from __future__ import annotations

import pytest

from finale_file_parser.enigma.stem_sides import StemNote, diatonic, middle_line, stems_up

_TREBLE = middle_line("G", 2)


def _note(*notes: str, **more: object) -> StemNote:
    steps = tuple(diatonic(n[0], int(n[1])) for n in notes)
    return StemNote(steps=steps, middle=_TREBLE, **more)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("sign", "line", "octave", "note"),
    [
        ("G", 2, 0, ("B", 4)),
        ("G", 2, -1, ("B", 3)),
        ("F", 4, 0, ("D", 3)),
        ("C", 3, 0, ("C", 4)),
        ("C", 4, 0, ("A", 3)),
        (None, None, 0, ("B", 4)),
    ],
)
def test_the_middle_line_of_a_clef(
    sign: str | None, line: int | None, octave: int, note: tuple[str, int]
) -> None:
    assert middle_line(sign, line, octave) == diatonic(*note)


def test_a_note_below_the_middle_line_has_its_stem_up() -> None:
    assert stems_up([_note("A4"), _note("B4"), _note("C5")]) == [True, False, False]


def test_the_farther_end_of_a_chord_decides() -> None:
    assert stems_up([_note("E4", "C5"), _note("A4", "F5"), _note("G4", "D5")]) == [
        True,
        False,
        False,
    ]


def test_a_beam_group_has_one_direction() -> None:
    group = [_note("C5", beam="begin"), _note("E4", beam="continue"), _note("D5", beam="end")]
    assert stems_up([*group, _note("C5")]) == [True, True, True, False]


def test_equal_distances_in_a_group_are_decided_by_the_sum() -> None:
    low = [_note("A4", beam="begin"), _note("C5", beam="continue"), _note("A4", beam="end")]
    high = [_note("C5", beam="begin"), _note("A4", beam="continue"), _note("C5", beam="end")]
    assert (stems_up(low), stems_up(high)) == ([True] * 3, [False] * 3)


def test_a_layer_and_a_frozen_stem_overrule_the_notes() -> None:
    notes = [_note("D4"), _note("D4", frozen=True)]
    assert stems_up(notes, fixed=False) == [False, True]


def test_a_grace_note_is_up_and_does_not_end_a_beam_group() -> None:
    notes = [_note("C5", beam="begin"), _note("F5", grace=True), _note("E4", beam="end")]
    assert stems_up(notes) == [True, True, True]
    assert stems_up(notes, fixed=False) == [False, False, False]
