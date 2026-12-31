"""Drawn lines (solid or dashed, with or without hooks) as line ends per staff and measure.

    line(cmper) -> staff, startMeasure, startEdu, endMeasure, endEdu, dashed, startHook, endHook

Like a hairpin such a line names no entry: each end is a staff, a measure and an EDU position (1024
to a quarter note). Both ends are always on one staff.
"""

from __future__ import annotations

from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, field_int
from finale_file_parser.ir import LineEnd

__all__ = ["lines_by_measure"]

_TAG = "line"
_EDU_PER_WHOLE = 4096
_MIDDLE_LINE = -48
"""Height of the staff's middle line, in EVPU from its top line."""


def lines_by_measure(document: EnigmaDocument) -> dict[tuple[int, int], tuple[LineEnd, ...]]:
    """The line ends keyed by `(staff, measure)`, in start order. Lines that touch or overlap in
    a measure have different numbers."""
    spans = []
    for record in document.others.of_tag(_TAG):
        values = [
            field_int(record.fields.get(name))
            for name in ("staff", "startMeasure", "startEdu", "endMeasure", "endEdu", "startY")
        ]
        if any(value is None for value in values):
            continue
        staff, start_m, start_edu, end_m, end_edu, height = (int(value or 0) for value in values)
        if (end_m, end_edu) < (start_m, start_edu):
            continue
        hooks = (str(record.fields.get("startHook", "")), str(record.fields.get("endHook", "")))
        dashed = "dashed" in record.fields
        spans.append((staff, start_m, start_edu, end_m, end_edu, dashed, hooks, height))
    out: dict[tuple[int, int], list[LineEnd]] = {}
    open_until: dict[tuple[int, int], int] = {}
    for staff, start_m, start_edu, end_m, end_edu, dashed, hooks, height in sorted(set(spans)):
        number = 1
        while open_until.get((staff, number), 0) >= start_m:
            number += 1
        open_until[staff, number] = end_m
        above = height >= _MIDDLE_LINE
        for role, measure, edu, hook in (
            ("start", start_m, start_edu, hooks[0]),
            ("stop", end_m, end_edu, hooks[1]),
        ):
            out.setdefault((staff, measure), []).append(
                LineEnd(
                    role=role,
                    number=number,
                    offset=Fraction(edu, _EDU_PER_WHOLE),
                    dashed=dashed,
                    hook=hook,
                    plain=dashed and not any(hooks),
                    above=above,
                )
            )
    return {key: tuple(items) for key, items in out.items()}
