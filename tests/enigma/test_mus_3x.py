"""End-to-end tests for a Finale 3.x `.mus`, built from a synthetic file.

Nothing here is copied from a real score: every value is authored for the test, in
the layout `docs/formats/mus-3x-container.md` describes. The container is four
uncompressed pool records (kinds 1-4); the rows are ETF's 16-byte rows.
"""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

import pytest

from finale_file_parser import build_score, detect_version, to_musicxml
from finale_file_parser.enigma.document import EnigmaDocument, OthersPool, Record
from finale_file_parser.enigma.mus_document import read_mus_document
from finale_file_parser.enigma.mus_payload import read_mus_pools
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows

SLOT = 38
SETBIT = 0x80000000
NOTEBIT = 0x40000000
BEATBIT = 0x00000800
OPTIONS = 65534


def _others_row(cmper: int, tag: str, *words: int) -> bytes:
    """An `others` row: cmper, the tag stored reversed (little-endian), 6 words."""
    padded = list(words) + [0] * (6 - len(words))
    return struct.pack("<H", cmper) + tag.encode()[::-1] + struct.pack("<6h", *padded)


def _details_row(cmper1: int, cmper2: int, tag: str, *words: int) -> bytes:
    padded = list(words) + [0] * (5 - len(words))
    return struct.pack("<HH", cmper1, cmper2) + tag.encode()[::-1] + struct.pack("<5h", *padded)


def _entry(entnum: int, prev: int, nxt: int, dura: int, harm: int, alt: int = 0) -> bytes:
    """One 38-byte entry slot holding a single note."""
    tcd = (harm << 4) | (alt & 0xF)
    body = (
        struct.pack("<II", prev, nxt)
        + struct.pack("<HH", dura, 0)
        + struct.pack("<I", SETBIT | NOTEBIT | BEATBIT)
        + struct.pack("<HH", 0, 1)
        + struct.pack("<HI", tcd, SETBIT | (1 << 16))
    )
    return struct.pack("<IH", entnum, 0) + body.ljust(SLOT - 6, b"\x00")


