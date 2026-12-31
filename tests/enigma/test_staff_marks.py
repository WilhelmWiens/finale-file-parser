"""Which staves show the marks placed on every staff, and commands left open in a text."""

from __future__ import annotations

import pytest

from finale_file_parser.enigma.mus_document import _rows_others
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.text import plain_text


@pytest.mark.parametrize(
    ("bits", "hides"), [(0x00, False), (0x02, False), (0x06, False), (0x08, True), (0x0E, True)]
)
def test_bit_3_of_is_byte_23_hides_the_marks_of_every_staff(bits: int, hides: bool) -> None:
    payload = bytearray(72)
    payload[23] = bits
    rows = MusRows(others={("IS", 1): MusRowRecord("IS", 1, payload=bytes(payload), incidences=6)})
    staff = next(r for r in _rows_others(rows, {}) if r.tag == "staffSpec")
    assert ("noScoreMarks" in staff.fields) is hides


def test_a_command_left_open_at_the_end_is_no_text() -> None:
    assert plain_text("Middle part^lyrics") == "Middle part"
    assert plain_text("a ^ b") == "a ^ b"
