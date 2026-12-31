"""Cross-staff notes: the `CD` entry detail draws single notes of an entry on another staff.

A record is up to several slots of ten bytes: the note's number (note flag bits 16-20) and the
staff it is drawn on. The pitch stays what it is; only the place changes.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.mus_rows import MusRows

__all__ = ["cross_staff_by_entry", "cross_staff_records"]

_SLOT = 10


def cross_staff_records(rows: MusRows) -> list[Record]:
    """`crossStaff` entry details, one a moved note."""
    out: list[Record] = []
    for (tag, high, low), record in rows.details.items():
        if tag != "CD":
            continue
        for inci, at in enumerate(range(0, len(record.payload) - _SLOT + 1, _SLOT)):
            note = int.from_bytes(record.payload[at : at + 2], rows.byte_order)
            staff = int.from_bytes(record.payload[at + 2 : at + 4], rows.byte_order)
            if note and staff:
                out.append(
                    Record(
                        tag="crossStaff",
                        attrs={"entnum": str(high << 16 | low), "inci": str(inci)},
                        text="",
                        fields={"noteID": str(note), "staff": str(staff)},
                    )
                )
    return out


def cross_staff_by_entry(document: EnigmaDocument) -> dict[int, dict[int, int]]:
    """Entry number -> note number -> the staff the note is drawn on."""
    out: dict[int, dict[int, int]] = {}
    for record in document.details.of_tag("crossStaff"):
        entry, note, staff = (
            field_int(value)
            for value in (
                record.attrs.get("entnum"),
                record.fields.get("noteID"),
                record.fields.get("staff"),
            )
        )
        if entry is not None and note is not None and staff is not None:
            out.setdefault(entry, {})[note] = staff
    return out
