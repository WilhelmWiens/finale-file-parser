"""Resolve a document's slurs: which entries each one starts and ends on.

A slur is a *smart shape*: a record naming its first and last entry, and the entries
themselves carry a detail pointing back at the shape. Only a shape an entry points at is
live -- a file keeps stale ones from earlier edits (19 shape records, 10 of them attached, in the
sample), so an unattached record is never turned into a slur.

    smartShape(cmper) -> startEntry, endEntry

Each end carries its shape's id; the exporter turns ids into MusicXML numbers in the order it
writes the notes, because only there is the playing order known.

Only slurs whose two ends sit on the same staff, with the start played before the end, are
returned: MusicXML pairs a slur inside one part, and a start with no stop makes a reader drop or
stretch it.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, field_int
from finale_file_parser.enigma.location import EntryLocation

__all__ = ["slurs_by_entry"]

_SHAPE = "smartShape"


def slurs_by_entry(
    document: EnigmaDocument,
    location: dict[int, tuple[EntryLocation, ...]],
    order: dict[int, int],
) -> dict[int, tuple[tuple[str, int], ...]]:
    """`{entnum: (("start" | "stop", shape id), ...)}` for every live slur.

    `order` maps an entry number to its playing position, so a slur drawn backwards is dropped
    rather than emitted as a stop before its start.
    """
    out: dict[int, list[tuple[str, int]]] = {}
    for record in document.others.of_tag(_SHAPE):
        if record.fields.get("kind") != "slur":
            continue
        shape = field_int(record.attrs.get("cmper"))
        start = field_int(record.fields.get("startEntry"))
        end = field_int(record.fields.get("endEntry"))
        if shape is None or start is None or end is None or start == end:
            continue
        here, there = location.get(start), location.get(end)
        if not here or not there or here[0].staff != there[0].staff:
            continue
        if order.get(start, 0) >= order.get(end, 0):
            continue
        out.setdefault(start, []).append(("start", shape))
        out.setdefault(end, []).append(("stop", shape))
    return {entnum: tuple(marks) for entnum, marks in out.items()}
