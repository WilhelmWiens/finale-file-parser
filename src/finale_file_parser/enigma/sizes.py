"""Which notes are drawn small or large, and which are not played.

    entrySize(entnum) -> percent        a whole entry
    noteSize(entnum) -> noteID, percent one note of a chord
    layerAtts(layer) -> playsHidden     what the layer does with its hidden notes

An entry or a note can also say itself that it is not played (`silent`).
"""

from __future__ import annotations

from dataclasses import replace

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.ir import Pitch

__all__ = ["NoteSizes", "rest_size", "sized"]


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
        self.silent_layers = {
            int(record.attrs["cmper"]) + 1
            for record in document.others.of_tag("layerAtts")
            if record.fields.get("playsHidden") == "0"
        }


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
        silent = unheard or "silent" in fields
        out.append(replace(pitch, size=size, silent=silent) if size or silent else pitch)
    return out


def rest_size(record: Record, sizes: NoteSizes) -> str:
    """The size of a rest, by its entry's percentage."""
    return _named(sizes.entries.get(field_int(record.attrs.get("entnum")) or 0, 100))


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
