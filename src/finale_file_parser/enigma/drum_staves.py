"""Percussion staves of a row-based ``.mus``: where each note is drawn, what it is and plays.

Bit 0x2000 of ``IS(staff)`` +10 is Finale's percussion notation; ``DS(staff)`` names the staff's
percussion map in its first word and, one bit each, the input notes of the map that the staff has.
A note is stored as a pitch: read in C major with its own
alteration, whatever key is in force, it is the *input note*, and ``DF(map, input note)`` says the
note played, the staff position (0 is middle C as a treble clef has it) and the characters of the
filled and the open notehead. An input note that is not the staff's is drawn where it is stored and
plays itself, even if the map has an entry for it.

The word at ``IS`` +6 is not the map but the font of the staff's noteheads, used with bit 0x20.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.mus_rows import MusRows
from finale_file_parser.enigma.music import Note
from finale_file_parser.enigma.noteheads import MUSIC_FONT, notehead
from finale_file_parser.ir import Instrument, Pitch

__all__ = ["DrumStaff", "drum_records", "drum_staves", "staff_line_count"]

_FLAGS = 10
_FONT = 6
_TOP_LINES = 14
_BOTTOM_LINES = 16
_PERCUSSION = 0x2000
_OWN_FONT = 0x20
_ONE_LINE = (1, 4)
"""Custom lines of a staff that shows its middle line only."""
_USUAL_LINES = 5
_MOST_LINES = 16

_INPUTS = 2
"""Where `DS` has its 128 bits, input note 0 in the lowest bit of the first word."""

_STEPS = "CDEFGAB"
_SEMITONES = (0, 2, 4, 5, 7, 9, 11)
_MIDDLE_C = 60
_MIDDLE_C_OCTAVE = 4
_MIDI_NOTES = 128
_TO_THE_ONE_LINE = -4
"""The single line is B4 on the five-line staff the positions count on and E4 in MusicXML, whose
display octaves count from the bottom line."""


def _line_words(spec: bytes, order: Literal["little", "big"]) -> tuple[int, int]:
    top, bottom = (int.from_bytes(spec[at : at + 2], order) for at in (_TOP_LINES, _BOTTOM_LINES))
    return top, bottom


def staff_line_count(spec: bytes, order: Literal["little", "big"]) -> int:
    """How many lines the staff of an `IS` record has.

    With `topLines` 0 `botLines` is their number, counted from the top line down. With 1 it is a
    mask of the lines drawn, bit 0 the top one: 4 is the middle line alone, 10 the second and
    fourth. Both seen in NotePad 2012 on made files; other values of `topLines` are in no file."""
    if len(spec) < _BOTTOM_LINES + 2:
        return _USUAL_LINES
    top, bottom = _line_words(spec, order)
    if top == 1:
        return bottom.bit_count()
    return bottom if top == 0 and bottom <= _MOST_LINES else _USUAL_LINES


def drum_records(
    rows: MusRows, fonts: dict[int, str], decode: Callable[[bytes], str]
) -> list[Record]:
    """`drumStaff` (map, font, oneLine) and, for the maps in use, `drumNote` records."""
    order = rows.byte_order

    def word(payload: bytes, at: int) -> int:
        return int.from_bytes(payload[at : at + 2], order)

    out: list[Record] = []
    maps: set[int] = set()
    for (tag, staff), record in rows.others.items():
        spec = record.payload
        if tag != "IS" or not word(spec, _FLAGS) & _PERCUSSION:
            continue
        fields = {"font": fonts.get(word(spec, _FONT) if word(spec, _FLAGS) & _OWN_FONT else 0, "")}
        named = rows.others.get(("DS", staff))
        if named is not None:
            maps.add(word(named.payload, 0))
            fields["map"] = str(word(named.payload, 0))
            fields["inputs"] = ",".join(
                str(key)
                for key in range(_MIDI_NOTES)
                if word(named.payload, _INPUTS + key // 16 * 2) >> key % 16 & 1
            )
        if _line_words(spec, order) == _ONE_LINE:
            fields["oneLine"] = "1"
        out.append(Record(tag="drumStaff", attrs={"cmper": str(staff)}, text="", fields={**fields}))
    for (tag, number, key), record in rows.details.items():
        if tag != "DF" or number not in maps or not any(record.payload):
            continue
        playback, position, closed, opened = (word(record.payload, at) for at in (0, 2, 4, 6))
        fields = {
            "playback": str(playback),
            "position": str(position - 0x10000 if position & 0x8000 else position),
            "closed": str(closed),
            "open": str(opened),
        }
        label = rows.details.get(("DN", number, key))
        if label is not None:
            fields["name"] = decode(label.payload.split(b"\0", 1)[0]).strip()
        out.append(
            Record(
                tag="drumNote",
                attrs={"cmper": str(number), "inci": str(key)},
                text="",
                fields={**fields},
            )
        )
    return out


@dataclass(frozen=True)
class _DrumNote:
    playback: int
    position: int
    closed: int
    open: int
    name: str


@dataclass(frozen=True)
class DrumStaff:
    """One percussion staff and the notes of its map that it has."""

    font: str
    one_line: bool
    notes: dict[int, _DrumNote] = field(default_factory=dict)

    def pitch(self, note: Note, *, hollow: bool) -> Pitch:
        """`note` as an unpitched note; `hollow` for a half note or longer."""
        key = _input_note(note)
        drum = self.notes.get(key)
        position = note.harm_lev if drum is None else drum.position
        if self.one_line:
            position += _TO_THE_ONE_LINE
        head, filled = "", None
        if drum is not None:
            head, filled = notehead(drum.open if hollow else drum.closed, self.font, hollow=hollow)
        return Pitch(
            step=_STEPS[position % len(_STEPS)],
            octave=_MIDDLE_C_OCTAVE + position // len(_STEPS),
            alteration=0,
            tie_start=note.tie_start,
            tie_end=note.tie_end,
            unpitched=True,
            instrument=f"X{key}",
            notehead=head,
            notehead_filled=filled,
        )

    def instruments(self, used: set[str], played_by: Instrument) -> tuple[Instrument, ...]:
        """One instrument for each input note in `used` (`Pitch.instrument`), on the channel and
        program of the staff's own."""
        out = []
        for key in sorted(int(name[1:]) for name in used):
            drum = self.notes.get(key)
            sound = key if drum is None else drum.playback
            out.append(
                Instrument(
                    id=f"X{key}",
                    name=(drum.name if drum is not None else "") or played_by.name,
                    channel=played_by.channel,
                    program=played_by.program,
                    bank=played_by.bank,
                    volume=played_by.volume,
                    pan=played_by.pan,
                    key=sound if 0 <= sound < _MIDI_NOTES else None,
                )
            )
        return tuple(out)


