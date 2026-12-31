"""Key and time signatures one staff has for itself in one measure.

A `.mus` keeps them in `FL(staff, measure)` and EnigmaXML in `floats`; both hold a whole key and a
whole time signature and say with a flag each which of the two is meant. The staff has to allow it
as well: `IS` +22 bit 0x8000 (own key) and 0x4000 (own time). Finale leaves the rows in the file
when the staff's switch is turned off again; six pieces have such rows with another key, and Finale
NotePad 2012 writes the measure's key there. The record speaks for its own measure only: without
one the staff has the measure's key and time.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, Record
from finale_file_parser.enigma.models import CorruptScoreError
from finale_file_parser.enigma.mus_rows import MusRows
from finale_file_parser.enigma.timesig import PrintedTime, TimeSignature, read_time_signature

__all__ = ["floating_records", "staff_keys", "staff_times"]

_FLOATS = "floats"
_KEY, _BEATS, _UNIT, _FLAGS = 0, 2, 4, 8
_OWN_TIME = 0x0400
_OWN_KEY = 0x0800
_STAFF_FLAGS = 22
_STAFF_OWN_TIME = 0x4000
_STAFF_OWN_KEY = 0x8000


def floating_records(rows: MusRows) -> list[Record]:
    """The `FL` rows as EnigmaXML `floats` records."""
    out: list[Record] = []
    for (tag, staff, measure), row in rows.details.items():
        if tag != "FL" or len(row.payload) < _FLAGS + 2:
            continue
        key, beats, unit, flags = (
            int.from_bytes(row.payload[at : at + 2], rows.byte_order)
            for at in (_KEY, _BEATS, _UNIT, _FLAGS)
        )
        spec = rows.others.get(("IS", staff))
        allowed = spec.payload[_STAFF_FLAGS : _STAFF_FLAGS + 2] if spec is not None else b""
        switches = int.from_bytes(allowed, rows.byte_order)
        fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {}
        if flags & _OWN_KEY and switches & _STAFF_OWN_KEY:
            fields["hasKey"] = ""
            fields["keySig"] = Record(tag="keySig", attrs={}, text="", fields={"key": str(key)})
        if flags & _OWN_TIME and switches & _STAFF_OWN_TIME and beats and unit:
            fields |= {"hasTime": "", "beats": str(beats), "divbeat": str(unit)}
        if fields:
            attrs = {"cmper1": str(staff), "cmper2": str(measure)}
            out.append(Record(tag=_FLOATS, attrs=attrs, text="", fields=fields))
    return out


def _floats(document: EnigmaDocument, flag: str) -> dict[tuple[int, int], Record]:
    return {
        (int(record.attrs["cmper1"]), int(record.attrs["cmper2"])): record
        for record in document.details.of_tag(_FLOATS)
        if "part" not in record.attrs and flag in record.fields
    }


def staff_keys(document: EnigmaDocument) -> dict[tuple[int, int], int]:
    """The raw key of each (staff, measure) that has its own; no `keySig` is C major, as in
    `measSpec`."""
    out: dict[tuple[int, int], int] = {}
    for place, record in _floats(document, "hasKey").items():
        signature = record.fields.get("keySig")
        raw = signature.fields.get("key") if isinstance(signature, Record) else "0"
        if not isinstance(raw, str) or not raw.lstrip("-").isdigit():
            raise CorruptScoreError(f"floats {place} has no readable key: {raw!r}")
        out[place] = int(raw)
    return out


def staff_times(
    document: EnigmaDocument, measures: dict[int, PrintedTime]
) -> dict[tuple[int, int], PrintedTime]:
    """The time signature of each (staff, measure) that has its own, as it is printed.

    `measures` gives what the measure prints: a staff whose signature is the measure's keeps that
    form (common or cut, hidden).
    """
    out: dict[tuple[int, int], PrintedTime] = {}
    for place, record in _floats(document, "hasTime").items():
        signature: TimeSignature = read_time_signature(record)
        shared = measures.get(place[1])
        if shared is not None and shared.signature == signature:
            continue
        out[place] = PrintedTime(signature, hidden=shared is not None and shared.hidden)
    return out
