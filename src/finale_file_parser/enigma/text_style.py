"""Font, size, bold, italic and underline of a text, from its Enigma markup or a style word.

Both containers say it with the same bits: 1 bold, 2 italic, 4 underlined. A `.mus` expression up
to 2003 keeps them in its definition (`DT` +2), every other text in its markup: `^efx(bold)` by
name, `^nfx(3)` by number, or the numeric dialect's `^<0x84>` with four bytes, each a hex digit
plus one. The font is named (`^font(Times New Roman,0)`) or numbered (`^font(Font3,0)`, the numeric
dialect's 0x85); `font_names` gives the numbers their names.

`text_style` is the style of the first printed character, `text_runs` the pieces of a text whose
style or size changes on the way.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from itertools import groupby
from types import MappingProxyType
from typing import NamedTuple

from finale_file_parser.enigma.document import EnigmaDocument, field_int
from finale_file_parser.enigma.text_fonts import is_keyboard_font, is_symbol_font_name
from finale_file_parser.ir import TextRun

__all__ = ["TextStyle", "font_names", "printed_font", "style_of_bits", "text_runs", "text_style"]


class TextStyle(NamedTuple):
    """How a text is set."""

    bold: bool = False
    italic: bool = False
    underline: bool = False
    font: str = ""
    """Its name; empty where the text says none, or one whose letters are not where they belong."""

    size: int = 0
    """Points; 0 where the text says none."""

    fixed: bool = False
    """The size is that on the paper: no reduction applies to it."""


_NO_NAMES: Mapping[int, str] = MappingProxyType({})

_BOLD = 1
_ITALIC = 2
_UNDERLINE = 4
_FIXED = 0x40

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
_FONT_OPCODES = "\u2026\u00d6"
_NUMBERED = re.compile(r"Font(\d+)")
_OTHER_NUMERIC = re.compile("\\^[^\x00-\x7f].{4}", re.DOTALL)
_MOST_POINTS = 500


def font_names(document: EnigmaDocument) -> dict[int, str]:
    """The names of the document's fonts by number (a `.mus`; empty for a `.musx`)."""
    return {
        number: str(record.fields.get("name", ""))
        for record in document.others.of_tag("fontNumber")
        if (number := field_int(record.attrs.get("cmper"))) is not None
    }


def printed_font(name: str) -> str:
    """`name` as a font to ask for; empty for one of music signs, and for one that keeps Russian
    letters on Latin keys: those letters are written as what they are."""
    name = name.strip()
    return "" if is_symbol_font_name(name) or is_keyboard_font(name) else name


def style_of_bits(bits: int, font: str = "", size: int = 0) -> TextStyle:
    """The style a number stands for."""
    return TextStyle(
        bool(bits & _BOLD),
        bool(bits & _ITALIC),
        bool(bits & _UNDERLINE),
        printed_font(font),
        size,
        bool(bits & _FIXED),
    )


def _restyled(style: TextStyle, bits: int) -> TextStyle:
    return style_of_bits(bits, style.font, style.size)


def text_style(markup: str, fonts: Mapping[int, str] = _NO_NAMES) -> TextStyle:
    """The style of the first character `markup` prints."""
    style = TextStyle()
    at = 0
    while at < len(markup):
        named = _NAMED.match(markup, at)
        numeric = None if named else _NUMERIC.match(markup, at)
        if named:
            style, prints = _named(style, named[1], named[2], fonts)
            if prints:
                break
            at = named.end()
        elif numeric:
            if numeric[1]:
                style = _numbered(style, numeric[1], numeric[2], fonts)
            at = numeric.end()
        elif markup[at].isspace() or markup[at] < " ":
            at += 1
        else:
            break
    return style


def text_runs(
    markup: str, text: str, *, size: int = 0, fonts: Mapping[int, str] = _NO_NAMES
) -> tuple[TextRun, ...]:
    """The pieces of `text`, the words of `markup`, that differ in style; () where they do not.

    `size` is the points of a character no command sizes.
    `text` is what the caller prints. If the words found here are others (an insert it filled, a
    character it replaced), there are no pieces.
    """
    found: _Looks = []
    style = TextStyle(size=size)
    markup = markup.replace("^\u2019", "\u266d")
    at = 0
    while at < len(markup):
        if named := _NAMED.match(markup, at):
            style, _ = _named(style, named[1], named[2], fonts)
            at = named.end()
        elif numeric := _NUMERIC.match(markup, at) or _OTHER_NUMERIC.match(markup, at):
            style = _numbered(style, markup[at + 1], markup[at + 2 : at + 6], fonts)
            at = numeric.end()
        else:
            found.append((markup[at], style))
            at += 1
    for looks in (found, _squeezed(found)):
        if "".join(character for character, _ in looks).strip() == text:
            break
    else:
        return ()
    runs = [
        TextRun("".join(character for character, _ in same), **look._asdict())
        for look, same in groupby(_spaces_follow(_stripped(looks)), key=lambda item: item[1])
    ]
    return tuple(runs) if len(runs) > 1 else ()


_Looks = list[tuple[str, TextStyle]]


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


def _named(
    style: TextStyle, name: str, argument: str, fonts: Mapping[int, str]
) -> tuple[TextStyle, bool]:
    """The style after a named command, and whether the command prints something."""
    if name == "nfx":
        return (_restyled(style, int(argument)) if argument.isdecimal() else style), False
    if name == "size":
        points = min(int(argument), _MOST_POINTS) if argument.isdecimal() else style.size
        return style._replace(size=points), False
    if name in ("font", "fontTxt"):
        font = argument.rsplit(",", 1)[0]
        numbered = _NUMBERED.fullmatch(font)
        if numbered:
            font = fonts.get(int(numbered[1]), "")
        return style._replace(font=printed_font(font)), False
    if name == "efx":
        if argument == "plain":
            return _restyled(style, 0), False
        bit = {"bold": _BOLD, "italic": _ITALIC, "underline": _UNDERLINE, "absolute": _FIXED}.get(
            argument, 0
        )
        kept = _BOLD * style.bold | _ITALIC * style.italic | _UNDERLINE * style.underline
        kept |= _FIXED * style.fixed
        return _restyled(style, kept | bit), False
    return style, name not in _FONT_COMMANDS


def _numbered(style: TextStyle, opcode: str, digits: str, fonts: Mapping[int, str]) -> TextStyle:
    """The style after a command of the numeric dialect."""
    value = _hex_digits(digits)
    if opcode in _STYLE_OPCODES:
        return _restyled(style, value)
    if opcode in _SIZE_OPCODES:
        return style._replace(size=min(value, _MOST_POINTS))
    if opcode in _FONT_OPCODES:
        return style._replace(font=printed_font(fonts.get(value, "")))
    return style


def _hex_digits(digits: str) -> int:
    """Four characters, each a hex digit plus one, most significant first."""
    return sum(((ord(c) - 1) & 0xF) << (4 * (3 - i)) for i, c in enumerate(digits))