def _file(
    *,
    text: bytes | None = None,
    banner: bytes | None = None,
    named: bool = False,
    articulated: bool = False,
    slurred: bool = False,
    dynamic_flags: int | None = None,
    ending: bool = False,
    hairpin: bool = False,
    octave_shift: int | None = None,
    spare: tuple[int, ...] = (),
    instflag: int = 0,
) -> bytes:
    """A 6/8 piece in C minor: two measures, three dotted-quarter-grouped notes."""
    others = (
        # MS: measpace, key (minor bank 1, three flats), beats 2 x divbeat 1536, flags
        _others_row(1, "MS", 300, 0x01FD, 2, 1536, 6, 16)
        + _others_row(2, "MS", 300, 0x01FD, 2, 1536, 6, 0x16 if ending else 16)
        # IS: three incidences, as in the ETF spec's worked example (clef 0 = treble)
        + _others_row(1, "IS", 0, 0, 0, 0, 0, 0)
        + _others_row(1, "IS", 0, 0, 5, 0, 0, instflag)
        + _others_row(1, "IS", -772, -772, -4, 5 if named else 0, 0, 0)
        # FR: startEntry, endEntry as u32 pairs
        + _others_row(1, "FR", 1, 0, 2, 0, 0, 0)
        + _others_row(2, "FR", 3, 0, 3, 0, 0, 0)
        # frames no hold names: frame 3 + k is the one entry 4 + k
        + b"".join(_others_row(3 + k, "FR", 4 + k, 0, 4 + k, 0, 0, 0) for k in range(len(spare)))
    )
    if named:
        # TX(5): text block 5 shows ^block(7), as in the ETF spec's `^TX(1) 1 0 0 0 100 0`.
        others += _others_row(5, "TX", 7, 0, 0, 0, 100, 0)
    if articulated:
        # IX(1): articulation definition 1 is character 62 ('>', an accent): 4 incidences.
        others += _others_row(1, "IX", 62, 6144, 0, 0, 0, 536) + b"".join(
            _others_row(1, "IX", 62, 6144, 0, -4, 16, 97) for _ in range(3)
        )
    if slurred:
        # Sx(507): a smart shape of type 15 (a slur) from entry 1 to entry 2, over 8 incidences.
        words = [0] * 48
        words[0], words[5], words[20] = 15, 1, 2
        words[3], words[4], words[18], words[19] = 1, 1, 1, 1
        others += b"".join(_others_row(507, "Sx", *words[i : i + 6]) for i in range(0, 48, 6))
        # A stale shape no entry points at must not become a slur.
        stale = [0] * 48
        stale[0], stale[5], stale[20] = 15, 2, 3
        stale[3], stale[4], stale[18], stale[19] = 1, 1, 1, 2
        others += b"".join(_others_row(508, "Sx", *stale[i : i + 6]) for i in range(0, 48, 6))
    if hairpin:
        # Sx(600): a crescendo (type 3) on staff 1 from measure 1 at 0 EDU to measure 2 at 1600
        # EDU. Words 3/4/5 and 18/19/20 hold each end's staff, measure and position (u32).
        words = [0] * 48
        words[0], words[3], words[4] = 3, 1, 1
        words[18], words[19], words[20] = 1, 2, 1600
        others += b"".join(_others_row(600, "Sx", *words[i : i + 6]) for i in range(0, 48, 6))
    if octave_shift is not None:
        # Sx(601): an 8va (type 5) or 8vb (type 4) line on staff 1 from measure 1 at 0 EDU to
        # measure 1 at 1000 EDU, laid out like the hairpin above.
        words = [0] * 48
        words[0], words[3], words[4] = octave_shift, 1, 1
        words[18], words[19], words[20] = 1, 1, 1000
        others += b"".join(_others_row(601, "Sx", *words[i : i + 6]) for i in range(0, 48, 6))
    if dynamic_flags is not None:
        # DT(1): a text expression whose first incidence carries the playback velocity (word 2)
        # and whose second starts with its glyph: 'p'. DY(1): measure 1 assigns it.
        others += _others_row(1, "DT", 0x1800, 0, 49, 0, 0, 2) + _others_row(1, "DT", 0x70)
        others += _others_row(1, "DY", 1, 0, -150, 0, 0, dynamic_flags)
    if ending:
        # Measure 2: an ending bracket starts, is taken on pass 1, and a backward repeat (2
        # passes) closes it: the shape of `ES`/`EE`/`BR` rows and the 0x16 measure flag.
        others += _others_row(2, "ES", 0, 0, 24, 0, 0, 1024)
        others += _others_row(2, "EE", 1) + _others_row(2, "BR", 0, 2)
    details = (
        # 3.x GF: [frame1, clefID, ...] in a single incidence
        _details_row(1, 1, "GF", 1)
        + _details_row(1, 2, "GF", 2)
        # lyrics: verse 1, syllable n on entry n (entry key = two words, high first)
        + _details_row(0, 1, "ve", 1, 1)
        + _details_row(0, 2, "ve", 1, 2)
        + _details_row(0, 3, "ve", 1, 3)
    )
    if slurred:
        details += _details_row(0, 1, "Ex", 507) + _details_row(0, 2, "Ex", 507)
    if articulated:
        # IM(0,1): entry 1 stores the same assignment twice, as real files do.
        details += _details_row(0, 1, "IM", 1, 2, 0, 0, 0) + _details_row(0, 1, "IM", 1, 6, 0, 0, 0)
    entries = _entry(1, 0, 2, 1536, 4) + _entry(2, 1, 3, 1536, 2) + _entry(3, 2, 0, 3072, 0)
    entries += b"".join(_entry(4 + k, 0, 0, length, 4) for k, length in enumerate(spare))
    if named:
        text = (
            "^block(7)^font(Times)^size(12)Fl\xf6te\r\nzwei^end"
            "^text^lyrics^verse(1)Gr\xfc-\xdfe Gott\r\n"
        ).encode("latin-1")
    if text is None:
        # No `^end`: Finale 97 added it; a 3.x pool has none.
        text = "^text^lyrics^verse(1)Grü-ße Gott\r\n".encode("cp1252")
    header = bytearray(b"\x00" * 0x200)
    header[0:18] = b"ENIGMA BINARY FILE"
    banner = banner or b"Finale(R) 3.5 Copyright (c) 1995 Coda Music Technology"
    header[0x20 : 0x20 + len(banner)] = banner
    header[0x66:0x69] = bytes([95, 1, 1])
    header[0x70:0x74] = b"FIN\x00"
    header[0x74:0x78] = b"WIN\x00"
    out = bytes(header)
    for kind, pool in enumerate((others, details, entries, text), start=1):
        out += struct.pack("<HI", kind, 6 + len(pool)) + pool
    return out


@pytest.fixture
def mus(tmp_path: Path) -> Path:
    path = tmp_path / "piece.mus"
    path.write_bytes(_file())
    return path


def test_the_version_is_reported_as_a_numbered_release(mus: Path) -> None:
    assert detect_version(mus).label == "Finale 3.5"


def test_the_pools_are_found_without_decompression(mus: Path) -> None:
    sizes = {pool.kind: len(pool.data) for pool in read_mus_pools(mus)}
    assert sizes[15] == 16 * 7  # others rows
    assert sizes[17] == SLOT * 3  # entries


def test_a_3x_gf_names_its_frame_at_offset_zero(mus: Path) -> None:
    document = read_mus_document(mus)
    first = document.details.get("gfhold", 1, 1)
    second = document.details.get("gfhold", 1, 2)
    assert first is not None and second is not None
    assert first.fields["frame1"] == "1"
    assert second.fields["frame1"] == "2"


def test_lyrics_are_assigned_per_entry_and_decoded_as_cp1252(mus: Path) -> None:
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(mus))))
    syllables = [
        (n.findtext("lyric/syllabic"), n.findtext("lyric/text")) for n in root.iter("note")
    ]
    assert syllables == [("begin", "Grü"), ("end", "ße"), ("single", "Gott")]


def test_the_piece_converts_with_its_key_time_clef_and_pitches(mus: Path) -> None:
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(mus))))
    attributes = root.find("part/measure/attributes")
    assert attributes is not None
    assert attributes.findtext("key/fifths") == "-3"
    assert attributes.findtext("key/mode") == "minor"
    assert attributes.findtext("time/beats") == "6"
    assert attributes.findtext("time/beat-type") == "8"
    assert attributes.findtext("clef/sign") == "G"
    # harmLev 4, 2, 0 from the C-minor tonic at middle C: G4, Eb4, C4
    pitches = [
        (p.findtext("step"), p.findtext("alter"), p.findtext("octave")) for p in root.iter("pitch")
    ]
    assert pitches == [("G", None, "4"), ("E", "-1", "4"), ("C", None, "4")]
    assert len(root.findall("part/measure")) == 2


