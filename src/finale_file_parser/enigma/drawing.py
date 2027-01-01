"""The lines, rectangles and ellipses of a shape, in EVPU from its origin (spec 7.4.2)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

__all__ = ["Box", "Drawing", "Line", "read_drawing"]

_START, _MOVE, _LINE, _RECTANGLE, _ELLIPSE = "so", "rm", "rl", "re", "el"
_SILENT = frozenset({"st", "lw", "sd", "sr", "er", "gr", "go", "sg", "fs"})
"""Line looks, groups, gray and fill: they draw nothing of their own."""
_SCALE_AT, _START_ITEMS, _UNIT = 6, 8, 1000


@dataclass(frozen=True)
class Line:
    """A straight line from its left end, or its upper end where it is upright. `y` grows up."""

    x: float
    y: float
    across: float
    up: float


@dataclass(frozen=True)
class Box:
    """A rectangle, or the one around an ellipse."""

    left: float
    right: float
    bottom: float
    top: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.top - self.bottom

    @property
    def middle(self) -> tuple[float, float]:
        return (self.left + self.right) / 2, (self.bottom + self.top) / 2


@dataclass
class Drawing:
    lines: list[Line] = field(default_factory=list)
    rectangles: list[Box] = field(default_factory=list)
    ellipses: list[Box] = field(default_factory=list)
    other: bool = False
    """It also has characters, curves or something not known."""


def read_drawing(shape: Iterable[tuple[str, Sequence[int]]]) -> Drawing:
    """What the instructions of a shape draw. Lines and figures without a size are left out."""
    out = Drawing()
    x = y = 0.0
    scale = (1.0, 1.0)
    for code, data in shape:
        if code == _START and len(data) >= _START_ITEMS:
            x, y = float(data[0]), float(data[1])
            scale = (data[_SCALE_AT] / _UNIT, data[_SCALE_AT + 1] / _UNIT)
        elif code in (_MOVE, _LINE, _RECTANGLE, _ELLIPSE) and len(data) >= 2:  # noqa: PLR2004
            across, up = data[0] * scale[0], data[1] * scale[1]
            if code in (_RECTANGLE, _ELLIPSE):
                if across and up:
                    box = Box(
                        min(x, x + across), max(x, x + across), min(y, y + up), max(y, y + up)
                    )
                    (out.rectangles if code == _RECTANGLE else out.ellipses).append(box)
                continue
            if code == _LINE and (across or up):
                forward = across > 0 if round(across) else up < 0
                out.lines.append(
                    Line(x, y, across, up) if forward else Line(x + across, y + up, -across, -up)
                )
            x, y = x + across, y + up
        elif code not in _SILENT:
            out.other = True
    return out
