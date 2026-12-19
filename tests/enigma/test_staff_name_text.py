"""How a staff or group name is turned into text."""

from __future__ import annotations

from finale_file_parser.enigma.text import _lines, name_text


def test_a_flat_insert_or_character_is_written_as_b() -> None:
    assert name_text("^size(12)Trumpet in B^flat()") == "Trumpet in Bb"
    assert name_text("Kornett (B^\u2019) 1") == "Kornett (Bb) 1"


def test_a_line_break_is_one_space_and_other_spaces_stay() -> None:
    single, display = _lines("Kornett (Bb) 1\r\n                       2")
    assert single == "Kornett (Bb) 1" + " " * 24 + "2"
    assert display == "Kornett (Bb) 1\n" + " " * 23 + "2"


def test_a_one_line_name_has_no_display_form() -> None:
    assert _lines("Flute") == ("Flute", "")