def _input_note(note: Note) -> int:
    octave, step = divmod(note.harm_lev, len(_STEPS))
    return _MIDDLE_C + 12 * octave + _SEMITONES[step] + note.harm_alt


def drum_staves(document: EnigmaDocument) -> dict[int, DrumStaff]:
    """The percussion staves of a document, by staff number."""
    maps: dict[int | None, dict[int, _DrumNote]] = {}
    for record in document.others.of_tag("drumNote"):
        key = field_int(record.attrs.get("inci"))
        if key is None:
            continue
        maps.setdefault(field_int(record.attrs.get("cmper")), {})[key] = _DrumNote(
            playback=field_int(record.fields.get("playback")) or 0,
            position=field_int(record.fields.get("position")) or 0,
            closed=field_int(record.fields.get("closed")) or 0,
            open=field_int(record.fields.get("open")) or 0,
            name=str(record.fields.get("name") or ""),
        )
    out: dict[int, DrumStaff] = {}
    for record in document.others.of_tag("drumStaff"):
        own = str(record.fields.get("inputs") or "").split(",")
        notes = maps.get(field_int(record.fields.get("map")), {})
        out[int(record.attrs["cmper"])] = DrumStaff(
            font=str(record.fields.get("font") or MUSIC_FONT),
            one_line="oneLine" in record.fields,
            notes={key: drum for key, drum in notes.items() if str(key) in own},
        )
    return out
