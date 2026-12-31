"""The side of a tie the file fixes (entry flag FLIPTIE, 0x2000)."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import pytest

from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.to_ir import _tie_side
from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Event, Measure, Part, Pitch, Score, Voice


@pytest.mark.parametrize(
    ("flags", "side"),
    [
        ((), ""),
        (("upStem",), ""),
        (("flipTie", "upStem"), "over"),
        (("flipTie",), "under"),
    ],
)
def test_the_stem_bit_names_the_side(flags: tuple[str, ...], side: str) -> None:
    record = Record(tag="entry", attrs={}, text="", fields=dict.fromkeys(flags, ""))
    assert _tie_side(record) == side


def test_the_side_is_written_on_the_start_of_the_tie() -> None:
    whole = Fraction(1)
    first = Event(
        duration=whole, written_duration=whole, pitches=(Pitch("C", 4, 0),), tie_start=True
    )
    last = replace(first, tie_start=False, tie_end=True)
    measures = tuple(
        Measure(number=n, voices=(Voice(1, (event,)),))
        for n, event in enumerate((replace(first, tie_side="under"), last), start=1)
    )
    xml = to_musicxml(Score(parts=(Part("P1", "Part", measures),)))
    assert b'<tied type="start" orientation="under"' in xml
    assert b'<tied type="stop" />' in xml
