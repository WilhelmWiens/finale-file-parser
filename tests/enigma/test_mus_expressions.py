"""Expressions of a row-era `.mus` (`DT`, `DO`, `DY`, `ED`, `De`, `DC`, `dc`): synthetic data."""

from __future__ import annotations

import struct
from fractions import Fraction

import pytest

from finale_file_parser.enigma import mus_document as adapter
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
from finale_file_parser.enigma.expressions import (
    expressions_by_measure,
    staff_expressions_by_entry,
)
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.tempo import base_tempo
from finale_file_parser.enigma.to_ir import _Cell, _move_fermatas
from finale_file_parser.ir import Event, Expression, Pitch

TEXT, MUSIC = 2, 0
FONTS = {MUSIC: b"Maestro", TEXT: b"Times New Roman"}
QUARTER = 1024


def _words(*values: int) -> bytes:
    return struct.pack(f"<{len(values)}h", *values)


def _others(entries: dict[tuple[str, int], bytes]) -> MusRows:
    for number, name in FONTS.items():
        entries[("FN", number)] = bytes(12) + name + b"\0"
    return MusRows(
        others={
            key: MusRowRecord(tag=key[0], cmper=key[1], payload=payload, incidences=1)
            for key, payload in entries.items()
        }
    )


def _text(
    words: bytes, font: int = TEXT, value: int = 0, beat: int = 0, play: int = 0, flags: int = 0
) -> bytes:
    """A `DT` row up to 2003, with its words inline."""
    head = bytes([font, 14]) + _words(0, value, beat, 0) + bytes([play, flags])
    return head + words + b"\0" * (12 - len(words) % 12)


def _document(rows: MusRows) -> EnigmaDocument:
    empty: tuple[Record, ...] = ()
    details = tuple(adapter._rows_staff_expressions(rows))
    return EnigmaDocument(
        version="test",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=OptionsPool(records=empty),
        others=OthersPool(records=tuple(adapter._rows_others(rows, {}))),
        details=DetailsPool(records=details),
        entries=EntriesPool(records=empty),
        texts=TextsPool(records=tuple(adapter._with_expression_texts(rows, [], "cp1252"))),
    )


def _one(definition: bytes, *, flags: int = 0x1001, **more: bytes) -> Expression:
    """The expression of a file with one definition, put on staff 1 of measure 1."""
    entries = {("DT", 5): definition, ("DY", 1): _words(5, 0, 0, 0, 0, flags)}
    entries.update({(tag, 5): payload for tag, payload in more.items()})
    ((found,),) = expressions_by_measure(_document(_others(entries))).values()
    return found


def test_a_tempo_word_plays_its_value_in_its_own_beat() -> None:
    found = _one(_text(b"Moderato", value=80, beat=1536, play=1))
    assert (found.text, found.tempo, found.plays_velocity) == ("Moderato", 120, False)


def test_a_dynamic_plays_a_key_velocity() -> None:
    found = _one(_text(b"f", font=MUSIC, value=88, play=2))
    assert (found.marking, found.velocity, found.plays_velocity) == ("f", 88, True)
    assert found.tempo is None


def test_a_value_that_names_an_executable_shape_is_no_playback() -> None:
    found = _one(_text(b"rit.", value=20, beat=QUARTER, play=1, flags=0x20))
    assert (found.text, found.tempo) == ("rit.", None)


@pytest.mark.parametrize(
    ("words", "frame", "width", "rehearsal", "enclosure"),
    [
        (b"A", 0x1001, 147, True, None),
        (b"1.", 0x1002, 147, True, "oval"),
        (b"12", 0x4002, 147, True, "circle"),
        (b"Vers 1", 0x1001, 147, False, "rectangle"),
        (b"Vers 1", 0x4001, 147, False, "square"),
        (b"rit.", 0x1001, 0, False, None),
    ],
)
def test_a_framed_label_is_a_rehearsal_mark_and_framed_words_are_words(
    words: bytes, frame: int, width: int, rehearsal: bool, enclosure: str | None
) -> None:
    found = _one(_text(words, flags=0x08), De=_words(0, 0, 18, 18, width, frame))
    assert found.text == words.decode()
    assert (found.is_rehearsal, found.enclosure) == (rehearsal, enclosure)