def test_a_text_pool_with_no_lyrics_still_converts(tmp_path: Path) -> None:
    path = tmp_path / "plain.mus"
    path.write_bytes(_file(text=b"^text"))
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(path))))
    assert root.find(".//lyric") is None


def _hidden(entnum: int, prev: int, nxt: int, dura: int) -> bytes:
    """A hidden entry slot: IGNOREBIT set, so its `dura` may be anything."""
    slot = bytearray(_entry(entnum, prev, nxt, dura, 4))
    slot[18:22] = struct.pack("<I", SETBIT | NOTEBIT | 0x8000)
    return bytes(slot)


def test_a_hidden_entry_with_no_note_value_is_kept_and_moves_the_cursor(tmp_path: Path) -> None:
    """Finale keeps invisible entries with any duration (here 230 EDU): trills and spacers."""
    data = bytearray(_file())
    # Replace the entry pool: entries 1, 2 (hidden, dura 230), 3 -- frame 1 spans 1..3.
    pool = _entry(1, 0, 2, 1536, 4) + _hidden(2, 1, 3, 230) + _entry(3, 2, 0, 1536, 2)
    start = 0x200
    records = []
    while start < len(data):
        kind, length = struct.unpack_from("<HI", data, start)
        records.append((kind, bytes(data[start + 6 : start + length])))
        start += length
    rebuilt = bytes(data[:0x200])
    for kind, body in records:
        if kind == 3:
            body = pool
        elif kind == 1:
            body = body.replace(
                _others_row(1, "FR", 1, 0, 2, 0, 0, 0), _others_row(1, "FR", 1, 0, 3, 0, 0, 0)
            )
            body = body.replace(
                _others_row(2, "FR", 3, 0, 3, 0, 0, 0), _others_row(2, "FR", 3, 0, 3, 0, 0, 0)
            )
        rebuilt += struct.pack("<HI", kind, 6 + len(body)) + body
    path = tmp_path / "hidden.mus"
    path.write_bytes(rebuilt)
    document = read_mus_document(path)
    numbers = [r.attrs["entnum"] for r in document.entries.records]
    assert "2" in numbers
    events = build_score(document).parts[0].measures[0].voices[0].events
    assert (events[1].hidden, events[1].written_duration) == (True, Fraction(230, 4096))


def test_a_staff_name_follows_staff_spec_to_text_block_to_block_text(tmp_path: Path) -> None:
    """IS fullName -> TX row -> `^block(N)` in the text pool, two lines read as one."""
    path = tmp_path / "named.mus"
    path.write_bytes(_file(named=True))
    score = build_score(read_mus_document(path))
    assert [part.name for part in score.parts] == ["Flöte zwei"]


def test_an_unnamed_staff_keeps_its_positional_label(mus: Path) -> None:
    score = build_score(read_mus_document(mus))
    assert [part.name for part in score.parts] == ["Staff 1"]


def test_a_duplicated_articulation_assignment_prints_once(tmp_path: Path) -> None:
    path = tmp_path / "accent.mus"
    path.write_bytes(_file(articulated=True))
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(path))))
    first = next(root.iter("note"))
    marks = first.find("notations/articulations")
    assert marks is not None
    assert [child.tag for child in marks] == ["accent"]
    assert len(list(root.iter("accent"))) == 1


def test_a_smart_shape_an_entry_points_at_is_a_slur_and_a_stale_one_is_not(tmp_path: Path) -> None:
    path = tmp_path / "slur.mus"
    path.write_bytes(_file(slurred=True))
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(path))))
    marks = [
        [(s.get("type"), s.get("number")) for s in note.findall("notations/slur")]
        for note in root.iter("note")
    ]
    assert marks == [[("start", "1")], [("stop", "1")], []]


def _dynamics(path: Path) -> list[str]:
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(path))))
    return [child.tag for d in root.iter("dynamics") for child in d]


def test_a_score_expression_with_staff_zero_goes_on_every_staff(tmp_path: Path) -> None:
    """The glyph is the text itself (`p`): the first byte after the `DT` velocity row."""
    path = tmp_path / "dyn.mus"
    path.write_bytes(_file(dynamic_flags=0x0800))
    assert _dynamics(path) == ["p"]


def test_a_score_expression_names_its_staff_in_the_flag_low_byte(tmp_path: Path) -> None:
    on = tmp_path / "on.mus"
    on.write_bytes(_file(dynamic_flags=0x1801))
    off = tmp_path / "off.mus"
    off.write_bytes(_file(dynamic_flags=0x1803))  # staff 3 holds no music here
    assert _dynamics(on) == ["p"]
    assert _dynamics(off) == []


def test_a_shape_assignment_is_not_a_text_expression(tmp_path: Path) -> None:
    path = tmp_path / "shape.mus"
    path.write_bytes(_file(dynamic_flags=0x2800))  # bit 0x20 of the high byte: a shape
    assert _dynamics(path) == []


