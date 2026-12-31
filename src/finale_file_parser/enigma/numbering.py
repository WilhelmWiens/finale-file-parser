"""Measure numbers: which measures are counted, and from which number.

A document holds numbering regions (`MN`), each a run of measures from `first` up to but not
including `end`, whose first measure has the number `number`. A measure outside every region has
no number: a pickup before a region that starts at measure 2, or the second half of a measure split
at a repeat. NotePad 2012 writes those as `implicit="yes"` with the number 0 (before the first
region) or X1, X2, ...; region and numbers agree with it in 7,343 of 7,395 files.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, field_int

__all__ = ["measure_labels"]


def measure_labels(document: EnigmaDocument, numbers: list[int]) -> dict[int, tuple[str, bool]]:
    """Measure -> (its number as MusicXML writes it, is it counted?).

    Empty where the document has no region. A number that repeats the one right before it (a
    measure split in two, with a second region starting at its second half) is not written twice:
    the second half is uncounted. A region may start again from 1 (a second movement).
    """
    regions = []
    for record in document.others.of_tag("measureNumbers"):
        first, end, number = (field_int(record.fields.get(k)) for k in ("first", "end", "number"))
        if "part" not in record.attrs and None not in (first, end, number):
            regions.append((first or 0, end or 0, number or 0))
    if not regions:
        return {}
    out: dict[int, tuple[str, bool]] = {}
    last: int | None = None
    uncounted = 0
    for index, measure in enumerate(numbers):
        value = next(
            (n + measure - first for first, end, n in regions if first <= measure < end), None
        )
        if value is not None and (last is None or value != last):
            out[measure] = (str(value), True)
            last = value
        elif index == 0:
            out[measure] = ("0", False)
        else:
            uncounted += 1
            out[measure] = (f"X{uncounted}", False)
    return out
