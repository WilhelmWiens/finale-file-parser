"""Words drawn by articulation shapes and Cyrillic-charset text (round 8): synthetic data only."""

from __future__ import annotations

import struct

from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.mus_document import (
    _SHAPE_WORD_BASE,
    _artic_drawing,
    _shape_words_as_expressions,
    _text_shape_articulations,
    _with_expression_texts,
)
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows


def _row(tag: str, cmper: int, payload: bytes) -> MusRowRecord:
    return MusRowRecord(tag=tag, cmper=cmper, payload=payload, incidences=1)


def _font(charset: int, name: str) -> bytes:
    return bytes([charset, 0x20]) + bytes(10) + name.encode().ljust(24, b"\0")


def _instructions(*codes: tuple[bytes, int]) -> bytes:
    return b"".join(code + bytes([count, 2]) for code, count in codes) + bytes(4)


def _ints(*values: int) -> bytes:
    return b"".join(struct.pack("<i", v) for v in values)


def _shape_rows(
    font: int, chars: tuple[int, ...], charset: int = 0, name: str = "Times New Roman"
) -> MusRows:
    """`IX` 1 drawing `chars` in font number `font` (shape 7, lists 9)."""
    ix = bytearray(48)
    ix[0:2] = (0x3E).to_bytes(2, "little")
    ix[32:34] = (7).to_bytes(2, "little")
    code = [(b"os", 1), (b"fs", 1), *[(b"cd", 1)] * len(chars), (b"ts", 0)]
    return MusRows(
        others={
            ("IX", 1): _row("IX", 1, bytes(ix)),
            ("SD", 7): _row("SD", 7, struct.pack("<HH", 9, 9) + bytes(8)),
            ("sL", 9): _row("sL", 9, _instructions(*code)),
            ("sb", 9): _row("sb", 9, _ints(0, font, *chars)),
            ("FN", font): _row("FN", font, _font(charset, name)),
        }
    )


def test_a_text_shape_is_the_word_it_draws() -> None:
    assert _text_shape_articulations(_shape_rows(2, (0x61, 0x32)), "cp1252") == {1: "a2"}


def test_a_text_shape_keeps_the_style_of_its_font() -> None:
    rows = _shape_rows(2, (0x61, 0x32))
    code = [(b"os", 1), (b"fs", 3), (b"cd", 1), (b"cd", 1), (b"ts", 0)]
    rows.others[("sL", 9)] = _row("sL", 9, _instructions(*code))
    rows.others[("sb", 9)] = _row("sb", 9, _ints(0, 2, 12, 2, 0x61, 0x32))
    assert _text_shape_articulations(rows, "cp1252") == {1: "^nfx(2)a2"}


def test_a_symbol_font_shape_stays_an_articulation() -> None:
    assert _text_shape_articulations(_shape_rows(0, (0xD9, 0x69), name="Maestro"), "cp1252") == {}


def test_a_drawn_shape_stays_an_articulation() -> None:
    rows = _shape_rows(2, (0x61,))
    rows.others[("sL", 9)] = _row("sL", 9, _instructions((b"os", 1), (b"lr", 2), (b"ts", 0)))
    assert _text_shape_articulations(rows, "cp1252") == {}


def test_a_character_above_ascii_in_a_cyrillic_shape_is_a_letter() -> None:
    rows = _shape_rows(2, (0xE0, 0x32), charset=0xCC)
    assert _text_shape_articulations(rows, "cp1252") == {1: "\u04302"}
    assert _text_shape_articulations(_shape_rows(2, (0xE0, 0x32)), "cp1252") == {1: "à2"}


def test_the_articulation_becomes_a_staff_expression_on_its_entry() -> None:
    artic = Record(
        tag="articAssign",
        attrs={"entnum": str((1 << 16) | 5), "inci": "0"},
        text="",
        fields={"articDef": "1"},
    )
    other = Record(
        tag="articAssign", attrs={"entnum": "6", "inci": "0"}, text="", fields={"articDef": "2"}
    )
    holds, texts, definitions = _shape_words_as_expressions([artic, other], [], {1: "a2"})
    assert other in holds
    assert artic not in holds
    (expression,) = [r for r in holds if r.tag == "staffExprAssign"]
    assert expression.attrs["cmper1"] == "1"
    assert expression.attrs["cmper2"] == "5"
    assert expression.fields["textExprID"] == str(_SHAPE_WORD_BASE + 1)
    assert [(t.attrs["number"], t.text) for t in texts] == [(str(_SHAPE_WORD_BASE + 1), "a2")]
    assert [d.attrs["cmper"] for d in definitions] == [str(_SHAPE_WORD_BASE + 1)]


def _inline_rows(charset: int) -> MusRows:
    payload = bytearray(12) + b"\xe02" + bytes(10)
    payload[0] = 2  # font number 2
    return MusRows(
        others={
            ("DT", 30): _row("DT", 30, bytes(payload)),
            ("FN", 2): _row("FN", 2, _font(charset, "Times New Roman")),
        }
    )


def _inline_text(charset: int) -> str:
    texts = _with_expression_texts(_inline_rows(charset), [], "cp1252")
    return next(r.text for r in texts if r.attrs.get("number") == "30")


def test_inline_text_in_a_cyrillic_charset_font_is_cp1251() -> None:
    assert _inline_text(0xCC) == "а2"


def test_inline_text_in_a_charset_zero_font_keeps_its_latin_letter() -> None:
    assert _inline_text(0) == "à2"


def test_what_an_articulation_draws_has_a_kind_and_a_text() -> None:
    rows = MusRows(
        others={
            ("FN", 2): _row("FN", 2, _font(0, "Times New Roman")),
            ("FN", 9): _row("FN", 9, _font(2, "Maestro")),
        }
    )
    origin = ("so", (0, 0, 0, 0, 0, 0, 1000, 1000, 0, 0, 0))

    def drawn(font: int, *steps: tuple[str, tuple[int, ...]]) -> str:
        return _artic_drawing(rows, [origin, ("sf", (font, 12, 0)), *steps])

    box, seven, trill = ("re", (72, -72)), ("dc", (0x37,)), ("dc", (0xD9,))
    assert drawn(2, box, seven) == "rectangle:7"
    assert drawn(2, seven) == ""
    assert drawn(9, trill) == drawn(0, trill) == "character:217"
    assert drawn(9, trill, trill) == ""
    assert drawn(2, trill) == ""
    assert _artic_drawing(rows, [origin, ("rl", (10, 28)), ("rl", (10, -28))]) == "point-up"
