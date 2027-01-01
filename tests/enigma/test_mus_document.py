"""Unit tests for the `.mus` -> `EnigmaDocument` adapter.

The three pool readers are stubbed, so these cover the translation itself: which
records are emitted, and the two places where *omitting* a field is the correct
translation rather than writing a zero.
"""

from __future__ import annotations

import ast
import inspect
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import pytest

from finale_file_parser.enigma import mus_details
from finale_file_parser.enigma import mus_document as adapter
from finale_file_parser.enigma.articulations import articulations_by_entry
from finale_file_parser.enigma.clef import ClefSign, clef_definitions
from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.groups import staff_order
from finale_file_parser.enigma.mus_details import (
    TAG_ARTIC_ASSIGN,
    TAG_LYRIC_VERSE,
    TAG_TUPLET_DEF,
    MusDetailRecord,
)
from finale_file_parser.enigma.mus_document import read_mus_document
from finale_file_parser.enigma.mus_others import (
    OPTIONS_CMPER,
    TAG_ARTIC_DEF,
    TAG_CLEF_OPTIONS,
    TAG_STAFF_SPEC,
    MusOther,
)
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.pitch import read_transposition
from finale_file_parser.enigma.to_ir import build_score
from finale_file_parser.enigma.tuplet import tuplets_by_entry

PATH = "unused.mus"
"""Every reader is stubbed, so no file is ever opened."""

FRAME_SPEC = 146
MEAS_SPEC = 176
GFHOLD = 1044


def meas_spec_payload(width: int, key: int, beats: int, divbeat: int) -> bytes:
    return b"".join(v.to_bytes(2, "little") for v in (width, key, beats, divbeat))


def gfhold_payload(clef: int, frame1: int, frame2: int = 0) -> bytes:
    return (
        clef.to_bytes(2, "little")
        + bytes(4)
        + frame1.to_bytes(2, "little")
        + frame2.to_bytes(2, "little")
        + bytes(10)
    )


