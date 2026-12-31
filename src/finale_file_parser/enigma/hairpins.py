"""Hairpins (crescendo and diminuendo) as wedge ends per staff and measure.

    hairpin(cmper) -> staff, startMeasure, startEdu, endMeasure, endEdu, kind

A hairpin names no entry: each end is a staff, a measure and an EDU position (1024 to a quarter
note). The reader's note on the `Sx` types 2 and 3 gives the evidence for the layout.

Only a hairpin on one staff whose end follows its start is returned, because MusicXML pairs a
start with its stop inside one part.
"""

from __future__ import annotations

from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, field_int
from finale_file_parser.ir import Wedge

__all__ = ["wedges_by_measure"]

_TAG = "hairpin"
_EDU_PER_WHOLE = 4096


def wedges_by_measure(document: EnigmaDocument) -> dict[tuple[int, int], tuple[Wedge, ...]]:
    """The wedge ends keyed by `(staff, measure)`, in start order.

    A hairpin still open when the next one starts on the same staff, or ending in the measure the
    next one starts in, keeps its number, so the numbers on one staff never collide.
    """
    spans: list[tuple[int, int, int, int, int, str]] = []
    for record in document.others.of_tag(_TAG):
        values = [
            field_int(record.fields.get(name))
            for name in ("staff", "startMeasure", "startEdu", "endMeasure", "endEdu")
        ]
        kind = record.fields.get("kind")
        if not isinstance(kind, str) or any(value is None for value in values):
            continue
        staff, start_m, start_edu, end_m, end_edu = (int(value or 0) for value in values)
        if (end_m, end_edu) <= (start_m, start_edu):
            continue
        spans.append((staff, start_m, start_edu, end_m, end_edu, kind))
    spans.sort()
    out: dict[tuple[int, int], list[Wedge]] = {}
    open_until: dict[tuple[int, int], tuple[int, int]] = {}
    for staff, start_m, start_edu, end_m, end_edu, kind in spans:
        number = 1
        # Busy until the end of the measure it stops in: an exporter rounds ends to its divisions,
        # so two hairpins meeting inside one measure may land on one spot, and only distinct
        # numbers keep their ends paired.
        while (staff, number) in open_until and open_until[(staff, number)][0] >= start_m:
            number += 1
        open_until[(staff, number)] = (end_m, end_edu)
        out.setdefault((staff, start_m), []).append(
            Wedge(kind, number, Fraction(start_edu, _EDU_PER_WHOLE))
        )
        out.setdefault((staff, end_m), []).append(
            Wedge("stop", number, Fraction(end_edu, _EDU_PER_WHOLE))
        )
    return {key: tuple(items) for key, items in out.items()}
