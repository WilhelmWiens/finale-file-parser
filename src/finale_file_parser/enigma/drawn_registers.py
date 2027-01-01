"""Accordion registers: a circle with two level lines and dots (spec 7.4.5).

The fields are the ranks of reeds: above the lines 4', between them 8' (up to three dots, the
tuned reeds), below them 16'. The font standard SMuFL has a named character for each combination.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from finale_file_parser.enigma.drawing import Box, read_drawing

__all__ = ["REGISTERS", "drawn_register"]

REGISTERS = {
    f"accdnRH3Ranks{name}": (high, middle, low)
    for name, high, middle, low in (
        ("Piccolo", 1, "", 0),
        ("Clarinet", 0, "c", 0),
        ("UpperTremolo8", 0, "r", 0),
        ("LowerTremolo8", 0, "l", 0),
        ("Bassoon", 0, "", 1),
        ("Oboe", 1, "c", 0),
        ("Violin", 0, "cr", 0),
        ("ImitationMusette", 1, "cr", 0),
        ("AuthenticMusette", 0, "clr", 0),
        ("Organ", 1, "", 1),
        ("Harmonium", 1, "c", 1),
        ("Bandoneon", 0, "c", 1),
        ("Accordion", 0, "cr", 1),
        ("Master", 1, "lr", 1),
        ("TwoChoirs", 0, "lr", 0),
        ("TremoloLower8ve", 0, "lr", 1),
        ("TremoloUpper8ve", 1, "lr", 0),
        ("DoubleTremoloLower8ve", 0, "clr", 1),
        ("DoubleTremoloUpper8ve", 1, "clr", 0),
        ("FullFactory", 1, "clr", 1),
    )
}
"""SMuFL name -> dots above, between (left, centre, right) and below the lines."""

_NAMES = {fields: name for name, fields in REGISTERS.items()}
_SMALLEST = 48
"""EVPU: two staff spaces. The circles seen are 72 to 132 wide."""
_ROUND = 1.6
_DOT = (0.1, 0.45)
"""Size of a dot as a share of the circle; those seen have 0.17 to 0.35."""
_BESIDE = 0.1
_LEVEL = 2


def drawn_register(shape: Iterable[tuple[str, Sequence[int]]]) -> str:
    """The SMuFL name of the register a shape draws, "" where it draws something else."""
    drawing = read_drawing(shape)
    if drawing.other or not drawing.ellipses:
        return ""
    circle = max(drawing.ellipses, key=lambda box: box.width * box.height)
    if min(circle.width, circle.height) < _SMALLEST:
        return ""
    if max(circle.width, circle.height) > _ROUND * min(circle.width, circle.height):
        return ""
    levels = [
        line.y
        for line in drawing.lines
        if abs(line.up) <= _LEVEL and line.across * 2 >= circle.width
    ]
    if len(levels) != len(drawing.lines):
        return ""
    for box in drawing.rectangles:
        if box.width * 2 < circle.width:
            return ""
        levels += [box.bottom, box.top]
    if len(levels) != 2 or not all(circle.bottom < y < circle.top for y in levels):  # noqa: PLR2004
        return ""
    lower, upper = sorted(levels)
    high = low = 0
    middle = ""
    for dot in drawing.ellipses:
        if dot is circle or not _is_dot(dot, circle):
            continue
        x, y = dot.middle
        if y > upper:
            high += 1
        elif y < lower:
            low += 1
        else:
            aside = (x - circle.middle[0]) / circle.width
            middle += "l" if aside < -_BESIDE else "r" if aside > _BESIDE else "c"
    return _NAMES.get((high, "".join(sorted(middle)), low), "")


def _is_dot(dot: Box, circle: Box) -> bool:
    small, large = _DOT
    x, y = dot.middle
    return (
        small <= dot.width / circle.width <= large
        and small <= dot.height / circle.height <= large
        and circle.left < x < circle.right
        and circle.bottom < y < circle.top
    )