def test_an_ending_bracket_and_its_repeat_come_from_es_ee_br_rows(tmp_path: Path) -> None:
    path = tmp_path / "ending.mus"
    path.write_bytes(_file(ending=True))
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(path))))
    second = root.findall("part/measure")[1]
    endings = [
        (b.get("location"), e.get("type"), e.get("number"))
        for b in second.findall("barline")
        for e in b.findall("ending")
    ]
    assert ("left", "start", "1") in endings
    assert any(kind in ("stop", "discontinue") for _where, kind, _n in endings)
    assert [r.get("direction") for r in second.iter("repeat")] == ["backward"]


def _gf(measure: int, frame: int) -> bytes:
    return _details_row(1, measure, "GF", frame)


def _notes(path: Path) -> int:
    score = build_score(read_mus_document(path))
    return sum(
        1
        for part in score.parts
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        if event.pitches
    )


def test_holds_that_name_no_frame_take_the_frames_in_measure_order(tmp_path: Path) -> None:
    """Some 3.x files store frame 0 in every hold: frame k then belongs to the k-th measure."""
    data = _file().replace(_gf(1, 1), _gf(1, 0)).replace(_gf(2, 2), _gf(2, 0))
    path = tmp_path / "unnamed.mus"
    path.write_bytes(data)
    assert _notes(path) == 3


def test_a_frame_chain_broken_by_one_zeroed_next_is_mended_from_prev(tmp_path: Path) -> None:
    """Entry 1's `next` is 0, but entry 2 still names entry 1 in `prev`."""
    data = _file().replace(_entry(1, 0, 2, 1536, 4), _entry(1, 0, 0, 1536, 4))
    path = tmp_path / "broken.mus"
    path.write_bytes(data)
    assert _notes(path) == 3


def test_a_hold_naming_a_frame_with_no_fr_row_is_dropped_not_fatal(tmp_path: Path) -> None:
    data = _file().replace(_gf(2, 2), _gf(2, 9))
    path = tmp_path / "missing.mus"
    path.write_bytes(data)
    assert _notes(path) == 2  # measure 2's frame is gone; measure 1 is intact


def test_stray_bytes_before_the_first_pool_record_are_skipped(tmp_path: Path) -> None:
    data = _file()
    path = tmp_path / "stray.mus"
    path.write_bytes(data[:0x200] + b"ttarre,Mandoline / Schwer. Grad." + data[0x200:])
    assert [pool.data for pool in read_mus_pools(path)] == [
        pool.data for pool in read_mus_pools(_write(tmp_path / "plain.mus", data))
    ]


def test_stray_bytes_with_no_pool_chain_after_them_are_still_refused(tmp_path: Path) -> None:
    from finale_file_parser.enigma.models import CorruptScoreError

    path = tmp_path / "junk.mus"
    path.write_bytes(_file()[:0x200] + bytes(range(256)) * 3)
    with pytest.raises(CorruptScoreError):
        read_mus_pools(path)


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_a_frame_may_begin_on_the_entry_its_neighbour_ends_on() -> None:
    from finale_file_parser.enigma.document import Record
    from finale_file_parser.enigma.mus_document import _live_entries

    def entry(n: int, prev: int, nxt: int) -> Record:
        return Record(
            tag="entry",
            attrs={"entnum": str(n), "prev": str(prev), "next": str(nxt)},
            text="",
            fields={},
        )

    entries = (entry(1, 0, 2), entry(2, 1, 3), entry(3, 2, 0))
    frames: dict[int, tuple[int, int, int | None]] = {1: (1, 2, None), 2: (2, 3, None)}
    holds = [
        Record(tag="gfhold", attrs={}, text="", fields={"frame1": "1"}),
        Record(tag="gfhold", attrs={}, text="", fields={"frame1": "2"}),
    ]
    assert [r.attrs["entnum"] for r in _live_entries(entries, frames, holds)] == ["1", "2", "3"]


def test_a_crescendo_smart_shape_becomes_a_wedge_on_its_staff(tmp_path: Path) -> None:
    path = tmp_path / "hairpin.mus"
    path.write_bytes(_file(hairpin=True))
    measures = build_score(read_mus_document(path)).parts[0].measures
    assert [(w.kind, w.number) for w in measures[0].wedges] == [("crescendo", 1)]
    assert [(w.kind, w.number) for w in measures[1].wedges] == [("stop", 1)]
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(path))))
    assert [w.get("type") for w in root.iter("wedge")] == ["crescendo", "stop"]


def _first_octaves(path: Path) -> list[int]:
    measure = build_score(read_mus_document(path)).parts[0].measures[0]
    return [p.octave for v in measure.voices for e in v.events for p in e.pitches]


def test_an_8va_shape_raises_the_notes_under_it_and_writes_the_line(tmp_path: Path) -> None:
    plain, shifted = tmp_path / "plain.mus", tmp_path / "shift.mus"
    plain.write_bytes(_file())
    shifted.write_bytes(_file(octave_shift=5))
    base = _first_octaves(plain)
    # Notes start at 0 and 1536 EDU and the line ends at 1000: only the first is under it.
    assert _first_octaves(shifted) == [base[0] + 1, base[1]]
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(shifted))))
    marks = [(o.get("type"), o.get("size")) for o in root.iter("octave-shift")]
    assert marks == [("down", "8"), ("stop", "8")]


