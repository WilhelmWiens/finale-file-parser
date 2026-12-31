"""Words and dynamics of a `.mus` (round 5): synthetic data only, no corpus file."""

from __future__ import annotations

from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.jumps import _is_glyph
from finale_file_parser.enigma.mus_document import _in_symbol_font
from finale_file_parser.enigma.to_ir import _place_score_wide
from finale_file_parser.ir import Expression


def _text(number: int, body: str) -> Record:
    return Record(tag="expression", attrs={"number": str(number)}, text=body, fields={})


def test_text_in_font_zero_is_a_symbol_not_a_word() -> None:
    rows_fonts = {0: "Maestro", 2: "Times New Roman"}
    glyph = _text(7, "u")
    word = _text(8, "u")
    assert _in_symbol_font(glyph, rows_fonts, {7: 0})
    assert not _in_symbol_font(word, rows_fonts, {8: 2})
    # The numeric dialect names the font in the text, one-based: 1 is font 0.
    assert _in_symbol_font(
        _text(9, "^\u2026\x01\x01\x01\x01^\u2020\x01\x01\x02\tU"), rows_fonts, {}
    )
    assert not _in_symbol_font(
        _text(9, "^\u2026\x01\x01\x01\x03^\u2020\x01\x01\x02\tU"), rows_fonts, {}
    )


def test_an_inline_text_in_any_symbol_font_is_a_symbol() -> None:
    # The fermata `u` of a score that sets it in Petrucci, font 6 (not font 0).
    fonts = {0: "Maestro", 2: "Times New Roman", 6: "Petrucci"}
    assert _in_symbol_font(_text(7, "u"), fonts, {7: 6})
    # A low byte that names no font, or a text font, does not make a symbol.
    assert not _in_symbol_font(_text(7, "u"), fonts, {7: 99})
    assert not _in_symbol_font(_text(7, "u"), fonts, {7: 2})


def test_coda_byte_is_a_glyph_but_a_word_is_not() -> None:
    assert _is_glyph("\u00de")
    assert _is_glyph("%")
    assert not _is_glyph("Fine")
    assert not _is_glyph("\u044f")


def _mark(text: str) -> Expression:
    return Expression(text=text, category="", marking=None, velocity=None, score_wide=True)


def test_once_marks_go_to_the_top_staff_the_system_shows() -> None:
    expressions: dict[tuple[int, int], tuple[Expression, ...]] = {
        (-1, 1): (_mark("Vorspiel"),),
        (-1, 20): (_mark("Fine"),),
    }
    placed = _place_score_wide(expressions, [1, 9], frozenset(), {1: frozenset({9})})
    assert set(placed) == {(9, 1), (1, 20)}


def test_every_staff_marks_skip_staves_that_do_not_show_them() -> None:
    every: dict[tuple[int, int], tuple[Expression, ...]] = {(0, 1): (_mark("rit."),)}
    placed = _place_score_wide(every, [1, 2, 3], frozenset({2}))
    assert set(placed) == {(1, 1), (3, 1)}
