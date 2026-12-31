"""Trills: the trill sign and the wavy line, as spans from one place to another.

    trill(cmper) -> staff, startMeasure, startEdu, endMeasure, endEdu, kind

An `Sx` of type 14 is a trill sign with a wavy line, type 17 the wavy line alone. Neither names an
entry: each end is a staff, a measure and an EDU position (1024 to a quarter), so `to_ir` puts it on
the note whose onset is nearest. The positions are the shape's graphical ends, a few EDU either side
of a note (8, 30 and 6 in the files that agree with a reference, 3059 for a note at 3072), which is
why the nearest onset is used, not the last one at or before.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, field_int

__all__ = ["TrillLine", "trill_lines"]

_TAG = "trill"
_EDU_PER_WHOLE = 4096


@dataclass(frozen=True, order=True)
class TrillLine:
    """One line; positions are fractions of a whole note from the start of their measure."""

    staff: int
    start_measure: int
    start: Fraction
    end_measure: int
    end: Fraction
    sign: bool
    """Whether the line starts with a trill sign."""


def trill_lines(document: EnigmaDocument) -> tuple[TrillLine, ...]:
    """Every trill line, in the order of its start; copies over the same span count once."""
    out: set[TrillLine] = set()
    for record in document.others.of_tag(_TAG):
        values = [
            field_int(record.fields.get(name))
            for name in ("staff", "startMeasure", "startEdu", "endMeasure", "endEdu")
        ]
        if any(value is None for value in values):
            continue
        staff, start_m, start_edu, end_m, end_edu = (int(value or 0) for value in values)
        if (end_m, end_edu) < (start_m, start_edu):
            end_m, end_edu = start_m, start_edu
        out.add(
            TrillLine(
                staff,
                start_m,
                Fraction(start_edu, _EDU_PER_WHOLE),
                end_m,
                Fraction(end_edu, _EDU_PER_WHOLE),
                record.fields.get("kind") != "line",
            )
        )
    return tuple(sorted(out))
