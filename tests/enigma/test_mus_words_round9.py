"""Round 9 words of a `.mus`: music-font tempo marks, entry expressions (synthetic data only)."""

from __future__ import annotations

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
from finale_file_parser.enigma.expressions import staff_expressions_by_entry
from finale_file_parser.enigma.metronome import parse_metronome
from finale_file_parser.ir import MetronomeMark


def test_a_maestro_tempo_mark_is_a_metronome() -> None:
    # `q = 112`: quarter note, equals sign, Maestro digits 1 1 2
    assert parse_metronome(bytes([0x71, 0xC8, 0xC1, 0xC1, 0xAA])) == MetronomeMark(
        "quarter", 0, 112
    )
    # `q. = 55`: a dot, and two Maestro fives
    mark = parse_metronome(bytes([0x71, 0x6B, 0xC8, 0xB0, 0xB0]))
    assert mark == MetronomeMark("quarter", 1, 55)
    assert mark is not None
    assert mark.quarters == 1.5


def test_a_combined_glyph_takes_ascii_digits_and_parentheses_are_kept() -> None:
    assert parse_metronome(b"\xf2112") == MetronomeMark("quarter", 0, 112)
    assert parse_metronome(b"(q\xc8\xa6\xaa)") == MetronomeMark("quarter", 0, 72, None, 0, True)


def test_a_metric_modulation_has_two_beat_units() -> None:
    assert parse_metronome(bytes([0x71, 0x6B, 0xC8, 0x71])) == MetronomeMark(
        "quarter", 1, None, "quarter", 0
    )


def test_a_dot_on_the_second_unit_is_kept_and_a_spaced_one_is_not() -> None:
    assert parse_metronome(bytes([0x71, 0xC8, 0x71, 0x6B])) == MetronomeMark(
        "quarter", 0, None, "quarter", 1
    )
    assert parse_metronome(bytes([0x71, 0xC8, 0x71, 0x20, 0x20, 0x6B])) is None
    # one space between a note and its dot is allowed (`q k = q`)
    assert parse_metronome(bytes([0x71, 0x20, 0x6B, 0xC8, 0x71])) == MetronomeMark(
        "quarter", 1, None, "quarter", 0
    )


def test_other_music_font_text_is_not_a_metronome() -> None:
    for raw in (
        b"sp",
        bytes([0x71, 0xC8, 0x71, 0x20, 0x20, 0x6B]),
        b"..",
        b"q",
        b"q\xc8",
        b"\xcf\\.   \xcf\\",
        b"q\xc8Ab",
    ):
        assert parse_metronome(raw) is None


def _entry_document(
    kind: int, text: str, flags: int | None, printed_id: str = "21"
) -> EnigmaDocument:
    fields = {"textExprID": printed_id}
    if flags is not None:
        fields["flags"] = str(flags)
    return EnigmaDocument(
        version="test",
        header=Pool(records=()),
        mappings=Pool(records=()),
        options=OptionsPool(records=()),
        others=OthersPool(
            records=(
                Record(
                    tag="textExprDef",
                    attrs={"cmper": printed_id},
                    text="",
                    fields={"kind": str(kind)},
                ),
            )
        ),
        details=DetailsPool(
            records=(
                Record(
                    tag="staffExprAssign",
                    attrs={"cmper1": "0", "cmper2": "7", "inci": "0"},
                    text="",
                    fields=fields,
                ),
            )
        ),
        entries=EntriesPool(records=()),
        texts=TextsPool(
            records=(Record(tag="expression", attrs={"number": printed_id}, text=text, fields={}),)
        ),
    )


def test_a_rehearsal_letter_on_an_entry_is_a_rehearsal_mark() -> None:
    found = staff_expressions_by_entry(_entry_document(0x08, "A", 0x8000))
    (mark,) = found[7]
    assert mark.is_rehearsal
    assert mark.text == "A"


def test_an_entry_expression_without_the_drawn_bit_is_not_exported() -> None:
    assert staff_expressions_by_entry(_entry_document(0x08, "A", 0)) == {}
    assert staff_expressions_by_entry(_entry_document(0xC0, "Solo", 0)) == {}
    assert 7 in staff_expressions_by_entry(_entry_document(0xC0, "Solo", 0x8000))
    # no flag word read (the 2011 era): kept
    assert 7 in staff_expressions_by_entry(_entry_document(0xC0, "Solo", None))
