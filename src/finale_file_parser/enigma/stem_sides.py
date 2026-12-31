"""Which way the stem of a note points on the page.

The stored bit of a stem that is not frozen is what Finale last worked out, and it is often out
of date. This works it out anew, for the signs that stand on the stem's or the notehead's side:

1. a frozen stem keeps its bit;
2. where another layer shows notes or rests in the measure, a layer whose settings (`LA`) say so
   has all its stems up or all down; the second voice of a layer has them down;
3. a grace note is up;
4. else the note of the beam group (or chord) farthest from the middle line decides: below it the
   stems are up, above it down. At equal distance the sum of the group's highest and lowest
   notes decides, and on the line the stems are down.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

__all__ = [
    "LAYER_FIXES_STEMS",
    "LAYER_UP",
    "StemNote",
    "diatonic",
    "middle_line",
    "stems_up",
]

LAYER_FIXES_STEMS = 0x0B80
LAYER_UP = 0x0400
"""Bits of `LA` +10."""

_LETTERS = "CDEFGAB"
_CLEF_NOTES = {"G": ("G", 4), "F": ("F", 3), "C": ("C", 4)}
_MIDDLE = 3
_STEPS_PER_OCTAVE = 7


@dataclass(frozen=True)
class StemNote:
    """What decides the stem of one entry."""

    steps: tuple[int, ...]
    """Each note's place, in diatonic steps from C0; empty for a rest."""

    middle: int
    """The place of the staff's middle line in the clef that holds there."""

    frozen: bool | None = None
    """The direction the file fixes (up is true)."""

    beam: str = ""
    """`begin`, `continue` or `end` of the group's first beam."""

    grace: bool = False
    """It stands beside the notes of a beam; its stem is up unless the layer or the file says no."""


def diatonic(letter: str, octave: int) -> int:
    """Steps from C0 to a written note."""
    return octave * _STEPS_PER_OCTAVE + _LETTERS.index(letter)


def middle_line(sign: str | None, line: int | None, octave: int = 0) -> int:
    """The place of a staff's middle line under a clef; an unknown clef counts as treble."""
    letter, height = _CLEF_NOTES.get(sign or "", _CLEF_NOTES["G"])
    at = line if line is not None and sign in _CLEF_NOTES else 2
    return diatonic(letter, height + octave) + 2 * (_MIDDLE - at)


def stems_up(notes: Sequence[StemNote], fixed: bool | None = None) -> list[bool]:
    """Whether each stem of a layer's measure points up. `fixed`: the direction of the layer."""
    out = [False] * len(notes)
    group: list[int] = []

    def close() -> None:
        shared = _direction([notes[at] for at in group]) if fixed is None else fixed
        for at in group:
            frozen = notes[at].frozen
            out[at] = shared if frozen is None else frozen
        group.clear()

    for index, note in enumerate(notes):
        if note.grace:
            # It stands between the notes of a beam and does not end their group.
            out[index] = fixed is not False if note.frozen is None else note.frozen
            continue
        group.append(index)
        if note.beam not in ("begin", "continue"):
            close()
    close()
    return out


def _direction(group: Sequence[StemNote]) -> bool:
    frozen = [n.frozen for n in group if n.frozen is not None]
    if frozen:
        return frozen[0]
    ends = [(max(n.steps) - n.middle, min(n.steps) - n.middle) for n in group if n.steps]
    if not ends:
        return False
    above, below = max(high for high, _ in ends), -min(low for _, low in ends)
    if above == below:
        return sum(high + low for high, low in ends) < 0
    return above < below
