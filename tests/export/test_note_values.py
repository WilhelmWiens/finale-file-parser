"""Hidden voices with lengths that are no note value (`export.note_values`), on invented music."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from xml.etree import ElementTree as ET

import pytest

from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.export.note_values import _dots, with_storable_lengths
from finale_file_parser.ir import (
    Event,
    Expression,
    Lyric,
    Measure,
    Part,
    Pitch,
    Score,
    Sign,
    SlurEnd,
    Voice,
)

WHOLE = 4096
"""Lengths below are in EDU, as Finale counts them."""


def _hidden(edu: int, *steps: str, **more: object) -> Event:
    length = Fraction(edu, WHOLE)
    pitches = tuple(Pitch(step, 4, 0) for step in steps)
    values = {"pitches": pitches, "hidden": True, **more}
    return Event(duration=length, written_duration=length, **values)  # type: ignore[arg-type]


def _part(*voices: Voice) -> Part:
    return Part(id="P1", name="A", measures=(Measure(number=1, voices=voices),))


def _visible(edu: int = WHOLE) -> Voice:
    length = Fraction(edu, WHOLE)
    pitches = (Pitch("C", 5, 0),)
    return Voice(1, (Event(duration=length, written_duration=length, pitches=pitches),))


def _trill(count: int = 14, last: int = 0) -> tuple[Event, ...]:
    """A half note played as a trill: a longer first note, then 122 EDU each, and a spacer."""
    notes = [_hidden(326, "D"), *(_hidden(122, "ED"[n % 2]) for n in range(count))]
    rest = 2048 - 326 - 122 * count - last
    return (*notes, *((_hidden(rest),) if rest else ()))


def _voice(part: Part, index: int = 1) -> Voice:
    return with_storable_lengths(part).measures[0].voices[index]


def _length(voice: Voice) -> Fraction:
    return sum((event.duration for event in voice.events), Fraction(0))


def _onsets(voice: Voice) -> list[Fraction]:
    onset, out = voice.offset, []
    for event in voice.events:
        if event.pitches:
            out.append(onset)
        onset += event.duration
    return out


def _all_storable(voice: Voice) -> bool:
    return all(_dots(e.duration, 2) is not None for e in voice.events if e.pitches)


def test_a_played_trill_goes_onto_note_values_and_fills_its_bar() -> None:
    hidden = Voice(2, (*_trill(), _hidden(2048)))
    out = _voice(_part(_visible(), hidden))
    assert [e.pitches for e in out.events if e.pitches] == [
        e.pitches for e in hidden.events if e.pitches
    ]
    assert _all_storable(out)
    assert _length(out) == 1
    assert all(event.duration > 0 for event in out.events)
    moved = zip(_onsets(hidden), _onsets(out), strict=True)
    assert max(abs(before - after) for before, after in moved) <= Fraction(1, 256)


def test_the_written_file_has_whole_bars_and_no_length_below_one() -> None:
    hidden = Voice(2, (*_trill(), _hidden(2048)))
    data = to_musicxml(Score(parts=(_part(_visible(), hidden),)))
    measure = ET.fromstring(data).find("part/measure")
    assert measure is not None
    divisions = int(measure.findtext("attributes/divisions") or 0)
    position, ends = 0, []
    for element in measure:
        length = int(element.findtext("duration") or 0)
        if element.tag in ("note", "forward", "backup"):
            assert length > 0
        if element.tag == "backup":
            ends.append(position)
            position -= length
        else:
            position += length
    assert [*ends, position] == [4 * divisions, 4 * divisions]
    assert len([n for n in measure.findall("note") if n.find("pitch") is not None]) == 16


def test_the_part_keeps_the_divisions_of_the_stored_lengths() -> None:
    """Markings are placed in divisions; coarser ones would move them."""
    hidden = Voice(2, (*_trill(), _hidden(2048)))
    data = to_musicxml(Score(parts=(_part(_visible(), hidden),)))
    assert ET.fromstring(data).findtext("part/measure/attributes/divisions") == "512"


def test_a_chord_keeps_its_notes_and_an_event_its_signs() -> None:
    marked = _hidden(
        179,
        "D",
        "F",
        lyrics=(Lyric(1, "la"),),
        signs=(Sign("articulation", "accent"),),
        slurs=(SlurEnd("start", 1),),
        expressions=(Expression(text="p", category="dynamics"),),
    )
    hidden = Voice(2, (marked, _hidden(845, "E", slurs=(SlurEnd("stop", 1),)), _hidden(3072)))
    out = _voice(_part(_visible(), hidden))
    first = next(event for event in out.events if event.pitches)
    kept = replace(
        first,
        duration=marked.duration,
        written_duration=marked.written_duration,
        dots=marked.dots,
    )
    assert kept == marked
    assert _length(out) == 1


def test_a_voice_that_starts_later_keeps_its_start_and_its_end() -> None:
    """A second voice begins at the note that launched it, here on beat 2."""
    hidden = Voice(1, _trill(), offset=Fraction(1, 4), layer=1)
    out = _voice(_part(_visible(), hidden))
    assert out.offset == Fraction(1, 4)
    assert _length(out) == Fraction(1, 2)
    assert _all_storable(out)


def test_two_pieces_of_one_voice_are_each_put_right() -> None:
    first = Voice(2, (_hidden(78, "D"), _hidden(78, "E"), _hidden(1380, "D")))
    second = Voice(2, (_hidden(78, "B"), _hidden(78, "C"), _hidden(356, "B")), Fraction(5, 8))
    part = _part(_visible(3072), first, second)
    for index, length in ((1, Fraction(3, 8)), (2, Fraction(1, 8))):
        out = _voice(part, index)
        assert _all_storable(out)
        assert _length(out) == length


def test_the_last_note_never_passes_the_bar() -> None:
    hidden = Voice(2, (*_trill(14), _hidden(2034, "D")))
    out = _voice(_part(_visible(), hidden))
    assert _length(out) == 1


def test_a_tie_never_crosses_a_gap() -> None:
    """A tied note whose place is no note value is written as notes tied to each other."""
    held = _hidden(1330, "D", tie_start=True)
    hidden = Voice(2, (held, _hidden(1742, "D", tie_end=True), _hidden(1024)))
    out = _voice(_part(_visible(), hidden))
    notes = [event for event in out.events if event.pitches]
    assert len(notes) > 2
    chain = notes[: next(i for i, e in enumerate(notes) if not e.tie_start) + 1]
    assert [e.tie_start for e in chain] == [True] * (len(chain) - 1) + [False]
    assert [e.tie_end for e in chain] == [False] + [True] * (len(chain) - 1)
    assert out.events[: len(chain)] == tuple(chain)
    assert _length(out) == 1


def test_only_the_tied_note_of_a_chord_stays_tied_onward() -> None:
    pitches = (Pitch("D", 4, 0, tie_start=True), Pitch("F", 4, 0))
    held = replace(_hidden(1330), pitches=pitches)
    out = _voice(_part(_visible(), Voice(2, (_hidden(2766), held))))
    notes = [event for event in out.events if event.pitches]
    assert len(notes) > 1
    assert [p.tie_start for p in notes[0].pitches] == [True, True]
    assert [p.tie_start for p in notes[-1].pitches] == [True, False]
    assert [p.tie_end for p in notes[-1].pitches] == [True, True]


def test_notes_closer_than_the_grid_take_a_finer_one() -> None:
    hidden = Voice(2, (*(_hidden(11, "DE"[n % 2]) for n in range(40)), _hidden(4096 - 440)))
    out = _voice(_part(_visible(), hidden))
    assert sum(1 for event in out.events if event.pitches) == 40
    moved = zip(_onsets(hidden), _onsets(out), strict=True)
    assert max(abs(before - after) for before, after in moved) <= Fraction(1, 256)
    assert all(event.duration > 0 for event in out.events)
    assert _length(out) == 1


@pytest.mark.parametrize(
    "events",
    [
        # Something visible in the voice.
        (*_trill(), replace(_hidden(2048, "D"), hidden=False)),
        (*_trill(), replace(_hidden(2048), hidden=False)),
        # Note values with up to four dots, on or off the grid.
        (_hidden(240, "D"), _hidden(248, "E"), _hidden(3608)),
        # Odd spacers alone.
        (_hidden(2048, "D"), _hidden(26), _hidden(2022)),
        # A tuplet in the voice.
        (_hidden(122, "D"), _hidden(3974, "E", tuplet_ratio=Fraction(2, 3))),
    ],
)
def test_every_other_voice_stays_as_it_is(events: tuple[Event, ...]) -> None:
    part = _part(_visible(), Voice(2, events))
    assert with_storable_lengths(part) is part


def test_more_notes_than_the_finest_grid_has_places_for_stay_as_they_are() -> None:
    voice = Voice(2, tuple(_hidden(3, "D") for _ in range(5)))
    assert _voice(_part(voice), 0) is voice
