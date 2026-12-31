"""Resolve the human-readable text a score carries: staff names and file info.

Enigma does not store a staff's name on the staff. `staffSpec.fullName` holds a
number, and reaching the string takes two hops:

    staffSpec.fullName  ->  others.textBlock[cmper]  ->  textID
                        ->  texts.blockText[number]  ->  the text itself

Going straight from `fullName` to `blockText` finds nothing -- all 24 named staves
in the sampled corpus fail that way, because the numbers belong to different
spaces.

The text itself is Enigma's tagged markup (`^fontid(9)^size(12)^nfx(0)Voice`),
which also carries *inserts* -- `^title()`, `^partname()` -- that are placeholders
resolved at render time rather than literal text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from finale_file_parser.enigma.document import EnigmaDocument

__all__ = ["StaffNames", "file_info", "name_text", "plain_text", "staff_names", "text_block"]

_MARKUP = re.compile(r"\^[A-Za-z]+\([^)]*\)")
"""An Enigma text command as EnigmaXML writes it: a caret, a name, and
parenthesised arguments."""

_OPEN_COMMAND = re.compile(r"\^[A-Za-z]+\s*$")
"""A command's caret and name at the end of a text, without its brackets."""

_BINARY_MARKUP = re.compile(r"\^(?:\ufffd.{8}|[^\x00-\x7f].{4})", re.DOTALL)
"""The same command in the dialect a `.mus` text stream uses: a caret, a
high-byte opcode, and four argument bytes -- eight for the font command, whose opcode 0x81 is
undefined in cp1252 and so decodes to U+FFFD (`^\x81\x10\x10\x10\x10\x10\x10\x0f\x04` set a
font in 29 of 1,487 sampled files).

A `.mus` writes `^\x85\x01\x01\x02\x08` where a `.musx` writes `^size(13)`.
Both are commands rather than content, so both are stripped. The pattern is
deliberately narrow -- caret, one non-ASCII character, then exactly four -- so a
caret in real lyric or title text is left alone.

**Any non-ASCII, not `\u0080-\u00ff`.** The opcode is a byte above 0x7F, but
what it decodes *to* depends on the encoding: cp1252 maps 0x85, 0x86 and 0x84 to
U+2026, U+2020 and U+201E, all outside Latin-1. Matching the Latin-1 range left
that markup in the text, which is why a `.mus` staff name came back as
`^\u2026\x01\x01\x01\n^\u2020\x01\x01\x01\rScore` rather than `Score`.
"""

_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")
"""Control characters left once the markup is gone: arguments of a command whose length this does
not know. They are never text, and XML cannot hold them."""

_TEXT_BLOCK = "textBlock"
_BLOCK_TEXT = "blockText"
_FILE_INFO = "fileInfo"
_STAFF_SPEC = "staffSpec"


@dataclass(frozen=True)
class StaffNames:
    """A staff's names, as far as the document supplies them."""

    full: str = ""
    abbreviated: str = ""
    full_display: str = ""
    """The full name with its line breaks (`\\n`), where it has any; `full` joins the lines with
    a space."""
    abbreviated_display: str = ""
    hidden: bool = False
    """The staff's name is not printed (the staff-name display is off)."""


def plain_text(markup: str) -> str:
    """Strip Enigma's text commands, leaving the literal text.

    Inserts such as `^title()` disappear along with formatting commands, since
    both are commands rather than content. A block that is *only* inserts
    therefore yields an empty string -- which is the correct answer: it has no
    literal text of its own.

    Handles both dialects: EnigmaXML's `^name(args)` and the binary
    `^<opcode><4 bytes>` a `.mus` text stream uses. A command name left open at the end of
    the text (`Refrain^lyrics`) is dropped too; NotePad 2012 does not write it.
    """
    text = _BINARY_MARKUP.sub("", _MARKUP.sub("", markup.replace("^\u2019", "\u266d")))
    text = _OPEN_COMMAND.sub("", text)
    return _CONTROL.sub("", text).strip()


