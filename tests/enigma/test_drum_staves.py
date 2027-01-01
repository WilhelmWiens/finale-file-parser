"""Percussion staves of a row-based `.mus`: `IS`, `DS`, `DF`, `DN` rows to unpitched notes."""

from __future__ import annotations

import struct
from dataclasses import replace
from fractions import Fraction
from xml.etree import ElementTree as ET

import pytest

from finale_file_parser.enigma.document import (
    DetailsPool,
    EnigmaDocument,
    EntriesPool,
    OptionsPool,
    OthersPool,
    Pool,
    Record,
    TextsPool,
)
from finale_file_parser.enigma.drum_staves import (
    DrumStaff,
    drum_records,
    drum_staves,
    staff_line_count,
)
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.music import Note
from finale_file_parser.enigma.noteheads import notehead
from finale_file_parser.enigma.playback import with_instruments
from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Event, Measure, Part, Pitch, Score, Voice

FONTS = {0: "Maestro", 14: "Maestro Percussion"}
DRUM_FONT = 0x2020


def _pack(*words: int) -> bytes:
    return struct.pack(f"<{len(words)}H", *(word & 0xFFFF for word in words))


def _staff(staff: int, flags: int, *, one_line: bool = False) -> MusRowRecord:
    words = [0] * 18
    words[3], words[5] = 14, flags
    words[7], words[8] = (1, 4) if one_line else (0, 5)
    return MusRowRecord("IS", staff, payload=_pack(*words))


def _document(*others: MusRowRecord) -> EnigmaDocument:
    """Map 9: input 49 plays 42 on position 7 with an x, 60 is left empty."""
    details = [
        MusRowRecord("DF", 9, 49, payload=_pack(42, 7, 121, 89, 0)),
        MusRowRecord("DF", 9, 60, payload=_pack(0, 0, 0, 0, 0)),
        MusRowRecord("DF", 8, 49, payload=_pack(1, 1, 1, 1, 0)),
        MusRowRecord("DN", 9, 49, payload=b"Alpha\0"),
    ]
    rows = MusRows(
        others={(r.tag, r.cmper): r for r in others},
        details={(r.tag, r.cmper, r.cmper2): r for r in details},
    )
    records = drum_records(rows, FONTS, lambda raw: raw.decode())
    empty: tuple[Record, ...] = ()
    return EnigmaDocument(
        version="",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=OptionsPool(records=empty),
        others=OthersPool(records=tuple(records)),
        details=DetailsPool(records=empty),
        entries=EntriesPool(records=empty),
        texts=TextsPool(records=empty),
    )


# Map 9; input notes 49 and 60 are the staff's: bits 1 and 12 of the fourth word of the mask.
DS_9 = MusRowRecord("DS", 3, payload=_pack(9, 0, 0, 0, 0x1002, 0, 0, 0, 0, 0, 0, 0))


def _drums(*, one_line: bool = False) -> DrumStaff:
    return drum_staves(_document(_staff(3, DRUM_FONT, one_line=one_line), DS_9))[3]


def test_only_the_percussion_bit_makes_a_percussion_staff() -> None:
    """The word at +6 is the notehead font: a pitched staff can have one, and even a map."""
    document = _document(_staff(3, 0x20), DS_9)
    assert drum_staves(document) == {}
    assert _drums().font == "Maestro Percussion"
    assert drum_staves(_document(_staff(3, 0x2000), DS_9))[3].font == "Maestro"


def test_the_map_says_where_a_note_is_and_what_plays() -> None:
    """C#3 (level -7, sharp) is input note 49; the staff's key does not count."""
    pitch = _drums().pitch(Note(-7, 1, True, False), hollow=False)
    assert pitch == Pitch("C", 5, 0, tie_start=True, unpitched=True, instrument="X49", notehead="x")
    assert _drums().pitch(Note(-7, 1, False, False), hollow=True).notehead == "circle-x"


