"""Characters drawn as a shape expression (spec 7.4.3): numbers in a frame, words.

Before Finale could frame a text, a rehearsal number was a drawing: the character and a rectangle
around it, or four lines. The drawing says both, so it is read like a framed text.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

__all__ = ["DrawnLabel", "drawn_label"]

_RECTANGLE, _ELLIPSE, _LINE, _CHARACTER = "re", "el", "rl", "dc"
_FONT = "sf"
_STYLE = 2
"""The style is the third number of a font instruction."""
_SIDES = 4
_WORD = re.compile("[A-Za-z]{3}")
"""Without a frame, letters apart from each other are note signs of the music font."""


@dataclass(frozen=True)
class DrawnLabel:
    """The characters of a drawing and the frame around them: `rectangle`, `circle` or none."""

    text: str
    frame: str
    style: int = 0
    """Bits of the font instruction: 1 bold, 2 italic."""


def drawn_label(shape: Sequence[tuple[str, Sequence[int]]]) -> DrawnLabel | None:
    """What a shape writes, None where it holds no plain characters."""
    codes = [data[0] & 0xFF for code, data in shape if code == _CHARACTER and data]
    text = bytes(codes).decode("latin-1").strip()
    if not (text.isascii() and text.isprintable() and any(c.isalnum() for c in text)):
        return None
    fonts = [data for code, data in shape if code == _FONT and len(data) > _STYLE]
    style = fonts[0][_STYLE] if fonts else 0
    names = {code for code, _ in shape}
    lines = sum(code == _LINE and any(data) for code, data in shape)
    if _RECTANGLE in names or lines >= _SIDES:
        return DrawnLabel(text, "rectangle", style)
    if _ELLIPSE in names:
        return DrawnLabel(text, "circle", style)
    return DrawnLabel(text, "", style) if _WORD.search(text) else None
