"""Words, tempo words and chords of a `.mus` (round 7): synthetic data only, no corpus file."""

from __future__ import annotations

from finale_file_parser.enigma.chords import WORDS_KIND, chord_symbols_by_entry, harmony_in_key
from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.key import decode_key
from finale_file_parser.enigma.mus_document import (
    _chord_letter,
    _linked_expression_texts,
)
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows

from .test_chords import document
from .test_mus_words_round6 import _suffix_document


def _definition(key: int, level: int, kind: int, flavour: int = 0) -> MusRowRecord:
    payload = bytearray(48)
    payload[0:2] = key.to_bytes(2, "little")
    payload[4:6] = level.to_bytes(2, "little")
    payload[10] = flavour
    payload[11] = kind
    return MusRowRecord(tag="DT", cmper=0, payload=bytes(payload), incidences=4)


def _text(number: int, text: str) -> Record:
    return Record(tag="expression", attrs={"number": str(number)}, text=text, fields={})


def test_a_suffix_without_playback_that_names_a_quality_is_that_kind() -> None:
    found = chord_symbols_by_entry(_suffix_document({"text": "m"}))
    assert [(c.kind, c.text) for c in found[5]] == [("minor", "m")]
    # ... and one that does not stays words
    found = chord_symbols_by_entry(_suffix_document({"text": "n"}))
    assert [c.kind for c in found[5]] == [WORDS_KIND]


def test_a_signed_byte_is_the_windows_letter_it_draws() -> None:
    assert _chord_letter(0xFFF7) == "\u00f7"
    assert _chord_letter(0xF7) == "\u00f7"
    assert _chord_letter(0x1234) is None


def test_a_no_playback_suffix_with_a_symbol_is_words_with_the_symbol() -> None:
    found = chord_symbols_by_entry(_suffix_document({"printed": "n\u00f7"}))
    assert [(c.kind, c.text) for c in found[5]] == [(WORDS_KIND, "n\u00f7")]


def test_a_chord_with_no_suffix_is_the_key_s_own_triad() -> None:
    doc = document(((5, 0x61, 0, 0),), {})
    chord = chord_symbols_by_entry(doc)[5][0]
    # degree 1 of a minor key is diminished; a major key keeps the major triad (NotePad 2012
    # writes `major` for these in the major-key files of the corpus)
    assert harmony_in_key(chord, decode_key(0x0100)).kind == "diminished"
    assert harmony_in_key(chord, decode_key(0x0000)).kind == "major"


def _block(number: int, target: int, kind: bytes) -> MusRowRecord:
    payload = bytearray(36)
    payload[0:2] = target.to_bytes(2, "little")
    payload[24:26] = kind
    return MusRowRecord(tag="TX", cmper=number, payload=bytes(payload), incidences=3)


def test_a_definition_prints_the_text_its_text_block_names() -> None:
    # Definition 1 has key 801: `TX 801` names expression 575. Definition 2's block names a
    # `^block`, which is no expression text, and definition 3 a block the file does not have.
    others = {
        ("DT", 1): _definition(801, 105, 0, 2),
        ("DT", 2): _definition(802, 0, 0),
        ("DT", 3): _definition(803, 0, 0),
        ("TX", 801): _block(801, 575, b"px"),
        ("TX", 802): _block(802, 575, b"lb"),
    }
    pool = [_text(1, "cresc."), _text(575, "F")]
    found = _linked_expression_texts(MusRows(others=others), pool)
    assert {r.attrs["number"]: r.text for r in found} == {"1": "F"}