def test_a_letter_without_a_frame_is_a_word() -> None:
    assert not _one(_text(b"A")).is_rehearsal


def test_the_music_font_u_is_a_fermata() -> None:
    assert _one(_text(b"U", font=MUSIC)).fermata == "upright"
    assert _one(_text(b"u", font=MUSIC)).fermata == "inverted"
    word = _one(_text(b"u", font=TEXT))
    assert (word.text, word.fermata) == ("u", None)


def test_a_fermata_goes_to_the_nearest_event_and_its_tempo_stays() -> None:
    note = Event(
        duration=Fraction(1, 4), written_duration=Fraction(1, 4), pitches=(Pitch("C", 0, 4),)
    )
    cell = _Cell(events_by_layer={1: [note, note, note]}, key_raw=0)
    mark = Expression(text="", category="", fermata="upright", offset=Fraction(1900, 4096))
    left = _move_fermatas({(1, 1): (mark, Expression(text="Fine", category=""))}, {(1, 1): cell})
    assert [event.fermatas for event in cell.events_by_layer[1]] == [(), (), ("upright",)]
    assert [item.text for item in left[1, 1]] == ["Fine"]
    slow = Expression(text="", category="", fermata="upright", tempo=60)
    ((kept,),) = _move_fermatas({(1, 1): (slow,)}, {(1, 1): cell}).values()
    assert (kept.fermata, kept.tempo) == (None, 60)


def test_a_shape_expression_prints_nothing_but_can_play() -> None:
    entries = {
        ("DO", 5): _words(1, 0, 90, 0, 0, 2),
        ("DO", 6): _words(1, 0, 0, 0, 0, 0),
        ("DY", 1): _words(5, 0, 0, 0, 0, 0x3001, 6, 0, 0, 0, 0, 0x3001),
    }
    ((found,),) = expressions_by_measure(_document(_others(entries))).values()
    assert (found.text, found.velocity, found.plays_velocity) == ("", 90, True)


def test_the_flag_bit_of_a_note_expression_says_text_or_shape() -> None:
    entries = {
        ("DT", 5): _text(b"Solo"),
        ("DO", 5): _words(1, 0, 90, 0, 0, 2),
    }
    rows = _others(entries)
    for entry, flag in ((7, -0x8000), (8, 0)):
        rows.details[("ED", 0, entry)] = MusRowRecord(
            tag="ED", cmper=0, payload=_words(5, 0, 0, 0, flag), incidences=1
        )
    found = staff_expressions_by_entry(_document(rows))
    assert [(e.text, e.velocity) for e in found[7]] == [("Solo", None)]
    assert [(e.text, e.velocity) for e in found[8]] == [("", 90)]


def test_the_position_is_kept_and_a_staff_can_shift_its_own() -> None:
    entries = {
        ("IU", 0): _words(1, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0, 0),
        ("DT", 5): _text(b"dolce"),
        ("DY", 1): _words(5, 2048, 0, 3, 0, 0x0800),
        ("DY", 2): _words(5, 2048, 0, 3, 0, 0x1802),
        ("DI", 2): _words(2, 3, -1024, 0, 0, 0),
        ("DY", 3): _words(5, -40, 0, 0, 0, 0x1002),
    }
    found = expressions_by_measure(_document(_others(entries)))
    assert {place: items[0].offset for place, items in found.items()} == {
        (0, 1): Fraction(1, 2),
        (2, 2): Fraction(1, 4),
        (2, 3): Fraction(0),
    }


def test_a_hidden_mark_is_left_out() -> None:
    entries = {("DT", 5): _text(b"dolce"), ("DY", 1): _words(5, 0, 0, 0, 0, -0x7000 + 1)}
    assert expressions_by_measure(_document(_others(entries))) == {}


