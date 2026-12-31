"""Cross-staff notes (`CD`): the records, and where the note is written."""

from __future__ import annotations

from fractions import Fraction

from finale_file_parser.enigma.cross_staff import cross_staff_records
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Event, Measure, Part, PartGroup, Pitch, Score, Voice


def _rows(payload: bytes) -> MusRows:
    record = MusRowRecord(tag="CD", cmper=1, cmper2=7, payload=payload, incidences=1)
    return MusRows(others={}, details={("CD", 1, 7): record}, byte_order="little")


def _slot(note: int, staff: int) -> bytes:
    return note.to_bytes(2, "little") + staff.to_bytes(2, "little") + bytes(6)


def test_each_slot_names_a_note_and_a_staff() -> None:
    records = cross_staff_records(_rows(_slot(2, 5) + _slot(0, 0)))
    assert [(r.attrs["entnum"], r.fields["noteID"], r.fields["staff"]) for r in records] == [
        (str((1 << 16) | 7), "2", "5")
    ]


def _part(number: int, *pitches: Pitch) -> Part:
    whole = Fraction(1)
    event = Event(duration=whole, written_duration=whole, pitches=pitches)
    return Part(f"P{number}", "Piano", (Measure(number=1, voices=(Voice(1, (event,)),)),))


def _written(score: Score) -> list[tuple[str, str, str]]:
    import xml.etree.ElementTree as ET

    xml = to_musicxml(score)
    assert b"on-part" not in xml and b"home-staff" not in xml
    return [
        (n.findtext("pitch/step", ""), n.findtext("staff", ""), n.findtext("voice", ""))
        for n in ET.fromstring(xml).iter("note")
    ]


def test_a_moved_note_takes_the_other_staff_and_keeps_its_voice() -> None:
    upper = _part(1, Pitch("C", 4, 0), Pitch("E", 3, 0, on_part="P2"))
    score = Score(
        parts=(upper, _part(2, Pitch("G", 2, 0))),
        groups=(PartGroup(part_ids=("P1", "P2"), one_part=True),),
    )
    assert _written(score) == [("C", "1", "1"), ("E", "2", "1"), ("G", "2", "2")]


def test_a_note_sent_to_another_part_stays() -> None:
    score = Score(parts=(_part(1, Pitch("C", 4, 0, on_part="P9")),))
    assert _written(score) == [("C", "", "1")]
