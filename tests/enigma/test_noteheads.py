"""Notes with a notehead of their own: `CN` and `cn` rows to `<notehead>`."""

from __future__ import annotations

import struct
from fractions import Fraction
from xml.etree import ElementTree as ET

import pytest

from finale_file_parser.enigma import mus_entries
from finale_file_parser.enigma.document import parse_enigma
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.noteheads import notehead_records
from finale_file_parser.enigma.to_ir import build_score
from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Event, Measure, Part, Pitch, Score, Voice

NS = "http://www.makemusic.com/2012/finale"


def _changes(tag: str, *words: int) -> list[tuple[dict[str, str], dict[str, object]]]:
    row = MusRowRecord(tag, 1, 2, payload=struct.pack(f"<{len(words)}h", *words))
    rows = MusRows(others={}, details={(tag, 1, 2): row})
    return [(dict(r.attrs), dict(r.fields)) for r in notehead_records(rows)]


@pytest.mark.parametrize(
    ("tag", "words"),
    [("CN", (2, 0, 5, 7, -30)), ("cn", (2, 100, 5, -30, 7))],
)
def test_the_character_stands_in_another_word_from_2001_on(tag: str, words: tuple[int]) -> None:
    ((attrs, fields),) = _changes(tag, *words)
    assert attrs == {"entnum": str((1 << 16) + 2), "inci": "0"}
    assert fields == {"noteID": "2", "character": "226"}


def test_empty_slots_and_mere_shifts_change_no_head() -> None:
    assert _changes("CN", 0, 0, 0, 0, 243, 1, 75, -3, 4, 0) == []


def test_a_note_keeps_the_number_its_details_name() -> None:
    stored = struct.pack("<HI", 0x10, 0x80030000)
    assert mus_entries._note_record(stored, 0, "little").attrs == {"id": "3"}


def _heads(dura: int, *characters: int) -> list[tuple[str | None, str | None] | None]:
    """The heads of a chord whose first notes have the given characters, and one more note."""
    count = len(characters) + 1
    notes = "".join(
        f"<note id='{n}'><harmLev>{n}</harmLev><harmAlt>0</harmAlt></note>"
        for n in range(1, count + 1)
    )
    changes = "".join(
        f"<noteheadChange entnum='1' inci='{n}'><noteID>{n + 1}</noteID>"
        f"<character>{character}</character></noteheadChange>"
        for n, character in enumerate(characters)
    )
    xml = f"""<finale version="18.0" xmlns="{NS}"><entries>
      <entry entnum="1" prev="0" next="0"><numNotes>{count}</numNotes><dura>{dura}</dura><isNote/>
        {notes}</entry></entries><others>
      <frameSpec cmper="10" inci="0"><startEntry>1</startEntry><endEntry>1</endEntry></frameSpec>
      <measSpec cmper="1"><keySig><key>0</key></keySig><beats>4</beats>
        <divbeat>1024</divbeat></measSpec>
      <staffSpec cmper="1"><x>a</x></staffSpec></others>
      <details><gfhold cmper1="1" cmper2="1"><frame1>10</frame1></gfhold>{changes}</details>
      </finale>"""
    root = ET.fromstring(to_musicxml(build_score(parse_enigma(xml.encode()))))
    heads = [note.find("notehead") for note in root.iter("note")]
    return [None if head is None else (head.text, head.get("filled")) for head in heads]


def test_only_the_named_notes_of_a_chord_change() -> None:
    assert _heads(1024, 226, 243) == [("diamond", "yes"), ("slash", None), None]


def test_an_open_head_on_a_quarter_is_an_open_normal_head() -> None:
    assert _heads(1024, 250) == [("normal", "no"), None]
    assert _heads(2048, 250) == [None, None]


def test_the_head_follows_the_stem_and_precedes_the_beam() -> None:
    eighth = Event(
        duration=Fraction(1, 8),
        written_duration=Fraction(1, 8),
        pitches=(Pitch("C", 4, 0, notehead="x"),),
        stem="up",
    )
    part = Part("P1", "Alpha", (Measure(1, (Voice(1, (eighth,)),)),))
    note = ET.fromstring(to_musicxml(Score(parts=(part,)))).find(".//note")
    assert note is not None
    assert [e.tag for e in note][-2:] == ["stem", "notehead"]
