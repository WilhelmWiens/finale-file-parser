"""Characters that are drawings (spec 7.4.3)."""

from __future__ import annotations

import pytest

from finale_file_parser.enigma.drawn_labels import DrawnLabel, drawn_label

LINE = ("rl", (0, 40))


@pytest.mark.parametrize(
    ("shape", "expected"),
    [
        ([("re", (9, 9)), ("dc", (49,)), ("dc", (50,))], DrawnLabel("12", "rectangle")),
        ([LINE, LINE, LINE, LINE, ("dc", (65,))], DrawnLabel("A", "rectangle")),
        ([LINE, LINE, LINE, ("rl", (0, 0)), ("dc", (65,))], None),
        ([("dc", (ord(c),)) for c in "dim."], DrawnLabel("dim.", "")),
        ([("dc", (ord(c),)) for c in "e  e  e"], None),
        ([("el", (9, 9)), ("dc", (0x3133,))], DrawnLabel("3", "circle")),
        ([("sf", (1, 12, 2)), *(("dc", (ord(c),)) for c in "dim.")], DrawnLabel("dim.", "", 2)),
        ([("dc", (222,))], None),
        ([("re", (9, 9))], None),
        ([("dc", (62,)), ("dc", (45,))], None),
    ],
    ids=[
        "rectangle",
        "four lines",
        "a line of no length",
        "word",
        "note signs",
        "ellipse",
        "italic",
        "sign",
        "empty",
        "marks",
    ],
)
def test_the_characters_and_their_frame(
    shape: list[tuple[str, tuple[int, ...]]], expected: DrawnLabel | None
) -> None:
    assert drawn_label(shape) == expected
