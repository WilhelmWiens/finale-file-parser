"""Which way each stem points, worked out as Finale draws it.

An entry stores the direction Finale last computed (`UPSTEMBIT`), and that is stale in a tenth of
the notes: only a frozen stem has to follow it. A sign whose side goes by the stem (`IX` side 0 and
1) needs the direction that is drawn:

1. a frozen stem follows its bit;
2. where another layer has notes in the measure, layers 1 and 3 have stems up, 2 and 4 down;
3. in a second voice run the first voice is up, the second down;
4. a grace note is up;
5. else the note farthest from the middle line decides, for a whole beam group together; a tie, and
   a note on the line, point down.
"""

from __future__ import annotations

from dataclasses import replace

from finale_file_parser.ir import Event, Measure, Part, Pitch, Sign, Voice

__all__ = ["stems_up", "with_drawn_sides"]

_LETTERS = "CDEFGAB"
_CLEF_NOTES = {"G": 4 * 7 + 4, "F": 3 * 7 + 3, "C": 4 * 7}
"""Diatonic number (octave * 7 + letter) of the note on the line a clef names."""
_CLEF_LINES = {"G": 2, "F": 4, "C": 3}
_MIDDLE_LINE = 3
_OTHER_SIDE = {"above": "below", "below": "above", "up": "down", "down": "up"}


def with_drawn_sides(part: Part) -> Part:
    """`part` with each sign that goes by the stem moved to the side the drawn stem gives."""
    measures = []
    middle = 0
    clef: tuple[str, int | None, int] = ("G", None, 0)
    for measure in part.measures:
        if measure.clef_sign is not None:
            clef = (measure.clef_sign, measure.clef_line, measure.clef_octave)
        middle = _middle(*clef)
        up = stems_up(measure, middle)
        measures.append(
            replace(
                measure,
                voices=tuple(
                    replace(voice, events=tuple(_sided(e, up.get(id(e))) for e in voice.events))
                    for voice in measure.voices
                ),
            )
        )
        if measure.mid_clefs:
            last = measure.mid_clefs[-1]
            clef = (last.sign, last.line, last.octave)
    return replace(part, measures=tuple(measures))


def _sided(event: Event, up: bool | None) -> Event:
    if up is None or not any(sign.by_stem for sign in event.signs):
        return event
    drawn = "up" if up else "down"
    return replace(
        event,
        signs=tuple(
            _moved(sign) if sign.by_stem and sign.by_stem != drawn else sign for sign in event.signs
        ),
    )


def _moved(sign: Sign) -> Sign:
    return replace(
        sign,
        placement=_OTHER_SIDE.get(sign.placement, sign.placement),
        type=_OTHER_SIDE.get(sign.type, sign.type) if sign.name == "strong-accent" else sign.type,
    )


def _middle(sign: str, line: int | None, octave: int) -> int:
    """Diatonic number of the note on the middle line."""
    note = _CLEF_NOTES.get(sign, _CLEF_NOTES["G"])
    at = line if line is not None and sign in _CLEF_NOTES else _CLEF_LINES.get(sign, 2)
    return note + 2 * (_MIDDLE_LINE - at) + 7 * octave


def stems_up(measure: Measure, middle: int) -> dict[int, bool]:
    """`id(event)` -> is its stem up, for the notes of one measure."""
    layers = {
        voice.layer or voice.number
        for voice in measure.voices
        if any(event.pitches and not event.hidden for event in voice.events)
    }
    out: dict[int, bool] = {}
    for voice in measure.voices:
        fixed = _voice_side(voice, layers, measure)
        group: list[Event] = []
        onset = voice.offset
        for event in voice.events:
            here = middle
            for change in measure.mid_clefs:
                if change.offset <= onset:
                    here = _middle(change.sign, change.line, change.octave)
            onset += event.duration
            if not event.pitches:
                continue
            if event.is_grace:
                out[id(event)] = event.stem == "up" if event.stem else fixed is not False
                continue
            role = event.beams[0].type if event.beams else ""
            if role in ("", "begin"):
                _decide(group, fixed, here, out)
                group = []
            group.append(event)
            if role in ("", "end"):
                _decide(group, fixed, here, out)
                group = []
        _decide(group, fixed, middle, out)
    return out


def _voice_side(voice: Voice, layers: set[int], measure: Measure) -> bool | None:
    """Up or down for a voice that shares its measure, None for one alone."""
    if voice.layer is not None and voice.layer != voice.number:
        return False
    if any(v.layer == voice.number and v.number != v.layer for v in measure.voices):
        return True
    if len(layers) > 1:
        return voice.number % 2 == 1
    return None


def _decide(group: list[Event], fixed: bool | None, middle: int, out: dict[int, bool]) -> None:
    """One direction for the notes of a beam group, or for one note."""
    if not group:
        return
    stored = next((event.stem for event in group if event.stem in ("up", "down")), "")
    if stored:
        up = stored == "up"
    elif fixed is not None:
        up = fixed
    else:
        places = [_place(pitch) - middle for event in group for pitch in event.pitches]
        up = -min(places) > max(places)
    for event in group:
        out[id(event)] = up


def _place(pitch: Pitch) -> int:
    return pitch.octave * 7 + _LETTERS.index(pitch.step)
