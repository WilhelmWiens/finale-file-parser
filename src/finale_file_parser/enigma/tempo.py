"""Tempo changes: the playback tempo the Tempo Tool sets, as quarter notes per minute.

One record, an `others` row (ETF `AC`, "Tempo") under the measure's cmper, one 12-byte
incidence per change in chronological order:

    tempoChange(measure) -> edu, ratio, unit, flags

    +0 u32 position in the measure, EDU (1024 to a quarter)
    +4 u32 ratio
    +8 u16 unit (1000 in every file seen)
    +10 u16 flags

**Absolute tempo (flag bit 0 clear).** `ratio` is 16.16 fixed point, EDU per `unit` RTU, where
one RTU is a thousandth of a second at `unit` 1000: `bpm = ratio / 65536 * 1000 / unit * 60 /
1024 * 1000`. Evidence: piece 7014 holds 67108 = 60.0 bpm at the start, the same 60.0 again
at the "a tempo" after a ritardando whose 11 steps read 57.9 ... 41.5; piece 7189
holds 89456 = 80.0 bpm and then steps of exactly 0.5 bpm every 256 EDU (79.5, 79.0, ...), which
is a figure nobody would arrive at by accident. A quarter-note beat is assumed because the
record names no beat unit.

**Relative (flag bit 0 set).** `ratio` is a percentage of the current tempo with `unit` 1000 =
100% (750, 2000 and 666 in piece 7128, a swing feel). It carries no
tempo of its own and is not read.

Bit 15 (0x8000) is set on every incidence of piece 7189 and nowhere else seen; its
meaning is not known and it is ignored. Any other flag bit makes the incidence skipped.

A tempo is a score-wide playback fact, so `to_ir` places it on the top staff. A change to the
tempo already in force is dropped.
"""

from __future__ import annotations

from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, field_int
from finale_file_parser.ir import Tempo

__all__ = ["base_tempo", "tempos_by_measure", "bpm_from_ratio"]

_TAG = "tempoChange"
_EDU_PER_WHOLE = 4096
_RELATIVE = 0x0001
_KNOWN_FLAGS = _RELATIVE | 0x8000
_RAMP_EDU = 512
"""A change this close (half a quarter) after the previous one in its measure is a step of a
gradual change, which NotePad 2012 does not write: file 7189 holds 80.0 and
then 79.5, 79.0 ... every 256 EDU and NotePad exports `<sound tempo="80"/>` and no other;
file 7047 holds 11 steps from 57.9 to 41.5 and NotePad
writes only the 60 at the start (three parts) and `rit.` as words."""
_MIN_BPM = 10.0
_MAX_BPM = 500.0


def bpm_from_ratio(ratio: int, unit: int) -> float:
    """Quarter notes per minute for an absolute `ratio` at `unit` RTU."""
    return ratio / 65536 * 1000 / unit * 60 / 1024 * 1000


def base_tempo(document: EnigmaDocument) -> Tempo | None:
    """The tempo playback starts with, from the document options of a `.mus` (`baseTempo`).

    NotePad 2012 writes it as the first measure's `<sound tempo>`, unless a tempo word stands at
    the start, in 6,198 of 6,199 files.
    """
    for record in document.others.of_tag("baseTempo"):
        bpm = field_int(record.fields.get("bpm"))
        beat = field_int(record.fields.get("beat")) or _EDU_PER_WHOLE // 4
        bpm = None if bpm is None else (bpm * beat * 8 // _EDU_PER_WHOLE + 1) // 2
        if bpm is not None and _MIN_BPM <= bpm <= _MAX_BPM:
            return Tempo(Fraction(0), float(bpm))
    return None


def tempos_by_measure(document: EnigmaDocument) -> dict[int, tuple[Tempo, ...]]:
    """Absolute tempo changes keyed by measure, in time order; a repeat of the tempo is dropped."""
    found: list[tuple[int, int, float]] = []
    for record in document.others.of_tag(_TAG):
        measure = field_int(record.attrs.get("cmper"))
        edu = field_int(record.fields.get("edu"))
        ratio = field_int(record.fields.get("ratio"))
        unit = field_int(record.fields.get("unit"))
        flags = field_int(record.fields.get("flags")) or 0
        if measure is None or edu is None or ratio is None or not unit:
            continue
        if flags & _RELATIVE or flags & ~_KNOWN_FLAGS:
            continue
        bpm = round(bpm_from_ratio(ratio, unit), 1)
        if _MIN_BPM <= bpm <= _MAX_BPM:
            found.append((measure, edu, bpm))
    found.sort()
    out: dict[int, list[Tempo]] = {}
    current: float | None = None
    previous: tuple[int, int] | None = None
    for measure, edu, bpm in found:
        step = (
            previous is not None and previous[0] == measure and 0 < edu - previous[1] <= _RAMP_EDU
        )
        previous = (measure, edu)
        if step:
            # One step of a gradual change (a ritardando played as a run of small tempo changes).
            continue
        if bpm == current:
            continue
        current = bpm
        out.setdefault(measure, []).append(Tempo(Fraction(edu, _EDU_PER_WHOLE), bpm))
    return {measure: tuple(items) for measure, items in out.items()}
