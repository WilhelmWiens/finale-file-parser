"""A staff that prints no key signature (`IS` +22 bit 0x20)."""

from __future__ import annotations

from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Measure, Part, Score


def test_the_key_is_written_and_marked_as_not_printed() -> None:
    shown = Measure(number=1, key_fifths=2)
    hidden = Measure(number=1, key_fifths=2, key_hidden=True)
    for measure, mark in ((shown, b"<key>"), (hidden, b'<key print-object="no">')):
        xml = to_musicxml(Score(parts=(Part("P1", "Part", (measure,)),)))
        assert mark in xml
        assert b"<fifths>2</fifths>" in xml