def test_a_repeated_8va_shape_shifts_once(tmp_path: Path) -> None:
    from finale_file_parser.enigma.octave_shifts import octave_shift_spans

    path = tmp_path / "shift.mus"
    path.write_bytes(_file(octave_shift=5))
    document = read_mus_document(path)
    (record,) = document.others.of_tag("octaveShift")
    copy = Record(tag=record.tag, attrs={"cmper": "602"}, text="", fields=record.fields)
    twice = EnigmaDocument(
        version=document.version,
        header=document.header,
        mappings=document.mappings,
        options=document.options,
        others=OthersPool(records=(record, copy)),
        details=document.details,
        entries=document.entries,
        texts=document.texts,
    )
    assert octave_shift_spans(twice) == octave_shift_spans(document)


def test_an_8vb_shape_lowers_the_notes_under_it(tmp_path: Path) -> None:
    plain, shifted = tmp_path / "plain.mus", tmp_path / "shift.mus"
    plain.write_bytes(_file())
    shifted.write_bytes(_file(octave_shift=4))
    base = _first_octaves(plain)
    assert _first_octaves(shifted) == [base[0] - 1, base[1]]
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(shifted))))
    assert [o.get("type") for o in root.iter("octave-shift")] == ["up", "stop"]


def test_a_slur_shape_with_no_attachment_is_not_a_wedge(tmp_path: Path) -> None:
    path = tmp_path / "plain.mus"
    path.write_bytes(_file(slurred=True))
    measures = build_score(read_mus_document(path)).parts[0].measures
    assert all(not m.wedges for m in measures)


def test_a_frameless_hold_takes_the_frame_of_its_measure_number(tmp_path: Path) -> None:
    """Measure 1 names frame 1; measure 2's hold carries 0 while frame 2 fills measure 2."""
    path = _write(tmp_path / "half.mus", _file().replace(_gf(2, 2), _gf(2, 0)))
    assert _notes(path) == 3


def test_a_frameless_hold_keeps_no_frame_whose_length_differs(tmp_path: Path) -> None:
    data = (
        _file()
        .replace(_gf(2, 2), _gf(2, 0))
        .replace(_entry(3, 2, 0, 3072, 0), _entry(3, 2, 0, 1536, 0))
    )
    assert _notes(_write(tmp_path / "short.mus", data)) == 2


def test_a_chosen_font_reading_overrides_the_heuristic(tmp_path: Path) -> None:
    """A verse in an unknown font is read as stored, unless the user says it is keyboard-mapped."""
    from finale_file_parser.enigma.mus_document import text_font_uses
    from finale_file_parser.enigma.text_fonts import font_readings

    text = b"^text^lyrics^verse(1)^font(Unknown,0)ytn ytn ytn\r\n"
    path = _write(tmp_path / "font.mus", _file(text=text))

    def first_lyric() -> str:
        score = build_score(read_mus_document(path))
        return next(
            lyric.text
            for measure in score.parts[0].measures
            for voice in measure.voices
            for event in voice.events
            for lyric in event.lyrics
        )

    assert first_lyric() == "ytn"
    with font_readings({"Unknown": "keyboard"}):
        assert first_lyric() == "нет"
    [use] = text_font_uses(path)
    assert (use.font, use.default) == ("Unknown", "latin")
    assert use.previews["keyboard"] == "нет нет нет"


def _gfw(measure: int, frame: int, number: int) -> bytes:
    """A 3.x hold with a creation number in word 3 (byte 6)."""
    return _details_row(1, measure, "GF", frame, 0, 0, number)


def _out_of_order(*, number: int = 5) -> bytes:
    """Measure 1 names frame 2; measure 2 names none, and its own number 2 is taken."""
    return _file().replace(_gf(1, 1), _gfw(1, 2, 6)).replace(_gf(2, 2), _gfw(2, 0, number))


def test_a_frameless_hold_created_just_before_an_anchor_takes_the_frame_below_it(
    tmp_path: Path,
) -> None:
    """Created first, measure 2's hold owns the frame just below the anchor's: frame 1."""
    assert _notes(_write(tmp_path / "order.mus", _out_of_order())) == 3


def test_creation_order_needs_a_word_3(tmp_path: Path) -> None:
    assert _notes(_write(tmp_path / "none.mus", _out_of_order(number=0))) == 1


def test_creation_order_keeps_no_frame_whose_length_differs(tmp_path: Path) -> None:
    data = _out_of_order().replace(_entry(2, 1, 3, 1536, 2), _entry(2, 1, 3, 256, 2))
    assert _notes(_write(tmp_path / "short.mus", data)) == 1


def test_creation_order_takes_a_last_measure_cut_short_by_a_quarter(tmp_path: Path) -> None:
    """Measure 2 is the piece's last: a frame of three quarters of it still fills it."""
    data = _out_of_order().replace(_entry(2, 1, 3, 1536, 2), _entry(2, 1, 3, 768, 2))
    assert _notes(_write(tmp_path / "ending.mus", data)) == 3


