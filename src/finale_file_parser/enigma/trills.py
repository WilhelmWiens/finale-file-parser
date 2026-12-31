"""Trills: where a trill mark sits, as `(staff, measure) -> offsets within the measure`.

    trill(cmper) -> staff, measure, edu

An `Sx` of type 14 names no entry: it is a staff, a measure and an EDU position (1024 to a
quarter), so `to_ir` puts the mark on the note whose onset is nearest that position. The position
is the shape's graphical start, a few EDU either side of its note (8, 30 and 6 in the files that
agree with a reference, 3059 for a note at 3072), which is why the nearest onset is used, not the
last one at or before. See `mus_document._SX_TRILL` for the evidence. The extension line is not
read.
"""

from __future__ import annotations

from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, field_int

__all__ = ["trills_by_measure"]

_TAG = "trill"
_EDU_PER_WHOLE = 4096


def trills_by_measure(document: EnigmaDocument) -> dict[tuple[int, int], tuple[Fraction, ...]]:
    """Trill positions as fractions of a whole note from the measure start, in document order."""
    out: dict[tuple[int, int], list[Fraction]] = {}
    for record in document.others.of_tag(_TAG):
        staff = field_int(record.fields.get("staff"))
        measure = field_int(record.fields.get("measure"))
        edu = field_int(record.fields.get("edu"))
        if staff is None or measure is None or edu is None:
            continue
        out.setdefault((staff, measure), []).append(Fraction(edu, _EDU_PER_WHOLE))
    return {key: tuple(items) for key, items in out.items()}
