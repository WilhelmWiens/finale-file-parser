"""Ending brackets that are drawings (`enigma.drawn_endings`)."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import pytest

from finale_file_parser.enigma.drawn_endings import drawn_bracket, with_drawn_endings
from finale_file_parser.ir import DrawnBracket, Ending, Event, Expression, Measure, Part, Voice

Step = tuple[str, tuple[int, ...]]


def _start(x: int, y: int) -> Step:
    return "so", (x, y, 0, 0, 0, 0, 1000, 1000, 0, 0, 0)


LINE = [_start(144, 24), ("rm", (0, 0)), ("rl", (-400, 0))]


def test_a_line_with_an_end_down_at_the_left_opens() -> None:
    shape = [*LINE, ("rl", (0, -60)), ("st", ())]
    assert drawn_bracket(shape) == DrawnBracket(-256, 144, opens=True)


def test_both_ends_and_lines_too_short_to_see() -> None:
    right = [_start(144, 26), ("rm", (0, -3)), ("rl", (0, -60)), _start(150, 4), ("rl", (3, 0))]
    shape = [*LINE, ("rl", (0, -60)), *right]
    assert drawn_bracket(shape) == DrawnBracket(-256, 144, opens=True, closes=True)


def test_a_plain_level_line() -> None:
    assert drawn_bracket([*LINE, ("rl", (0, -1))]) == DrawnBracket(-256, 144)


@pytest.mark.parametrize(
    "shape",
    [
        [_start(0, 0), ("rl", (144, 0)), ("rl", (23, -20))],  # too short, and a slant
        [*LINE, ("rl", (0, 60))],  # an end up
        [*LINE, ("rl", (23, -20))],
        [*LINE, ("el", (9, 9))],
        [*LINE, _start(0, 24), ("rl", (0, -60))],  # in the middle
    ],
)
def test_other_drawings_are_none(shape: list[Step]) -> None:
    assert drawn_bracket(shape) is None


OPEN = DrawnBracket(-10, 380, opens=True)
WIDTH = 400


def _measure(number: int, *marks: Expression, backward: bool = False, passes: int = 2) -> Measure:
    rest = Event(duration=Fraction(1), written_duration=Fraction(1), pitches=())
    return Measure(
        number,
        voices=(Voice(1, (rest,)),),
        expressions=marks,
        repeat_backward=backward,
        repeat_passes=passes,
        width=WIDTH,
    )


def _text(text: str) -> Expression:
    return Expression(text=text, category="")


def _drawn(bracket: DrawnBracket = OPEN) -> Expression:
    return Expression(text="", category="", bracket=bracket)


def _part(*measures: Measure) -> Part:
    return Part(id="P1", name="", measures=measures)


def _endings(part: Part) -> list[list[tuple[tuple[int, ...], str, str | None]]]:
    assert not any(e.bracket for m in part.measures for e in m.expressions)
    return [[(e.numbers, e.type, e.text) for e in m.endings] for m in part.measures]


def test_two_brackets_around_a_backward_repeat_are_endings_and_take_their_numbers() -> None:
    shown = _part(
        _measure(1),
        _measure(2, _text("1."), _drawn(), _text("dolce"), backward=True),
        _measure(3, _text("2."), _drawn(replace(OPEN, closes=True))),
    )
    plain = _part(_measure(1), _measure(2, _text("1."), backward=True), _measure(3))
    first, second = with_drawn_endings([shown, plain], {})
    assert _endings(first) == [
        [],
        [((1,), "start", "1."), ((1,), "stop", None)],
        [((2,), "start", "2."), ((2,), "stop", None)],
    ]
    assert [e.text for m in first.measures for e in m.expressions] == ["dolce"]
    assert _endings(second) == _endings(first)
    assert [m.endings[0].hidden for m in second.measures[1:]] == [True, True]
    assert not any(m.expressions for m in second.measures)


def test_a_repeat_played_three_times_takes_the_first_ending_twice() -> None:
    part = _part(_measure(1, _drawn(), backward=True, passes=3), _measure(2, _drawn()))
    (found,) = with_drawn_endings([part], {})
    assert _endings(found) == [
        [((1, 2), "start", ""), ((1, 2), "stop", None)],
        [((3,), "start", ""), ((3,), "discontinue", None)],
    ]
    assert found.measures[0].repeat_passes == 3


@pytest.mark.parametrize(
    "measures",
    [
        (_measure(1, _drawn()), _measure(2, _drawn())),  # no repeat
        (_measure(1, _drawn(), backward=True), _measure(2)),  # one bracket
        (_measure(1, _drawn(), backward=True), _measure(2, _drawn(), backward=True)),
        (_measure(1, _drawn(), _text("1"), backward=True), _measure(2, _drawn(), _text("1"))),
        (_measure(1, _drawn(), _text("1"), backward=True, passes=3), _measure(2, _drawn())),
        (_measure(1, _drawn(replace(OPEN, right=900)), backward=True), _measure(2, _drawn())),
    ],
)
def test_what_is_not_certain_stays_as_it_is(measures: tuple[Measure, ...]) -> None:
    (found,) = with_drawn_endings([_part(*measures)], {})
    assert _endings(found) == [[] for _ in measures]
    texts = [e.text for m in measures for e in m.expressions if e.text]
    assert [e.text for m in found.measures for e in m.expressions] == texts


def _stored(backward: bool) -> Part:
    start, stop = Ending((1, 2, 3), "start", "1-3"), Ending((1, 2, 3), "discontinue")
    line = _drawn(DrawnBracket(0, 380))
    return _part(
        replace(_measure(1), endings=(start, stop)),
        _measure(2),
        _measure(3, line, backward=backward),
        replace(_measure(4), endings=(Ending((4,), "start", "4"), Ending((4,), "discontinue"))),
    )


def test_a_level_line_prolongs_the_ending_before_it() -> None:
    (found,) = with_drawn_endings([_stored(backward=True)], {})
    assert _endings(found)[:3] == [[((1, 2, 3), "start", "1-3")], [], [((1, 2, 3), "stop", None)]]
    assert found.measures[2].repeat_passes == 4
    (found,) = with_drawn_endings([_stored(backward=False)], {})
    assert _endings(found)[2] == [((1, 2, 3), "discontinue", None)]


def test_a_level_line_without_an_ending_behind_it_means_nothing() -> None:
    part = _stored(backward=True)
    (found,) = with_drawn_endings([replace(part, measures=part.measures[:3])], {})
    assert _endings(found)[2] == []
