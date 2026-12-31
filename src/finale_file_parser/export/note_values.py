"""Hidden voices that play odd lengths, put on note values a notation program can store.

Finale can write a trill out into a hidden layer with the lengths it was played with: 122 or 127
EDU, no note value with dots. MusicXML may say so, but MuseScore holds a note only as a note value:
it rounds each length, the voice no longer fills its bar, and the file is called damaged. Here such
a voice is laid on a grid instead. Every note stays, in order and with all it carries; it starts
at most one grid step from where it was, and the grid is finer where notes stand too close for
that. A note gets the longest value that fits before the next one, and a `<forward>` fills the
rest.
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

from finale_file_parser.ir import Event, Measure, Part, Voice

__all__ = ["with_storable_lengths"]

_MAX_DOTS = 4
_SHORTEST = 1024
"""What MuseScore can store: a breve to a 1024th, with up to four dots."""

_GRIDS = (Fraction(1, 128), Fraction(1, 256), Fraction(1, 512), Fraction(1, 1024))
"""Grid steps in whole notes. The first is taken on which every event finds a place at most one step
from where it was, or else the last, if it has room for all."""

_NEW_DOTS = 2


def with_storable_lengths(part: Part) -> Part:
    """`part` with its hidden odd-length voices on a grid; the same object if it has none."""
    measures = tuple(_measure(measure) for measure in part.measures)
    if all(new is old for new, old in zip(measures, part.measures, strict=True)):
        return part
    return replace(part, measures=measures)


def _measure(measure: Measure) -> Measure:
    if not any(_is_odd(voice) for voice in measure.voices):
        return measure
    end = max(_end(voice) for voice in measure.voices)
    voices = tuple(_on_grid(voice, end) if _is_odd(voice) else voice for voice in measure.voices)
    return replace(measure, voices=voices)


def _end(voice: Voice) -> Fraction:
    return voice.offset + sum((event.duration for event in voice.events), Fraction(0))


def _is_odd(voice: Voice) -> bool:
    """Is everything in the voice hidden, and has a note a length that is no note value?

    A voice with anything visible in it, or with a tuplet, is left as it is.
    """
    return all(
        event.hidden and event.tuplet_ratio is None and not event.is_measure_rest
        for event in voice.events
    ) and any(
        not event.is_rest and not event.is_grace and _dots(event.duration, _MAX_DOTS) is None
        for event in voice.events
    )


def _dots(length: Fraction, most: int) -> int | None:
    """The dots that make `length` a note value, or None where it is none."""
    for dots in range(most + 1):
        plain = length / (2 - Fraction(1, 2**dots))
        power = plain.denominator & (plain.denominator - 1) == 0
        if plain == 2 or (plain.numerator == 1 and power and plain.denominator <= _SHORTEST):  # noqa: PLR2004
            return dots
    return None


def _on_grid(voice: Voice, measure_end: Fraction) -> Voice:
    for step in _GRIDS:
        steps = _places(voice, step, measure_end)
        if steps is not None and (_is_close(voice, steps, step) or step == _GRIDS[-1]):
            return replace(voice, events=_placed(voice.events, steps, step))
    return voice


def _is_close(voice: Voice, places: list[int], step: Fraction) -> bool:
    """Does no event start more than one step from where it was?"""
    onset = Fraction(0)
    for event, place in zip(voice.events, places, strict=False):
        if abs(place * step - onset) > step:
            return False
        onset += event.duration
    return True


def _is_spacer(event: Event) -> bool:
    """A hidden rest that says nothing but its length."""
    return event == Event(
        duration=event.duration,
        written_duration=event.written_duration,
        dots=event.dots,
        hidden=True,
        beams=event.beams,
        size=event.size,
        stem=event.stem,
    )


def _places(voice: Voice, step: Fraction, measure_end: Fraction) -> list[int] | None:
    """The grid step each event starts at, and at last where the voice ends; None if too coarse.

    Counted from the voice's own start. Only grace notes and bare spacers may take no step.
    """
    onset = Fraction(0)
    least, starts, needed = 0, [], []
    for event in voice.events:
        start = max(round(onset / step), least)
        need = 0 if event.is_grace or _is_spacer(event) else 1
        starts.append(start)
        needed.append(need)
        least = start + need
        onset += event.duration
    end = round(onset / step)
    if voice.offset + end * step > measure_end:
        end -= 1
    # Events pushed past the end move back to the left as far as they must.
    starts.append(end)
    for index in range(len(needed) - 1, -1, -1):
        starts[index] = min(starts[index], starts[index + 1] - needed[index])
    return starts if starts[0] == 0 else None


def _placed(events: tuple[Event, ...], places: list[int], step: Fraction) -> tuple[Event, ...]:
    out: list[Event] = []
    for event, start, stop in zip(events, places, places[1:], strict=False):
        room = (stop - start) * step
        if event.is_grace or room == event.duration and _dots(room, _MAX_DOTS) is not None:
            out.append(event)
        elif _is_spacer(event):
            if room:
                out.append(_spacer(room))
        else:
            lengths = _lengths(room, step)
            if _is_tied_on(event):
                out.extend(_tied(event, lengths))
            else:
                out.append(_with_length(event, lengths[0]))
                if room > lengths[0]:
                    out.append(_spacer(room - lengths[0]))
    return tuple(out)


def _lengths(room: Fraction, step: Fraction) -> list[Fraction]:
    """Note values that fill `room` together, the longest first."""
    out: list[Fraction] = []
    while room:
        steps = range(int(room / step), 0, -1)
        out.append(next(n * step for n in steps if _dots(n * step, _NEW_DOTS) is not None))
        room -= out[-1]
    return out


def _with_length(event: Event, length: Fraction) -> Event:
    dots = _dots(length, _NEW_DOTS) or 0
    return replace(event, duration=length, written_duration=length, dots=dots)


def _is_tied_on(event: Event) -> bool:
    return event.tie_start or any(pitch.tie_start for pitch in event.pitches)


def _tied(event: Event, lengths: list[Fraction]) -> list[Event]:
    """`event` as notes tied to each other: the tie to the next note must not cross a gap.

    The first keeps all that is attached to the event, the last its ties onward.
    """
    if len(lengths) == 1:
        return [_with_length(event, lengths[0])]
    by_pitch = any(pitch.tie_start or pitch.tie_end for pitch in event.pitches)
    joined = tuple(replace(pitch, tie_start=True) for pitch in event.pitches) if by_pitch else ()
    first = replace(event, pitches=joined or event.pitches, tie_start=True)
    out = [_with_length(first, lengths[0])]
    for index, length in enumerate(lengths[1:], 2):
        last = index == len(lengths)
        pitches = tuple(
            replace(
                pitch,
                tie_start=by_pitch and (pitch.tie_start or not last),
                tie_end=by_pitch,
                accidental_shown=False,
                accidental_parentheses=False,
            )
            for pitch in event.pitches
        )
        bare = Event(
            duration=length,
            written_duration=length,
            pitches=pitches,
            tie_start=event.tie_start or not last,
            tie_end=True,
            hidden=True,
            stem=event.stem,
        )
        out.append(_with_length(bare, length))
    return out


def _spacer(length: Fraction) -> Event:
    """Time without a note. A written length of 0 is no note value: it is exported as a
    `<forward>`, not as a rest."""
    return Event(duration=length, written_duration=Fraction(0), hidden=True)
