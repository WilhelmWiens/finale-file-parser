"""Endings (voltas) drawn by hand as a shape expression (spec 7.4.6).

Before or beside Finale's own ending brackets some files have a drawing: a level line over one
measure with a short line down at its left end, often at the right end too, and the number as a
text expression. The line lies on the page by the hand of the writer and overlaps its barlines by up
to a third of a measure, so the drawing alone does not say where the ending is. The repeat does: two
such brackets in neighbouring measures, a backward repeat right between them, and no number that
says otherwise, are the first and the second ending. The number of times a repeat is played says
how often the first is taken where the drawings have no number. Everything else stays unread.

A level line without the upright end, on the last measure before the next ending, prolongs the
ending before it, whose own bracket was too short.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from fractions import Fraction

from finale_file_parser.enigma.drawing import Line, read_drawing
from finale_file_parser.enigma.drawn_hairpins import MeasurePage
from finale_file_parser.ir import DrawnBracket, Ending, Expression, Measure, Part

__all__ = ["drawn_bracket", "with_drawn_endings"]

_LONG = 200
_LEVEL = 3
_TOUCHES = 8
_HOOK = (20, 110)
"""EVPU. The lines seen are 297 to 572 long, their upright ends 27 to 92."""
_LONGEST = Fraction(3, 2)
"""A line longer than this many widths of its measure is not over that measure alone."""
_PASSES = 2
_NUMBER = re.compile(r"\s*([12])\s*[.)]?\s*")


def drawn_bracket(shape: Iterable[tuple[str, Sequence[int]]]) -> DrawnBracket | None:
    """The bracket a shape draws, None where it draws anything else."""
    drawing = read_drawing(shape)
    if drawing.other or drawing.rectangles or drawing.ellipses:
        return None
    lines = [n for n in drawing.lines if max(abs(n.across), abs(n.up)) > _LEVEL + 1]
    level = [n for n in lines if n.across >= _LONG and abs(n.up) <= _LEVEL]
    if len(level) != 1:
        return None
    line = level[0]
    ends = {line.x: False, line.x + line.across: False}
    for hook in lines:
        if hook is line:
            continue
        end = next((x for x in ends if _hangs(hook, x, line.y)), None)
        if end is None or ends[end]:
            return None
        ends[end] = True
    opens, closes = ends.values()
    return DrawnBracket(round(line.x), round(line.x + line.across), opens=opens, closes=closes)


def _hangs(hook: Line, x: float, y: float) -> bool:
    shortest, longest = _HOOK
    return (
        abs(hook.across) <= _LEVEL
        and shortest <= -hook.up <= longest
        and abs(hook.x - x) <= _TOUCHES
        and abs(hook.y - y) <= _TOUCHES
    )


def with_drawn_endings(parts: list[Part], spaces: dict[int, int]) -> list[Part]:
    """`parts` with their drawn brackets as endings, on every part as the stored ones are.

    A part that does not draw the bracket has it `hidden`. `spaces`: the stored width of each
    measure, for those the layout gives none."""
    if not any(_brackets(measure) for part in parts for measure in part.measures):
        return parts
    drawn: list[dict[int, DrawnBracket]] = []
    for part in parts:
        page = MeasurePage(part.measures, spaces)
        drawn.append(
            {
                index: bracket
                for index, measure in enumerate(part.measures)
                for bracket, offset in _brackets(measure)
                if _over_measure(page, index, offset, bracket)
            }
        )
    rows = [list(part.measures) for part in parts]
    for index in sorted({index for here in drawn for index in here}):
        if _is_pair(rows, drawn, index):
            _put_pair(rows, drawn, index)
        elif any(index in here and not here[index].opens for here in drawn):
            _prolong(rows, index)
    return [
        replace(part, measures=tuple(_without_brackets(measure) for measure in row))
        for part, row in zip(parts, rows, strict=True)
    ]


def _brackets(measure: Measure) -> list[tuple[DrawnBracket, Fraction]]:
    out = [(e.bracket, e.offset) for e in measure.expressions if e.bracket is not None]
    for voice in measure.voices:
        onset = voice.offset
        for event in voice.events:
            out += [(e.bracket, onset) for e in event.expressions if e.bracket is not None]
            onset += event.duration
    return out


def _over_measure(page: MeasurePage, index: int, offset: Fraction, bracket: DrawnBracket) -> bool:
    """Whether the middle of the line lies in the measure and it is not much longer than that."""
    left, width = page.left(index), page.width(index)
    middle = page.at(index, offset) - left + Fraction(bracket.left + bracket.right, 2)
    return 0 <= middle <= width and bracket.right - bracket.left <= width * _LONGEST


def _is_pair(rows: list[list[Measure]], drawn: list[dict[int, DrawnBracket]], index: int) -> bool:
    """Are the brackets over this measure and the next one the first and second ending?"""
    if index + 1 >= len(rows[0]):
        return False
    if not any(all(i in here and here[i].opens for i in (index, index + 1)) for here in drawn):
        return False
    first, second = rows[0][index], rows[0][index + 1]
    if first.endings or second.endings or _in_ending(rows[0], index):
        return False
    if not first.repeat_backward or second.repeat_backward:
        return False
    if first.repeat_passes != _PASSES:
        return not any(_numbers(row[i]) for row in rows for i in (index, index + 1))
    return all(
        {found for row in rows for found, _ in _numbers(row[i])} <= {number}
        for i, number in ((index, 1), (index + 1, 2))
    )


def _put_pair(rows: list[list[Measure]], drawn: list[dict[int, DrawnBracket]], index: int) -> None:
    passes = rows[0][index].repeat_passes
    for at, numbers in ((index, tuple(range(1, passes))), (index + 1, (passes,))):
        texts = [text for row in rows for _, text in _numbers(row[at])]
        closes = at == index or any(at in here and here[at].closes for here in drawn)
        for row, here in zip(rows, drawn, strict=True):
            start = Ending(numbers, "start", texts[0] if texts else "", hidden=at not in here)
            stop = Ending(numbers, "stop" if closes else "discontinue")
            row[at] = replace(_without_numbers(row[at]), endings=(start, stop))


def _in_ending(row: list[Measure], index: int) -> bool:
    """Whether an ending that starts before measure `index` reaches into it."""
    ends = [ending for measure in row[:index] for ending in measure.endings]
    return bool(ends) and ends[-1].type == "start"


def _prolong(rows: list[list[Measure]], index: int) -> None:
    """Move the stop of the last ending before measure `index` there, where the next one starts
    right behind it."""
    first = rows[0]
    following = first[index + 1].endings if index + 1 < len(first) else ()
    if first[index].endings or not any(ending.type == "start" for ending in following):
        return
    last = next((at for at in range(index - 1, -1, -1) if first[at].endings), None)
    if last is None or _in_ending(first, index):
        return
    last_pass = max((n for e in first[last].endings for n in e.numbers), default=1)
    next_passes = {n for ending in following for n in ending.numbers}
    # MuseScore 4.7 plays a repeat twice unless it has a number, whatever its endings say.
    passes = last_pass + 1 if last_pass + 1 in next_passes else _PASSES
    for row in rows:
        starts = tuple(ending for ending in row[last].endings if ending.type == "start")
        stops = [ending for ending in row[last].endings if ending.type != "start"]
        if not stops:
            continue
        kind = "stop" if row[index].repeat_backward else "discontinue"
        row[last] = replace(row[last], endings=starts)
        row[index] = replace(
            row[index], endings=(replace(stops[-1], type=kind),), repeat_passes=passes
        )


def _number(expression: Expression) -> int | None:
    if expression.is_rehearsal or expression.enclosure or expression.metronome is not None:
        return None
    found = _NUMBER.fullmatch(expression.text)
    return int(found.group(1)) if found else None


def _numbers(measure: Measure) -> list[tuple[int, str]]:
    marks = [
        *measure.expressions,
        *(mark for v in measure.voices for event in v.events for mark in event.expressions),
    ]
    return [(n, mark.text.strip()) for mark in marks if (n := _number(mark)) is not None]


def _without_numbers(measure: Measure) -> Measure:
    return _with_marks(
        measure, lambda mark: mark if _number(mark) is None else replace(mark, text="")
    )


def _without_brackets(measure: Measure) -> Measure:
    if not _brackets(measure):
        return measure
    return _with_marks(measure, lambda mark: replace(mark, bracket=None) if mark.bracket else mark)


def _with_marks(measure: Measure, change: Callable[[Expression], Expression]) -> Measure:
    """`measure` with its expressions changed; a changed one stays only for what it plays."""

    def changed(marks: tuple[Expression, ...]) -> tuple[Expression, ...]:
        pairs = [(mark, change(mark)) for mark in marks]
        return tuple(
            new
            for old, new in pairs
            if new is old or new.tempo or new.plays_velocity or new.program is not None
        )

    voices = tuple(
        replace(
            voice,
            events=tuple(replace(e, expressions=changed(e.expressions)) for e in voice.events),
        )
        for voice in measure.voices
    )
    return replace(measure, expressions=changed(measure.expressions), voices=voices)
