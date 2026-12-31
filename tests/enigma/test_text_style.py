"""Bold and italic read from Enigma markup and from a style word."""

import pytest

from finale_file_parser.enigma.text_style import TextStyle, style_of_bits, text_style

PLAIN, BOLD, ITALIC, BOTH = (
    TextStyle(*x) for x in ((False,) * 2, (True, False), (False, True), (True,) * 2)
)


@pytest.mark.parametrize(
    ("markup", "style"),
    [
        ("dolce", PLAIN),
        ("^font(Times,0)^size(12)^efx(italic)dolce", ITALIC),
        ("^efx(bold)^efx(italic)dolce", BOTH),
        ("^efx(bold)^efx(plain)dolce", PLAIN),
        ("^efx(absolute)^efx(bold)dolce", BOLD),
        ("^efx(underline)dolce", PLAIN),
        ("^fontid(9)^size(12)^nfx(3)dolce", BOTH),
        ("^nfx(64)dolce", PLAIN),
        ("^nfx()dolce", PLAIN),
        ("^nfx(1)dolce ^nfx(2)molto", BOLD),
        ("^nfx(1) \r\n^nfx(2)dolce", ITALIC),
        ("^nfx(1)^title()^nfx(2) dolce", BOLD),
        ("^\u2026\x01\x01\x01\x02^\u2020\x01\x01\x01\x0d^\u201e\x01\x01\x01\x03dolce", ITALIC),
        ("^\u00d1\x01\x01\x01\x04dolce", BOTH),
        ("^\ufffd\x10\x10\x10\x10\x10\x10\x0f\x04^\u201e\x01\x01\x01\x02dolce", BOLD),
        ("", PLAIN),
    ],
)
def test_the_first_printed_character_decides(markup: str, style: TextStyle) -> None:
    assert text_style(markup) == style


def test_other_bits_are_not_kept() -> None:
    assert style_of_bits(0x44) == PLAIN
    assert style_of_bits(0x43) == BOTH
