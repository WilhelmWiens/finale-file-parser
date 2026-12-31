"""Notehead characters of Finale's fonts as MusicXML noteheads.

A file names a notehead by its character, whose shape depends on the font: 121 is an x in Maestro
Percussion and an open triangle in Maestro. The tables hold the characters the files use, read from
the rendered fonts. A character that is not listed is left as an ordinary head.
"""

from __future__ import annotations

__all__ = ["MUSIC_FONT", "notehead"]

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
