"""A tie ends where the note before it in the line starts one."""

from __future__ import annotations

from collections import defaultdict
from fractions import Fraction

from finale_file_parser.enigma.to_ir import _Cell, _join_ties
from finale_file_parser.ir import Event, Pitch

QUARTER = Fraction(1, 4)


def event(*pitches: Pitch) -> Event:
    return Event(duration=QUARTER, written_duration=QUARTER, pitches=pitches)


def cell(*events: Event) -> _Cell:
    return _Cell(events_by_layer=defaultdict(list, {1: list(events)}), key_raw=0)


def ends(found: _Cell) -> list[list[bool]]:
    return [[p.tie_end for p in e.pitches] for e in found.events_by_layer[1]]


def test_a_stop_needs_a_start_on_the_note_before() -> None:
    c_start, e = Pitch("C", 4, 0, tie_start=True), Pitch("E", 4, 0, tie_end=True)
    first = cell(event(c_start, e))
    second = cell(event(Pitch("C", 4, 0), e), event(Pitch("C", 4, 0, tie_end=True)))
    _join_ties({(1, 1): first, (1, 2): second})
    assert ends(first) == [[False, False]]
    assert ends(second) == [[True, False], [False]]


def test_an_empty_measure_ends_the_line() -> None:
    first = cell(event(Pitch("C", 4, 0, tie_start=True)))
    third = cell(event(Pitch("C", 4, 0, tie_end=True)))
    _join_ties({(1, 1): first, (1, 3): third})
    assert ends(third) == [[False]]


def test_the_stored_end_holds_after_a_backward_repeat() -> None:
    found = cell(event(Pitch("C", 4, 0, tie_end=True)), event(Pitch("C", 4, 0, tie_end=True)))
    _join_ties({(1, 5): found}, {5})
    assert ends(found) == [[True], [False]]


def test_a_stored_end_closes_a_tie_that_is_still_open() -> None:
    """Another note stands between them; without an open tie the same bit says nothing."""
    start, other = Pitch("C", 4, 0, tie_start=True), Pitch("E", 4, 0, tie_end=True)
    found = cell(event(start), event(other), event(Pitch("C", 4, 0, tie_end=True)))
    _join_ties({(1, 1): found})
    assert ends(found) == [[False], [False], [True]]
