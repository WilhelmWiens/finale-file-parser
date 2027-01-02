"""Resolve a document's text repeats: "Fine", "D.C. al Coda" and their kin.

Three records, one of which is a trap:

    textRepeatAssign(measure)  -- a marking is placed here, naming a definition
    textRepeatDef(repnum)      -- how it is drawn
    textRepeatText(repnum)     -- what it says

**`textRepeatText` is a palette, not a list of what the score uses.** Every one
of the 401 corpus documents carries the same nine or so definitions -- "D.C. al
Fine", "D.S. al Coda", "Fine", "To Coda #" -- whether or not it uses any of
them, roughly 400 occurrences each. Reading the palette would put a D.S. in
every score in the corpus. Only an **assignment** puts a marking in the music,
and there are 17 of those, across 10 documents.

`repnum` names the definition, confirmed by what comes back: measure 5 of one
score resolves to "Fine" and measure 10 of another to "D.C. al Coda", which is
not what a wrong link produces. Five of the 17 name a `textRepeatDef` that
exists while its `textRepeatText` does not, so the file simply does not carry
their words.

## What a jump plays

The `.mus` reader writes what playback does into the assignment (`jump`, `target`, `pass`; see
`mus_document._repeat_jump`), and which definition is the segno or the coda (`sign`, known from
the font). This module turns them into the MusicXML `<sound>` attributes:

    mark (a sign without a jump)   segno="M" or coda="M", M being the number of its own measure
    jump to measure 1              dacapo="yes"
    jump back to measure T         dalsegno="T"
    jump ahead to measure T        tocoda="T"
    stop                           fine="yes"

with `time-only` where the pass is not the one MusicXML takes for granted (the first for a jump
back, the second for "to coda" and "fine"). NotePad 2012 writes the same.

A `.musx` carries `action` and `target` under other names, and its definitions have no `fontID`:
its words are emitted, its jumps and signs are not.
"""

from __future__ import annotations

from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.text import plain_text
from finale_file_parser.enigma.text_style import style_of_bits
from finale_file_parser.ir import Jump

__all__ = ["jumps_by_measure"]

_ASSIGN = "textRepeatAssign"
_TEXT = "textRepeatText"

_EDU_PER_WHOLE = 4096

_MAX_GLYPH = 2
"""A marking this short and not alphanumeric is a music-font character rather
than words -- `%` for the segno. See the module docstring."""


def jumps_by_measure(document: EnigmaDocument) -> dict[int, tuple[Jump, ...]]:
    """The text repeats each measure carries, keyed by measure number.

    A measure can hold more than one, and order follows the document.
    """
    definitions = {
        cmper: record
        for record in document.others.of_tag(_TEXT)
        if "part" not in record.attrs
        and (cmper := field_int(record.attrs.get("cmper"))) is not None
    }
    out: dict[int, list[Jump]] = {}
    for record in document.others.of_tag(_ASSIGN):
        if "part" in record.attrs:
            continue
        measure = field_int(record.attrs.get("cmper"))
        repnum = field_int(record.fields.get("repnum"))
        if measure is None or repnum is None:
            continue
        definition = definitions.get(repnum)
        sign = str(definition.fields.get("sign", "")) if definition is not None else ""
        words = _words(definition) if definition is not None and not sign else ""
        sound = _sound(record, measure, sign)
        if not words and not sign and not sound:
            continue
        bits = field_int(definition.fields.get("style")) if definition is not None else None
        style = style_of_bits(
            bits or 0,
            str(definition.fields.get("font", "")) if definition is not None else "",
            (field_int(definition.fields.get("size")) or 0) if definition is not None else 0,
        )
        moves = record.fields.get("jump") in ("to", "stop")
        marks = bool(sign) and record.fields.get("jump") == "mark"
        # Words stand where they are drawn, whatever they do; signs mark the measure.
        at = field_int(record.fields.get("at")) if words else None
        out.setdefault(measure, []).append(
            Jump(
                words=words,
                sign=sign,
                sound=sound,
                at_end=moves or (record.fields.get("atEnd") == "1" and not marks),
                at=None if at is None else Fraction(at, _EDU_PER_WHOLE),
                bold=style.bold,
                italic=style.italic,
                underline=style.underline,
                font=style.font,
                size=style.size,
                fixed=style.fixed,
            )
        )
    return {measure: tuple(items) for measure, items in out.items()}


def _sound(record: Record, measure: int, sign: str) -> tuple[tuple[str, str], ...]:
    """The `<sound>` attributes of one assignment; see the module docstring."""
    kind = record.fields.get("jump")
    on_pass = field_int(record.fields.get("pass")) or 0
    if kind == "mark":
        return ((sign, str(measure)),) if sign else ()
    if kind == "stop":
        action, usual = ("fine", "yes"), 2
    elif kind == "to":
        target = field_int(record.fields.get("target")) or 0
        if target == 1:
            action, usual = ("dacapo", "yes"), 1
        elif target <= measure:
            action, usual = ("dalsegno", str(target)), 1
        else:
            action, usual = ("tocoda", str(target)), 2
    else:
        return ()
    return (action, ("time-only", str(on_pass))) if on_pass > usual else (action,)


def _words(record: Record) -> str:
    """The words of a definition; none for a font glyph."""
    raw = record.fields.get("rptText")
    if not isinstance(raw, str):
        return ""
    text = plain_text(raw).strip()
    if "symbols" in record.fields:  # The font is known.
        return "" if record.fields["symbols"] == "1" and _is_glyph(text) else text
    return "" if _is_glyph(text) else text


def _is_glyph(text: str) -> bool:
    """One or two characters with no letter or digit (`%`, the segno), or one Latin-1 high byte.

    The coda is U+00DE, a single high byte of Maestro that Python calls a letter (file 2474:
    `RT` 8 and 11; NotePad exports `<coda>`)."""
    if len(text) == 1 and 0x7F < ord(text) < 0x100:
        return True
    return len(text) <= _MAX_GLYPH and not any(character.isalnum() for character in text)
