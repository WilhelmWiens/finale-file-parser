"""Round 9 words of a `.mus`: music-font tempo marks (synthetic data only)."""

from __future__ import annotations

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
