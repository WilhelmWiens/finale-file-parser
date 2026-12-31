"""Octave shifts (8va and 8vb lines) as spans per staff and measure.

    octaveShift(cmper) -> staff, startMeasure, startEdu, endMeasure, endEdu, kind

A shift names no entry: each end is a staff, a measure and an EDU position (1024 to a quarter
note), like a hairpin. The reader's note on `_SX_OCTAVE_SHIFTS` gives the evidence for the layout.

NotePad 2012 writes the notes under a line at their sounding pitch (an octave above the stored
one under an 8va, below under an 8vb) and the line itself as `<octave-shift>`, so a converter
that keeps the stored pitch is an octave off on every shifted note.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, field_int
from finale_file_parser.ir import OctaveShift

__all__ = ["ShiftSpan", "octave_shift_marks", "octave_shift_spans"]

_TAG = "octaveShift"
_EDU_PER_WHOLE = 4096


@dataclass(frozen=True)
class ShiftSpan:
    """The part of one measure a line covers, as fractions of a whole note from its start."""

    octaves: int
    """+1 under an 8va (sounds an octave higher than written), -1 under an 8vb."""

    start: Fraction | None
    """Where the line begins in this measure; None when it began in an earlier one."""

    end: Fraction | None
    """Where the line ends in this measure; None when it goes on into the next."""


def _shifts(document: EnigmaDocument) -> list[tuple[int, int, int, int, int, str]]:
    out: list[tuple[int, int, int, int, int, str]] = []
    for record in document.others.of_tag(_TAG):
        values = [
            field_int(record.fields.get(name))
            for name in ("staff", "startMeasure", "startEdu", "endMeasure", "endEdu")
        ]
        kind = record.fields.get("kind")
        if not isinstance(kind, str) or any(value is None for value in values):
            continue
        staff, start_m, start_edu, end_m, end_edu = (int(value or 0) for value in values)
        if (end_m, end_edu) < (start_m, start_edu) or end_m - start_m > _MAX_MEASURES:
            continue
        out.append((staff, start_m, start_edu, end_m, end_edu, kind))
    # A copy of a line over the same span (4 identical shapes on one staff in file 7310,
    # which NotePad shifts once) is one line.
    return sorted(set(out))


_MAX_MEASURES = 2000


def octave_shift_spans(document: EnigmaDocument) -> dict[tuple[int, int], tuple[ShiftSpan, ...]]:
    """The lines covering each `(staff, measure)`."""
    out: dict[tuple[int, int], list[ShiftSpan]] = {}
    for staff, start_m, start_edu, end_m, end_edu, kind in _shifts(document):
        octaves = 1 if kind == "down" else -1
        for measure in range(start_m, end_m + 1):
            out.setdefault((staff, measure), []).append(
                ShiftSpan(
                    octaves,
                    Fraction(start_edu, _EDU_PER_WHOLE) if measure == start_m else None,
                    Fraction(end_edu, _EDU_PER_WHOLE) if measure == end_m else None,
                )
            )
    return {key: tuple(items) for key, items in out.items()}


def octave_shift_marks(document: EnigmaDocument) -> dict[tuple[int, int], tuple[OctaveShift, ...]]:
    """The line's start and stop as marks keyed by `(staff, measure)`, in start order."""
    out: dict[tuple[int, int], list[OctaveShift]] = {}
    numbers: dict[int, int] = {}
    for staff, start_m, start_edu, end_m, end_edu, kind in _shifts(document):
        number = 1 if numbers.get(staff, -1) < start_m else 2
        numbers[staff] = end_m
        out.setdefault((staff, start_m), []).append(
            OctaveShift(kind, number, Fraction(start_edu, _EDU_PER_WHOLE))
        )
        out.setdefault((staff, end_m), []).append(
            OctaveShift("stop", number, Fraction(end_edu, _EDU_PER_WHOLE))
        )
    return {key: tuple(items) for key, items in out.items()}
