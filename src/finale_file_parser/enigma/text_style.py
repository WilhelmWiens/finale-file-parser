"""Bold and italic of a text, from its Enigma markup or from a style word.

Both containers say it with the same bits: 1 bold, 2 italic. A `.mus` expression up to 2003 keeps
them in its definition (`DT` +2), every other text in its markup: `^efx(bold)` by name, `^nfx(3)`
by number, or the numeric dialect's `^<0x84>` with four bytes, each a hex digit plus one.

A text has one style here, that of its first printed character.
"""

from __future__ import annotations

import re
from typing import NamedTuple

__all__ = ["TextStyle", "style_of_bits", "text_style"]


class TextStyle(NamedTuple):
    """How a text is set."""

    bold: bool = False
    italic: bool = False


_BOLD = 1
_ITALIC = 2

_NAMED = re.compile(r"\^([A-Za-z]+)\(([^)]*)\)")
_FONT_COMMANDS = frozenset(
    {"font", "fontid", "fontMus", "fontTxt", "fontNum", "size", "baseline", "superscript"}
    | {"tracking", "block", "expression"}
)
"""Named commands that print nothing; any other one (`^title()`, `^flat()`) puts text there."""

_NUMERIC = re.compile("\\^(?:\ufffd.{8}|([\u201e\u00d1\u2026\u00d6\u2020\u00dc])(.{4}))", re.DOTALL)
"""The numeric dialect's font (0x85, 0x81), size (0x86) and style (0x84) commands, as Windows-1252
and Mac Roman decode their opcodes."""
_STYLE_OPCODES = "\u201e\u00d1"


def style_of_bits(bits: int) -> TextStyle:
    """The style a number stands for; its other bits (underline, fixed size) are not kept."""
    return TextStyle(bool(bits & _BOLD), bool(bits & _ITALIC))


def text_style(markup: str) -> TextStyle:
    """The style of the first character `markup` prints."""
    style = TextStyle()
    at = 0
    while at < len(markup):
        named = _NAMED.match(markup, at)
        numeric = None if named else _NUMERIC.match(markup, at)
        if named:
            style, prints = _named(style, named[1], named[2])
            if prints:
                break
            at = named.end()
        elif numeric:
            if numeric[1] and numeric[1] in _STYLE_OPCODES:
                style = style_of_bits(_hex_digits(numeric[2]))
            at = numeric.end()
        elif markup[at].isspace() or markup[at] < " ":
            at += 1
        else:
            break
    return style


def _named(style: TextStyle, name: str, argument: str) -> tuple[TextStyle, bool]:
    """The style after a named command, and whether the command prints something."""
    if name == "nfx":
        return (style_of_bits(int(argument)) if argument.isdecimal() else style), False
    if name == "efx":
        if argument == "plain":
            return TextStyle(), False
        if argument in ("bold", "italic"):
            return style._replace(**{argument: True}), False
        return style, False
    return style, name not in _FONT_COMMANDS


def _hex_digits(digits: str) -> int:
    """Four characters, each a hex digit plus one, most significant first."""
    return sum(((ord(c) - 1) & 0xF) << (4 * (3 - i)) for i, c in enumerate(digits))
