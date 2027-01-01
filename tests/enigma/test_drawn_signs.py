"""Signs drawn with lines (`enigma.drawn_signs`)."""

from __future__ import annotations

from fractions import Fraction

import pytest

from finale_file_parser.enigma.drawn_labels import drawn_label
from finale_file_parser.enigma.drawn_signs import drawn_sign, with_drawn_signs
from finale_file_parser.ir import Event, Expression, Measure, Part, Pitch, Voice

START = ("so", (0, 0, 0, 0, 0, 0, 500, 1000, 0, 0, 0))
"""Half as wide as the numbers say."""


@pytest.mark.parametrize(
    ("lines", "name"),
    [
        ([(28, 28)], "breath"),
        ([(0, 45)], "breath"),
        ([(-28, -28)], "breath"),
        ([(28, -28)], ""),  # leans the other way
        ([(0, 96)], ""),  # through the whole staff
        ([(20, -28), (20, 28)], "point-down"),
        ([(20, 28), (20, -28)], "point-up"),
        ([(64, -8), (-64, -8)], "accent"),
        ([(64, -8), (-64, -8), (66, 0)], "accent-tenuto"),
        ([(176, 25), (176, 26), (180, 26)], ""),  # between two systems
        ([(0, -92), (20, 0), (0, 92)], ""),  # joined: no two single lines
        ([], ""),
    ],
)
def test_lines_have_a_name(lines: list[tuple[int, int]], name: str) -> None:
    assert drawn_sign([START, *(("rl", line) for line in lines), ("st", ())]) == name


def test_a_drawing_with_more_than_lines_has_none() -> None:
    assert drawn_sign([START, ("rl", (28, 28)), ("el", (9, 9))]) == ""


def _part(*marks: tuple[str, Fraction]) -> Part:
    def event(length: Fraction, *pitches: Pitch) -> Event:
        return Event(duration=length, written_duration=length, pitches=pitches)

    note = Pitch("C", 5, 0)
    half, quarter = Fraction(1, 2), Fraction(1, 4)
    events = (event(half, note), event(quarter, note), event(quarter))
    drawn = tuple(Expression(text="", category="", drawn_sign=k, offset=o) for k, o in marks)
    return Part(
        id="P1",
        name="",
        measures=(Measure(1, voices=(Voice(1, events),), expressions=drawn),),
    )


def _found(part: Part) -> list[list[str]]:
    (measure,) = with_drawn_signs(part).measures
    assert measure.expressions == ()
    return [[sign.name for sign in event.signs] for event in measure.voices[0].events]


def _upright(x: int, height: int) -> list[tuple[str, tuple[int, ...]]]:
    return [("so", (x, 46, 0, 0, 0, 0, 1000, 1000, 0, 0, 0)), ("rl", (0, height)), ("st", ())]


@pytest.mark.parametrize(
    ("first", "second", "name"),
    [
        ((-4, -90), (15, -92), "double-barline"),
        ((-4, -90), (-4, -92), ""),  # one line twice
        ((-4, -90), (80, -92), ""),  # too far apart
        ((-4, -18), (15, -18), ""),  # too short
    ],
)
def test_two_upright_lines_through_the_staff(
    first: tuple[int, int], second: tuple[int, int], name: str
) -> None:
    assert drawn_sign([*_upright(*first), *_upright(*second)]) == name


def test_a_double_barline_stands_before_the_next_note_inside_the_measure() -> None:
    def found(place: Fraction) -> tuple[tuple[Fraction, str], ...]:
        (measure,) = with_drawn_signs(_part(("double-barline", place))).measures
        assert measure.expressions == ()
        return measure.mid_barlines

    assert found(Fraction(3, 8)) == ((Fraction(1, 2), "light-light"),)
    assert found(Fraction(3, 4)) == ((Fraction(3, 4), "light-light"),)
    assert found(Fraction(7, 8)) == ()
    assert found(Fraction(0)) == ()


def test_a_breath_belongs_to_the_note_before_it() -> None:
    breath = ["breath-mark"]
    assert _found(_part(("breath", Fraction(3, 8)))) == [breath, [], []]
    assert _found(_part(("breath", Fraction(1, 2)))) == [breath, [], []]
    assert _found(_part(("breath", Fraction(3, 4)))) == [[], breath, []]


def test_a_point_alone_has_no_meaning_and_two_kinds_are_strokes() -> None:
    down, up = ("point-down", Fraction(0)), ("point-up", Fraction(1, 2))
    assert _found(_part(down)) == [[], [], []]
    assert _found(_part(down, up)) == [["down-bow"], ["up-bow"], []]


def test_letters_of_another_alphabet_need_their_font() -> None:
    shape = [("el", (1, 1)), ("sf", (7, 12, 0)), ("dc", (0x31,)), ("dc", (0xEA,))]
    assert drawn_label(shape) is None
    label = drawn_label(shape, lambda font, raw: raw.decode("cp1251") if font == 7 else None)
    assert label is not None
    assert (label.text, label.frame) == ("1\N{CYRILLIC SMALL LETTER KA}", "circle")