def text_block(document: EnigmaDocument, number: int) -> str | None:
    """Follow a text-block number to its text, or None if it does not resolve."""
    block = document.others.get(_TEXT_BLOCK, number)
    if block is None:
        return None
    text_id = block.fields.get("textID")
    if not isinstance(text_id, str):
        return None
    for record in document.texts.of_tag(_BLOCK_TEXT):
        if record.attrs.get("number") == text_id:
            return record.text
    return None


_NAME_INSERTS = (("^flat()", "b"), ("^sharp()", "#"), ("^\u2019", "b"))
"""Accidental characters in an instrument name as NotePad 2012 writes them in `<part-name>`:
"Trumpet in B^flat()" and the Maestro flat `^’` of a `.mus` both come out as "Trumpet in Bb"
(219 of 219 names and abbreviations with a flat letter agree in the three NotePad sets; no sharp
in a name was met)."""


def name_text(markup: str) -> str:
    """A name's plain text: `plain_text`, with the accidental characters written as letters."""
    for old, new in _NAME_INSERTS:
        markup = markup.replace(old, new)
    return plain_text(markup)


def _named(document: EnigmaDocument, record_field: object) -> tuple[str, str]:
    """A staff or group name as (one line, lines joined by `\\n` or "" for a one-line name).

    NotePad 2012 turns a line break into one space and keeps every other space of the line:
    `Kornett (B^flat()) 1\\r\\n<23 spaces>2` is "Kornett (Bb) 1" + 24 spaces + "2" in its
    `<part-name>`, with the broken text in `<part-name-display>` (20 of 20 such names).
    """
    if not isinstance(record_field, str):
        return "", ""
    try:
        number = int(record_field)
    except ValueError:
        return "", ""
    return _lines(name_text(text_block(document, number) or ""))


def _lines(text: str) -> tuple[str, str]:
    lines = re.split(r"\r\n|\r|\n", text)
    return " ".join(lines), "\n".join(lines) if len(lines) > 1 else ""


def staff_names(document: EnigmaDocument, *, literal: bool = False) -> dict[int, StaffNames]:
    """Each staff's names, keyed by staff number.

    Staves without a name are absent rather than given a placeholder: inventing
    one here would hide the distinction between "unnamed" and "named blank", and
    the caller is better placed to choose a fallback. In the sampled corpus only
    24 of 84 staves carry a name at all.

    `literal` also reads the names a 2001-2005 `.mus` keeps as plain text in its `IN` (full) and
    `in` (abbreviated) records (`staffSpec.fullNameText`, `abbrvNameText`); a text block wins.
    """
    out: dict[int, StaffNames] = {}
    for record in document.others.of_tag(_STAFF_SPEC):
        if "part" in record.attrs:
            continue
        full, full_display = _named(document, record.fields.get("fullName"))
        abbreviated, abbreviated_display = _named(document, record.fields.get("abbrvName"))
        if literal and not full:
            typed = record.fields.get("fullNameText")
            if isinstance(typed, str):
                full, full_display = _lines(typed.strip())
        if literal and not abbreviated:
            typed = record.fields.get("abbrvNameText")
            if isinstance(typed, str):
                abbreviated, abbreviated_display = _lines(typed.strip())
        if literal and not full and not abbreviated:
            # An unnamed staff takes the name of the one-staff group around it.
            full, full_display = _named(document, record.fields.get("groupName"))
            if full:
                abbreviated, abbreviated_display = _named(document, record.fields.get("groupAbbrv"))
        if full or abbreviated:
            out[int(record.attrs["cmper"])] = StaffNames(
                full=full,
                abbreviated=abbreviated,
                full_display=full_display,
                abbreviated_display=abbreviated_display,
                hidden=record.fields.get("nameHidden") == "1",
            )
    return out


def file_info(document: EnigmaDocument) -> dict[str, str]:
    """Title, composer, copyright and so on, keyed by their `type` attribute.

    These are literal strings in the texts pool rather than pointers, so no
    indirection applies. Values are returned verbatim -- they are content, not
    markup.
    """
    out: dict[str, str] = {}
    for record in document.texts.of_tag(_FILE_INFO):
        kind = record.attrs.get("type")
        if kind and record.text:
            out[kind] = record.text
    return out
