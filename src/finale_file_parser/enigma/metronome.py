"""A tempo mark set in a music font: a note glyph, an equals sign and a number (`q = 112`).

Finale NotePad 2012 exports these as `<metronome>`, not as `<words>`; the file stores them as
a run of Maestro (or Petrucci) bytes in the expression's inline text:

    71 c8 c1 c1 aa      q = 112     (`q` the quarter note, 0xC8 the equals sign)
    71 6b c8 b0 b0      q. = 55     (`k` the augmentation dot)
    71 6b c8 71         q. = q      (a metric modulation: two beat units, no number)
    f2 31 31 32         q = 112     (0xF2 is "q =" in one glyph, then the number in ASCII)
    28 71 c8 a6 aa 29   (q = 72)    (parentheses)

The digits are Maestro's own codes (0xC1 `1`, 0xBC `0`, 0xAA `2`, 0xA3 `3`, 0xA2 `4`, 0xB0 `5`,
0xA4 `6`, 0xA6 `7`, 0xA5 `8`, 0xBB `9`), or plain ASCII after 0xF2. Read off 25 files whose
exports carry `<per-minute>` (one file: 55, 100, 104, 112, 70, 72, 88, 90, 96;
the playback word of the definition agrees in every one).
"""

from __future__ import annotations

from finale_file_parser.ir import MetronomeMark

__all__ = ["parse_metronome"]

_EQUALS = 0xC8
_QUARTER_EQUALS = 0xF2
_DOT = 0x6B
_NOTES = {
    0x77: "whole",
    0x68: "half",
    0x71: "quarter",
    0xA9: "quarter",  # a Mac file's glyph (`©ÈÁ¼¥`: NotePad 2012 writes quarter = 108)
    0x65: "eighth",
    0x78: "16th",
}
_MAESTRO_DIGITS = {
    0xBC: 0,
    0xC1: 1,
    0xAA: 2,
    0xA3: 3,
    0xA2: 4,
    0xB0: 5,
    0xA4: 6,
    0xA6: 7,
    0xA5: 8,
    0xBB: 9,
}


def _unit(raw: bytes, at: int) -> tuple[str, int, int] | None:
    """A note glyph and its dots from `at`: `(unit, dots, next index)`."""
    if at >= len(raw) or raw[at] not in _NOTES:
        return None
    unit = _NOTES[raw[at]]
    at += 1
    dots = 0
    if raw[at : at + 2] == bytes([0x20, _DOT]):
        at += 1  # one space may stand between a note and its dot (`q k = q`, file 2445)
    while at < len(raw) and raw[at] == _DOT:
        dots += 1
        at += 1
    return unit, dots, at


def _skip_spaces(raw: bytes, at: int) -> int:
    while at < len(raw) and raw[at] == 0x20:
        at += 1
    return at


def parse_metronome(raw: bytes) -> MetronomeMark | None:
    """The mark a run of music-font bytes spells, or None when it is anything else."""
    at = 0
    parentheses = raw[:1] == b"("
    if parentheses:
        at = 1
    end = len(raw) - 1 if parentheses and raw[-1:] == b")" else len(raw)
    raw = raw[:end]
    first = raw[at : at + 1]
    if first and first[0] == _QUARTER_EQUALS:
        unit, dots = "quarter", 0
        at += 1
    else:
        found = _unit(raw, at)
        if found is None:
            return None
        unit, dots, at = found
        at = _skip_spaces(raw, at)
        if at >= len(raw) or raw[at] != _EQUALS:
            return None
        at += 1
    at = _skip_spaces(raw, at)
    second = _unit(raw, at)
    if second is not None:
        unit2, dots2, at = second
        if at != len(raw):
            # A dot set apart by two spaces is not read (`q = q  k` in file 2216: 6 marks,
            # NotePad exports neither a metronome nor words; `q = qk` in piece 1132,
            # exported with the dot on the second unit).
            return None
        return MetronomeMark(unit, dots, None, unit2, dots2, parentheses)
    number = 0
    count = 0
    while at < len(raw):
        byte = raw[at]
        if 0x30 <= byte <= 0x39:  # noqa: PLR2004
            digit = byte - 0x30
        elif byte in _MAESTRO_DIGITS:
            digit = _MAESTRO_DIGITS[byte]
        else:
            return None
        number = number * 10 + digit
        count += 1
        at += 1
    if not 1 <= count <= 3 or number <= 0:  # noqa: PLR2004
        return None
    return MetronomeMark(unit, dots, number, None, 0, parentheses)
