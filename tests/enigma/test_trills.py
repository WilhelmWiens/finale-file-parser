"""Trill marks (`Sx` type 14), on synthetic records."""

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
from finale_file_parser.enigma.trills import trills_by_measure
from finale_file_parser.ir import Event, Pitch


def test_a_trill_is_a_staff_measure_and_position() -> None:
    record = Record(
        tag="trill",
        attrs={"cmper": "1"},
        text="",
        fields={"staff": "1", "measure": "7", "edu": "1024"},
    )
    document = EnigmaDocument(
        version="test",
        header=Pool(records=()),
        mappings=Pool(records=()),
        options=OptionsPool(records=()),
        others=OthersPool(records=(record,)),
        details=DetailsPool(records=()),
        entries=EntriesPool(records=()),
        texts=TextsPool(records=()),
    )
    assert trills_by_measure(document) == {(1, 7): (Fraction(1, 4),)}


def test_the_mark_goes_on_the_nearest_note_not_the_last_before() -> None:
    quarter = Fraction(1, 4)
    pitch = Pitch("C", 4, 0)
    cell = _Cell(
        events_by_layer={
            1: [
                Event(duration=quarter, written_duration=quarter, pitches=(pitch,))
                for _ in range(4)
            ],
        },
        key_raw=0,
    )
    _apply_trills(cell, (Fraction(3059, 4096),))
    assert [e.ornaments for e in cell.events_by_layer[1]] == [(), (), (), ("trill-mark",)]
