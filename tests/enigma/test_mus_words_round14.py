"""Round 14 words: block labels of 3.x files, punctuation in a text font, the Mac quarter note."""

from __future__ import annotations

from finale_file_parser.enigma.metronome import parse_metronome
from finale_file_parser.enigma.mus_document import _rows_bare_text_blocks
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.export.musicxml import prints_as_words
from finale_file_parser.ir import Expression, MetronomeMark


def _record(tag: str, payload: bytes) -> MusRowRecord:
    return MusRowRecord(tag=tag, cmper=1, cmper2=1, payload=payload)


def test_a_file_without_tx_rows_names_its_measure_blocks_directly() -> None:
    mt = _record("mt", bytes([3, 0, 0x44, 0, 0, 0, 0, 0, 0, 0]))
    rows = MusRows(others={}, details={("mt", 1, 1): mt}, byte_order="little")
    (block,) = _rows_bare_text_blocks(rows)
    assert (block.attrs["cmper"], block.fields["textID"]) == ("3", "3")


def test_a_file_with_tx_rows_needs_no_made_up_blocks() -> None:
    mt = _record("mt", bytes([3, 0, 0x44, 0, 0, 0, 0, 0, 0, 0]))
    others = {("TX", 3): _record("TX", bytes(12))}
    rows = MusRows(others=others, details={("mt", 1, 1): mt}, byte_order="little")
    assert _rows_bare_text_blocks(rows) == []


def test_punctuation_of_a_text_font_is_a_word() -> None:
    assert prints_as_words(Expression(text="#", category="", literal=True))
    assert not prints_as_words(Expression(text="#", category=""))


def test_the_mac_quarter_note_glyph_is_read_in_a_tempo_mark() -> None:
    assert parse_metronome(bytes([0xA9, 0xC8, 0xC1, 0xBC, 0xA5])) == MetronomeMark(
        "quarter", 0, 108, None, 0, False
    )
