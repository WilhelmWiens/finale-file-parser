"""Measure text blocks (`mt`), on synthetic records."""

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
from finale_file_parser.enigma.measure_text import measure_texts_by_staff


def _document() -> EnigmaDocument:
    def assign(staff: int, measure: int, block: int) -> Record:
        return Record(
            tag="measureText",
            attrs={"cmper1": str(staff), "cmper2": str(measure), "inci": "0"},
            text="",
            fields={"textBlock": str(block)},
        )

    return EnigmaDocument(
        version="test",
        header=Pool(records=()),
        mappings=Pool(records=()),
        options=OptionsPool(records=()),
        others=OthersPool(
            records=(
                Record(tag="textBlock", attrs={"cmper": "1"}, text="", fields={"textID": "7"}),
                Record(tag="textBlock", attrs={"cmper": "2"}, text="", fields={"textID": "8"}),
            )
        ),
        details=DetailsPool(records=(assign(8, 9, 1), assign(8, 10, 2), assign(8, 11, 5))),
        entries=EntriesPool(records=()),
        texts=TextsPool(
            records=(
                Record(
                    tag="blockText",
                    attrs={"number": "7"},
                    text="^font(Times New Roman,8192)^size(10)Vers 1",
                    fields={},
                ),
                Record(tag="blockText", attrs={"number": "8"}, text="^title()", fields={}),
            )
        ),
    )


def test_a_measure_text_is_the_block_it_points_at() -> None:
    found = measure_texts_by_staff(_document())
    assert [(k, [e.text for e in v]) for k, v in found.items()] == [((8, 9), ["Vers 1"])]
    assert found[(8, 9)][0].category == "measureText"


def test_a_block_with_only_an_insert_or_no_block_is_skipped() -> None:
    found = measure_texts_by_staff(_document())
    assert (8, 10) not in found
    assert (8, 11) not in found
