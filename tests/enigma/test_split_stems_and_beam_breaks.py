"""Split stems (SPLITBIT, UPSPBIT) and secondary beam breaks (`sB`)."""

from __future__ import annotations

from fractions import Fraction

import pytest

from finale_file_parser.enigma.beams import BeamedNote, beams_for
from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.mus_document import _rows_beam_breaks
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.to_ir import _split_stems
from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Event, Measure, Part, Pitch, Score, Voice


def _note(*marks: str) -> Record:
    return Record(tag="note", attrs={}, text="", fields=dict.fromkeys(marks, ""))


def _entry(notes: tuple[Record, ...]) -> Record:
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "note": notes if len(notes) > 1 else notes[0]
    }
    return Record(tag="entry", attrs={}, text="", fields=fields)


def test_a_single_note_with_a_split_stem_has_both_stems() -> None:
    stem, pitches = _split_stems(_entry((_note(),)), (Pitch("C", 4, 0),))
    assert stem == "double"
    assert [p.stem for p in pitches] == [""]


def test_the_notes_of_a_chord_take_the_stem_their_flag_names() -> None:
    record = _entry((_note(), _note("upSplit")))
    stem, pitches = _split_stems(record, (Pitch("C", 4, 0), Pitch("G", 4, 0)))
    assert stem == ""
    assert [p.stem for p in pitches] == ["down", "up"]


def test_each_note_is_written_with_its_own_stem() -> None:
    quarter = Fraction(1, 4)
    pitches = (Pitch("C", 4, 0, stem="down"), Pitch("G", 4, 0, stem="up"))
    event = Event(duration=quarter, written_duration=quarter, pitches=pitches)
    measure = Measure(number=1, voices=(Voice(1, (event,)),))
    xml = to_musicxml(Score(parts=(Part("P1", "Part", (measure,)),)))
    assert xml.index(b"<stem>down</stem>") < xml.index(b"<stem>up</stem>")


@pytest.mark.parametrize(
    ("payload", "broken"),
    [
        (b"\x01\x00" + bytes(8), True),
        (b"\x01\x01" * 5, True),
        (b"\x00\x00" + b"\x01\x01" * 4, False),
        (bytes(10), False),
    ],
)
def test_a_record_with_its_first_word_set_breaks(payload: bytes, broken: bool) -> None:
    row = MusRowRecord(tag="sB", cmper=1, cmper2=7, payload=payload, incidences=1)
    rows = MusRows(others={}, details={("sB", 1, 7): row}, byte_order="little")
    found = [(r.attrs["cmper1"], r.attrs["cmper2"]) for r in _rows_beam_breaks(rows)]
    assert found == ([("1", "7")] if broken else [])


def test_the_beams_above_the_first_restart_at_a_break() -> None:
    notes = [
        BeamedNote(Fraction(1, 32), 0, False, n == 0, breaks_secondary=n == 2) for n in range(4)
    ]
    kinds = [[beam.type for beam in beams] for beams in beams_for(notes)]
    assert kinds == [
        ["begin", "begin", "begin"],
        ["continue", "end", "end"],
        ["continue", "begin", "begin"],
        ["end", "end", "end"],
    ]
