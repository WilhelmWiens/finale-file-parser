"""Bold and italic read from Enigma markup and from a style word."""

import pytest

from finale_file_parser.enigma.text_style import (
    TextStyle,
    style_of_bits,
    text_runs,
    text_style,
)
from finale_file_parser.ir import TextRun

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
        ("^efx(underline)dolce", TextStyle(underline=True)),
        ("^nfx(5)dolce", TextStyle(bold=True, underline=True)),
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
    assert style_of_bits(0x40) == PLAIN
    assert style_of_bits(0x43) == BOTH


NUMERIC = "^\u2026\x01\x01\x01\x02^\u2020\x01\x01\x01\x0d^\u201e\x01\x01\x01"


def test_a_change_of_style_makes_pieces() -> None:
    markup = "^nfx(1)Allegro ^nfx(0)ma non ^nfx(4)troppo"
    assert text_runs(markup, "Allegro ma non troppo") == (
        TextRun("Allegro ", bold=True),
        TextRun("ma non "),
        TextRun("troppo", underline=True),
    )
    assert text_runs(NUMERIC + "\x03dolce ^\u201e\x01\x01\x01\x01molto", "dolce molto") == (
        TextRun("dolce ", italic=True),
        TextRun("molto"),
    )


def test_a_change_of_size_counts_where_sizes_are_asked_for() -> None:
    markup = "^size(14)Werk ^size(9)Nr. 3"
    assert text_runs(markup, "Werk Nr. 3") == ()
    assert text_runs(markup, "Werk Nr. 3", size=12) == (
        TextRun("Werk ", size=14),
        TextRun("Nr. 3", size=9),
    )
    markup = NUMERIC + "\x01Werk ^\u2020\x01\x01\x02\x01Nr. 3"
    assert [run.size for run in text_runs(markup, "Werk Nr. 3", size=9)] == [12, 16]


@pytest.mark.parametrize(
    ("markup", "text"),
    [
        ("^nfx(1)dolce", "dolce"),
        ("^nfx(1)dolce^nfx(0) ", "dolce"),
        ("^nfx(1)dolce^nfx(0) ^nfx(1)molto", "dolce molto"),
        ("^nfx(1)dolce ^nfx(0)molto", "another text"),
        ("", ""),
    ],
)
def test_a_text_of_one_style_or_another_text_has_no_pieces(markup: str, text: str) -> None:
    assert text_runs(markup, text) == ()


def test_white_space_is_joined_as_the_caller_does() -> None:
    runs = text_runs("^nfx(1)eins\r\n^nfx(0)  zwei", "eins zwei")
    assert [run.text for run in runs] == ["eins ", "zwei"]
