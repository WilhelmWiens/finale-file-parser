"""Words and dynamics of a `.mus` (round 6): synthetic data only, no corpus file."""

from __future__ import annotations

from finale_file_parser.enigma.chords import WORDS_KIND, chord_symbols_by_entry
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
from finale_file_parser.enigma.expressions import expressions_by_measure
from finale_file_parser.enigma.mus_document import _in_text_font, _staff_list_targets
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.formats.dynamics import dynamic_for, marking_of

EMPTY: tuple[Record, ...] = ()


def _rows(lists: dict[int, tuple[int, ...]], staves: tuple[int, ...]) -> MusRows:
    others: dict[tuple[str, int], MusRowRecord] = {}
    for number, members in lists.items():
        words = (members + (0,) * 6)[:6]
        payload = b"".join(w.to_bytes(2, "little") for w in words)
        others[("DC", number)] = MusRowRecord(tag="DC", cmper=number, payload=payload, incidences=1)
    for staff in staves:
        others[("IS", staff)] = MusRowRecord(tag="IS", cmper=staff, payload=b"\0" * 8, incidences=1)
    return MusRows(others=others)


def test_a_list_of_staves_shows_on_each_staff_it_names() -> None:
    rows = _rows({2: (4, 11), 3: (9, 10, 11, 12)}, (11,))
    # The once bit (0x04) does not cut a list to its first staff: a part file holds staff 11 of a
    # list that names 4 and 11, and NotePad shows the mark there.
    assert _staff_list_targets(rows, 0x0C02) == (4, 11)
    assert _staff_list_targets(rows, 0x0803) == (9, 10, 11, 12)


def test_a_once_copy_that_names_no_list_shows_nowhere() -> None:
    assert _staff_list_targets(_rows({}, (1, 11)), 0x040B) == ()
    assert _staff_list_targets(_rows({}, (1, 11)), 0x0801) == (1,)
    assert _staff_list_targets(_rows({}, (1, 11)), 0x1001) == (1,)


def test_a_dynamic_letter_in_a_text_font_is_a_word() -> None:
    fonts = {0: "Maestro", 2: "Times New Roman"}
    inline = Record(tag="expression", attrs={"number": "7"}, text="p", fields={})
    assert _in_text_font(inline, fonts, {7: 2}, {"7"})
    assert not _in_text_font(inline, fonts, {7: 0}, {"7"})
    # A text that names its font in the numeric dialect (one-based: 3 is font 2).
    named = Record(
        tag="expression", attrs={"number": "8"}, text="^\u2026\x01\x01\x01\x03f", fields={}
    )
    assert _in_text_font(named, fonts, {}, set())


def test_the_two_accent_glyphs_are_sf_and_sfz() -> None:
    assert marking_of("S") == "sf"
    assert marking_of("\u00a7") == "sfz"
    assert dynamic_for("\x8d") is not None and marking_of("\x8d") is None


def _suffix_document(fields: dict[str, str]) -> EnigmaDocument:
    suffix = Record(tag="chordSuffix", attrs={"cmper": "33"}, text="", fields=fields)
    assign = Record(
        tag="chordAssign",
        attrs={"cmper1": "0", "cmper2": "5", "inci": "0"},
        text="",
        fields={"root": str(0xE4), "bass": "0", "suffix": "33"},
    )
    return EnigmaDocument(
        version="test",
        header=Pool(records=EMPTY),
        mappings=Pool(records=EMPTY),
        options=OptionsPool(records=EMPTY),
        others=OthersPool(records=(suffix,)),
        details=DetailsPool(records=(assign,)),
        entries=EntriesPool(records=EMPTY),
        texts=TextsPool(records=EMPTY),
    )


def test_a_suffix_with_text_and_no_playback_is_words() -> None:
    found = chord_symbols_by_entry(_suffix_document({"text": "n"}))
    assert [(c.kind, c.text) for c in found[5]] == [(WORDS_KIND, "n")]
    assert chord_symbols_by_entry(_suffix_document({})) == {}


def _marks(on_staff: int, placed: set[int] | None) -> dict[tuple[int, int], tuple[object, ...]]:
    def rec(tag: str, attrs: dict[str, str], fields: dict[str, str]) -> Record:
        return Record(tag=tag, attrs=attrs, text="", fields=fields)

    others = (
        rec("textExprDef", {"cmper": "14"}, {"textIDKey": "14"}),
        rec(
            "measExprAssign",
            {"cmper": "1", "inci": "0"},
            {"textExprID": "14", "staffAssign": str(on_staff)},
        ),
        rec(
            "measExprAssign", {"cmper": "1", "inci": "1"}, {"textExprID": "14", "staffAssign": "-1"}
        ),
        rec("staffSpec", {"cmper": "1"}, {}),
        rec("staffSpec", {"cmper": "21"}, {}),
    )
    texts = (Record(tag="expression", attrs={"number": "14"}, text="Moderato", fields={}),)
    document = EnigmaDocument(
        version="test",
        header=Pool(records=EMPTY),
        mappings=Pool(records=EMPTY),
        options=OptionsPool(records=EMPTY),
        others=OthersPool(records=others),
        details=DetailsPool(records=EMPTY),
        entries=EntriesPool(records=EMPTY),
        texts=TextsPool(records=texts),
    )
    return dict(expressions_by_measure(document, placed))


def test_a_copy_on_a_staff_with_no_part_does_not_hide_the_score_wide_one() -> None:
    # `000 Wenn dein Lebenslauf - mit Floete.MUS`: Moderato is assigned to staff 1 and to every
    # staff; the file holds only staff 21.
    assert set(_marks(1, {21})) == {(-1, 1), (1, 1)}
    assert set(_marks(1, {1, 21})) == {(1, 1)}
    assert set(_marks(1, None)) == {(1, 1)}


def test_steps_of_a_gradual_tempo_change_are_not_tempo_marks() -> None:
    from finale_file_parser.enigma.tempo import tempos_by_measure

    def change(measure: int, edu: int, ratio: int) -> Record:
        return Record(
            tag="tempoChange",
            attrs={"cmper": str(measure), "inci": str(edu)},
            text="",
            fields={"edu": str(edu), "ratio": str(ratio), "unit": "1000", "flags": "32768"},
        )

    records = (
        change(1, 0, 89456),  # 80.0
        change(2, 2048, 89456),
        change(2, 2304, 88866),  # 79.5, then every 256 EDU
        change(2, 2560, 88342),
        change(5, 0, 80000),
    )
    document = EnigmaDocument(
        version="test",
        header=Pool(records=EMPTY),
        mappings=Pool(records=EMPTY),
        options=OptionsPool(records=EMPTY),
        others=OthersPool(records=records),
        details=DetailsPool(records=EMPTY),
        entries=EntriesPool(records=EMPTY),
        texts=TextsPool(records=EMPTY),
    )
    found = tempos_by_measure(document)
    assert sorted(found) == [1, 5]
