"""Trill lines (`Sx` types 14 and 17), on synthetic records."""

from __future__ import annotations

from fractions import Fraction

from finale_file_parser.enigma.document import (
    DetailsPool,
    EnigmaDocument,
    EntriesPool,
    OptionsPool,
    OthersPool,
    Pool,
    Record,
    TextsPool,
)
from finale_file_parser.enigma.to_ir import _apply_trills, _Cell
from finale_file_parser.enigma.trills import TrillLine, trill_lines
from finale_file_parser.ir import Event, Pitch

_QUARTER = Fraction(1, 4)


def _note(**changes: object) -> Event:
    return Event(
        duration=_QUARTER,
        written_duration=_QUARTER,
        pitches=(Pitch("C", 4, 0),),
        **changes,  # type: ignore[arg-type]
    )


def _record(kind: str, start: tuple[int, int], end: tuple[int, int], number: int = 1) -> Record:
    return Record(
        tag="trill",
        attrs={"cmper": str(number)},
        text="",
        fields={
            "kind": kind,
            "staff": "1",
            "startMeasure": str(start[0]),
            "startEdu": str(start[1]),
            "endMeasure": str(end[0]),
            "endEdu": str(end[1]),
        },
    )


def _lines(*records: Record) -> tuple[TrillLine, ...]:
    return trill_lines(
        EnigmaDocument(
            version="test",
            header=Pool(records=()),
            mappings=Pool(records=()),
            options=OptionsPool(records=()),
            others=OthersPool(records=records),
            details=DetailsPool(records=()),
            entries=EntriesPool(records=()),
            texts=TextsPool(records=()),
        )
    )


def test_a_trill_line_is_a_staff_and_two_places() -> None:
    records = [_record("trill", (7, 1024), (8, 2048), number) for number in (1, 2)]
    line = TrillLine(1, 7, _QUARTER, 8, Fraction(1, 2), sign=True)
    assert _lines(*records) == (line,)


def test_a_wavy_line_alone_has_no_sign() -> None:
    assert [line.sign for line in _lines(_record("line", (1, 0), (1, 900)))] == [False]


def test_the_ends_go_on_the_nearest_notes_not_the_last_before() -> None:
    cells = {(1, 1): _Cell({1: [_note() for _ in range(4)]}, 0)}
    _apply_trills(cells, _lines(_record("trill", (1, 1010), (1, 3059))))
    events = cells[1, 1].events_by_layer[1]
    assert [e.ornaments for e in events] == [(), ("trill-mark",), (), ()]
    assert [e.wavy_lines for e in events] == [(), (("start", 1),), (), (("stop", 1),)]


def test_a_short_line_starts_and_stops_on_one_note() -> None:
    cells = {(1, 1): _Cell({1: [_note() for _ in range(4)]}, 0)}
    _apply_trills(cells, _lines(_record("trill", (1, 30), (1, 400))))
    assert cells[1, 1].events_by_layer[1][0].wavy_lines == (("start", 1), ("stop", 1))


def test_the_stop_stays_in_the_layer_of_the_start_and_off_hidden_entries() -> None:
    cells = {
        (1, 1): _Cell({1: [_note()], 2: [_note(), _note()]}, 0),
        (1, 2): _Cell({1: [_note()], 2: [_note(hidden=True), _note(hidden=True)]}, 0),
    }
    _apply_trills(cells, _lines(_record("line", (1, 0), (2, 1100))))
    assert cells[1, 1].events_by_layer[1][0].wavy_lines == (("start", 1),)
    assert cells[1, 2].events_by_layer[1][0].wavy_lines == (("stop", 1),)


def test_a_line_into_an_empty_measure_stops_on_the_last_note_before() -> None:
    cells = {(1, 1): _Cell({1: [_note(), _note()]}, 0)}
    _apply_trills(cells, _lines(_record("trill", (1, 0), (2, 500))))
    events = cells[1, 1].events_by_layer[1]
    assert [e.wavy_lines for e in events] == [(("start", 1),), (("stop", 1),)]


def test_a_trill_with_no_note_in_its_measure_is_dropped() -> None:
    rest = Event(duration=_QUARTER, written_duration=_QUARTER)
    cells = {(1, 1): _Cell({1: [rest]}, 0)}
    _apply_trills(cells, _lines(_record("trill", (1, 0), (1, 500))))
    assert not cells[1, 1].events_by_layer[1][0].wavy_lines


def test_lines_open_together_have_different_numbers() -> None:
    cells = {(1, 1): _Cell({1: [_note() for _ in range(4)]}, 0)}
    lines = _lines(_record("trill", (1, 0), (1, 3072)), _record("line", (1, 1024), (1, 2048), 2))
    _apply_trills(cells, lines)
    marks = [mark for e in cells[1, 1].events_by_layer[1] for mark in e.wavy_lines]
    assert marks == [("start", 1), ("start", 2), ("stop", 2), ("stop", 1)]
