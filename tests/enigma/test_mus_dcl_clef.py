"""The 2001-2005 clef table.

`^95` holds what the later era calls `clefOptions`. Before this the whole DCL
cohort exported no clef at all -- a consumer given none assumes treble, so a
bass staff read an octave and a half wrong.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from fractions import Fraction

import pytest

from finale_file_parser.enigma.clef import clef_definitions, clefs_by_measure, default_clefs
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
from finale_file_parser.enigma.mus_document import (
    _ROWS_CLEF_OPTIONS,
    _ROWS_CLEF_STRIDE,
    _clef_list,
    _rows_options,
    _rows_others,
)
from finale_file_parser.enigma.mus_others import OPTIONS_CMPER
from finale_file_parser.enigma.mus_payload import ByteOrder
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Event, Measure, MidClef, Part, Score, Voice


def _rows(payload: bytes, order: ByteOrder = "little") -> MusRows:
    record = MusRowRecord(
        tag=_ROWS_CLEF_OPTIONS, cmper=OPTIONS_CMPER, cmper2=0, payload=payload, incidences=1
    )
    return MusRows(
        others={(_ROWS_CLEF_OPTIONS, OPTIONS_CMPER): record},
        details={},
        byte_order=order,
    )


def _entry(adjust: int, clef_char: int, order: ByteOrder) -> bytes:
    """One 18-byte clef entry: adjust at +0, clefChar at +2, the rest zero."""
    out = bytearray(_ROWS_CLEF_STRIDE)
    out[0:2] = adjust.to_bytes(2, order, signed=True)
    out[2:4] = clef_char.to_bytes(2, order)
    return bytes(out)


def _definitions(options: Record) -> tuple[Record, ...]:
    """The clef entries, narrowed from the field union a `Record` allows."""
    raw = options.fields["clefDef"]
    assert isinstance(raw, tuple)
    assert all(isinstance(entry, Record) for entry in raw)
    return raw  # type: ignore[return-value]


@pytest.mark.parametrize("order", ["little", "big"])
def test_the_table_is_read_in_the_documents_own_byte_order(order: ByteOrder) -> None:
    """37 corpus documents carry this table big-endian. Read little-endian, a
    clefChar of 38 becomes 9,728 -- a different character, so a different clef,
    reported with no sign that anything went wrong."""
    options = _rows_options(_rows(_entry(-10, 38, order), order))
    assert len(options) == 1
    first = _definitions(options[0])[0]
    assert first.fields["clefChar"] == "38"
    assert first.fields["adjust"] == "-10"


def test_every_entry_becomes_a_definition() -> None:
    payload = b"".join(_entry(0, char, "little") for char in (38, 63, 66))
    definitions = _definitions(_rows_options(_rows(payload))[0])
    assert [d.fields["clefChar"] for d in definitions] == ["38", "63", "66"]


def test_a_payload_that_is_not_whole_entries_yields_no_table() -> None:
    """The stride is known, so a payload that does not divide by it is not this
    record. A mis-strided table would produce plausible wrong clefs, which is
    worse than none: nothing on the page would say the clefs were guesses."""
    assert _rows_options(_rows(b"\x00" * (_ROWS_CLEF_STRIDE + 3))) == []


def test_a_document_without_the_record_gets_the_programs_clefs() -> None:
    """Finale 98 and 2000 store no table."""
    empty = MusRows(others={}, details={}, byte_order="little")
    definitions = _definitions(_rows_options(empty)[0])
    assert [d.fields["clefChar"] for d in definitions[:4]] == ["38", "66", "66", "63"]


@pytest.mark.parametrize(
    ("char", "sign", "octave"),
    [(116, "F", -1), (160, "G", 1), (214, "shape", 0), (139, "shape", 0), (0xFFD6, "shape", 0)],
)
def test_octave_and_percussion_clef_characters(char: int, sign: str, octave: int) -> None:
    options = _rows_options(_rows(_entry(0, char, "little")))[0]
    document = EnigmaDocument(
        version="1",
        header=Pool(records=()),
        mappings=Pool(records=()),
        options=OptionsPool(records=(options,)),
        others=OthersPool(records=()),
        details=DetailsPool(records=()),
        entries=EntriesPool(records=()),
        texts=TextsPool(records=()),
    )
    clef = clef_definitions(document)[0]
    assert (clef.sign.value, clef.octave_change) == (sign, octave)


def test_the_staffs_clef_byte_is_its_default_clef() -> None:
    payload = bytearray(72)
    payload[12] = 3
    record = MusRowRecord(tag="IS", cmper=1, cmper2=0, payload=bytes(payload), incidences=6)
    rows = MusRows(others={("IS", 1): record}, details={}, byte_order="little")
    specs = [r for r in _rows_others(rows, {}, False) if r.tag == "staffSpec"]
    assert specs[0].fields["defaultClef"] == "3"


def test_a_transposition_that_sets_the_clef_replaces_the_staffs_clefs() -> None:
    payload = bytearray(72)
    payload[12] = 3
    payload[20:22] = (0x8202).to_bytes(2, "little")
    record = MusRowRecord(tag="IS", cmper=1, cmper2=0, payload=bytes(payload), incidences=6)
    rows = MusRows(others={("IS", 1): record}, details={}, byte_order="little")
    specs = tuple(r for r in _rows_others(rows, {}, False) if r.tag == "staffSpec")
    hold = Record(
        tag="gfhold", attrs={"cmper1": "1", "cmper2": "1"}, text="", fields={"clefID": "3"}
    )
    document = EnigmaDocument(
        version="1",
        header=Pool(records=()),
        mappings=Pool(records=()),
        options=OptionsPool(records=()),
        others=OthersPool(records=specs),
        details=DetailsPool(records=(hold,)),
        entries=EntriesPool(records=()),
        texts=TextsPool(records=()),
    )
    assert default_clefs(document) == {1: 0}
    assert clefs_by_measure(document) == {(1, 1): 0}


def test_a_clef_list_gives_the_opening_clef_and_the_changes_inside_the_measure() -> None:
    slots = _u16s(3, 0, 0, 75, 0, 0) + _u16s(0, 2048, 0xFFFD, 75, 0, 0)
    record = MusRowRecord(tag="CE", cmper=4, cmper2=0, payload=slots, incidences=2)
    rows = MusRows(others={("CE", 4): record}, details={}, byte_order="little")
    assert _clef_list(rows, 4) == {"clefID": "3", "midClefs": "2048:0"}
    assert _clef_list(rows, 5) == {}


def test_a_clef_change_inside_a_measure_is_written_between_its_notes() -> None:
    quarter = Event(duration=Fraction(1, 4), written_duration=Fraction(1, 4))
    measure = Measure(
        number=1,
        voices=(Voice(number=1, events=(quarter, quarter)),),
        mid_clefs=(MidClef(Fraction(1, 4), "G", 2),),
    )
    score = Score(parts=(Part(id="P1", name="P", measures=(measure,)),))
    root = ET.fromstring(to_musicxml(score))
    found = root.find("part/measure")
    assert found is not None
    assert [child.tag for child in found][-3:] == ["note", "attributes", "note"]


def _u16s(*values: int) -> bytes:
    return b"".join(value.to_bytes(2, "little") for value in values)
