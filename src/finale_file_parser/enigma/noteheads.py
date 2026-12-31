"""Notehead characters of Finale's fonts as MusicXML noteheads.

A file names a notehead by its character, whose shape depends on the font: 121 is an x in Maestro
Percussion and an open triangle in Maestro. The tables hold the characters the files use, read from
the rendered fonts. A character that is not listed is left as an ordinary head.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.mus_rows import MusRows

__all__ = ["MUSIC_FONT", "notehead", "notehead_records", "noteheads_by_entry"]

MUSIC_FONT = "Maestro"
"""Petrucci, the default of older files, has the same heads at the same characters."""

_PERCUSSION_FONT = "percussion"

_NORMAL = {207: True, 250: False, 119: False}
"""Filled, open and whole head, the same in all of these fonts."""

_PERCUSSION_HEADS: dict[int, tuple[str, bool | None]] = {
    120: ("x", None),
    121: ("x", None),
    122: ("x", None),
    88: ("circle-x", None),
    89: ("circle-x", None),
    116: ("diamond", True),
    84: ("diamond", False),
    51: ("diamond", True),
    35: ("diamond", False),
    49: ("triangle", True),
    33: ("triangle", False),
    104: ("slashed", None),
    115: ("back slashed", None),
}
_MUSIC_HEADS: dict[int, tuple[str, bool | None]] = {
    192: ("x", None),
    226: ("diamond", True),
    225: ("diamond", False),
    79: ("diamond", False),
    209: ("triangle", True),
    121: ("triangle", False),
    208: ("square", True),
    173: ("square", False),
    243: ("slash", None),
}


def notehead(character: int, font: str, *, hollow: bool) -> tuple[str, bool | None]:
    """MusicXML's name of the head and whether it is filled; `("", None)` for the usual head.

    `hollow` says that the note's length gives it an open head anyway: an ordinary head is named
    only where it is not the one the length gives.
    """
    if character in _NORMAL:
        filled = _NORMAL[character]
        return ("normal", filled) if filled is hollow else ("", None)
    heads = _PERCUSSION_HEADS if _PERCUSSION_FONT in font.lower() else _MUSIC_HEADS
    return heads.get(character, ("", None))


_NOTE_CHANGE = {"CN": 8, "cn": 6}
"""The note details that change a head (up to 2000, and from 2001) and where the character is.
Ten bytes a note, the note's number first."""

_CHANGE_BYTES = 10
_CHARACTER = 0xFF
"""The character is one byte, written with its sign: -30 is 226."""


def notehead_records(rows: MusRows) -> list[Record]:
    """`noteheadChange` entry details: a note of an entry with a notehead of its own."""
    out: list[Record] = []
    for (tag, high, low), record in rows.details.items():
        if tag not in _NOTE_CHANGE:
            continue
        for inci, at in enumerate(range(0, len(record.payload) - _CHANGE_BYTES + 1, _CHANGE_BYTES)):
            slot = record.payload[at : at + _CHANGE_BYTES]
            note = int.from_bytes(slot[:2], rows.byte_order)
            where = _NOTE_CHANGE[tag]
            character = int.from_bytes(slot[where : where + 2], rows.byte_order) & _CHARACTER
            if note and character:
                out.append(
                    Record(
                        tag="noteheadChange",
                        attrs={"entnum": str(high << 16 | low), "inci": str(inci)},
                        text="",
                        fields={"noteID": str(note), "character": str(character)},
                    )
                )
    return out


def noteheads_by_entry(document: EnigmaDocument) -> dict[int, dict[int, int]]:
    """Entry number -> note number -> character of the notehead the note has instead."""
    out: dict[int, dict[int, int]] = {}
    for record in document.details.of_tag("noteheadChange"):
        entry, note, character = (
            field_int(value)
            for value in (
                record.attrs.get("entnum"),
                record.fields.get("noteID"),
                record.fields.get("character"),
            )
        )
        if entry is not None and note is not None and character is not None:
            out.setdefault(entry, {})[note] = character
    return out
