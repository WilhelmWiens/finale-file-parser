"""Note sizes and notes that are not played (`AS`, `CN`, `LA`), on synthetic records."""

from __future__ import annotations

import struct
from fractions import Fraction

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
from finale_file_parser.enigma.mus_document import _rows_performance
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.sizes import NoteSizes, carried_sizes, rest_size, sized
from finale_file_parser.ir import Beam, Event, Pitch

CHORD = (Pitch(step="C", octave=4, alteration=0), Pitch(step="E", octave=4, alteration=0))


def _sizes(*details: Record, layer_plays: str = "1") -> NoteSizes:
    layer = Record("layerAtts", {"cmper": "0"}, "", {"playsHidden": layer_plays})
    return NoteSizes(
        EnigmaDocument(
            version="test",
            header=Pool(records=()),
            mappings=Pool(records=()),
            options=OptionsPool(records=()),
            others=OthersPool(records=(layer,)),
            details=DetailsPool(records=details),
            entries=EntriesPool(records=()),
            texts=TextsPool(records=()),
        )
    )


def _detail(tag: str, percent: int, note: int = 0) -> Record:
    fields = {"percent": str(percent), "noteID": str(note)}
    return Record(tag, {"cmper1": "0", "cmper2": "9", "inci": "0"}, "", dict(fields))


def _entry(*marks: str, silent_note: int = 0) -> Record:
    notes = tuple(
        Record("note", {}, "", {"noteID": str(n), **({"silent": ""} if n == silent_note else {})})
        for n in (1, 2)
    )
    return Record("entry", {"entnum": "9"}, "", {"note": notes, **dict.fromkeys(marks, "")})


def test_a_percentage_names_the_size_of_the_whole_chord() -> None:
    def size(percent: int) -> list[str]:
        return [p.size for p in sized(CHORD, _entry(), 1, _sizes(_detail("entrySize", percent)))]

    assert [size(n) for n in (75, 100, 120)] == [["cue"] * 2, [""] * 2, ["large"] * 2]
    assert rest_size(_entry(), _sizes(_detail("entrySize", 75))) == "cue"


def test_one_note_of_a_chord_can_be_small() -> None:
    small = sized(CHORD, _entry(), 1, _sizes(_detail("noteSize", 60, note=2)))
    assert [p.size for p in small] == ["", "cue"]


def test_a_grace_note_of_full_size_says_so() -> None:
    grace = _entry("graceNote")
    assert [p.size for p in sized(CHORD, grace, 1, _sizes(_detail("entrySize", 100)))][0] == "full"
    assert [p.size for p in sized(CHORD, grace, 1, _sizes())][0] == ""


def test_what_is_not_played() -> None:
    def silent(entry: Record, plays: str = "1") -> list[bool]:
        return [p.silent for p in sized(CHORD, entry, 1, _sizes(layer_plays=plays))]

    assert silent(_entry("silent")) == [True, True]
    assert silent(_entry(silent_note=1)) == [True, False]
    assert silent(_entry("isHidden")) == [False, False]
    assert silent(_entry("isHidden"), plays="0") == [True, True]
    assert silent(_entry(), plays="0") == [False, False]


def test_the_size_of_an_entry_holds_to_the_end_of_its_beam() -> None:
    def note(role: str) -> Event:
        beams = (Beam(1, role),) if role else ()
        return Event(Fraction(1, 8), Fraction(1, 8), pitches=CHORD[:1], beams=beams)

    def carried(stored: list[str | None], *roles: str) -> list[str]:
        return [e.pitches[0].size for e in carried_sizes([note(r) for r in roles], stored)]

    # `carried_sizes` leaves the entries with a size of their own to `sized`.
    group = ("begin", "continue", "end", "")
    assert carried(["cue", None, None, None], *group) == ["", "cue", "cue", ""]
    assert carried([None, "cue", None, None], *group) == ["", "", "cue", ""]
    assert carried(["cue", "", None, None], *group) == ["", "", "", ""]
    assert carried(["cue", None], "", "") == ["", ""]


def test_a_note_turned_off_by_the_performance_data_is_not_played() -> None:
    found = sized(CHORD, _entry(), 1, _sizes(_detail("noteMuted", 0, note=2)))
    assert [p.silent for p in found] == [False, True]
    rows = MusRows(
        details={
            ("ac", 0, 9): MusRowRecord(
                tag="ac",
                cmper=0,
                payload=struct.pack("<H4hH4h", 1, 0, -20, 0, -119, 2, 0, 0, -126, -128),
                incidences=2,
            )
        }
    )
    assert [(r.tag, r.fields["noteID"]) for r in _rows_performance(rows)] == [
        ("noteVelocity", "1"),
        ("noteMuted", "2"),
    ]


def test_a_note_played_louder_stands_on_top_of_the_marking_in_force() -> None:
    from xml.etree import ElementTree as ET

    from finale_file_parser.export.musicxml import _set_loudness

    note = "<note{}><duration>1</duration></note>"
    mark = '<direction><direction-type/><sound dynamics="{}"/></direction>'
    part = ET.fromstring(
        "<part><measure>"
        + note.format(' dynamics="26"')
        + mark.format(50)
        + note.format(' dynamics="-9"')
        + note.format("")
        + "</measure><measure>"
        + note.format(' dynamics="200"')
        + "</measure></part>"
    )
    _set_loudness(part)
    assert [n.get("dynamics") for n in part.iter("note")] == ["100.00", "40.00", None, "141.11"]