def test_a_word_can_change_the_program() -> None:
    found = _one(_text(b"pizz.", value=45, play=0xC0))
    assert (found.text, found.program, found.plays_velocity) == ("pizz.", 45, False)
    assert _one(_text(b"arco", value=0, play=0xC0)).program == 0
    assert _one(_text(b"dolce", value=45, play=0xB0)).program is None
    shape = _one(_text(b"dolce", value=45, play=0xC0, flags=0x20))
    assert shape.program is None


def test_a_hidden_mark_still_plays() -> None:
    found = _one(_text(b"pizz.", value=45, play=0xC0), flags=-0x7000 + 1)
    assert (found.text, found.program) == ("", 45)


def _lists(**lists: tuple[int, ...]) -> MusRows:
    return _others(
        {(name, 2): _words(*(members + (0,) * 6)[:6]) for name, members in lists.items()}
    )


def test_a_score_reads_the_list_for_scores() -> None:
    rows = _lists(DC=(1, 11), dc=(1, 2, 3, 11))
    staves = frozenset({1, 2, 3})
    assert adapter._staff_list_targets(rows, 0x0002, staves) == (1,)
    assert adapter._staff_list_targets(rows, 0x0002, frozenset({2, 3})) == ()
    assert adapter._staff_list_targets(rows, 0x1002, staves) == (2,)
    assert adapter._staff_list_targets(rows, 0x0000, staves) == (0,)
    assert adapter._staff_list_targets(rows, 0x0007, staves) == ()


def test_a_part_reads_the_list_for_parts() -> None:
    part = frozenset({2})
    assert adapter._staff_list_targets(_lists(DC=(1,), dc=(1, 2)), 2, part, True) == (2,)
    assert adapter._staff_list_targets(_lists(DC=(2,), dc=(1,)), 2, part, True) == ()
    assert adapter._staff_list_targets(_lists(DC=(-1,), dc=(1,)), 2, part, True) == ()
    assert adapter._staff_list_targets(_lists(DC=(1,), dc=(-3, 1)), 2, part, True) == (0,)


def test_the_top_staff_is_shown_once_where_the_list_names_it_as_well() -> None:
    rows = _lists(DC=(-1, 3))
    assert adapter._staff_list_targets(rows, 0x0002, frozenset({3, 4})) == (-1, 3)

    def assign(staff: int, inci: int) -> Record:
        fields = {"textExprID": "15", "staffAssign": str(staff)}
        attrs = {"cmper": "12", "inci": str(inci)}
        return Record(tag="measExprAssign", attrs=attrs, text="", fields=fields)

    def order(*staves: int) -> tuple[Record, ...]:
        return tuple(
            Record("instUsed", {"cmper": "0", "inci": str(n)}, "", {"inst": str(staff)})
            for n, staff in enumerate(staves)
        )

    holds = [
        Record("gfhold", {"cmper1": str(staff), "cmper2": "1"}, "", {"frame1": "1"})
        for staff in (3, 4)
    ]
    for staves, expected in (((3, 4), ["3"]), ((4, 3), ["-1", "3"])):
        marks = (assign(-1, 0), assign(3, 4096), *order(*staves))
        out = adapter._resolve_top_staff(marks, holds)
        assert [r.fields["staffAssign"] for r in out if r.tag == "measExprAssign"] == expected


@pytest.mark.parametrize(("beat", "quarters"), [(1024, 96), (512, 48), (1536, 144)])
def test_the_starting_tempo_counts_the_beat_of_the_options(beat: int, quarters: int) -> None:
    options = {
        ("39", 65534): _words(24, 0, 100, 96, 0, 0),
        ("13", 65534): _words(0, beat, 0, 0, 0, 0),
    }
    found = base_tempo(_document(_others(options)))
    assert found is not None and found.bpm == quarters


def test_a_segno_or_coda_of_the_music_font_is_a_sign() -> None:
    assert _one(_text(b"%", font=MUSIC)).sign == "segno"
    assert _one(_text(b"\xde", font=MUSIC)).sign == "coda"
    assert _one(_text(b"%")).sign == ""