def test_flags_6_of_a_hold_hide_its_first_layer(tmp_path: Path) -> None:
    """The notes stay in the score and play; those of the other measure are drawn."""

    def drawn(flags: int) -> list[list[bool]]:
        data = _file().replace(_gf(1, 1), _details_row(1, 1, "GF", 1, 0, 0, 0, flags))
        score = build_score(read_mus_document(_write(tmp_path / f"{flags}.mus", data)))
        return [
            [not e.hidden for v in m.voices for e in v.events if e.pitches]
            for m in score.parts[0].measures
        ]

    shown = drawn(0x0200)
    assert all(shown[0]) and shown[0]
    hidden = drawn(0x0206)
    assert len(hidden[0]) == len(shown[0]) and not any(hidden[0])
    assert hidden[1:] == shown[1:]


def test_a_3x_file_selects_alto_and_octave_bass_clefs_by_index(mus: Path) -> None:
    from finale_file_parser.enigma.clef import ClefSign, clef_definitions

    table = clef_definitions(read_mus_document(mus))
    assert table[1].sign is ClefSign.C
    assert (table[6].sign, table[6].octave_change) == (ClefSign.F, -1)


def _layered(frames: int, *, length: int = 3072) -> bytes:
    """`_file()` plus `frames` frames no hold names, each one entry of `length` EDU."""
    return _file(spare=(length,) * frames)


def test_frames_no_hold_names_become_the_later_layers_when_there_is_one_per_hold(
    tmp_path: Path,
) -> None:
    """Two holds, two unnamed frames that fill their measures: layer 2 of each (3 + 2 notes)."""
    assert _notes(_write(tmp_path / "layers.mus", _layered(2))) == 5


def test_a_few_unnamed_frames_are_not_taken_as_later_layers(tmp_path: Path) -> None:
    assert _notes(_write(tmp_path / "stale.mus", _layered(1))) == 3
    assert _notes(_write(tmp_path / "many.mus", _layered(3))) == 3


def test_an_unnamed_frame_of_the_wrong_length_is_not_a_later_layer(tmp_path: Path) -> None:
    assert _notes(_write(tmp_path / "short.mus", _layered(2, length=768))) == 3


def test_an_unnamed_frame_half_as_long_as_the_measure_is_a_layer_that_stops_early(
    tmp_path: Path,
) -> None:
    """Frames of 1536 and 3072 EDU for two measures of 3072: the first is a short layer 2."""
    path = _write(tmp_path / "early.mus", _file(spare=(1536, 3072)))
    assert _notes(path) == 5


def test_a_short_frame_does_not_stop_the_later_layers_after_it(tmp_path: Path) -> None:
    """A frame of a quarter of the measure fits no hold; the one after it still takes measure 2."""
    path = _write(tmp_path / "stale.mus", _file(spare=(768, 3072)))
    assert _notes(path) == 4


def _first_pitch_and_key(path: Path) -> tuple[list[str], str]:
    root = ET.fromstring(to_musicxml(build_score(read_mus_document(path))))
    pitches = [(p.findtext("step") or "") + (p.findtext("alter") or "") for p in root.iter("pitch")]
    return pitches, root.findtext(".//key/fifths") or ""


def test_a_staff_flagged_no_key_reads_its_notes_against_c(tmp_path: Path) -> None:
    """`instflag` bit 0 (file 4499): the key word is stored but the notes count from C."""
    keyed = _first_pitch_and_key(_write(tmp_path / "keyed.mus", _file()))
    unkeyed = _first_pitch_and_key(_write(tmp_path / "unkeyed.mus", _file(instflag=1)))
    assert keyed[1] == "-3"
    assert unkeyed[1] == "0"
    assert keyed[0] != unkeyed[0]


def _hold(staff: int, measure: int, frame: int = 0) -> Record:
    fields = {"frame1": str(frame)} if frame else {}
    return Record(
        tag="gfhold", attrs={"cmper1": str(staff), "cmper2": str(measure)}, text="", fields=fields
    )


def _layout_rows(staves: int, measures: int, unnamed: int) -> tuple[MusRows, list[Record]]:
    """A score entered measure by measure: frame = (measure - 1) * staves + staff.

    The holds of staff `unnamed` carry word 0 = 0, the others name their frame.
    """
    others = {
        ("MS", m): MusRowRecord("MS", m, payload=struct.pack("<6H", 300, 0, 2, 1536, 6, 16))
        for m in range(1, measures + 1)
    }
    details = {}
    holds = []
    for m in range(1, measures + 1):
        for staff in range(1, staves + 1):
            frame = (m - 1) * staves + staff
            word = 0 if staff == unnamed else frame
            details[("GF", staff, m)] = MusRowRecord(
                "GF", staff, m, payload=struct.pack("<5H", word, 0, 0, 0, 0)
            )
            holds.append(_hold(staff, m, word))
    return MusRows(others=others, details=details), holds


def _layout_frames(count: int) -> tuple[dict[int, tuple[int, int, int | None]], tuple[Record, ...]]:
    frames: dict[int, tuple[int, int, int | None]] = {f: (f, f, None) for f in range(1, count + 1)}
    entries = tuple(
        Record(tag="entry", attrs={"entnum": str(f), "next": "0"}, text="", fields={"dura": "3072"})
        for f in range(1, count + 1)
    )
    return frames, entries


