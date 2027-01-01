"""Bold, italic and underline of a text, from its Enigma markup or from a style word.

Both containers say it with the same bits: 1 bold, 2 italic, 4 underlined. A `.mus` expression up
to 2003 keeps them in its definition (`DT` +2), every other text in its markup: `^efx(bold)` by
name, `^nfx(3)` by number, or the numeric dialect's `^<0x84>` with four bytes, each a hex digit
plus one.

`text_style` is the style of the first printed character, `text_runs` the pieces of a text whose
style or size changes on the way.
"""

from __future__ import annotations

import re
from itertools import groupby
from typing import NamedTuple

from finale_file_parser.ir import TextRun

__all__ = ["TextStyle", "style_of_bits", "text_runs", "text_style"]


class TextStyle(NamedTuple):
    """How a text is set."""

    bold: bool = False
    italic: bool = False
    underline: bool = False


_BOLD = 1
_ITALIC = 2
_UNDERLINE = 4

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
_SIZE_OPCODES = "\u2020\u00dc"
_OTHER_NUMERIC = re.compile("\\^[^\x00-\x7f].{4}", re.DOTALL)
_MOST_POINTS = 500


def style_of_bits(bits: int) -> TextStyle:
    """The style a number stands for; its other bits (fixed size) are not kept."""
    return TextStyle(bool(bits & _BOLD), bool(bits & _ITALIC), bool(bits & _UNDERLINE))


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


def text_runs(markup: str, text: str, *, size: int = 0) -> tuple[TextRun, ...]:
    """The pieces of `text`, the words of `markup`, that differ in style; () where they do not.

    With `size`, the points of a character no command sizes, a change of size makes a piece as well.
    `text` is what the caller prints. If the words found here are others (an insert it filled, a
    character it replaced), there are no pieces.
    """
    found: list[tuple[str, tuple[TextStyle, int]]] = []
    style, points = TextStyle(), size
    markup = markup.replace("^\u2019", "\u266d")
    at = 0
    while at < len(markup):
        if named := _NAMED.match(markup, at):
            style, _ = _named(style, named[1], named[2])
            if size and named[1] == "size" and named[2].isdecimal():
                points = min(int(named[2]), _MOST_POINTS)
            at = named.end()
        elif numeric := _NUMERIC.match(markup, at) or _OTHER_NUMERIC.match(markup, at):
            opcode, digits = markup[at + 1], markup[at + 2 : at + 6]
            if opcode in _STYLE_OPCODES:
                style = style_of_bits(_hex_digits(digits))
            elif size and opcode in _SIZE_OPCODES:
                points = min(_hex_digits(digits), _MOST_POINTS)
            at = numeric.end()
        else:
            found.append((markup[at], (style, points)))
            at += 1
    for looks in (found, _squeezed(found)):
        if "".join(character for character, _ in looks).strip() == text:
            break
    else:
        return ()
    runs = [
        TextRun("".join(character for character, _ in same), size=look[1], **look[0]._asdict())
        for look, same in groupby(_spaces_follow(_stripped(looks)), key=lambda item: item[1])
    ]
    return tuple(runs) if len(runs) > 1 else ()


_Looks = list[tuple[str, tuple[TextStyle, int]]]


def _squeezed(found: _Looks) -> _Looks:
    """`found` with each stretch of white space as one space."""
    out: _Looks = []
    for character, look in found:
        if not character.isspace():
            out.append((character, look))
        elif not out or out[-1][0] != " ":
            out.append((" ", look))
    return out


def _stripped(looks: _Looks) -> _Looks:
    printed = [index for index, (character, _) in enumerate(looks) if not character.isspace()]
    return looks[printed[0] : printed[-1] + 1] if printed else []


def _spaces_follow(looks: _Looks) -> _Looks:
    """White space looks like the character before it: it makes no piece of its own."""
    out: _Looks = []
    for character, look in looks:
        out.append((character, out[-1][1] if character.isspace() and out else look))
    return out


def _named(style: TextStyle, name: str, argument: str) -> tuple[TextStyle, bool]:
    """The style after a named command, and whether the command prints something."""
    if name == "nfx":
        return (style_of_bits(int(argument)) if argument.isdecimal() else style), False
    if name == "efx":
        if argument == "plain":
            return TextStyle(), False
        if argument in ("bold", "italic", "underline"):
            return style._replace(**{argument: True}), False
        return style, False
    return style, name not in _FONT_COMMANDS


def _hex_digits(digits: str) -> int:
    """Four characters, each a hex digit plus one, most significant first."""
    return sum(((ord(c) - 1) & 0xF) << (4 * (3 - i)) for i, c in enumerate(digits))
