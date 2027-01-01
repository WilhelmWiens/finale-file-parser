"""Signs drawn as lines instead of taken from a music font (spec 7.4.4).

    one short steep or upright line     a breath mark: choir parts, on the last note of a phrase
    two steep lines, `V` or `^`         as an articulation a strong accent; as an expression the
                                        strokes of the pick, `V` down and `^` up
    two flat lines, `>`                 an accent; with a level line under it also a tenuto
    two upright lines as high as the    a double barline inside the measure, before the next note
    staff, side by side

In the mandolin parts that draw both, `V` stands on the beat (37 of 39) and `^` after it (28 of 29).
NotePad 2012 draws all of these and exports none.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace
from fractions import Fraction

from finale_file_parser.enigma.drawing import Drawing, read_drawing
from finale_file_parser.ir import Event, Expression, Measure, MidBarline, Part, Sign, Voice

__all__ = ["ACCENT", "ACCENT_TENUTO", "BREATH", "DOUBLE_BARLINE", "POINT_DOWN", "POINT_UP",
           "drawn_sign", "with_drawn_signs"]  # fmt: skip

BREATH, POINT_UP, POINT_DOWN = "breath", "point-up", "point-down"
ACCENT, ACCENT_TENUTO = "accent", "accent-tenuto"
DOUBLE_BARLINE = "double-barline"

_START, _LINE = "so", "rl"
_PLAIN = frozenset({"so", "rm", "rl", "st", "lw", "sd", "sr", "er", "gr", "go"})
"""Everything else draws characters, circles, curves or fills."""
_SCALE_AT, _START_ITEMS, _UNIT = 6, 8, 1000
_SHORT, _TALL = 22, 50
"""EVPU: a stroke is one to two staff spaces high (a whole staff is 96)."""
_NARROW = 20
_WIDE = 45
_LEVEL = 2
_STAFF_HIGH = (84, 120)
_SIDE_BY_SIDE = (4, 30)

Line = tuple[float, float]


def drawn_sign(shape: Iterable[tuple[str, Sequence[int]]]) -> str:
    """The name of the sign a shape draws with lines, "" where it has none."""
    shape = list(shape)
    if _is_double_barline(read_drawing(shape)):
        return DOUBLE_BARLINE
    lines: list[Line] = []
    x = y = 1.0
    for code, data in shape:
        if code not in _PLAIN:
            return ""
        if code == _START and len(data) >= _START_ITEMS:
            x, y = data[_SCALE_AT] / _UNIT, data[_SCALE_AT + 1] / _UNIT
        elif code == _LINE and len(data) >= 2 and any(data):  # noqa: PLR2004
            lines.append((data[0] * x, data[1] * y))
    if len(lines) == 1:
        across, up = lines[0]
        leans = across * up > 0 or abs(across) <= _LEVEL
        return BREATH if leans and _steep(lines[0]) else ""
    if len(lines) not in (2, 3):
        return ""
    first, second, *under = lines
    if not under and first[0] * second[0] > 0 > first[1] * second[1]:
        if _steep(first) and _steep(second):
            return POINT_UP if first[0] * first[1] > 0 else POINT_DOWN
        return ""
    head = first[0] > 0 > second[0] and first[1] * second[1] > 0
    if not (head and _flat(first) and _flat(second)):
        return ""
    if not under:
        return ACCENT
    return ACCENT_TENUTO if abs(under[0][1]) <= _LEVEL and abs(under[0][0]) <= _WIDE else ""


def _is_double_barline(drawing: Drawing) -> bool:
    if drawing.other or drawing.rectangles or drawing.ellipses or len(drawing.lines) != 2:  # noqa: PLR2004
        return False
    one, two = drawing.lines
    low, high = _STAFF_HIGH
    near, far = _SIDE_BY_SIDE
    return (
        all(abs(n.across) <= _LEVEL and low <= abs(n.up) <= high for n in (one, two))
        and near <= abs(one.x - two.x) <= far
        and abs(one.y - two.y) <= _WIDE
    )


def _steep(line: Line) -> bool:
    return abs(line[0]) <= _NARROW and _SHORT <= abs(line[1]) <= _TALL


def _flat(line: Line) -> bool:
    return _NARROW < abs(line[0]) <= _WIDE and _LEVEL <= abs(line[1]) * 2 <= abs(line[0])


_STROKES = {POINT_DOWN: "down-bow", POINT_UP: "up-bow"}


def with_drawn_signs(part: Part) -> Part:
    """`part` with the drawn signs of its expressions on the notes they belong to.

    A `V` or `^` alone has no certain meaning; both in one part are the strokes of the pick.
    """
    marks = [_marks(measure) for measure in part.measures]
    kinds = {kind for here in marks for kind, _ in here}
    if not kinds:
        return part
    names = {BREATH: ("articulation", "breath-mark"), ACCENT: ("articulation", "accent")}
    if kinds >= _STROKES.keys():
        names |= {kind: ("technical", name) for kind, name in _STROKES.items()}
    measures = []
    for measure, here in zip(part.measures, marks, strict=True):
        clean = _without_marks(measure) if here else measure
        for kind, place in here:
            if kind == DOUBLE_BARLINE:
                clean = _with_barline(clean, place)
            elif kind in names:
                group, name = names[kind]
                sign = Sign(group, name, text="tick" if kind == BREATH else "")
                clean = _with_sign(clean, sign, place, after=kind == BREATH)
        measures.append(clean)
    return replace(part, measures=tuple(measures))


def _with_barline(measure: Measure, place: Fraction) -> Measure:
    """A double barline before the first note or rest that starts at or after `place`; none where
    that is the end of the measure, whose own barline stands there."""
    starts = set()
    for voice in measure.voices:
        onset = voice.offset
        for event in voice.events:
            starts.add(onset)
            onset += event.duration
    at = min((start for start in starts if start >= place), default=Fraction(0))
    if not at or any(line.offset == at for line in measure.mid_barlines):
        return measure
    lines = sorted((*measure.mid_barlines, MidBarline(at, "light-light")))
    return replace(measure, mid_barlines=tuple(lines))


def _marks(measure: Measure) -> list[tuple[str, Fraction]]:
    out = [(e.drawn_sign, e.offset) for e in measure.expressions if e.drawn_sign]
    for voice in measure.voices:
        onset = voice.offset
        for event in voice.events:
            out += [(e.drawn_sign, onset) for e in event.expressions if e.drawn_sign]
            onset += event.duration
    return out


def _with_sign(measure: Measure, sign: Sign, place: Fraction, *, after: bool) -> Measure:
    """`sign` on the note that sounds at `place` in the first voice that has one.

    `after`: the sign stands behind its note, so at the start of a shorter note it belongs to the
    one before, and one over a rest too."""
    for index, voice in enumerate(measure.voices):
        at = _note_at(voice, place, after=after)
        if at is None:
            continue
        event = voice.events[at]
        if any(s.name == sign.name for s in event.signs):
            return measure
        marks = event.articulations
        if sign.kind == "articulation":
            marks = (*marks, sign.name)
        event = replace(event, signs=(*event.signs, sign), articulations=marks)
        events = (*voice.events[:at], event, *voice.events[at + 1 :])
        voices = list(measure.voices)
        voices[index] = replace(voice, events=events)
        return replace(measure, voices=tuple(voices))
    return measure


def _note_at(voice: Voice, place: Fraction, *, after: bool) -> int | None:
    onset = voice.offset
    before: int | None = None
    for index, event in enumerate(voice.events):
        if event.is_grace:
            continue
        if onset <= place < onset + event.duration:
            behind = (
                after
                and before is not None
                and (
                    event.is_rest
                    or (place == onset and voice.events[before].duration > event.duration)
                )
            )
            return before if behind else None if event.is_rest else index
        if not event.is_rest:
            before = index
        onset += event.duration
    return before if after else None


def _without_marks(measure: Measure) -> Measure:
    def clean(event: Event) -> Event:
        if not any(e.drawn_sign for e in event.expressions):
            return event
        return replace(event, expressions=_played(event.expressions))

    voices = tuple(replace(v, events=tuple(map(clean, v.events))) for v in measure.voices)
    return replace(measure, expressions=_played(measure.expressions), voices=voices)


def _played(expressions: tuple[Expression, ...]) -> tuple[Expression, ...]:
    """Without the signs; one that also sets a tempo, velocity or sound stays for that."""
    return tuple(
        replace(e, drawn_sign="") if e.drawn_sign else e
        for e in expressions
        if not e.drawn_sign or e.tempo or e.plays_velocity or e.program is not None
    )