def test_a_hold_with_no_frame_takes_the_free_frame_between_its_neighbours() -> None:
    from finale_file_parser.enigma.mus_document import _holds_by_layout_order

    rows, holds = _layout_rows(staves=3, measures=10, unnamed=2)
    frames, entries = _layout_frames(30)
    out = _holds_by_layout_order(rows, holds, frames, entries)
    got = {
        (r.attrs["cmper1"], r.attrs["cmper2"]): r.fields.get("frame1")
        for r in out
        if r.attrs["cmper1"] == "2"
    }
    assert got == {("2", str(m)): str(3 * (m - 1) + 2) for m in range(1, 11)}


def test_a_hold_with_no_frame_and_no_free_frame_between_stays_empty() -> None:
    from finale_file_parser.enigma.mus_document import _holds_by_layout_order

    rows, holds = _layout_rows(staves=3, measures=10, unnamed=2)
    frames, entries = _layout_frames(30)
    del frames[8]  # measure 3, staff 2: nothing to take
    out = _holds_by_layout_order(rows, holds, frames, entries)
    assert (
        next(r for r in out if r.attrs["cmper1"] == "2" and r.attrs["cmper2"] == "3").fields.get(
            "frame1"
        )
        is None
    )


def test_a_hold_after_an_off_line_frame_continues_into_the_free_frames_after_it() -> None:
    from finale_file_parser.enigma.mus_document import _holds_by_layout_order

    rows, holds = _layout_rows(staves=3, measures=10, unnamed=0)
    frames, entries = _layout_frames(34)
    # Staff 1, measure 5 names frame 31, off the line; measures 6-8 name none, and 32-34 are free.
    rows.details[("GF", 1, 5)] = MusRowRecord(
        "GF", 1, 5, payload=struct.pack("<5H", 31, 0, 0, 0, 0)
    )
    for m in (6, 7, 8):
        rows.details[("GF", 1, m)] = MusRowRecord(
            "GF", 1, m, payload=struct.pack("<5H", 0, 0, 0, 0, 0)
        )
    holds = [
        _hold(1, 5, 31) if (r.attrs["cmper1"], r.attrs["cmper2"]) == ("1", "5") else r
        for r in holds
        if not (r.attrs["cmper1"] == "1" and r.attrs["cmper2"] in ("6", "7", "8"))
    ] + [_hold(1, m) for m in (6, 7, 8)]
    out = _holds_by_layout_order(rows, holds, frames, entries)
    got = {int(r.attrs["cmper2"]): r.fields.get("frame1") for r in out if r.attrs["cmper1"] == "1"}
    assert [got[m] for m in (5, 6, 7, 8)] == ["31", "32", "33", "34"]


def test_the_longest_rising_run_leaves_out_copies_made_later() -> None:
    from finale_file_parser.enigma.mus_document import _increasing_run

    values = [1, 2, 3, 40, 4, 5, 41, 6]
    assert [values[i] for i in _increasing_run(values)] == [1, 2, 3, 4, 5, 6]
    assert _increasing_run([]) == []


def test_staves_are_left_out_of_the_later_layers_when_the_others_fill_every_free_frame() -> None:
    from finale_file_parser.enigma.mus_document import _staves_filling

    holds = [_hold(staff, m, 1) for staff, count in ((1, 4), (2, 5), (3, 2)) for m in range(count)]
    assert {r.attrs["cmper1"] for r in _staves_filling(holds, 9)} == {"1", "2"}
    assert len(_staves_filling(holds, 11)) == 11  # every staff already
    even = [_hold(staff, m, 1) for staff in (1, 2, 3) for m in range(3)]
    assert len(_staves_filling(even, 6)) == 9  # any two would do: a tie leaves every staff in


def test_a_positioned_rest_is_a_rest_in_the_document() -> None:
    from finale_file_parser.enigma.mus_document import _positioned_rests_as_rests

    note = Record(tag="note", attrs={}, text="", fields={"harmLev": "-4", "harmAlt": "0"})
    positioned = Record(
        tag="entry",
        attrs={"entnum": "1", "prev": "0", "next": "2"},
        text="",
        fields={"dura": "1024", "numNotes": "1", "positionedRest": "", "note": note},
    )
    plain = Record(
        tag="entry",
        attrs={"entnum": "2", "prev": "1", "next": "0"},
        text="",
        fields={"dura": "1024", "numNotes": "1", "note": note},
    )
    first, second = _positioned_rests_as_rests((positioned, plain))
    assert first.fields == {"dura": "1024", "numNotes": "0"}
    assert second is plain


def _chained(
    lengths: dict[int, int], links: dict[int, int]
) -> tuple[dict[int, tuple[int, int, int | None]], dict[int, Record]]:
    """One entry per frame (entry number = frame number), `links` frame -> next frame."""
    frames: dict[int, tuple[int, int, int | None]] = {f: (f, f, None) for f in lengths}
    entries = {
        f: Record(
            tag="entry",
            attrs={"entnum": str(f), "next": str(links.get(f, 0))},
            text="",
            fields={"dura": str(length)},
        )
        for f, length in lengths.items()
    }
    return frames, entries


def test_frames_form_chains_by_the_next_link_of_their_last_entry() -> None:
    from finale_file_parser.enigma.mus_document import _frame_chains

    frames, entries = _chained({f: 3072 for f in range(1, 8)}, {1: 2, 2: 3, 5: 7, 7: 6})
    assert _frame_chains(frames, entries) == [[1, 2, 3], [4], [5, 7, 6]]


