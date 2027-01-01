"""Hairpins that are drawings (spec 7.4.2). All shapes and music are made up."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import pytest

from finale_file_parser.enigma.drawn_hairpins import (
    drawn_hairpin,
    drawn_vibrato,
    with_drawn_hairpins,
)
from finale_file_parser.ir import (
    DrawnHairpin,
    Event,
    Expression,
    LineEnd,
    Measure,
    Part,
    Voice,
    Wedge,
)

QUARTER = Fraction(1, 4)
Shape = list[tuple[str, tuple[int, ...]]]


def _object(x: int, y: int, scale: int, *lines: tuple[int, int]) -> Shape:
    start = ("so", (x, y, 0, 0, 0, 0, scale, 1000, 0, 0, 0))
    return [start, ("lw", (128,)), *(("rl", line) for line in lines), ("st", ())]


@pytest.mark.parametrize(
    ("shape", "expected"),
    [
        (_object(-180, 36, 500, (360, -36), (-360, -36)), DrawnHairpin("diminuendo", -180, 0)),
        (_object(180, 36, 500, (-360, -36), (360, -36)), DrawnHairpin("crescendo", 0, 180)),
        (
            _object(0, 0, 1000, (300, 30)) + _object(0, 0, 1000, (296, -30)),
            DrawnHairpin("crescendo", 0, 300),
        ),
        (
            _object(0, 0, 0, (0, 0)) + _object(-360, 36, 1000, (360, -36), (-360, -36)),
            DrawnHairpin("diminuendo", -360, 0),
        ),
    ],
)
def test_two_strokes_from_one_tip_are_a_hairpin(shape: Shape, expected: DrawnHairpin) -> None:
    assert drawn_hairpin(shape) == expected


@pytest.mark.parametrize(
    "shape",
    [
        [],
        _object(0, 0, 1000, (300, 0)),
        _object(0, 0, 1000, (300, 30), (300, 30)),
        _object(0, 0, 1000, (300, -200), (-300, -200)),
        _object(0, 0, 1000, (20, -5), (-20, -5)),
        _object(0, 0, 1000, (300, -30), (-150, -30)),
        [*_object(-360, 36, 1000, (360, -36), (-360, -36)), ("dc", (49,))],
    ],
    ids=["empty", "line", "bent onwards", "roof", "small sign", "uneven", "with a letter"],
)
def test_other_drawings_are_none(shape: Shape) -> None:
    assert drawn_hairpin(shape) is None


def _measure(number: int, *marks: Expression, new_system: bool = False) -> Measure:
    notes = tuple(Event(duration=QUARTER, written_duration=QUARTER) for _ in range(4))
    return Measure(
        number=number,
        voices=(Voice(number=1, events=notes),),
        expressions=marks,
        new_system=new_system,
        width=400,
    )


def _mark(kind: str, left: int, right: int, at: Fraction = Fraction(0)) -> Expression:
    return Expression(text="", category="", offset=at, hairpin=DrawnHairpin(kind, left, right))


def _wedges(*measures: Measure) -> list[tuple[int, str, Fraction]]:
    part = with_drawn_hairpins(Part(id="P1", name="", measures=measures), {})
    assert not any(e.hairpin for m in part.measures for e in m.expressions)
    return [(m.number, wedge.kind, wedge.offset) for m in part.measures for wedge in m.wedges]


def test_the_ends_follow_the_width_of_the_measures() -> None:
    marked = _measure(1, _mark("crescendo", 0, 300, QUARTER))
    assert _wedges(marked, _measure(2)) == [(1, "crescendo", QUARTER), (1, "stop", Fraction(1))]
    marked = _measure(1, _mark("crescendo", 0, 500, QUARTER))
    assert _wedges(marked, _measure(2)) == [(1, "crescendo", QUARTER), (2, "stop", 2 * QUARTER)]


def test_a_hairpin_stays_in_its_system() -> None:
    first = _measure(1, _mark("crescendo", 200, 700))
    second = _measure(2, _mark("diminuendo", -300, 200), new_system=True)
    assert _wedges(first, second) == [
        (1, "crescendo", 2 * QUARTER),
        (1, "stop", Fraction(1)),
        (2, "diminuendo", Fraction(0)),
        (2, "stop", 2 * QUARTER),
    ]


def test_a_place_past_the_measure_goes_on_into_the_next() -> None:
    marked = _measure(1, _mark("diminuendo", -100, 0, Fraction(3, 2)))
    assert _wedges(marked, _measure(2)) == [(2, "diminuendo", QUARTER), (2, "stop", 2 * QUARTER)]


def test_a_hairpin_that_is_there_already_is_not_written_twice() -> None:
    marked = _measure(1, _mark("crescendo", 0, 200), _mark("crescendo", 10, 200))
    there = (Wedge("crescendo", 1, Fraction(0)), Wedge("stop", 1, QUARTER))
    assert len(_wedges(marked)) == 2
    assert len(_wedges(replace(marked, wedges=there))) == 2
    other = (Wedge("diminuendo", 1, Fraction(0)), Wedge("stop", 1, QUARTER))
    part = with_drawn_hairpins(
        Part(id="P1", name="", measures=(replace(marked, wedges=other),)), {}
    )
    assert {wedge.number for wedge in part.measures[0].wedges} == {1, 2}


def test_what_the_marking_plays_stays() -> None:
    loud = replace(_mark("crescendo", 0, 200), velocity=90, plays_velocity=True)
    part = with_drawn_hairpins(Part(id="P1", name="", measures=(_measure(1, loud),)), {})
    assert [e.velocity for e in part.measures[0].expressions] == [90]


def test_a_hairpin_on_a_note_starts_from_the_note() -> None:
    measure = _measure(1)
    voice = measure.voices[0]
    second = replace(voice.events[1], expressions=(_mark("crescendo", 0, 200),))
    events = (voice.events[0], second, *voice.events[2:])
    measure = replace(measure, voices=(replace(voice, events=events),))
    assert _wedges(measure) == [(1, "crescendo", QUARTER), (1, "stop", 3 * QUARTER)]


def test_a_level_line_with_a_bent_end_is_vibrato() -> None:
    line = _object(-8, 18, 1000, (144, 0), (23, -20))
    assert drawn_hairpin(line) is None
    assert drawn_vibrato(line) == DrawnHairpin("vibrato", -8, 159)


@pytest.mark.parametrize(
    "lines",
    [
        ((144, 0),),
        ((144, 0), (0, -36)),
        ((144, 0), (23, 20)),
        ((-144, 0), (-23, -31)),
        ((60, 0), (23, -20)),
        ((144, 0), (23, -20), (30, 0)),
    ],
    ids=["level only", "upright end", "bends up", "bends left", "short", "goes on"],
)
def test_other_level_lines_are_no_vibrato(lines: tuple[tuple[int, int], ...]) -> None:
    assert drawn_vibrato(_object(0, 0, 1000, *lines)) is None


def test_vibrato_is_a_line_with_a_word() -> None:
    part = with_drawn_hairpins(
        Part(id="P1", name="", measures=(_measure(1, _mark("vibrato", 0, 150)),)), {}
    )
    assert not part.measures[0].wedges
    start, stop = part.measures[0].lines
    assert start == LineEnd("start", 1, Fraction(0), text="vibr.")
    assert (stop.role, stop.number, stop.hook, stop.text) == ("stop", 1, "down", "")
    assert stop.offset > 0
