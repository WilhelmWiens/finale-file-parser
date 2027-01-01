"""Hairpins drawn as a shape expression (spec 7.4.1).

Beside the smart shape hairpin Finale has expressions that are a drawing (`DO`), and many files use
a drawn hairpin: two strokes from one point, the tip. With the tip at the right end it is a
diminuendo, at the left a crescendo. The playback curve of the expression agrees with that in
8,910 of 8,918 marks. NotePad 2012 exports none of them.

The drawing says how far the hairpin reaches to both sides of the place the expression has. That is
a length on the page (EVPU), so the ends in the music follow from the widths of the measures.

A level line whose right end bends down is read the same way (spec 7.4.4): vibrato in accordion
parts.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace
from fractions import Fraction

from finale_file_parser.enigma.drawing import read_drawing
from finale_file_parser.ir import DrawnHairpin, Expression, LineEnd, Measure, Part, Wedge

__all__ = ["MeasurePage", "drawn_hairpin", "drawn_vibrato", "with_drawn_hairpins"]

_START, _MOVE, _LINE, _DONE = "so", "rm", "rl", "st"
_SCALE_AT = 6
_START_ITEMS = 8
_UNIT = 1000
_MIN_WIDTH = 36
"""EVPU, one and a half staff spaces: a smaller V is a sign, not a hairpin."""
_SAME_LENGTH = Fraction(1, 10)
"""The two strokes of a hairpin differ by less than this share of their length."""

Stroke = tuple[Fraction, Fraction, Fraction]


def drawn_hairpin(shape: Iterable[tuple[str, Sequence[int]]]) -> DrawnHairpin | None:
    """The hairpin a shape draws, None where it draws anything else.

    `shape`: its instructions with their data. `so` starts an object with the place of its first
    point, its frame and its scale in thousandths; `rm` moves, `rl` draws a line, `st` ends it.
    Lines of no length only mark the origin.
    """
    paths: list[list[tuple[Fraction, Fraction]]] = []
    scale = (Fraction(0), Fraction(0))
    for code, data in shape:
        if code == _START and len(data) >= _START_ITEMS:
            scale = (Fraction(data[_SCALE_AT], _UNIT), Fraction(data[_SCALE_AT + 1], _UNIT))
            paths.append([(Fraction(data[0]), Fraction(data[1]))])
        elif code in (_MOVE, _LINE) and len(data) >= 2 and paths:  # noqa: PLR2004
            x, y = paths[-1][-1]
            point = (x + data[0] * scale[0], y + data[1] * scale[1])
            if code == _MOVE:
                paths[-1] = [point]
            elif point != (x, y):
                paths[-1].append(point)
        elif code in _OTHER_DRAWING:
            return None
    drawn = [path for path in paths if len(path) > 1 and _long(path)]
    strokes = _strokes(drawn)
    if strokes is None:
        return None
    (tip, first, up), (other_tip, second, down) = strokes
    if tip != other_tip or up * down >= 0 or first * second <= 0:
        return None
    longest = max(abs(first), abs(second))
    if longest < _MIN_WIDTH or abs(first - second) > longest * _SAME_LENGTH:
        return None
    if max(abs(up), abs(down)) * 2 > longest:
        return None
    ends = sorted((tip, tip + max(first, second, key=abs)))
    return DrawnHairpin("crescendo" if first > 0 else "diminuendo", round(ends[0]), round(ends[1]))


VIBRATO = "vibrato"
_VIBRATO_TEXT = "vibr."
_LEVEL = 3
_LINE_FROM = 100
_BEND = (10, 45)
"""EVPU: the line seen is 144 long, its bent end 23 across and 20 down."""


def drawn_vibrato(shape: Iterable[tuple[str, Sequence[int]]]) -> DrawnHairpin | None:
    """The level line with a right end that bends down, None for any other drawing."""
    drawing = read_drawing(shape)
    if drawing.other or drawing.rectangles or drawing.ellipses or len(drawing.lines) != 2:  # noqa: PLR2004
        return None
    line, bend = sorted(drawing.lines, key=lambda each: -each.across)
    near, far = _BEND
    joined = abs(line.x + line.across - bend.x) <= _LEVEL and abs(line.y - bend.y) <= _LEVEL
    if line.across < _LINE_FROM or abs(line.up) > _LEVEL or not joined:
        return None
    if not (near <= bend.across <= far and near <= -bend.up <= far):
        return None
    return DrawnHairpin(VIBRATO, round(line.x), round(bend.x + bend.across))


_OTHER_DRAWING = frozenset({"re", "el", "dc", "cd", "cv", "sg", "fs"})
"""Rectangle, ellipse, characters, curve, fill: a drawing with these is no plain hairpin."""


def _long(path: list[tuple[Fraction, Fraction]]) -> bool:
    return any(abs(x - path[0][0]) >= _MIN_WIDTH for x, _ in path)


def _strokes(paths: list[list[tuple[Fraction, Fraction]]]) -> tuple[Stroke, Stroke] | None:
    """(tip, width, height) of the two strokes seen from the tip: one bent line, or two lines."""
    if len(paths) == 1 and len(paths[0]) == 3:  # noqa: PLR2004
        begin, tip, end = paths[0]
        return (
            (tip[0], begin[0] - tip[0], begin[1] - tip[1]),
            (tip[0], end[0] - tip[0], end[1] - tip[1]),
        )
    if len(paths) == 2 and all(len(path) == 2 for path in paths):  # noqa: PLR2004
        (one, two), (three, four) = paths
        if one == three:
            return (
                (one[0], two[0] - one[0], two[1] - one[1]),
                (three[0], four[0] - three[0], four[1] - three[1]),
            )
    return None


Place = tuple[int, Fraction]
"""Index of a measure in the part, and how far into it, as a fraction of a whole note."""
Span = tuple[Place, Place, str, int]
"""Start, end, kind and number of a hairpin."""


def with_drawn_hairpins(part: Part, spaces: dict[int, int]) -> Part:
    """`part` with the drawn hairpins of its expressions as wedges.

    `spaces`: the stored width of each measure, for those the layout gives none. A hairpin
    starts and ends in the system its expression stands in. One that repeats a hairpin of the
    same kind at the same place is left out.
    """
    marks = [_marks(measure) for measure in part.measures]
    if not any(marks):
        return part
    page = MeasurePage(part.measures, spaces)
    found = {
        (*span, mark.kind)
        for index, here in enumerate(marks)
        for mark, offset in here
        if (span := page.span((index, offset), mark)) is not None
    }
    measures = [_without_marks(measure) for measure in part.measures]
    taken = _wedge_spans(part.measures)
    _put_lines(measures, sorted((a, b) for a, b, kind in found if kind == VIBRATO))
    for start, end, kind in sorted(each for each in found if each[2] != VIBRATO):
        if any(kind == other and start < b and a < end for a, b, other, _ in taken):
            continue
        # A number is busy until the end of the measure its hairpin stops in, as in `hairpins`.
        busy = {n for a, b, _, n in taken if a[0] <= end[0] and start[0] <= b[0]}
        number = next(n for n in range(1, len(busy) + 2) if n not in busy)
        taken.append((start, end, kind, number))
        for (at, offset), role in ((start, kind), (end, "stop")):
            wedges = (*measures[at].wedges, Wedge(role, number, offset))
            measures[at] = replace(measures[at], wedges=wedges)
    return replace(part, measures=tuple(measures))


def _put_lines(measures: list[Measure], spans: Sequence[tuple[Place, Place]]) -> None:
    for start, end in spans:
        busy = {line.number for at in range(start[0], end[0] + 1) for line in measures[at].lines}
        number = next(n for n in range(1, len(busy) + 2) if n not in busy)
        for (at, offset), role, hook, text in (
            (start, "start", "", _VIBRATO_TEXT),
            (end, "stop", "down", ""),
        ):
            line = LineEnd(role, number, offset, hook=hook, text=text)
            measures[at] = replace(measures[at], lines=(*measures[at].lines, line))


def _marks(measure: Measure) -> list[tuple[DrawnHairpin, Fraction]]:
    """The drawn hairpins of a measure and of its notes, with their place in it."""
    out = [(e.hairpin, e.offset) for e in measure.expressions if e.hairpin is not None]
    for voice in measure.voices:
        onset = voice.offset
        for event in voice.events:
            out += [(e.hairpin, onset) for e in event.expressions if e.hairpin is not None]
            onset += event.duration
    return out


def _without_marks(measure: Measure) -> Measure:
    if not _marks(measure):
        return measure
    return replace(
        measure,
        expressions=_played(measure.expressions),
        voices=tuple(
            replace(
                voice,
                events=tuple(
                    replace(event, expressions=_played(event.expressions))
                    if any(e.hairpin for e in event.expressions)
                    else event
                    for event in voice.events
                ),
            )
            for voice in measure.voices
        ),
    )


def _played(expressions: tuple[Expression, ...]) -> tuple[Expression, ...]:
    """Without the hairpins; one that also sets a tempo, velocity or sound stays for that."""
    return tuple(
        replace(e, hairpin=None) if e.hairpin is not None else e
        for e in expressions
        if e.hairpin is None or e.tempo or e.plays_velocity or e.program is not None
    )


def _wedge_spans(measures: Sequence[Measure]) -> list[Span]:
    out: list[Span] = []
    open_wedges: dict[int, tuple[Place, str]] = {}
    for index, measure in enumerate(measures):
        for wedge in measure.wedges:
            if wedge.kind != "stop":
                open_wedges[wedge.number] = ((index, wedge.offset), wedge.kind)
            elif wedge.number in open_wedges:
                start, kind = open_wedges.pop(wedge.number)
                out.append((start, (index, wedge.offset), kind, wedge.number))
    return out


class MeasurePage:
    """Where the measures of a part lie in their systems."""

    def __init__(self, measures: Sequence[Measure], spaces: dict[int, int]) -> None:
        self._left: list[int] = []
        self._width: list[int] = []
        self._length: list[Fraction] = []
        self._system: list[int] = []
        system, at, length = 0, 0, Fraction(1)
        for measure in measures:
            if measure.new_system or measure.new_page:
                system, at = system + 1, 0
            if measure.time is not None:
                length = Fraction(measure.time.beats, measure.time.beat_type)
            ends = [
                v.offset + sum((e.duration for e in v.events), Fraction(0)) for v in measure.voices
            ]
            self._length.append(max(ends, default=Fraction(0)) or length)
            self._width.append(measure.width or spaces.get(measure.number) or _USUAL_WIDTH)
            self._left.append(at)
            self._system.append(system)
            at += self._width[-1]

    def width(self, index: int) -> int:
        return self._width[index]

    def left(self, index: int) -> int:
        """Where measure `index` starts in its system."""
        return self._left[index]

    def at(self, index: int, offset: Fraction) -> Fraction:
        """Where in its system `offset` into measure `index` lies."""
        return self._left[index] + offset / self._length[index] * self._width[index]

    def span(self, place: Place, mark: DrawnHairpin) -> tuple[Place, Place] | None:
        index, offset = place
        x = self.at(index, offset)
        start = self._place(index, x + mark.left, ends=False)
        end = self._place(index, x + mark.right, ends=True)
        return (start, end) if start < end else None

    def _place(self, index: int, x: Fraction, *, ends: bool) -> Place:
        """The place in the music at `x` of the system measure `index` is in. A barline counts as
        the end of its measure for the end of a hairpin, else as the start of the next one."""
        system = self._system[index]
        inside = [i for i, s in enumerate(self._system) if s == system]
        at = inside[0]
        for i in inside:
            if self._left[i] < x or (self._left[i] == x and not ends):
                at = i
        share = min(max((x - self._left[at]) / self._width[at], Fraction(0)), Fraction(1))
        return at, Fraction(round(share * self._length[at] * _GRID), _GRID)


_USUAL_WIDTH = 600
_GRID = 32
"""A place is rounded to a 32nd note: closer than a drawing says."""
