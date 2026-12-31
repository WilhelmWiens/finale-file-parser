"""Slurs (`Sx` types 0, 1, 8, 9, 15 and 16), on synthetic records."""

from __future__ import annotations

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
from finale_file_parser.enigma.location import EntryLocation
from finale_file_parser.enigma.slurs import slurs_by_entry
from finale_file_parser.ir import SlurEnd


def _slurs(
    places: dict[int, tuple[int, int, int]], **fields: str
) -> dict[int, tuple[SlurEnd, ...]]:
    """The ends of one shape from entry 1 to entry 2; `places`: entry -> staff, measure, layer."""
    record = Record(
        tag="smartShape",
        attrs={"cmper": "5"},
        text="",
        fields={"kind": "slur", "startEntry": "1", "endEntry": "2", **fields},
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
    location: dict[int, tuple[EntryLocation, ...]] = {
        entry: (EntryLocation(entry, staff, measure, 0, layer),)
        for entry, (staff, measure, layer) in places.items()
    }
    return slurs_by_entry(document, location, {1: 0, 2: 1})


def test_a_slur_carries_its_side_and_line() -> None:
    assert _slurs({1: (1, 1, 1), 2: (1, 2, 1)}, side="above", dashed="1") == {
        1: (SlurEnd("start", 5, dashed=True, placement="above"),),
        2: (SlurEnd("stop", 5),),
    }


def test_a_slur_whose_measures_are_not_its_entries_is_stale() -> None:
    places = {1: (1, 9, 1), 2: (1, 9, 1)}
    assert _slurs(places, startMeasure="9", endMeasure="9")
    assert not _slurs(places, startMeasure="1", endMeasure="9")
    assert not _slurs(places, startMeasure="9", endMeasure="10")


def test_a_slur_that_runs_backwards_in_its_layer_is_dropped() -> None:
    assert not _slurs({1: (1, 1, 1), 2: (1, 1, 1)}, startEntry="2", endEntry="1")


def test_a_slur_may_end_in_another_layer_or_staff() -> None:
    assert _slurs({1: (1, 1, 1), 2: (1, 1, 2)})
    assert _slurs({1: (1, 1, 1), 2: (2, 1, 1)})


def test_a_slur_on_one_note_has_both_ends_there() -> None:
    marks = _slurs({1: (1, 1, 1)}, endEntry="1")
    assert marks == {1: (SlurEnd("start", 5), SlurEnd("stop", 5))}
