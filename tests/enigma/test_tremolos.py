"""Tremolos between two notes: a stretched pair with floating beams, on built events."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from fractions import Fraction

from finale_file_parser.enigma.to_ir import _apply_tremolos, _Cell
from finale_file_parser.ir import Beam, Event, Pitch, Sign, TupletMark


def _pair(loose: int) -> list[Event]:
    """Two 32nds that sound a quarter each: a tremolo of half notes."""
    first = Event(
        duration=Fraction(1, 4),
        written_duration=Fraction(1, 32),
        pitches=(Pitch("C", 4, 0),),
        tuplet_ratio=Fraction(8),
        tuplets=(TupletMark(role="start", level=1),),
        beams=tuple(Beam(n, "begin") for n in (1, 2, 3)),
        loose_beams=loose,
    )
    second = replace(
        first,
        tuplets=(TupletMark(role="stop", level=1),),
        beams=tuple(Beam(n, "end") for n in (1, 2, 3)),
        loose_beams=0,
    )
    return [first, second]


def _converted(events: list[Event]) -> list[Event]:
    cell = _Cell(events_by_layer=defaultdict(list, {1: events}), key_raw=0)
    _apply_tremolos(cell)
    return cell.events_by_layer[1]


def test_floating_beams_of_a_stretched_pair_are_strokes() -> None:
    first, second = _converted(_pair(0x980))
    assert (first.written_duration, first.tuplet_counts) == (Fraction(1, 2), (2, 1, None))
    assert first.duration == Fraction(1, 4)
    assert first.signs == (Sign("ornament", "tremolo", type="start", text="2"),)
    assert second.signs == (Sign("ornament", "tremolo", type="stop", text="2"),)
    # The eighth's beam is not in the mask: it runs from stem to stem.
    assert (first.beams, second.beams) == ((Beam(1, "begin"),), (Beam(1, "end"),))
    assert (first.tuplets, second.tuplets) == ((), ())


def test_a_pair_with_ordinary_beams_stays_a_tuplet() -> None:
    events = _pair(0)
    assert _converted(list(events)) == events


def test_three_notes_are_no_tremolo() -> None:
    first, second = _pair(0x980)
    middle = replace(second, tuplets=())
    assert _converted([first, middle, second]) == [first, middle, second]
