"""Accordion registers that are drawings (`enigma.drawn_registers`)."""

from __future__ import annotations

import pytest

from finale_file_parser.enigma.drawn_registers import REGISTERS, drawn_register

Step = tuple[str, tuple[int, ...]]


def _start(x: int, y: int, across: int = 1000, up: int = 1000) -> Step:
    return "so", (x, y, 0, 0, 0, 0, across, up, 0, 0, 0)


CIRCLE = [_start(-50, 50, 9000, -9000), ("sg", (100,)), ("el", (12, 12)), ("fs", ())]
"""Scaled: 108 wide and high, with its middle at (4, -4)."""
LINES = [s for y in (15, -20) for s in (_start(-45, y), ("rl", (95, 0)), ("st", ()))]
PLACES = {"high": (4, 32), "low": (4, -38), "l": (-20, -4), "c": (4, -4), "r": (28, -4)}


def _dots(*places: str) -> list[Step]:
    return [
        step
        for place in places
        for x, y in [PLACES[place]]
        for step in (_start(x - 12, y + 12, 83, -83), ("el", (288, 288)), ("fs", ()))
    ]


@pytest.mark.parametrize("name", REGISTERS)
def test_every_register(name: str) -> None:
    high, middle, low = REGISTERS[name]
    dots = _dots(*["high"] * high, *middle, *["low"] * low)
    assert drawn_register([*CIRCLE, *LINES, *dots]) == name


def test_a_rectangle_can_draw_both_lines() -> None:
    frame = [_start(-45, 15), ("re", (95, -35))]
    assert drawn_register([*CIRCLE, *frame, *_dots("low")]) == "accdnRH3RanksBassoon"


@pytest.mark.parametrize(
    "shape",
    [
        [],
        [*CIRCLE, *_dots("c")],  # no lines
        [*CIRCLE, *LINES],  # no dots
        [*CIRCLE, *LINES[:3], *_dots("c")],  # one line
        [*CIRCLE, *LINES, *_dots("c", "c")],  # no such register
        [*CIRCLE, *LINES, *_dots("c"), ("dc", (49,))],
        [*LINES, *_dots("c")],  # no circle
    ],
)
def test_other_drawings_are_none(shape: list[Step]) -> None:
    assert drawn_register(shape) == ""


def test_an_ellipse_without_size_draws_nothing() -> None:
    nothing = [_start(4, 32, 0, 0), ("el", (288, 288))]
    assert drawn_register([*CIRCLE, *LINES, *_dots("c"), *nothing]) == "accdnRH3RanksClarinet"