@pytest.fixture
def pools(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Install the three pool readers' returns, and the banner year, for one test."""

    def install(
        others: tuple[MusOther, ...] = (),
        details: tuple[MusDetailRecord, ...] = (),
        entries: tuple[Record, ...] = (),
        texts: tuple[Record, ...] = (),
        year: int | None = 2011,
        platform: str | None = "WIN",
    ) -> None:
        monkeypatch.setattr(adapter, "read_mus_others", lambda _p: others)
        monkeypatch.setattr(adapter, "read_mus_details", lambda _p: details)
        monkeypatch.setattr(adapter, "read_mus_entry_records", lambda _p: entries)
        monkeypatch.setattr(adapter, "_texts_records", lambda _p: list(texts))
        monkeypatch.setattr(adapter, "_banner_year", lambda _p: year)
        # Stubbed for the same reason as the year: it reads the banner off disk,
        # and these tests never open a file. It fixes the encoding a
        # `textExprDef` description is decoded with.
        monkeypatch.setattr(adapter, "_banner_platform", lambda _p: platform)

    return install


def clef_entry(stride: int, adjust: int, char: int, ydisp: int, shape: int = 0) -> bytes:
    """One clef-table entry in the layout the given stride implies."""
    offsets = adapter._CLEF_FIELD_OFFSETS[stride]
    entry = bytearray(stride)
    for name, value in (
        ("adjust", adjust),
        ("clefChar", char),
        ("clefYDisp", ydisp),
        ("shapeID", shape),
    ):
        at = offsets[name]
        entry[at : at + 2] = value.to_bytes(2, "little", signed=value < 0)
    return bytes(entry)


def test_translates_a_frame_spec(pools: Callable[..., None]) -> None:
    """A frame's own incidence is twelve bytes -- the pair, then four spare.
    Every one of the 10,465 corpus records is twelve or twenty-four."""
    pools(others=(MusOther(FRAME_SPEC, 3, 0, entry_pair(9, 10)),))
    record = read_mus_document(PATH).others.get("frameSpec", 3)
    assert record is not None
    assert (record.fields["startEntry"], record.fields["endEntry"]) == ("9", "10")


def test_translates_a_measure_s_key_and_beats(pools: Callable[..., None]) -> None:
    pools(others=(MusOther(MEAS_SPEC, 1, 0, meas_spec_payload(305, 253, 2, 1024)),))
    record = read_mus_document(PATH).others.get("measSpec", 1)
    assert record is not None
    key_sig = record.fields["keySig"]
    assert isinstance(key_sig, Record) and key_sig.fields["key"] == "253"
    assert (record.fields["beats"], record.fields["divbeat"]) == ("2", "1024")


def test_a_zero_key_becomes_no_key_signature_at_all(pools: Callable[..., None]) -> None:
    """`.mus` stores 0 where a `.musx` omits the element, and an absent key means
    "inherit the previous measure's". Writing `key="0"` instead would silently
    turn every inheriting measure into C major."""
    pools(others=(MusOther(MEAS_SPEC, 2, 0, meas_spec_payload(305, 0, 2, 1024)),))
    record = read_mus_document(PATH).others.get("measSpec", 2)
    assert record is not None
    assert "keySig" not in record.fields


def test_marks_a_part_variant_and_leaves_the_score_record_unmarked(
    pools: Callable[..., None],
) -> None:
    """Downstream modules select score records by the *absence* of `part`."""
    pools(
        others=(
            MusOther(MEAS_SPEC, 1, 0, meas_spec_payload(305, 253, 2, 1024)),
            MusOther(MEAS_SPEC, 1, 1, meas_spec_payload(600, 253, 2, 1024)),
        )
    )
    document = read_mus_document(PATH)
    score = document.others.get("measSpec", 1)
    variant = document.others.get("measSpec", 1, part=1)
    assert score is not None and "part" not in score.attrs
    assert variant is not None and variant.attrs["part"] == "1"


def test_translates_a_gfhold_with_two_layers(pools: Callable[..., None]) -> None:
    pools(details=(MusDetailRecord(GFHOLD, 2, 7, 0, gfhold_payload(3, 32, 33)),))
    record = read_mus_document(PATH).details.get("gfhold", 2, 7)
    assert record is not None
    assert (record.attrs["cmper1"], record.attrs["cmper2"]) == ("2", "7")
    assert (record.fields["clefID"], record.fields["frame1"]) == ("3", "32")
    assert record.fields["frame2"] == "33"


def test_an_empty_layer_slot_is_omitted(pools: Callable[..., None]) -> None:
    """A frame of 0 means the layer holds nothing. Emitting `frame2="0"` would
    send `locate_entries` looking for a frameSpec numbered 0."""
    pools(details=(MusDetailRecord(GFHOLD, 1, 1, 0, gfhold_payload(0, 32, 0)),))
    record = read_mus_document(PATH).details.get("gfhold", 1, 1)
    assert record is not None
    assert "frame2" not in record.fields


def test_passes_entry_records_through(pools: Callable[..., None]) -> None:
    entry = Record(tag="entry", attrs={"entnum": "9"}, text="", fields={"dura": "1024"})
    pools(entries=(entry,))
    assert read_mus_document(PATH).entries.get(9) is entry


def test_tagged_file_info_reaches_the_score(monkeypatch: pytest.MonkeyPatch) -> None:
    """The numeric kinds in a `.mus` text stream name bibliographic fields.

    This catches dropping the sections or mapping any of 1, 2 and 3 to the
    wrong Enigma `fileInfo.type`. The unknown kind proves the adapter does not
    invent a meaning for a number the paired corpus has not established.
    """
    stream = (
        b"^fileInfo(1)Legacy title^end"
        b"^fileInfo(2)Jos\xe9 Composer^end"
        b"^fileInfo(3)Copyright notice^end"
        b"^fileInfo(9)Unknown metadata^end"
    )
    monkeypatch.setattr(adapter, "read_mus_others", lambda _p: ())
    monkeypatch.setattr(adapter, "read_mus_details", lambda _p: ())
    monkeypatch.setattr(adapter, "read_mus_entry_records", lambda _p: ())
    monkeypatch.setattr(adapter, "read_mus_streams", lambda _p: [b"", b"", b"", stream])
    monkeypatch.setattr(adapter, "_banner_year", lambda _p: 2011)
    monkeypatch.setattr(adapter, "_banner_platform", lambda _p: "WIN")

    score = build_score(read_mus_document(PATH))

    assert score.title == "Legacy title"
    assert score.composer == "Jos\N{LATIN SMALL LETTER E WITH ACUTE} Composer"
    assert score.metadata == {"copyright": "Copyright notice"}


def test_skips_record_types_it_cannot_translate(pools: Callable[..., None]) -> None:
    """An undecoded payload is left out, never guessed at."""
    # 140 is fretboardSymbol and 1043 fretboard: both identified by key
    # sequence only, so neither is translated.
    pools(
        others=(MusOther(140, 1, 0, bytes(84)),),
        details=(MusDetailRecord(1043, 1, 1, 0, bytes(40)),),
    )
    document = read_mus_document(PATH)
    assert document.others.records == ()
    assert document.details.records == ()


def test_skips_a_payload_too_short_for_its_fields(pools: Callable[..., None]) -> None:
    pools(
        others=(MusOther(FRAME_SPEC, 3, 0, b"\x09\x00"),),
        details=(MusDetailRecord(GFHOLD, 1, 1, 0, b"\x00\x00"),),
    )
    document = read_mus_document(PATH)
    assert document.others.records == ()
    assert document.details.records == ()


@pytest.mark.parametrize(("year", "stride"), [(2011, 18), (2012, 20)])
def test_translates_the_clef_table_in_either_era_layout(
    pools: Callable[..., None], year: int, stride: int
) -> None:
    """2012 moved `clefYDisp` and `shapeID`; the banner year picks the layout."""
    payload = clef_entry(stride, -10, 38, -6) + clef_entry(stride, 2, 63, -2)
    pools(others=(MusOther(TAG_CLEF_OPTIONS, OPTIONS_CMPER, 0, payload),), year=year)
    table = clef_definitions(read_mus_document(PATH))
    assert len(table) == 2
    assert (table[0].clef_char, table[0].adjust, table[0].y_displacement) == (38, -10, -6)
    assert (table[1].clef_char, table[1].adjust, table[1].y_displacement) == (63, 2, -2)


def test_a_shape_clef_keeps_its_shape_id(pools: Callable[..., None]) -> None:
    pools(
        others=(MusOther(TAG_CLEF_OPTIONS, OPTIONS_CMPER, 0, clef_entry(18, -10, 0, 0, shape=50)),)
    )
    table = clef_definitions(read_mus_document(PATH))
    assert (table[0].shape_id, table[0].clef_char) == (50, None)
    assert table[0].sign is ClefSign.SHAPE


def test_a_zero_clef_char_becomes_an_absent_field(pools: Callable[..., None]) -> None:
    """Absent means "there is no character"; `clefChar="0"` would be a real
    character, and `Clef.sign` must report UNKNOWN rather than inventing one."""
    pools(others=(MusOther(TAG_CLEF_OPTIONS, OPTIONS_CMPER, 0, clef_entry(18, -10, 0, -6)),))
    table = clef_definitions(read_mus_document(PATH))
    assert table[0].clef_char is None
    assert table[0].sign is ClefSign.UNKNOWN


def test_skips_a_clef_table_that_is_not_a_whole_number_of_entries(
    pools: Callable[..., None],
) -> None:
    """A mis-strided table would yield plausible wrong clefs, so emit none."""
    pools(others=(MusOther(TAG_CLEF_OPTIONS, OPTIONS_CMPER, 0, clef_entry(18, -10, 38, -6)[:-3]),))
    assert clef_definitions(read_mus_document(PATH)) == {}


def test_skips_the_clef_table_when_the_era_is_unknown(pools: Callable[..., None]) -> None:
    """No banner year means no way to know the entry width."""
    pools(
        others=(MusOther(TAG_CLEF_OPTIONS, OPTIONS_CMPER, 0, clef_entry(18, -10, 38, -6)),),
        year=None,
    )
    assert clef_definitions(read_mus_document(PATH)) == {}


def tuplet_payload(sym_num: int, sym_dur: int, ref_num: int, ref_dur: int) -> bytes:
    return b"".join(v.to_bytes(2, "little") for v in (sym_num, sym_dur, ref_num, ref_dur)) + bytes(
        22
    )


def test_translates_a_tuplet_and_keys_it_by_entry(pools: Callable[..., None]) -> None:
    """A detail hanging off an entry packs the 32-bit entnum into the two key
    fields, high word first."""
    pools(details=(MusDetailRecord(TAG_TUPLET_DEF, 1, 4660, 0, tuplet_payload(3, 512, 2, 512)),))
    record = mus_details.entry_key(MusDetailRecord(TAG_TUPLET_DEF, 1, 4660, 0, b""))
    assert record == 70196
    tuplets = tuplets_by_entry(read_mus_document(PATH))
    assert list(tuplets) == [70196]
    assert tuplets[70196][0].ratio == Fraction(2, 3)


def test_a_tuplet_ratio_is_not_inverted(pools: Callable[..., None]) -> None:
    """Every corpus tuplet is 3:2, so nothing in the data distinguishes
    `symbolicNum` from `refNum`. A 5:4 case would come out 4/5 if the pairs were
    swapped, and 5/4 if not."""
    pools(details=(MusDetailRecord(TAG_TUPLET_DEF, 0, 9, 0, tuplet_payload(5, 256, 4, 256)),))
    assert tuplets_by_entry(read_mus_document(PATH))[9][0].ratio == Fraction(4, 5)


def test_skips_a_tuplet_payload_too_short_for_its_fields(pools: Callable[..., None]) -> None:
    pools(details=(MusDetailRecord(TAG_TUPLET_DEF, 0, 9, 0, b"\x03\x00"),))
    assert tuplets_by_entry(read_mus_document(PATH)) == {}


def staff_spec_payload(transposition: int) -> bytes:
    payload = bytearray(84)
    payload[20:22] = transposition.to_bytes(2, "little")
    return bytes(payload)


@pytest.mark.parametrize(
    ("stored", "adjust"),
    [(0x0000, 0), (0x0101, 1), (0x0042, 2), (0x0F83, 3)],
)
def test_reads_the_transposition_key_alteration(
    pools: Callable[..., None], stored: int, adjust: int
) -> None:
    """The alteration is the low nibble; the upper bits are something else and
    are deliberately not interpreted."""
    pools(others=(MusOther(TAG_STAFF_SPEC, 1, 0, staff_spec_payload(stored)),))
    record = read_mus_document(PATH).others.get("staffSpec", 1)
    assert record is not None
    assert read_transposition(record).adjust == adjust


def test_a_negative_alteration_is_sign_and_magnitude(pools: Callable[..., None]) -> None:
    """Bit 3 is the sign, not a two's-complement sign: `0x9` reads as -1 rather
    than the -7 two's complement would give.

    **This convention is borrowed, and the vendored specification does not
    state it.** Both `eeppd.txt` and `etfspec.pdf` say only that the alteration
    occupies "the low order nybble (four bits) as a signed quantity" -- the same
    sentence in both, since the two documents carry the same TCD text -- and
    they name no encoding. Read as two's complement, which is how "signed" in
    four bits ordinarily reads, `0x9` would be -7.

    Sign-and-magnitude is this project's own finding, and it was measured
    somewhere else: on note alterations in the entry pool, where the corpus
    contradicts the two's-complement reading. See
    `tests/enigma/test_mus_entries.py::test_alteration_is_sign_and_magnitude`.

    Applying it *here*, to a `staffSpec` transposition, is an assumption. Every
    corpus value in this field is positive, so nothing in the corpus
    distinguishes the two encodings for `staffSpec` -- this test pins the
    behaviour the reader has, and names the evidence it does not have.
    """
    pools(others=(MusOther(TAG_STAFF_SPEC, 1, 0, staff_spec_payload(0x0009)),))
    record = read_mus_document(PATH).others.get("staffSpec", 1)
    assert record is not None
    assert read_transposition(record).adjust == -1


def test_the_transposition_interval_is_left_absent(pools: Callable[..., None]) -> None:
    """The `.mus` does not store it. Absent reads as 0, which is right for the
    written pitch and wrong for the concert pitch -- see UNTRANSLATED."""
    pools(others=(MusOther(TAG_STAFF_SPEC, 1, 0, staff_spec_payload(0x0042)),))
    record = read_mus_document(PATH).others.get("staffSpec", 1)
    assert record is not None
    assert read_transposition(record).interval == 0


def test_a_concert_staff_gets_no_transposition_record(pools: Callable[..., None]) -> None:
    pools(others=(MusOther(TAG_STAFF_SPEC, 1, 0, staff_spec_payload(0)),))
    record = read_mus_document(PATH).others.get("staffSpec", 1)
    assert record is not None
    assert "transposition" not in record.fields


def lyric_payload(*groups: tuple[int, int, bool]) -> bytes:
    """A lyrDataVerse payload: one 20-byte group per verse."""
    out = bytearray()
    for number, syll, extend in groups:
        block = bytearray(20)
        block[0:2] = number.to_bytes(2, "little")
        block[2:4] = syll.to_bytes(2, "little")
        block[8:10] = (1 if extend else 0).to_bytes(2, "little")
        out += block
    return bytes(out)


def test_one_mus_lyric_record_becomes_one_record_per_verse(
    pools: Callable[..., None],
) -> None:
    """A `.mus` packs every verse into one record; a `.musx` writes one each.
    Splitting here is what lets one lyrics module read both."""
    pools(
        details=(
            MusDetailRecord(TAG_LYRIC_VERSE, 0, 9, 0, lyric_payload((1, 3, False), (2, 4, True))),
        )
    )
    found = read_mus_document(PATH).details.of_tag("lyrDataVerse")
    assert [(r.attrs["entnum"], r.fields["lyricNumber"], r.fields["syll"]) for r in found] == [
        ("9", "1", "3"),
        ("9", "2", "4"),
    ]
    assert "wext" not in found[0].fields
    assert "wext" in found[1].fields


def test_a_repeated_lyric_assignment_is_emitted_once(pools: Callable[..., None]) -> None:
    """A `.mus` repeats an entry's assignments, usually as two identical
    records. Emitting both would sing every syllable twice."""
    payload = lyric_payload((1, 3, False))
    pools(
        details=(
            MusDetailRecord(TAG_LYRIC_VERSE, 0, 9, 0, payload),
            MusDetailRecord(TAG_LYRIC_VERSE, 0, 9, 1, payload),
        )
    )
    assert len(read_mus_document(PATH).details.of_tag("lyrDataVerse")) == 1


def test_an_empty_verse_slot_is_skipped(pools: Callable[..., None]) -> None:
    pools(details=(MusDetailRecord(TAG_LYRIC_VERSE, 0, 9, 0, lyric_payload((0, 0, False))),))
    assert read_mus_document(PATH).details.of_tag("lyrDataVerse") == ()


def artic_def_payload(character: int, *, length: int = 48) -> bytes:
    payload = bytearray(length)
    offset = 0 if length == 48 else 2
    payload[offset : offset + 2] = character.to_bytes(2, "little")
    return bytes(payload)


@pytest.mark.parametrize("length", [48, 60])
def test_an_articulation_definition_reads_in_either_era_layout(
    pools: Callable[..., None], length: int
) -> None:
    """2012 puts two bytes ahead of the character, as it does for clefs."""
    pools(
        others=(MusOther(TAG_ARTIC_DEF, 1, 0, artic_def_payload(46, length=length)),),
        details=(
            MusDetailRecord(TAG_ARTIC_ASSIGN, 0, 9, 0, (1).to_bytes(2, "little") + bytes(18)),
        ),
    )
    assert articulations_by_entry(read_mus_document(PATH)) == {9: ("staccato",)}


def test_a_repeated_articulation_assignment_is_emitted_once(
    pools: Callable[..., None],
) -> None:
    """A `.mus` repeats an assignment on 23 corpus entries; no `.musx` ever
    assigns the same articDef twice, so a repeat would print the mark twice."""
    payload = (1).to_bytes(2, "little") + bytes(18)
    pools(
        others=(MusOther(TAG_ARTIC_DEF, 1, 0, artic_def_payload(62)),),
        details=(
            MusDetailRecord(TAG_ARTIC_ASSIGN, 0, 9, 0, payload),
            MusDetailRecord(TAG_ARTIC_ASSIGN, 0, 9, 1, payload),
        ),
    )
    assert articulations_by_entry(read_mus_document(PATH)) == {9: ("accent",)}


def test_two_different_articulations_on_one_entry_both_survive(
    pools: Callable[..., None],
) -> None:
    pools(
        others=(
            MusOther(TAG_ARTIC_DEF, 1, 0, artic_def_payload(46)),
            MusOther(TAG_ARTIC_DEF, 2, 0, artic_def_payload(62)),
        ),
        details=(
            MusDetailRecord(TAG_ARTIC_ASSIGN, 0, 9, 0, (1).to_bytes(2, "little") + bytes(18)),
            MusDetailRecord(TAG_ARTIC_ASSIGN, 0, 9, 1, (2).to_bytes(2, "little") + bytes(18)),
        ),
    )
    assert articulations_by_entry(read_mus_document(PATH)) == {9: ("staccato", "accent")}


def test_an_articulation_definition_of_unknown_length_is_skipped(
    pools: Callable[..., None],
) -> None:
    pools(others=(MusOther(TAG_ARTIC_DEF, 1, 0, artic_def_payload(46)[:30]),))
    assert read_mus_document(PATH).others.of_tag("articDef") == ()


def test_reports_what_it_does_not_translate() -> None:
    """`UNTRANSLATED` is the module's contract with its callers; an empty tuple
    would claim full fidelity."""
    assert adapter.UNTRANSLATED
    assert all(isinstance(gap, str) and gap for gap in adapter.UNTRANSLATED)


REPEAT_BACK = 203
REPEAT_ENDING_START = 204
REPEAT_PASS_LIST = 206


def meas_spec_with_flags(flags: int) -> bytes:
    """A `measSpec` long enough to carry the flags byte at +10."""
    return meas_spec_payload(305, 0, 2, 1024) + bytes(2) + bytes([flags]) + bytes(15)


@pytest.mark.parametrize(
    ("flags", "expected"),
    [(0x02, "barEnding"), (0x04, "bacRepBar"), (0x08, "forRepBar")],
)
def test_the_repeat_barline_flags_are_read(
    pools: Callable[..., None], flags: int, expected: str
) -> None:
    """All three live in one byte at +10, on adjacent bits."""
    pools(others=(MusOther(MEAS_SPEC, 4, 0, meas_spec_with_flags(flags)),))
    record = read_mus_document(PATH).others.get("measSpec", 4)
    assert record is not None
    assert expected in record.fields


def test_the_barline_style_nibble_is_not_mistaken_for_a_repeat(
    pools: Callable[..., None],
) -> None:
    """The same byte's high nibble is the barline style -- 0x10 normal, 0x20
    double. Reading the byte as a whole, or masking it loosely, would turn every
    ordinary barline into a repeat."""
    pools(others=(MusOther(MEAS_SPEC, 5, 0, meas_spec_with_flags(0x10)),))
    record = read_mus_document(PATH).others.get("measSpec", 5)
    assert record is not None
    assert not {"forRepBar", "bacRepBar", "barEnding"} & set(record.fields)


def test_a_measure_spec_too_short_for_the_flags_byte_keeps_its_other_fields(
    pools: Callable[..., None],
) -> None:
    pools(others=(MusOther(MEAS_SPEC, 6, 0, meas_spec_payload(305, 0, 2, 1024)),))
    record = read_mus_document(PATH).others.get("measSpec", 6)
    assert record is not None
    assert record.fields["beats"] == "2"


def test_translates_a_backward_repeat_s_total_passes(pools: Callable[..., None]) -> None:
    pools(others=(MusOther(REPEAT_BACK, 8, 0, bytes(2) + (3).to_bytes(2, "little") + bytes(20)),))
    record = read_mus_document(PATH).others.get("repeatBack", 8)
    assert record is not None
    assert record.fields["actuate"] == "3"


def test_a_zero_total_passes_becomes_no_field_at_all(pools: Callable[..., None]) -> None:
    """Same omission convention as `measSpec.key`: a `.musx` writes nothing
    where the value is the default, and the `.mus` stores 0 there."""
    pools(others=(MusOther(REPEAT_BACK, 9, 0, bytes(24)),))
    record = read_mus_document(PATH).others.get("repeatBack", 9)
    assert record is not None
    assert "actuate" not in record.fields


def test_translates_an_ending_start_and_its_pass_number(pools: Callable[..., None]) -> None:
    pools(
        others=(
            MusOther(REPEAT_ENDING_START, 21, 0, bytes(24)),
            MusOther(REPEAT_PASS_LIST, 21, 0, (2).to_bytes(2, "little") + bytes(10)),
        )
    )
    document = read_mus_document(PATH)
    assert document.others.get("repeatEndingStart", 21) is not None
    passes = document.others.get("repeatPassList", 21)
    assert passes is not None and passes.fields["act"] == "2"


STAFF_GROUP = 1057


def staff_group_payload(
    start: int,
    end: int,
    *,
    full_id: int = 0,
    bracket: int = 3,
    barline: bool = False,
) -> bytes:
    """A 40-byte `staffGroup`, in the field order etfspec.pdf documents."""
    out = bytearray(40)
    for offset, value in ((0, start), (2, end), (4, full_id), (10, bracket)):
        out[offset : offset + 2] = value.to_bytes(2, "little")
    if barline:
        out[21] |= 0x04
    return bytes(out)


def test_translates_a_staff_group(pools: Callable[..., None]) -> None:
    pools(details=(MusDetailRecord(STAFF_GROUP, 0, 1, 0, staff_group_payload(2, 3, bracket=6)),))
    record = read_mus_document(PATH).details.get("staffGroup", 0, 1)
    assert record is not None
    assert (record.fields["startInst"], record.fields["endInst"]) == ("2", "3")
    bracket = record.fields["bracket"]
    assert isinstance(bracket, Record) and bracket.fields["id"] == "6"


def test_the_group_barline_bit_is_read(pools: Callable[..., None]) -> None:
    """0x0400 of the flag word at +20 -- the bit etfspec.pdf's worked example
    sets and glosses as "barline through all staves"."""
    pools(details=(MusDetailRecord(STAFF_GROUP, 0, 1, 0, staff_group_payload(1, 2, barline=True)),))
    record = read_mus_document(PATH).details.get("staffGroup", 0, 1)
    assert record is not None
    assert record.fields["groupBarlineStyle"] == "group"


def test_a_group_without_the_barline_bit_says_nothing(pools: Callable[..., None]) -> None:
    """The flag word carries more than this one bit, so the byte has to be
    masked rather than tested whole -- ETF's own example reads 0x0440, two bits
    set, of which only 0x0400 is the barline."""
    other_bits = bytearray(staff_group_payload(1, 2))
    other_bits[21] = 0x08
    pools(details=(MusDetailRecord(STAFF_GROUP, 0, 1, 0, bytes(other_bits)),))
    record = read_mus_document(PATH).details.get("staffGroup", 0, 1)
    assert record is not None
    assert "groupBarlineStyle" not in record.fields


def test_a_zero_name_id_becomes_no_field_at_all(pools: Callable[..., None]) -> None:
    """Same omission convention as `measSpec.key`: 0 means "no name"."""
    pools(details=(MusDetailRecord(STAFF_GROUP, 0, 1, 0, staff_group_payload(1, 2, full_id=0)),))
    record = read_mus_document(PATH).details.get("staffGroup", 0, 1)
    assert record is not None
    assert "fullID" not in record.fields

    pools(details=(MusDetailRecord(STAFF_GROUP, 0, 2, 0, staff_group_payload(1, 2, full_id=99)),))
    named = read_mus_document(PATH).details.get("staffGroup", 0, 2)
    assert named is not None
    assert named.fields["fullID"] == "99"


def test_skips_a_group_payload_too_short_for_its_fields(pools: Callable[..., None]) -> None:
    pools(details=(MusDetailRecord(STAFF_GROUP, 0, 1, 0, bytes(8)),))
    assert read_mus_document(PATH).details.get("staffGroup", 0, 1) is None


@pytest.mark.parametrize(("nibble", "expected"), [(1, "normal"), (2, "double")])
def test_the_barline_style_nibble_is_read(
    pools: Callable[..., None], nibble: int, expected: str
) -> None:
    """The high nibble of the same flags byte the repeat bits live in."""
    pools(others=(MusOther(MEAS_SPEC, 7, 0, meas_spec_with_flags(nibble << 4)),))
    record = read_mus_document(PATH).others.get("measSpec", 7)
    assert record is not None
    assert record.fields["barline"] == expected


def test_an_unknown_barline_nibble_is_not_guessed_at(pools: Callable[..., None]) -> None:
    """Nibble 3 would be the obvious reading of `final`, and it does not occur
    once in 4,427 measures across 99 corpus `.mus` documents -- so there is
    nothing to check a guess against, and a wrong one puts the wrong bar at the
    end of a piece."""
    pools(others=(MusOther(MEAS_SPEC, 8, 0, meas_spec_with_flags(3 << 4)),))
    record = read_mus_document(PATH).others.get("measSpec", 8)
    assert record is not None
    assert "barline" not in record.fields


def test_the_barline_nibble_does_not_disturb_the_repeat_bits(
    pools: Callable[..., None],
) -> None:
    """They share a byte: reading the style off the whole byte, or the flags
    off the whole byte, breaks the other."""
    pools(others=(MusOther(MEAS_SPEC, 9, 0, meas_spec_with_flags((2 << 4) | 0x08)),))
    record = read_mus_document(PATH).others.get("measSpec", 9)
    assert record is not None
    assert record.fields["barline"] == "double"
    assert "forRepBar" in record.fields


def entry_record(entnum: int, prev: int = 0, next_: int = 0) -> Record:
    """An entry carrying only the chain links `_live_entries` walks."""
    return Record(
        tag="entry",
        attrs={"entnum": str(entnum), "prev": str(prev), "next": str(next_)},
        text="",
        fields={},
    )


def gfhold_record(*frames: int) -> Record:
    return Record(
        tag="gfhold",
        attrs={"cmper1": "1", "cmper2": "1"},
        text="",
        fields={f"frame{i + 1}": str(f) for i, f in enumerate(frames) if f},
    )


def test_an_entry_no_frame_reaches_is_dropped_as_dead_pool_space() -> None:
    """A `.mus` entry pool is a live database: entries deleted in Finale stay in
    it until the file is compacted, so the frames -- not the pool -- say what the
    music is."""
    entries = (entry_record(1, next_=2), entry_record(2, prev=1), entry_record(9))
    live = adapter._live_entries(entries, {7: (1, 2, None)}, [gfhold_record(7)])
    assert [r.attrs["entnum"] for r in live] == ["1", "2"]


def test_a_dead_entry_between_two_live_ones_does_not_break_the_chain() -> None:
    """Dead slots are not always a block at one end of the pool."""
    entries = (entry_record(1, next_=3), entry_record(2), entry_record(3, prev=1))
    live = adapter._live_entries(entries, {7: (1, 3, None)}, [gfhold_record(7)])
    assert [r.attrs["entnum"] for r in live] == ["1", "3"]


def test_every_layer_of_a_gfhold_keeps_its_music() -> None:
    """Reading fewer layer slots than a gfhold names would silently discard the
    rest as dead -- the failure this pruning could otherwise hide."""
    entries = tuple(entry_record(n) for n in range(1, 5))
    frames: dict[int, tuple[int, int, int | None]] = {
        1: (1, 1, None),
        2: (2, 2, None),
        3: (3, 3, None),
        4: (4, 4, None),
    }
    live = adapter._live_entries(entries, frames, [gfhold_record(1, 2, 3, 4)])
    assert [r.attrs["entnum"] for r in live] == ["1", "2", "3", "4"]


def test_a_chain_that_never_meets_its_end_entry_stops_at_the_pool_edge() -> None:
    """A `next` of 0 ends the walk: a frame whose endEntry is unreachable must
    not spin, and must not claim the whole pool."""
    entries = (entry_record(1, next_=0), entry_record(5))
    live = adapter._live_entries(entries, {7: (1, 99, None)}, [gfhold_record(7)])
    assert [r.attrs["entnum"] for r in live] == ["1"]


def test_a_cyclic_chain_terminates() -> None:
    """Hostile input: two entries pointing at each other, and an endEntry never
    reached."""
    entries = (entry_record(1, next_=2), entry_record(2, next_=1))
    live = adapter._live_entries(entries, {7: (1, 99, None)}, [gfhold_record(7)])
    assert [r.attrs["entnum"] for r in live] == ["1", "2"]


def pass_list_payload(*passes: int) -> bytes:
    """A `repeatPassList` payload: a u16 array, zero-terminated."""
    return b"".join(p.to_bytes(2, "little") for p in passes) + bytes(12)


def test_an_ending_taken_on_two_passes_keeps_both(pools: Callable[..., None]) -> None:
    """A "1., 2." ending stores both passes.

    Reading only the first at +0 turns it into a "1." ending -- the same notes
    with a different repeat structure. The `.musx` reader already treats `act` as
    possibly-a-tuple for exactly this case; the `.mus` side did not.
    """
    pools(others=(MusOther(REPEAT_PASS_LIST, 30, 0, pass_list_payload(1, 2)),))
    record = read_mus_document(PATH).others.get("repeatPassList", 30)
    assert record is not None
    assert record.fields["act"] == ("1", "2")


def test_an_ending_taken_on_one_pass_stays_a_single_act(pools: Callable[..., None]) -> None:
    """One pass keeps the scalar shape the `.musx` reader also produces."""
    pools(others=(MusOther(REPEAT_PASS_LIST, 31, 0, pass_list_payload(1)),))
    record = read_mus_document(PATH).others.get("repeatPassList", 31)
    assert record is not None
    assert record.fields["act"] == "1"


def test_a_zero_ends_the_pass_list(pools: Callable[..., None]) -> None:
    """The array is zero-terminated, so trailing padding is not a pass."""
    pools(others=(MusOther(REPEAT_PASS_LIST, 32, 0, pass_list_payload(1, 2, 0, 7)),))
    record = read_mus_document(PATH).others.get("repeatPassList", 32)
    assert record is not None
    assert record.fields["act"] == ("1", "2")


INST_USED = 159
_SLOT = 24


def inst_used_payload(*staves: int) -> bytes:
    """An `instUsed` payload: one 24-byte slot per staff, staff number first."""
    return b"".join(s.to_bytes(2, "little") + bytes(_SLOT - 2) for s in staves)


def test_the_score_staff_list_becomes_one_inst_used_record_per_slot(
    pools: Callable[..., None],
) -> None:
    """`groups.staff_order` reads one record per slot, keyed by `inci`."""
    pools(others=(MusOther(INST_USED, 0, 0, inst_used_payload(1, 2, 3)),))
    records = read_mus_document(PATH).others.of_tag("instUsed")
    assert [r.attrs["inci"] for r in records] == ["0", "1", "2"]
    assert [r.fields["inst"] for r in records] == ["1", "2", "3"]


def test_a_staff_list_that_is_not_ascending_keeps_its_order(
    pools: Callable[..., None],
) -> None:
    """The whole point: sorting would give the same answer for every ascending
    document and the wrong one for these. Two corpus documents lay five staves
    out this way, and they are the only evidence this record could be identified
    from."""
    pools(others=(MusOther(INST_USED, 0, 0, inst_used_payload(1, 2, 5, 3, 4)),))
    document = read_mus_document(PATH)
    assert [r.fields["inst"] for r in document.others.of_tag("instUsed")] == [
        "1",
        "2",
        "5",
        "3",
        "4",
    ]
    assert staff_order(document) == (1, 2, 5, 3, 4)


def test_a_part_instrument_list_is_marked_as_a_part_variant(
    pools: Callable[..., None],
) -> None:
    """`staff_order` skips part variants; a list read as the score's would order
    the score by a part's staves."""
    pools(others=(MusOther(INST_USED, 0, 1, inst_used_payload(3, 1)),))
    records = read_mus_document(PATH).others.of_tag("instUsed")
    assert records and all("part" in r.attrs for r in records)


def test_a_staff_list_payload_that_is_not_whole_slots_is_skipped(
    pools: Callable[..., None],
) -> None:
    """Hostile input: a trailing partial slot must not read past the payload."""
    pools(others=(MusOther(INST_USED, 0, 0, inst_used_payload(1, 2)[:-3]),))
    assert [r.fields["inst"] for r in read_mus_document(PATH).others.of_tag("instUsed")] == ["1"]


def entry_pair(start: int, end: int) -> bytes:
    return start.to_bytes(4, "little") + end.to_bytes(4, "little") + bytes(4)


def start_time_row(edu: int) -> bytes:
    """A `startTime` incidence: the block that precedes the entry pair."""
    return edu.to_bytes(4, "little") + bytes(4) + bytes(2) + (2048).to_bytes(2, "little")


def test_a_frame_with_no_start_time_keeps_its_entry_pair_first() -> None:
    """One incidence: the pair is the whole record."""
    assert adapter._frame_span(entry_pair(9, 12), 1, "little") == (9, 12, None)


def test_a_frame_with_a_start_time_takes_the_pair_from_the_last_incidence() -> None:
    """Two incidences: `startTime` comes first and the entry pair follows.

    The reader used to try +0 then +12 and keep whichever named entries the pool
    held -- a fallback that could say which worked, never which was right.
    """
    payload = start_time_row(3072) + entry_pair(9, 12)
    assert adapter._frame_span(payload, 2, "little") == (9, 12, 3072)


def test_a_zero_start_time_is_not_written_out() -> None:
    """The same omit-the-default convention as `measSpec.key` and `gfhold.clefID`."""
    payload = start_time_row(0) + entry_pair(9, 12)
    assert adapter._frame_span(payload, 2, "little") == (9, 12, None)


def test_a_frame_payload_too_short_for_its_incidence_count_is_refused() -> None:
    """Hostile input: the incidence count must not index past the payload."""
    assert adapter._frame_span(entry_pair(9, 12)[:6], 1, "little") is None
    assert adapter._frame_span(entry_pair(9, 12), 2, "little") is None


def meas_spec_be(width: int, key: int, beats: int, divbeat: int, flags: int) -> bytes:
    """A big-endian `measSpec`, flags in the low byte of the u16 at +10."""
    head = b"".join(v.to_bytes(2, "big") for v in (width, key, beats, divbeat))
    return head + bytes(2) + (flags).to_bytes(2, "big") + bytes(14)


def test_the_flags_byte_follows_the_documents_byte_order() -> None:
    """It is the low byte of a u16, so it moves with the byte order.

    Reading payload[10] unconditionally takes the *high* byte in a big-endian
    file. Every one of the 37 big-endian DCL documents was reading its barline
    style and repeat flags from the wrong byte -- the corpus shows nibble {1, 2}
    at +11 there, exactly the distribution little-endian files show at +10.
    """
    fields = adapter._meas_spec(meas_spec_be(305, 0, 4, 1024, (2 << 4) | 0x08), "big")
    assert fields["barline"] == "double"
    assert "forRepBar" in fields


def test_the_flags_byte_is_unmoved_in_a_little_endian_document() -> None:
    """The other half of the same claim: the fix must not shift the 102."""
    fields = adapter._meas_spec(meas_spec_with_flags((2 << 4) | 0x08), "little")
    assert fields["barline"] == "double"
    assert "forRepBar" in fields


def test_a_2011_frame_with_a_start_time_takes_the_pair_from_the_last_incidence(
    pools: Callable[..., None],
) -> None:
    """The same shape as a 2001-2005 frame, and it was only fixed there.

    A `frameSpec` carrying a `startTime` is 24 bytes: the start time block, then
    the entry pair. Reading +0 unconditionally takes the start time as the pair,
    which is why four corpus documents raised "chain references missing entry
    3584" -- 3584 EDU being a start time, not an entry number.
    """
    payload = start_time_row(3584) + entry_pair(129, 140)
    pools(others=(MusOther(FRAME_SPEC, 7, 0, payload),))
    record = read_mus_document(PATH).others.get("frameSpec", 7)
    assert record is not None
    assert (record.fields["startEntry"], record.fields["endEntry"]) == ("129", "140")
    assert record.fields["startTime"] == "3584"


def test_a_2011_frame_without_a_start_time_is_unchanged(
    pools: Callable[..., None],
) -> None:
    """10,450 of the 10,465 corpus records are this shape; the fix must not move
    them."""
    pools(others=(MusOther(FRAME_SPEC, 8, 0, entry_pair(9, 12)),))
    record = read_mus_document(PATH).others.get("frameSpec", 8)
    assert record is not None
    assert (record.fields["startEntry"], record.fields["endEntry"]) == ("9", "12")
    assert "startTime" not in record.fields


TEXT_EXPR_DEF = 241
MEAS_EXPR_ASSIGN = 177


def text_expr_def_payload(*, text_id: int, value: int, description: bytes) -> bytes:
    payload = bytearray(36 + len(description) + 1)
    payload[0:2] = text_id.to_bytes(2, "little")
    payload[4:6] = value.to_bytes(2, "little")
    payload[36 : 36 + len(description)] = description
    return bytes(payload)


def meas_expr_assign_slot(*, expr_id: int, staff: int, flags: int = 0x02) -> bytes:
    slot = bytearray(24)
    slot[0:2] = expr_id.to_bytes(2, "little")
    slot[8:10] = staff.to_bytes(2, "little", signed=True)
    slot[11] = flags
    return bytes(slot)


def test_a_mus_expression_definition_carries_its_value_and_description(
    pools: Callable[..., None],
) -> None:
    """The description is what names a dynamic in a `.mus`: the container has no
    `^fontMus` markup and its category is not decoded."""
    pools(
        others=(
            MusOther(
                tag=TEXT_EXPR_DEF,
                cmper=4,
                part=0,
                payload=text_expr_def_payload(
                    text_id=17, value=88, description=b"forte (velocity = 88)"
                ),
            ),
        )
    )
    (record,) = [r for r in read_mus_document(PATH).others.records if r.tag == "textExprDef"]
    assert record.attrs == {"cmper": "4"}
    assert record.fields["value"] == "88"
    assert record.fields["descStr"] == "forte (velocity = 88)"
    assert record.fields["textIDKey"] == "17"
    assert "categoryID" not in record.fields, "not identified, so it must not be invented"


def test_a_definition_with_no_playback_level_omits_the_field(pools: Callable[..., None]) -> None:
    """Zero is how the record writes "no level"; the `.musx` omits the field, and
    `expressions` reads absent as None rather than as a velocity of nought."""
    pools(
        others=(
            MusOther(
                tag=TEXT_EXPR_DEF,
                cmper=11,
                part=0,
                payload=text_expr_def_payload(text_id=24, value=0, description=b"forte piano"),
            ),
        )
    )
    (record,) = [r for r in read_mus_document(PATH).others.records if r.tag == "textExprDef"]
    assert "value" not in record.fields
    assert record.fields["descStr"] == "forte piano"


def test_two_markings_in_one_measure_become_two_assignments(pools: Callable[..., None]) -> None:
    """The payload is an array of 24-byte slots. Reading only the first would
    lose the second marking in any measure that carries two."""
    pools(
        others=(
            MusOther(
                tag=MEAS_EXPR_ASSIGN,
                cmper=9,
                part=0,
                payload=meas_expr_assign_slot(expr_id=4, staff=1)
                + meas_expr_assign_slot(expr_id=7, staff=2),
            ),
        )
    )
    found = [r for r in read_mus_document(PATH).others.records if r.tag == "measExprAssign"]
    assert [(r.attrs["inci"], r.fields["textExprID"], r.fields["staffAssign"]) for r in found] == [
        ("0", "4", "1"),
        ("1", "7", "2"),
    ]


def test_a_shape_assignment_is_not_read_as_an_expression(pools: Callable[..., None]) -> None:
    """Its id names a drawn shape, so emitting it as a `textExprID` places
    whatever definition happens to share that number -- 44 spurious markings
    across the paired corpus before the flag at +11 was found."""
    pools(
        others=(
            MusOther(
                tag=MEAS_EXPR_ASSIGN,
                cmper=3,
                part=0,
                payload=meas_expr_assign_slot(expr_id=4, staff=1, flags=0x20),
            ),
        )
    )
    assert [r for r in read_mus_document(PATH).others.records if r.tag == "measExprAssign"] == []


def test_a_staff_list_assignment_keeps_its_negative_staff(pools: Callable[..., None]) -> None:
    """-1 is a sentinel, not a staff, and it must survive the read as one: the
    downstream sweep counts how many markings it costs."""
    pools(
        others=(
            MusOther(
                tag=MEAS_EXPR_ASSIGN,
                cmper=1,
                part=0,
                payload=meas_expr_assign_slot(expr_id=72, staff=-1),
            ),
        )
    )
    (record,) = [r for r in read_mus_document(PATH).others.records if r.tag == "measExprAssign"]
    assert record.fields["staffAssign"] == "-1"


def test_every_entry_keyed_detail_this_adapter_emits_is_in_the_tag_map() -> None:
    """`ENTRY_DETAIL_TAGS` is what lets the report join a detail record back to
    the raw row it was read from (`report.model`). The join is silent when it
    misses -- a reference simply stops being clickable -- so a fourth
    entry-keyed detail added here without a map entry would break the feature
    with nothing to show for it.

    Read off this module's own source rather than off a corpus document: a tag
    the adapter emits only for a document this machine does not have would
    otherwise slip through. Every `Record(...)` built with an `entnum`
    attribute must have a name the map knows.
    """
    source = Path(inspect.getsourcefile(adapter) or "").read_text(encoding="utf-8")
    emitted = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or getattr(node.func, "id", None) != "Record":
            continue
        keywords = {kw.arg: kw.value for kw in node.keywords}
        attrs = keywords.get("attrs")
        if not isinstance(attrs, ast.Dict):
            continue
        names = {k.value for k in attrs.keys if isinstance(k, ast.Constant)}
        tag = keywords.get("tag")
        if "entnum" in names and isinstance(tag, ast.Constant):
            emitted.add(tag.value)

    assert emitted == set(mus_details.ENTRY_DETAIL_TAGS)


def test_the_tag_map_names_the_raw_tags_the_adapter_reads() -> None:
    """The other half: each name maps to the numeric tag whose branch emits it."""
    assert mus_details.ENTRY_DETAIL_TAGS == {
        "articAssign": TAG_ARTIC_ASSIGN,
        "tupletDef": TAG_TUPLET_DEF,
        "lyrDataVerse": TAG_LYRIC_VERSE,
    }


def test_a_row_era_staff_reads_its_transposition_as_two_signed_six_bit_fields() -> None:
    """Words seen across 27,184 staves: 0x0042 B-flat, 0x8202 a ninth, 0x00BD A clarinet."""
    from finale_file_parser.enigma.mus_document import _row_staff_transposition

    def read(word: int) -> tuple[str | None, str | None]:
        payload = bytes(20) + word.to_bytes(2, "little") + bytes(60)
        fields = _row_staff_transposition(payload)
        record = fields.get("transposition")
        if record is None or isinstance(record, (str, tuple)):
            return (None, None)
        keysig = record.fields["keysig"]
        assert not isinstance(keysig, (str, tuple))
        adjust, interval = keysig.fields.get("adjust"), keysig.fields.get("interval")
        return (str(adjust), str(interval) if interval is not None else None)

    assert read(0x0000) == (None, None)
    assert read(0x0042) == ("2", "1")
    assert read(0x8202) == ("2", "8")
    assert read(0x00BD) == ("-3", "2")  # clarinet in A: four-bit sign-magnitude would say -5
    assert read(0x00FF) == ("-1", "3")  # French horn: four bits would say -7
    assert read(0x0E40) == ("0", "-7")  # piccolo, sounds an octave higher


def test_a_row_era_tenor_word_is_read_as_an_octave_staff() -> None:
    """0x00F9 (interval 3, alteration -7) would push a flat key out of range; it sits on tenor
    voices NotePad exports with an octave `<transpose>`, so it is read as interval -7."""
    from finale_file_parser.enigma.mus_document import _row_staff_transposition

    def fields(word: int) -> dict[str, object]:
        return dict(_row_staff_transposition(bytes(20) + word.to_bytes(2, "little") + bytes(60)))

    for word in (0x00F9, 0x20F9, 0xA0F9):  # the same fields with flag bits set
        keysig = fields(word)["transposition"].fields["keysig"].fields  # type: ignore[attr-defined]
        assert (keysig["adjust"], keysig["interval"]) == ("0", "-7"), hex(word)
    # Real words that do not satisfy 4 * alteration = interval (mod 7) are still read.
    for word in (0x0042, 0x00BD, 0x00FF, 0x0E40, 0x8202, 0x0002, 0x00C2, 0x4FFF):
        assert fields(word), hex(word)
    # ...but only an interval that agrees with the alteration may choose an octave (0x0F02 on
    # file 3865 is interval -4, alteration +2).
    keysig = fields(0x0F02)["transposition"].fields["keysig"].fields  # type: ignore[attr-defined]
    assert dict(keysig) == {"adjust": "2"}
    keysig = fields(0x0580)["transposition"].fields["keysig"].fields  # type: ignore[attr-defined]
    assert dict(keysig) == {"adjust": "0", "interval": "22"}


def _u16s(*values: int) -> bytes:
    return b"".join(value.to_bytes(2, "little") for value in values)


def test_a_composite_time_signature_is_summed_from_its_tl_and_tu_records() -> None:
    """MS +8 bit 0x40: `divbeat` numbers a `TL` record. 2 quarters + 1 eighth = 5 eighths."""
    from finale_file_parser.enigma.mus_document import _composite_time

    meas = _u16s(0, 0, 2, 31, 0x40, 0x0001) + bytes(4)
    rows = MusRows(
        others={
            ("TL", 31): MusRowRecord(tag="TL", cmper=31, payload=_u16s(1024, 1, 512, 1, 0, 0)),
            ("TU", 31): MusRowRecord(tag="TU", cmper=31, payload=_u16s(2, 0, 1, 1, 0, 1)),
        },
        byte_order="little",
    )
    assert _composite_time(rows, meas) == {
        "beats": "5",
        "divbeat": "512",
        "compositeGroups": "2:1024+1:512",
    }
    plain = _u16s(0, 0, 2, 31, 0, 0x0001) + bytes(4)
    assert _composite_time(rows, plain) == {}
    assert _composite_time(MusRows(byte_order="little"), meas) == {}  # no TL record


def test_a_composite_time_signature_without_tu_counts_beats_of_the_first_unit() -> None:
    from finale_file_parser.enigma.mus_document import _composite_time

    meas = _u16s(0, 0, 9, 12, 0x40, 0x0001) + bytes(4)
    rows = MusRows(
        others={("TL", 12): MusRowRecord(tag="TL", cmper=12, payload=_u16s(512, 1, 0, 0, 0, 0))},
        byte_order="little",
    )
    assert _composite_time(rows, meas) == {
        "beats": "9",
        "divbeat": "512",
        "compositeGroups": "9:512",
    }


def _block(
    body: str,
    *,
    size: int = 12,
    align: int = 0x28,
    x: int = 0,
    fonts: int = 1,
    literal: bool = True,
) -> adapter._PageBlock:
    return adapter._PageBlock(body=body, literal=literal, size=size, align=align, x=x, fonts=fonts)


def test_credits_are_read_only_from_labelled_lines() -> None:
    blocks = [
        _block("Text: Anna Muster Musik: Karl Fr. Beispiel", align=0x14),
        _block("Deutsch: A. Möwe Satz: B. Meier", align=0x14),
        _block("Melodie: Meister unbekannt"),
        _block("Arr. A. E."),  # a later arranger: the first one wins
        _block("Emil Muster", align=0x14),  # a bare name could be either
    ]
    assert adapter._page_credits(blocks) == {
        "lyricist": "Anna Muster",
        "composer": "Karl Fr. Beispiel",
        "arranger": "B. Meier",
    }


def test_a_credit_in_a_second_font_is_not_read() -> None:
    """A Cyrillic font read as Latin letters looks like a name: `Arr.: F Gthtgbcxbr`."""
    assert adapter._page_credits([_block("Arr.: F Gthtgbcxbr", fonts=2)]) == {}


def test_text_und_melodie_names_both_roles() -> None:
    assert adapter._page_credits([_block("Text und Melodie: E. M. Muster")]) == {
        "lyricist": "E. M. Muster",
        "composer": "E. M. Muster",
    }


def test_the_title_skips_part_names_numbers_and_right_aligned_blocks() -> None:
    blocks = [
        _block("Violine I", size=24, align=0x00),
        _block("Song", size=22),
        _block("Nr. 7", size=30, align=0x14),
        _block("V 7", size=35, align=0x00, x=2050),
    ]
    assert adapter._page_title(blocks, {"violine i"}) == "Song"


def test_the_work_number_is_a_nr_block_at_the_right_edge() -> None:
    blocks = [
        _block("Song", size=22),
        _block("Lb. 21", align=0x14),
        _block("Nr. 7", align=0x00, x=2144),
        _block("Nr. 9", align=0x14),
    ]
    assert adapter._page_work_number(blocks) == "Nr. 7"
    assert adapter._page_work_number([_block("Nr. 7")]) == ""  # centred: not the book number
    assert adapter._page_work_number([_block("Nr. 7 und 8", align=0x14)]) == ""


def test_a_title_insert_outranks_a_smaller_literal_line() -> None:
    """The biggest block is File Info's placeholder: the file has no literal title."""
    blocks = [_block("", size=24, literal=False), _block("Cello", size=22, align=0x00)]
    assert adapter._page_title(blocks, set()) == ""


def test_the_numeric_markup_size_is_four_hex_digits_each_plus_one() -> None:
    raw = "^\x86\x01\x01\x02\x01Title"  # 0x0010 = 16 points
    assert adapter._markup_size(raw.encode("latin-1").decode("cp1252"), "cp1252") == 16
    assert adapter._markup_size("^size(14)Title", "cp1252") == 14
    assert adapter._markup_size("Title", "cp1252") == 0


def _assign(expr: int, staff: int) -> Record:
    return Record(
        tag="measExprAssign",
        attrs={"cmper": "1", "inci": str(expr)},
        text="",
        fields={"textExprID": str(expr), "staffAssign": str(staff)},
    )


def _hold(staff: int, frame: bool) -> Record:
    fields = {"frame1": "1"} if frame else {}
    return Record(tag="gfhold", attrs={"cmper1": str(staff), "cmper2": "1"}, text="", fields=fields)


def _expr_rows() -> MusRows:
    def definition(expr: int, kind: int) -> MusRowRecord:
        return MusRowRecord(tag="DT", cmper=expr, payload=_u16s(0, 0, 0, 0, 0, kind << 8))

    staves = {("IS", n): MusRowRecord(tag="IS", cmper=n, payload=bytes(12)) for n in (1, 2)}
    return MusRows(
        others={
            **staves,
            ("DT", 1): definition(1, 0x10),  # tempo word
            ("DT", 2): definition(2, 0x08),  # rehearsal mark
            ("DT", 3): definition(3, 0x00),  # dynamic
            ("DT", 4): definition(4, 0x20),  # other text (rit.)
        },
        byte_order="little",
    )


def test_cp1251_text_is_recognised_inside_its_markup() -> None:
    """A title block names its font in ASCII; those letters must not outvote the text."""
    raw = "^font(Times New Roman,8192)^size(24)^efx(plain)Образец строки^end".encode("cp1251")
    latin = raw.decode("cp1252")
    assert adapter._cyrillic_if_that_reads_better(raw, latin).endswith("Образец строки^end")
    german = "^font(Times New Roman,8192)Grüße aus Köln".encode("cp1252")
    assert adapter._cyrillic_if_that_reads_better(german, german.decode("cp1252")).endswith("Köln")


def test_short_cp1251_text_whose_letters_all_look_french_is_still_cyrillic() -> None:
    raw = "^font(Times New Roman,8396) О примере -2-".encode("cp1251")
    assert adapter._cyrillic_if_that_reads_better(raw, raw.decode("cp1252")).endswith(
        "О примере -2-"
    )
    french = "^font(Times,0) Été à côté".encode("cp1252")
    assert adapter._cyrillic_if_that_reads_better(french, french.decode("cp1252")).endswith("côté")


def test_the_copyright_insert_is_an_empty_word_when_file_info_has_none() -> None:
    # `^\u2039` (0x8B) is the copyright insert; its font prefix is markup, the rest is shown
    block = adapter._PageBlock(
        body="",
        literal=False,
        size=10,
        align=0x28,
        x=0,
        fonts=1,
        raw="^\u2026\x01\x01\x01\x03^\u2039 Verlag Musterton",
    )
    assert adapter._filled(block, {})[0] == "Verlag Musterton"
    assert adapter._filled(block, {"copyright": "Mein Verlag"})[0] == "Mein Verlag Verlag Musterton"
    alone = adapter._PageBlock(
        body="", literal=False, size=10, align=0x28, x=0, fonts=1, raw="^\u2039"
    )
    assert adapter._filled(alone, {})[0] == ""


def test_cp1251_words_among_latin_words_are_cyrillic() -> None:
    from finale_file_parser.enigma.mus_document import _decode

    raw = b"nr. 111 " + "пример строки".encode("cp1251")
    assert _decode(raw, "cp1252") == "nr. 111 пример строки"
    assert _decode("Über Größe".encode("cp1252"), "cp1252") == "Über Größe"


def test_a_block_run_in_a_russian_charset_font_is_cp1251_and_the_others_keep_their_reading() -> (
    None
):
    # `^font(name,N)`: N's low byte is the character set; 0xCC reads as Windows-1251 (NotePad
    # writes `Пс. 134` for `Ïñ. 134`, and `fьr` for `für`); a charset-0 run is left alone.
    raw = (
        b"^font(Times New Roman,8396)^size(14)^efx(plain)"
        + "Пс. 134".encode("cp1251")
        + b"^font(Times New Roman,8192)^size(12)Percussion "
        + "Für".encode("cp1252")
    )
    text = adapter._decode_block(raw, "cp1252", None)
    assert "Пс. 134" in text and text.endswith("Percussion Für")
    german = b"^font(Times New Roman,8192)^size(12)" + "Für".encode("cp1252")
    assert adapter._decode_block(german, "cp1252", None).endswith("Für")
    named = b"^font(Times New Roman,8396)" + "für".encode("cp1252")
    assert adapter._decode_block(named, "cp1252", None).endswith("fьr")
