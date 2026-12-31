"""Resolve a document's slurs and slides: which entries each one starts and ends on.

A slur is a *smart shape*: a record naming its first and last entry, and the entries
themselves carry a detail pointing back at the shape. Only a shape an entry points at is
live -- a file keeps stale ones from earlier edits -- so an unattached record is never turned into
a slur.

    smartShape(cmper) -> kind, startEntry, startMeasure, endEntry, endMeasure, side, dashed,
                         startNote, endNote

A glissando or slide is stored the same way and also names one note of each entry's chord.

A shape also stores the measure of each end. Where a measure is not the one the entry stands in, the
shape was left behind when the music was copied or moved, and neither Finale NotePad 2012 nor this
reader draws it.

A slur can start and end on one note: a short curve out of it or into it, as for a note that rings
on or a slur from before a repeat. Finale NotePad 2012 writes both ends on that note (239 of 239).

Each end carries its shape's id; the exporter turns ids into MusicXML numbers in the order it
writes the notes, because only there is the playing order known.

A slur can run from one layer or staff to another. The exporter writes it where both staves are in
one part (a grand staff): MusicXML pairs a slur inside one part, and a start with no stop makes a
reader drop or stretch it.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.location import EntryLocation
from finale_file_parser.ir import SlideEnd, SlurEnd

__all__ = ["slides_by_entry", "slurs_by_entry"]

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
        ends = _ends(record, location, order) if record.fields.get("kind") == "slur" else None
        if ends is None:
            continue
        shape, start, end = ends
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


_SLIDES = {"glissando": True, "slide": False}
"""Shape kind -> whether the line is wavy."""


def slides_by_entry(
    document: EnigmaDocument,
    location: dict[int, tuple[EntryLocation, ...]],
    order: dict[int, int],
) -> dict[int, tuple[tuple[int, SlideEnd], ...]]:
    """`{entnum: ((note id, end of the line), ...)}` for every live glissando and slide.

    The end's `note` is still 0: the note id is one of the entry's own, which the caller has.
    """
    out: dict[int, list[tuple[int, SlideEnd]]] = {}
    for record in document.others.of_tag(_SHAPE):
        wavy = _SLIDES.get(str(record.fields.get("kind")))
        ends = _ends(record, location, order, backwards=True) if wavy is not None else None
        if ends is None or wavy is None or ends[1] == ends[2]:
            continue
        shape, start, end = ends
        fields = ("startNote", "endNote")
        if _runs_back(start, end, location, order):
            # A straight line looks the same from either end, and MusicXML starts it at the first.
            start, end, fields = end, start, ("endNote", "startNote")
        for entnum, role, field in ((start, "start", fields[0]), (end, "stop", fields[1])):
            note = field_int(record.fields.get(field)) or 0
            out.setdefault(entnum, []).append((note, SlideEnd(role, shape, 0, wavy)))
    return {entnum: tuple(marks) for entnum, marks in out.items()}


def _runs_back(
    start: int, end: int, location: dict[int, tuple[EntryLocation, ...]], order: dict[int, int]
) -> bool:
    """Whether `end` comes before `start` in the one layer that holds both."""
    here, there = location[start][0], location[end][0]
    if (here.staff, here.layer) != (there.staff, there.layer):
        return False
    return order.get(start, 0) > order.get(end, 0)


def _ends(
    record: Record,
    location: dict[int, tuple[EntryLocation, ...]],
    order: dict[int, int],
    *,
    backwards: bool = False,
) -> tuple[int, int, int] | None:
    """A shape's id and its two entries, or None where it is stale or, unless `backwards`, runs
    from a later entry to an earlier one."""
    shape = field_int(record.attrs.get("cmper"))
    start = field_int(record.fields.get("startEntry"))
    end = field_int(record.fields.get("endEntry"))
    if shape is None or start is None or end is None:
        return None
    here, there = location.get(start), location.get(end)
    if not here or not there:
        return None
    if not _in_measure(record, "startMeasure", here) or not _in_measure(
        record, "endMeasure", there
    ):
        return None
    if not backwards and _runs_back(start, end, location, order):
        return None
    return shape, start, end


def _in_measure(record: Record, field: str, places: tuple[EntryLocation, ...]) -> bool:
    """Whether the entry stands in the measure the shape stores (a `.musx` stores none here)."""
    stored = field_int(record.fields.get(field))
    return stored is None or any(place.measure == stored for place in places)