def _marked_rows(numbers: dict[tuple[int, int], int]) -> MusRows:
    rows, _ = _layout_rows(staves=1, measures=4, unnamed=0)
    for (staff, measure), number in numbers.items():
        rows.details[("GF", staff, measure)] = MusRowRecord(
            "GF", staff, measure, payload=struct.pack("<5H", measure, 0, 0, number, 0x0200)
        )
    return rows


def test_later_layers_follow_the_chain_of_free_frames_through_the_marked_holds() -> None:
    """Layer 1 is frames 1-4; layer 2 is 5-8 but linked 5, 7, 6, 8: measure 2 has 7."""
    from finale_file_parser.enigma.mus_document import _layers_by_marks

    rows = _marked_rows({(1, m): m for m in range(1, 5)})
    holds = [_hold(1, m, m) for m in range(1, 5)]
    frames, entries = _chained({f: 3072 for f in range(1, 9)}, {1: 2, 2: 3, 3: 4, 5: 7, 7: 6, 6: 8})
    given, sound = _layers_by_marks(holds, [5, 6, 7, 8], frames, entries, rows)
    assert sound
    assert {key: extra["frame2"] for key, extra in given.items()} == {
        (1, 1): "5",
        (1, 2): "7",
        (1, 3): "6",
        (1, 4): "8",
    }


def test_a_hold_with_no_number_has_no_later_layer() -> None:
    """Two staves of two measures, only staff 1's holds numbered: the two free frames are its."""
    from finale_file_parser.enigma.mus_document import _layers_by_marks

    rows, _ = _layout_rows(staves=2, measures=2, unnamed=0)
    for m in (1, 2):
        rows.details[("GF", 1, m)] = MusRowRecord(
            "GF", 1, m, payload=struct.pack("<5H", 2 * m - 1, 0, 0, m, 0x0200)
        )
    holds = [_hold(1, 1, 1), _hold(1, 2, 3)]
    frames, entries = _chained({f: 3072 for f in range(1, 7)}, {5: 6})
    given, sound = _layers_by_marks(holds, [5, 6], frames, entries, rows)
    assert sound
    assert given == {(1, 1): {"frame2": "5"}, (1, 2): {"frame2": "6"}}


def test_a_chain_shorter_than_the_marked_holds_is_not_a_sound_reading() -> None:
    from finale_file_parser.enigma.mus_document import _layers_by_marks

    rows = _marked_rows({(1, m): m for m in range(1, 5)})
    holds = [_hold(1, m, m) for m in range(1, 5)]
    frames, entries = _chained({f: 3072 for f in range(1, 7)}, {5: 6})
    _, sound = _layers_by_marks(holds, [5, 6], frames, entries, rows)
    assert not sound


def _linked_rows(numbers: dict[tuple[int, int], int], links: dict[tuple[int, int], int]) -> MusRows:
    """Holds numbered by (staff, measure); `LL` rows by (number, layer index) naming a frame."""
    rows = _marked_rows(numbers)
    for (number, layer), frame in links.items():
        rows.details[("LL", number, layer)] = MusRowRecord(
            "LL", number, layer, payload=struct.pack("<5H", frame, 0, 0, number, 0x0200)
        )
    return rows


def test_a_later_layer_is_the_frame_the_ll_row_of_the_holds_number_names() -> None:
    """Measure 1 was made after measure 2 (numbers 4 and 2); no order of frames would say so."""
    from finale_file_parser.enigma.mus_document import _layers_by_links

    rows = _linked_rows({(1, 1): 4, (1, 2): 2}, {(4, 1): 6, (2, 1): 5, (4, 0): 0})
    holds = [_hold(1, 1, 1), _hold(1, 2, 2)]
    frames, _ = _chained({f: 3072 for f in range(1, 7)}, {})
    assert _layers_by_links(rows, holds, frames) == {
        (1, 1): {"frame2": "6"},
        (1, 2): {"frame2": "5"},
    }


def test_an_ll_row_naming_a_frame_a_hold_has_or_none_at_all_gives_no_layer() -> None:
    from finale_file_parser.enigma.mus_document import _layers_by_links

    rows = _linked_rows({(1, 1): 1, (1, 2): 2}, {(1, 1): 1, (2, 1): 9})
    holds = [_hold(1, 1, 1), _hold(1, 2, 2)]
    frames, _ = _chained({f: 3072 for f in range(1, 7)}, {})
    assert _layers_by_links(rows, holds, frames) == {}


def test_two_holds_with_one_number_or_one_frame_are_left_to_the_other_readings() -> None:
    from finale_file_parser.enigma.mus_document import _layers_by_links

    frames, _ = _chained({f: 3072 for f in range(1, 7)}, {})
    holds = [_hold(1, 1, 1), _hold(1, 2, 2)]
    same_number = _linked_rows({(1, 1): 3, (1, 2): 3}, {(3, 1): 5})
    assert _layers_by_links(same_number, holds, frames) == {}
    same_frame = _linked_rows({(1, 1): 3, (1, 2): 4}, {(3, 1): 5, (4, 1): 5})
    assert _layers_by_links(same_frame, holds, frames) == {}
