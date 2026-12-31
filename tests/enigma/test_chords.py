"""Unit tests for chord symbols, on synthetic records (no corpus file is involved)."""

from __future__ import annotations

from finale_file_parser.enigma.chords import (
    chord_symbols_by_entry,
    harmony_in_key,
    kind_for_intervals,
)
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
from finale_file_parser.enigma.key import decode_key

EMPTY: tuple[Record, ...] = ()


def document(
    assigns: tuple[tuple[int, int, int, int], ...], suffixes: dict[int, tuple[str, str]]
) -> EnigmaDocument:
    others = tuple(
        Record(
            tag="chordSuffix",
            attrs={"cmper": str(cmper)},
            text="",
            fields={"text": text, "intervals": intervals},
        )
        for cmper, (text, intervals) in suffixes.items()
    )
    details = tuple(
        Record(
            tag="chordAssign",
            attrs={"cmper1": str(entnum >> 16), "cmper2": str(entnum & 0xFFFF), "inci": str(i)},
            text="",
            fields={"root": str(root), "bass": str(bass), "suffix": str(suffix)},
        )
        for i, (entnum, root, bass, suffix) in enumerate(assigns)
    )
    return EnigmaDocument(
        version="test",
        header=Pool(records=EMPTY),
        mappings=Pool(records=EMPTY),
        options=OptionsPool(records=EMPTY),
        others=OthersPool(records=others),
        details=DetailsPool(records=details),
        entries=EntriesPool(records=EMPTY),
        texts=TextsPool(records=EMPTY),
    )


def test_the_quality_comes_from_the_playback_not_the_letters() -> None:
    assert kind_for_intervals((3, 7, 10)) == "minor-seventh"
    assert kind_for_intervals((4, 7)) == "major"
    assert kind_for_intervals((1, 2, 3)) == "other"


def test_the_root_is_a_degree_of_the_key() -> None:
    """Degree 3 of D major is G; the same word in C major is F."""
    doc = document(((5, 0x63, 0, 1),), {1: ("", "4,7")})
    (symbol,) = chord_symbols_by_entry(doc)[5]
    d_major = harmony_in_key(symbol, decode_key(2))
    c_major = harmony_in_key(symbol, decode_key(0))
    assert (d_major.root_step, d_major.root_alter) == ("G", 0)
    assert (c_major.root_step, c_major.root_alter) == ("F", 0)


def test_the_key_signature_gives_the_accidental() -> None:
    """Degree 6 of D major is C sharp."""
    doc = document(((5, 0x66, 0, 1),), {1: ("m", "3,7")})
    (symbol,) = chord_symbols_by_entry(doc)[5]
    harmony = harmony_in_key(symbol, decode_key(2))
    assert (harmony.root_step, harmony.root_alter, harmony.kind) == ("C", 1, "minor")


def test_an_alteration_nibble_moves_the_root() -> None:
    doc = document(((5, 0x140, 0, 1),), {1: ("", "4,7")})
    (symbol,) = chord_symbols_by_entry(doc)[5]
    assert harmony_in_key(symbol, decode_key(0)).root_alter == 1


def test_a_shown_bass_makes_a_slash_chord() -> None:
    doc = document(((5, 0x40, 0x42, 1),), {1: ("", "4,7")})
    (symbol,) = chord_symbols_by_entry(doc)[5]
    harmony = harmony_in_key(symbol, decode_key(0))
    assert (harmony.bass_step, harmony.bass_alter) == ("E", 0)


def test_a_chord_that_is_not_shown_is_playback_only() -> None:
    assert chord_symbols_by_entry(document(((5, 0x20, 0, 1),), {1: ("", "4,7")})) == {}


def test_root_bits_without_a_known_meaning_change_nothing() -> None:
    suffixes = {1: ("", "4,7")}
    plain = chord_symbols_by_entry(document(((5, 0x40, 0, 1),), suffixes))
    assert chord_symbols_by_entry(document(((5, 0x7000 | 0x40, 0, 1),), suffixes)) == plain


def test_a_degree_past_the_octave_counts_on() -> None:
    """0x6B: degree 11 is the fifth, 0x5E: degree 30 the third."""
    doc = document(((5, 0x6B, 0x4B, 1), (6, 0x5E, 0, 1)), {1: ("", "4,7")})
    chords = chord_symbols_by_entry(doc)
    assert (chords[5][0].root_degree, chords[5][0].bass_degree) == (4, 4)
    assert chords[6][0].root_degree == 2


def test_a_suffix_number_without_a_record_is_a_plain_triad() -> None:
    chords = chord_symbols_by_entry(document(((5, 0x40, 0, 9), (6, 0x8040, 0, 9)), {}))
    assert [chords[n][0].kind for n in (5, 6)] == ["major", "minor"]


def test_a_note_outside_the_kind_is_a_degree() -> None:
    (symbol,) = chord_symbols_by_entry(document(((5, 0x40, 0, 1),), {1: ("", "1,4,7,10")}))[5]
    assert (symbol.kind, symbol.degrees) == ("dominant", ((9, -1, "add"),))
    assert harmony_in_key(symbol, decode_key(0)).degrees == ((9, -1, "add"),)


def test_a_chord_without_its_fifth_keeps_its_kind() -> None:
    assert [kind_for_intervals(x) for x in ((4,), (3,), (3, 10), (4, 10))] == [
        "major",
        "minor",
        "minor-seventh",
        "dominant",
    ]


def test_on_a_transposing_staff_the_degree_counts_in_the_written_key() -> None:
    """Concert C on a B flat instrument is written in D: the tonic chord is D."""
    from finale_file_parser.enigma.pitch import StaffTransposition
    from finale_file_parser.enigma.to_ir import _written_key

    (symbol,) = chord_symbols_by_entry(document(((5, 0x40, 0, 1),), {1: ("", "4,7")}))[5]
    written = _written_key(0, StaffTransposition(interval=1, adjust=2))
    assert harmony_in_key(symbol, written).root_step == "D"


def test_a_3x_chord_takes_twenty_bytes_and_a_later_one_ten() -> None:
    """The second ten bytes of a `Ch` are no chord, even where they look like a shown one."""
    from finale_file_parser.enigma.mus_document import _rows_chords
    from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows

    def roots(tag: str) -> list[object]:
        payload = b"".join(w.to_bytes(2, "little") for w in (0x60, 0, 0, 0, 0, 0xFFF5, 0, 1, 0, 0))
        record = MusRowRecord(tag=tag, cmper=0, cmper2=7, payload=payload)
        return [r.fields["root"] for r in _rows_chords(MusRows(details={(tag, 0, 7): record}))]

    assert roots("Ch") == ["96"]
    assert roots("CH") == ["96", "65525"]
