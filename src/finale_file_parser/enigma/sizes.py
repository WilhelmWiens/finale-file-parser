"""Which notes are drawn small or large, and which are not played.

    entrySize(entnum) -> percent        a whole entry
    noteSize(entnum) -> noteID, percent one note of a chord
    layerAtts(layer) -> playsHidden     what the layer does with its hidden notes
    noteMuted(entnum) -> noteID         a note the performance data turns off
    noteVelocity(entnum) -> noteID, change   one played louder or softer than marked

The size of a whole entry holds for the notes that follow it under the same beam as well, up to one
with its own; the size of a single note does not.

An entry or a note can also say itself that it is not played (`silent`).
"""

from __future__ import annotations

from dataclasses import replace

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.ir import Event, Pitch

__all__ = ["NoteSizes", "carried_sizes", "rest_size", "sized"]


class NoteSizes:
    """The sizes and the silent layers of one document."""

    def __init__(self, document: EnigmaDocument) -> None:
        self.entries = _percents(document, "entrySize")
        self.notes: dict[int, dict[str, int]] = {}
        for record in document.details.of_tag("noteSize"):
            entnum, percent = _entnum(record), field_int(record.fields.get("percent"))
            if entnum is not None and percent is not None:
                note = str(record.fields.get("noteID"))
                self.notes.setdefault(entnum, {})[note] = percent
        self.muted = {
            (_entnum(record), str(record.fields.get("noteID")))
            for record in document.details.of_tag("noteMuted")
        }
        self.velocities = {
            (_entnum(record), str(record.fields.get("noteID"))): change
            for record in document.details.of_tag("noteVelocity")
            if (change := field_int(record.fields.get("change")))
        }
        self.silent_layers = {
            int(record.attrs["cmper"]) + 1
            for record in document.others.of_tag("layerAtts")
            if record.fields.get("playsHidden") == "0"
        }

    def of_entry(self, entnum: int) -> str | None:
        """The size stored for a whole entry, None where there is none."""
        percent = self.entries.get(entnum)
        return None if percent is None else _named(percent)


def sized(pitches: tuple[Pitch, ...], record: Record, layer: int, sizes: NoteSizes) -> list[Pitch]:
    """`pitches` of one entry with their size and whether they are played."""
    entnum = field_int(record.attrs.get("entnum")) or 0
    whole = sizes.entries.get(entnum, 100)
    own = sizes.notes.get(entnum, {})
    unheard = "silent" in record.fields or (
        "isHidden" in record.fields and layer in sizes.silent_layers
    )
    raw = record.fields.get("note", ())
    notes = raw if isinstance(raw, tuple) else (raw,)
    out: list[Pitch] = []
    for index, pitch in enumerate(pitches):
        note = notes[index] if index < len(notes) else None
        fields = note.fields if isinstance(note, Record) else {}
        size = _named(whole * own.get(str(fields.get("noteID")), 100) // 100)
        # A grace note is small of itself: one set to 100 % is as large as the others.
        if not size and entnum in sizes.entries and "graceNote" in record.fields:
            size = "full"
        key = (entnum, str(fields.get("noteID")))
        muted = key in sizes.muted
        change = sizes.velocities.get(key, 0)
        silent = unheard or muted or "silent" in fields
        if size or silent or change:
            pitch = replace(pitch, size=size, silent=silent, velocity_change=change)
        out.append(pitch)
    return out


def rest_size(record: Record, sizes: NoteSizes) -> str:
    """The size of a rest, by its entry's percentage."""
    return _named(sizes.entries.get(field_int(record.attrs.get("entnum")) or 0, 100))


def carried_sizes(events: list[Event], stored: list[str | None]) -> list[Event]:
    """`events` with the size of an entry given to the notes after it under its beam.

    `stored` has each entry's own size, None where the file has none.
    """
    out: list[Event] = []
    sizes = {False: "", True: ""}  # a grace note stands inside the beam of the others
    for event, own in zip(events, stored, strict=True):
        role = event.beams[0].type if event.beams else ""
        if role in ("", "begin"):
            sizes[event.is_grace] = ""
        size = sizes[event.is_grace]
        if own is not None:
            sizes[event.is_grace] = own
        elif size and role and event.pitches:
            event = replace(
                event, pitches=tuple(replace(p, size=p.size or size) for p in event.pitches)
            )
        out.append(event)
    return out


def _named(percent: int) -> str:
    return "cue" if percent < 100 else "large" if percent > 100 else ""


def _entnum(record: Record) -> int | None:
    high = field_int(record.attrs.get("cmper1"))
    low = field_int(record.attrs.get("cmper2"))
    return None if high is None or low is None else (high << 16) | low


def _percents(document: EnigmaDocument, tag: str) -> dict[int, int]:
    out: dict[int, int] = {}
    for record in document.details.of_tag(tag):
        entnum, percent = _entnum(record), field_int(record.fields.get("percent"))
        if entnum is not None and percent:
            out[entnum] = percent
    return out
