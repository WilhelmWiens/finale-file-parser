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
    assigns: tuple[tuple[int, int, int, int], ...],
    suffixes: dict[int, tuple[str, str]],
    **more: str,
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
            fields={"root": str(root), "bass": str(bass), "suffix": str(suffix), **more},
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


def test_a_chord_whose_letter_is_not_drawn_is_kept() -> None:
    chords = chord_symbols_by_entry(document(((5, 0x20, 0, 1), (6, 0x60, 0, 1)), {1: ("", "4,7")}))
    assert [chords[n][0].root_shown for n in (5, 6)] == [False, True]
    assert not harmony_in_key(chords[5][0], decode_key(0)).root_shown


def test_the_letter_that_is_not_drawn_has_an_empty_text() -> None:
    from xml.etree import ElementTree as ET

    from finale_file_parser.export.musicxml import _append_harmony
    from finale_file_parser.ir import Harmony

    parent = ET.Element("measure")
    for shown in (False, True):
        _append_harmony(parent, Harmony("G", 0, "major", root_shown=shown))
    assert [s.get("text") for s in parent.iter("root-step")] == ["", None]


def test_bits_of_a_bass_that_is_not_shown_change_nothing() -> None:
    (symbol,) = chord_symbols_by_entry(document(((5, 0x60, 0x8000, 1),), {1: ("", "4,7")}))[5]
    assert symbol.bass_degree is None


def test_a_bass_raised_by_three_semitones_is_the_next_letter() -> None:
    (symbol,) = chord_symbols_by_entry(document(((5, 0x66, 0x340, 1),), {1: ("7", "4,7,10")}))[5]
    harmony = harmony_in_key(symbol, decode_key(3))
    assert (harmony.bass_step, harmony.bass_alter) == ("C", 0)


def test_a_printed_minor_ninth_over_a_triad_is_a_minor_ninth() -> None:
    chords = chord_symbols_by_entry(
        document(((5, 0x60, 0, 1), (6, 0x60, 0, 2)), {1: ("m9", "3,7"), 2: ("m9", "3,9,7,14")})
    )
    assert [chords[n][0].kind for n in (5, 6)] == ["minor-ninth", "minor-ninth"]


def test_a_second_playback_list_replaces_the_first() -> None:
    from finale_file_parser.enigma.mus_document import _chord_suffix
    from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows

    def intervals(*words: int) -> object:
        payload = b"".join((w & 0xFFFF).to_bytes(2, "little") for w in words)
        play = MusRowRecord(tag="IK", cmper=1, payload=payload)
        sign = MusRowRecord(tag="IV", cmper=1, payload=bytes(12))
        rows = MusRows(others={("IK", 1): play, ("IV", 1): sign})
        return _chord_suffix(rows, 1, sign, {"cmper": "1"}).fields["intervals"]

    assert intervals(5, 0, 0, 0, 0, 0, -12, -8, -5, -2, 0, 0) == "-12,-8,-5,-2"
    assert intervals(4, 7, 10, 14, 17, 21, 24, 0, 0, 0, 0, 0) == "4,7,10,14,17,21,24"
    assert intervals(4, 7, 0, 0, 0, 0) == "4,7"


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


def test_the_high_bits_say_how_a_chord_is_drawn() -> None:
    """`D` for a D minor, `em`, a small bass under a line; 3.5 has no such bits (no `looks`)."""
    from xml.etree import ElementTree as ET

    from finale_file_parser.export.musicxml import _append_harmony

    assigns = ((5, 0x61, 0, 1), (5, 0xA062, 0, 1), (5, 0x60, 0x80E2, 0), (5, 0xFFE4, 0, 0))
    plain = document(assigns, {1: ("m", "3,7")})
    marked = document(assigns, {1: ("m", "3,7")}, looks="1")

    def drawn(doc: EnigmaDocument) -> list[tuple[str | None, ...]]:
        out = []
        for symbol in chord_symbols_by_entry(doc)[5]:
            parent = ET.Element("measure")
            _append_harmony(parent, harmony_in_key(symbol, decode_key(0)))
            looks = [("root/root-step", "text"), ("kind", "text"), ("bass", "arrangement")]
            looks.append(("bass/bass-step", "text"))
            found = [(parent.find(f"harmony/{path}"), name) for path, name in looks]
            out.append(tuple(None if e is None else e.get(name) for e, name in found))
        return out

    assert drawn(plain)[:2] == [(None, "m", None, None), (None, "m", None, None)]
    assert drawn(marked) == [
        (None, "", None, None),
        ("e", "m", None, None),
        (None, None, "vertical", "e"),
        (None, None, None, None),
    ]
