"""Resolve a document's slurs: which entries each one starts and ends on.

A slur is a *smart shape*: a record naming its first and last entry, and the entries
themselves carry a detail pointing back at the shape. Only a shape an entry points at is
live -- a file keeps stale ones from earlier edits -- so an unattached record is never turned into
a slur.

    smartShape(cmper) -> startEntry, startMeasure, endEntry, endMeasure, side, dashed

A shape also stores the measure of each end. Where a measure is not the one the entry stands in, the
shape was left behind when the music was copied or moved, and neither Finale NotePad 2012 nor this
reader draws it.

Each end carries its shape's id; the exporter turns ids into MusicXML numbers in the order it
writes the notes, because only there is the playing order known.

A slur can run from one layer or staff to another. The exporter writes it where both staves are in
one part (a grand staff): MusicXML pairs a slur inside one part, and a start with no stop makes a
reader drop or stretch it.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.location import EntryLocation
from finale_file_parser.ir import SlurEnd

__all__ = ["slurs_by_entry"]

_SHAPE = "smartShape"


def slurs_by_entry(
    document: EnigmaDocument,
    location: dict[int, tuple[EntryLocation, ...]],
    order: dict[int, int],
) -> dict[int, tuple[SlurEnd, ...]]:
    """`{entnum: (slur end with the shape's id as its number, ...)}` for every live slur.

    `order` maps an entry number to its place in its layer, so a slur drawn backwards is dropped
    rather than emitted as a stop before its start.
    """
    out: dict[int, list[SlurEnd]] = {}
    for record in document.others.of_tag(_SHAPE):
        if record.fields.get("kind") != "slur":
            continue
        shape = field_int(record.attrs.get("cmper"))
        start = field_int(record.fields.get("startEntry"))
        end = field_int(record.fields.get("endEntry"))
        if shape is None or start is None or end is None or start == end:
            continue
        here, there = location.get(start), location.get(end)
        if not here or not there:
            continue
        if not _in_measure(record, "startMeasure", here) or not _in_measure(
            record, "endMeasure", there
        ):
            continue
        same_line = (here[0].staff, here[0].layer) == (there[0].staff, there[0].layer)
        if same_line and order.get(start, 0) >= order.get(end, 0):
            continue
        side = record.fields.get("side")
        out.setdefault(start, []).append(
            SlurEnd(
                "start",
                shape,
                dashed="dashed" in record.fields,
                placement=side if isinstance(side, str) else "",
            )
        )
        out.setdefault(end, []).append(SlurEnd("stop", shape))
    return {entnum: tuple(marks) for entnum, marks in out.items()}


def _in_measure(record: Record, field: str, places: tuple[EntryLocation, ...]) -> bool:
    """Whether the entry stands in the measure the shape stores (a `.musx` stores none here)."""
    stored = field_int(record.fields.get(field))
    return stored is None or any(place.measure == stored for place in places)
