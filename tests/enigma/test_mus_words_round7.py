"""Words, tempo words and chords of a `.mus` (round 7): synthetic data only, no corpus file."""

from __future__ import annotations

from finale_file_parser.enigma.chords import WORDS_KIND, chord_symbols_by_entry, harmony_in_key
from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.key import decode_key
from finale_file_parser.enigma.mus_document import (
    _chord_letter,
    _key_expression_texts,
    _text_fits,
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


def test_a_definition_prints_the_text_its_key_names() -> None:
    # Definitions 1-4 are dynamics at levels 88/75/62/49 (`f F P p`), keyed 215-218; the pool
    # numbers them 4-7 (a constant of 211). Definition 5, made later, has key 220 and a pool text
    # of its own: it takes the text at 9, not at its number.
    others = {
        ("DT", n): _definition(214 + n, level, 0, 2) for n, level in enumerate((88, 75, 62, 49), 1)
    }
    others[("DT", 5)] = _definition(220, 0, 0)
    rows = MusRows(others=others)
    texts = [_text(n, glyph) for n, glyph in zip(range(4, 8), "fFPp", strict=True)]
    texts.append(_text(9, "Soli"))
    found = _key_expression_texts(rows, texts)
    assert found is not None
    assert {r.attrs["number"]: r.text for r in found} == {
        "1": "f",
        "2": "F",
        "3": "P",
        "4": "p",
        "5": "Soli",
    }


def test_a_key_past_the_pool_takes_the_next_unclaimed_text() -> None:
    others = {
        ("DT", n): _definition(n + 10, level, 0, 2) for n, level in enumerate((88, 75, 62, 49), 1)
    }
    others[("DT", 5)] = _definition(99, 0, 0)
    texts = [_text(n + 1, glyph) for n, glyph in enumerate("fFPp")]
    # numbers 1-4 claimed by keys 11-14 at constant 10; 5 holds the next free text
    texts.append(_text(6, "Pizz"))
    found = _key_expression_texts(MusRows(others=others), texts)
    assert found is not None
    assert {r.attrs["number"]: r.text for r in found}["5"] == "Pizz"


def test_no_key_constant_means_no_key_reading() -> None:
    rows = MusRows(others={("DT", 1): _definition(5, 88, 0, 2)})
    assert _key_expression_texts(rows, [_text(1, "f")]) is None


def test_a_text_fits_its_kind() -> None:
    assert _text_fits(0x10, 120, 1, "Moderato") == 1
    assert _text_fits(0x10, 120, 1, "P") == -1
    assert _text_fits(0x08, 0, 0, "A") == 1
    assert _text_fits(0x08, 0, 0, "Andante") == -1
    assert _text_fits(0, 88, 2, "f") == 1
    assert _text_fits(0, 88, 2, "p") == -1
    assert _text_fits(0, 0, 0, "anything") == 0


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