def test_a_note_of_the_map_that_the_staff_lacks_stays_where_it_is_stored() -> None:
    other = MusRowRecord("DS", 3, payload=_pack(9, 0, 0, 0, 0x1000, 0, 0, 0, 0, 0, 0, 0))
    drums = drum_staves(_document(_staff(3, DRUM_FONT), other))[3]
    pitch = drums.pitch(Note(-7, 1, False, False), hollow=False)
    assert (pitch.step, pitch.octave, pitch.notehead) == ("C", 3, "")


@pytest.mark.parametrize("level", [0, -3])
def test_a_note_the_map_leaves_empty_stays_where_it_is_stored(level: int) -> None:
    pitch = _drums().pitch(Note(level, 0, False, False), hollow=False)
    assert (pitch.octave - 4) * 7 + "CDEFGAB".index(pitch.step) == level
    assert pitch.notehead == ""


def test_the_single_line_is_e4() -> None:
    drums = _drums(one_line=True)
    on_the_line = drums.pitch(Note(6, 0, False, False), hollow=False)
    assert (on_the_line.step, on_the_line.octave) == ("E", 4)


def test_a_staff_without_a_map_keeps_its_stored_places() -> None:
    drums = drum_staves(_document(_staff(3, DRUM_FONT)))[3]
    pitch = drums.pitch(Note(5, 0, False, False), hollow=False)
    assert (pitch.step, pitch.octave, pitch.instrument) == ("A", 4, "X69")


def test_musicxml_names_each_sound_of_a_percussion_part() -> None:
    document = _document(_staff(3, DRUM_FONT, one_line=True), DS_9)
    drums = drum_staves(document)
    quarter = Event(duration=Fraction(1, 4), written_duration=Fraction(1, 4))
    levels = [Note(-7, 1, False, False), Note(0, 0, False, False)]
    events = tuple(
        replace(quarter, pitches=(drums[3].pitch(note, hollow=False),)) for note in levels
    )
    part = Part("P3", "Beta", (Measure(1, (Voice(1, events),), clef_sign="percussion"),))
    root = ET.fromstring(
        to_musicxml(Score(parts=tuple(with_instruments([part], [3], document, drums))))
    )
    assert [e.get("id") for e in root.iter("score-instrument")] == ["P3-X49", "P3-X60"]
    assert root.findtext(".//score-instrument/instrument-name") == "Alpha"
    assert root.find(".//instrument-sound") is None
    assert [e.text for e in root.iter("midi-unpitched")] == ["43", "61"]
    assert [e.text for e in root.iter("midi-channel")] == ["10", "10"]
    assert [e.get("id") for e in root.findall(".//note/instrument")] == ["P3-X49", "P3-X60"]
    assert [e.text for e in root.iter("display-step")] == ["F", "F"]
    assert [e.text for e in root.iter("display-octave")] == ["4", "3"]
    assert root.find(".//note/pitch") is None
    assert [e.text for e in root.iter("notehead")] == ["x"]
    attributes = root.find(".//attributes")
    assert attributes is not None
    assert [e.tag for e in attributes][-2:] == ["clef", "staff-details"]
    assert attributes.findtext("staff-details/staff-lines") == "1"


def test_a_character_is_read_in_its_font() -> None:
    assert notehead(121, "Maestro Percussion", hollow=False) == ("x", None)
    assert notehead(121, "Petrucci", hollow=False) == ("triangle", False)
    assert notehead(11, "Maestro", hollow=False) == ("", None)


def test_an_ordinary_head_is_named_only_against_the_length() -> None:
    assert notehead(207, "Maestro", hollow=False) == ("", None)
    assert notehead(250, "Maestro", hollow=False) == ("normal", False)
    assert notehead(207, "Maestro", hollow=True) == ("normal", True)
    assert notehead(119, "Maestro", hollow=True) == ("", None)


@pytest.mark.parametrize(
    ("top", "bottom", "lines"),
    [(0, 5, 5), (0, 1, 1), (0, 0, 0), (1, 4, 1), (1, 10, 2), (1, 0, 0), (7, 31, 5)],
)
def test_the_lines_of_a_staff_are_a_number_or_a_mask(top: int, bottom: int, lines: int) -> None:
    spec = struct.pack("<18H", *(0,) * 7, top, bottom, *(0,) * 9)
    assert staff_line_count(spec, "little") == lines
