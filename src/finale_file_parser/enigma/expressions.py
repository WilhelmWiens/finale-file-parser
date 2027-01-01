"""Which expressions a score actually places, and where.

Three records, and the middle one is a library rather than a list of what is
used:

    measExprAssign(measure)  -- a marking is placed here, on this staff
    textExprDef(cmper)       -- what it is: category, playback level, description
    texts/expression(number) -- what it prints, usually one music-font character

**Only an assignment puts a marking in the music.** Every corpus document ships
the same expression library whether it uses any of it or not -- sixteen
dynamics, a shelf of tempo words -- so reading `textExprDef` alone would print a
fortissimo in every part of every file. The same trap as `textRepeatText`; see
`enigma.jumps`.

## The join

`measExprAssign.textExprID` names the definition, and it holds up: across the
401-document corpus **every** assignment that carries an id resolves --
5,663 through `textExprID` to a `textExprDef` and 91 through `shapeExprID` to a
`shapeExprDef`, with none left dangling. The remaining 7,488 carry no id at all
and place nothing.

Resolved, the corpus yields **6,672 assigned dynamics across 315 documents**,
distributed as real music is rather than as a library is: f 1,715, mf 1,501,
p 1,461, mp 777, ff 420, pp 161, ppp 45, fff 38, ffff 12. A palette read by
mistake would instead give a flat count of about 400 for every entry.

Definition to printed text pairs on **`cmper`**, not `textIDKey` -- see
`docs/formats/expressions-and-dynamics.md` for why, and for how the ten dynamics
came to be named.

## When a glyph counts as a dynamic

Five of the ten dynamic characters are **plain ASCII letters** -- Maestro writes
forte as `f` and mezzo piano as `P` -- so matching the character alone would read
a literal "f" label as a fortissimo. Two signals settle it, and the corpus says
which to trust:

| category | font | glyph in the table | count |
| --- | --- | --- | --- |
| `dynamics` | `^fontMus` | yes | 6,182 |
| `techniqueText` | `^fontMus` | yes | 1,191 |
| `dynamics` | none | yes | 114 |
| `misc` / `tempoMarks` / `expressiveText` | none | yes | 129 |
| anything | `^fontTxt` | **yes** | **0** |

The last row is the useful one: across 401 documents **nothing set in a text
font ever matches the table**, so the font markup never produces a false
dynamic. The 1,191 `techniqueText` rows are user copies of a dynamic glyph filed
in a custom category -- still a dynamic, since it is the Maestro character.

So `marking` is claimed when the glyph is in the table **and** either the text is
set in a music font or the document's own category is `dynamics`. The 129 rows
with neither signal are left unmarked: a bare `f` in `misc` with no font at all
is as likely to be a label as a dynamic, and this project does not guess. The
text is still carried, so nothing is lost.

## Score expressions, and what still does not reach the IR

This module returns 11,732 markings and **11,367 reach a `Measure`**.

**596 of them name no staff at all.** `staffAssign = -1` means the marking belongs
to a **staff list**, and the file says so: all 746 corpus assignments carrying it
also carry `staffGroup` *and* `staffList`, where a positive-staff assignment
almost never does (138 of 11,687). 81 are a second copy of a marking the same
measure already places on a real staff, and this module drops those as redundant;
the remaining **563 are placed on the topmost part** by
`to_ir._place_score_wide`, which explains why that is a convention rather than a
reading. `Expression.score_wide` records the fact so it is not lost in the move.

**365 remain dropped**, all one cause: they are assigned to a staff that holds no
notes anywhere in the document, and one `Part` is built per staff *with music*, so
there is nowhere to put them. Whether such a staff should become an empty part is
a question about part construction, not about expressions.

`tests/enigma/test_expressions_ir_corpus_sweep.py` pins every number here, in
both directions. It exists because the sweep beside it does not catch this: that
one asks `expressions_by_measure` what `expressions_by_measure` found, which is a
reader confirming itself. Measure the delivered object.

## Rehearsal marks

Their label is not in the file: the expression text is the bare `^rehearsal()`
insert, so `plain_text` yields nothing and all 113 corpus assignments were
dropped for having nothing to print. `rehearsalMarkStyle` says how to work it out
-- `measNum` for 99 of them, where the label is the measure number and no
convention is involved, `letters` for 12, numbered by position. See
`_rehearsal_labels`. 90 marks are placed across 10 documents.

## What is not read

**Placement.** `horzEvpuOff` and `vertOff` carry the offsets Finale drew the
marking at. They are not converted: EVPU to tenths is a scaling this project has
not confirmed, and an exporter placing a dynamic at a wrong offset is worse than
one letting the consumer default it.

**Shape expressions.** `shapeExprID` names a drawn shape rather than text --
91 assignments in the corpus. There is nothing to print as text, and this module
carries text markings only.

**A 2001-2005 `.mus`.** The 2011 era is read -- `others` 241 is the definition
and 177 the assignment, see `mus_others` -- and yields 3,022 markings across 186
documents. The DCL era is not: it spells them `^DT` and `^DY`, and only one `DT`
field is decoded (the playback value at `+4`, confirmed 434/434 by the record's
own description). See `mus_document.UNTRANSLATED`.

**A `.mus` expression has no category and no layer.** `categoryID` is not
identified in the 241 record (best offset 20.3%, which is noise) and `layer`
collides with `staffAssign` at `+8`. Both are absent rather than invented, so
`category` is `""` and `layer` is None for every `.mus` expression -- and the
dynamics are still named, because the description does that on its own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from fractions import Fraction

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.metronome import parse_metronome
from finale_file_parser.enigma.text import plain_text
from finale_file_parser.enigma.text_style import (
    TextStyle,
    font_names,
    style_of_bits,
    text_runs,
    text_style,
)
from finale_file_parser.formats.dynamics import (
    DYNAMICS_CATEGORY,
    described_dynamic,
    dynamic_for,
)
from finale_file_parser.ir import (
    DrawnBracket,
    DrawnHairpin,
    Expression,
    MetronomeMark,
    TextRun,
)

__all__ = [
    "EVERY_STAFF",
    "SCORE_WIDE_STAFF",
    "expressions_by_measure",
    "staff_expressions_by_entry",
]

EVERY_STAFF = 0
"""The `staffAssign` the row-based eras write for every score expression: not a staff, and read
as "all of them" (a Finale-made export puts each on every part)."""

SCORE_WIDE_STAFF = -1
"""The `staffAssign` a score expression carries instead of a staff number.

It means "this belongs to a **staff list**", and the file says so: all 746 corpus
assignments carrying it also carry `staffGroup` *and* `staffList`, where a
positive-staff assignment almost never does (138 of 11,687). Kept as the key so
`to_ir` can decide where a score-wide marking goes; nothing downstream should
treat it as a staff.
"""

_ASSIGN = "measExprAssign"
_STAFF_ASSIGN = "staffExprAssign"
_DEF = "textExprDef"
_SHAPE_DEF = "shapeExprDef"
_CATEGORY = "markingsCategory"
_TEXT = "expression"

_REHEARSAL = re.compile(r"\^rehearsal\(\)")
"""The insert that stands where a rehearsal mark's label would be.

The label is not in the file. The expression text is this command and nothing
else, so `plain_text` yields `""` -- correctly, since it has no literal text --
and every one of the corpus's 113 marks was dropped for having nothing to print.
What the file gives instead is `rehearsalMarkStyle`, which says how to work the
label out. See `_rehearsal_labels`.
"""

_MEASURE_NUMBER_STYLE = "measNum"
_LETTER_STYLE = "letters"
_NUMBER_STYLE = "numbers"

_MUSIC_FONT = re.compile(r"\^fontMus\(")
"""EnigmaXML's marker for text set in a music font.

`fontName` cmper 0 is `Maestro` in every corpus document, so a character behind
this markup is a glyph rather than a letter to read.

A `.mus` has no equivalent: its dialect spells the command `^font(` without
saying whether the font is a music one, and it carries no `fontName` records to
resolve the id against. That is why the description is the primary signal -- a
`.mus` dynamic is named from `descStr` alone.
"""


_PROGRAM_CHANGE = "programChange"
"""A change of sound of the MIDI tool (`.mus` `ME`), printed nowhere."""


def expressions_by_measure(
    document: EnigmaDocument,
    placed_staves: set[int] | None = None,
) -> dict[tuple[int, int], tuple[Expression, ...]]:
    """The markings the score places, keyed by `(staff, measure)`.

    A staff and measure can carry more than one, and order follows the document.
    """
    categories = _categories(document)
    definitions = _definitions(document)
    shapes = _definitions(document, _SHAPE_DEF)
    texts = _texts(document)

    on_a_staff = _staffed(document, placed_staves)
    labels = _rehearsal_labels(document, definitions, texts)

    out: dict[tuple[int, int], list[Expression]] = {}
    for record in document.others.of_tag(_ASSIGN):
        # A linked part repeats every assignment. Counting those doubles each
        # marking: 20,606 of the corpus's 33,039 records carry a `part`.
        if "part" in record.attrs:
            continue
        measure = field_int(record.attrs.get("cmper"))
        staff = field_int(record.fields.get("staffAssign"))
        expr_id = field_int(record.fields.get("textExprID"))
        shape_id = field_int(record.fields.get("shapeExprID"))
        if measure is None or staff is None or (expr_id is None and shape_id is None):
            continue
        if expr_id is None or "playsOnly" in record.fields:
            # A drawn shape or a hidden text: of drawings hairpins, framed numbers and words are
            # printed, but either can play something.
            shape = shapes.get(shape_id or 0) if expr_id is None else None
            played = _playback(shape if expr_id is None else definitions.get(expr_id))
            if played is not None and "playsOnly" not in record.fields:
                played = _drawn(played, shape, record)
            if played is not None and (_plays(played) or _shows(played)):
                out.setdefault((staff, measure), []).append(_placed(played, record))
            continue
        definition = definitions.get(expr_id)
        if definition is None:
            continue
        if (
            staff == SCORE_WIDE_STAFF
            and (measure, expr_id) in on_a_staff
            and record.fields.get("keep") != "1"
        ):
            # The same expression is already placed on a real staff in this
            # measure, so the score-wide copy would print it twice. 102 of the
            # corpus's 746 list assignments are this shape.
            continue
        found = texts.get(expr_id)
        # A rehearsal mark of a `.musx` prints a label the file does not store; everything
        # else prints what its text record says.
        label = labels.get(measure) if found is not None and found.is_rehearsal else None
        category = categories.get(field_int(definition.fields.get("categoryID")), "")
        for item in _expressions(definition, found, label, category):
            out.setdefault((staff, measure), []).append(_placed(item, record))
    for record in document.details.of_tag(_PROGRAM_CHANGE):
        staff = field_int(record.attrs.get("cmper1"))
        measure = field_int(record.attrs.get("cmper2"))
        if staff is not None and measure is not None:
            played = Expression(
                text="", category="", program=field_int(record.fields.get("program"))
            )
            out.setdefault((staff, measure), []).append(_placed(played, record))
    return {where: tuple(items) for where, items in out.items()}


def _placed(expression: Expression, record: Record) -> Expression:
    """`expression` with what its assignment to a measure says of its place."""
    return replace(
        expression,
        score_wide=field_int(record.fields.get("staffAssign")) in (SCORE_WIDE_STAFF, EVERY_STAFF),
        layer=field_int(record.fields.get("layer")),
        offset=Fraction(field_int(record.fields.get("position")) or 0, _EDU_PER_WHOLE),
    )


def _expressions(
    definition: Record, found: _Text | None, label: str | None, category: str
) -> list[Expression]:
    """What one use of a definition prints and plays; empty where that is nothing.

    Two for words that end in a tempo sign (`_split_tempo_tail`), else at most one.
    """
    printed = _with_value(found.printed, definition) if found is not None else ""
    played = _playback(definition) or Expression(text="", category=category)
    style = found.style if found is not None else TextStyle()
    played = replace(played, category=category, **style._asdict())
    enclosure = definition.fields.get("enclosure")
    shape = str(enclosure) if enclosure else None
    if label is None and enclosure is not None and _is_rehearsal_label(printed):
        label = printed
    if label is not None:
        # A rectangle or square is what a rehearsal mark has anyway.
        rounded = shape if shape in ("oval", "circle") else None
        return [replace(played, text=label, is_rehearsal=True, enclosure=rounded)]
    if found is not None and found.symbol and printed in _FERMATAS:
        return [replace(played, fermata=_FERMATAS[printed])]
    if found is not None and found.symbol and printed in _JUMP_SIGNS:
        return [replace(played, sign=_JUMP_SIGNS[printed])]
    marking = _marking(
        printed,
        category=category,
        in_music_font=found.in_music_font if found is not None else False,
        description=str(definition.fields.get("descStr") or ""),
    )
    mark = found.metronome if found is not None else None
    out: list[Expression] = []
    if mark is None and marking is None:
        head, tail = _split_tempo_tail(printed)
        if tail is not None:
            if head:
                out.append(
                    Expression(
                        text=head,
                        category=category,
                        enclosure=shape,
                        **style._asdict(),
                    )
                )
            printed, mark = "", tail
    if found is not None and found.symbol and marking is None and mark is None:
        # One glyph in a music font that names no dynamic: the tempo-change signs, the accent
        # glyphs this project does not name (`S`, `§`). NotePad exports none of them as words
        # (file 6728: 7 `S`, no words). A lone `S` in a text font is a
        # word and stays (file 6466).
        printed = ""
    # An expression with nothing to print, no name and nothing to play is not a marking: 461
    # corpus assignments resolve to a definition with no text record and no naming description.
    if printed or marking is not None or mark is not None or _plays(played):
        out.append(
            replace(
                played,
                text=printed,
                marking=marking,
                metronome=mark,
                literal=found is not None and found.literal,
                enclosure=shape,
                runs=found.runs if found is not None and found.printed == printed else (),
            )
        )
    return out


_EDU_PER_WHOLE = 4096
_EDU_PER_QUARTER = 1024
_PLAYS_TEMPO = 1
_PLAYS_VELOCITY = 2
_PLAYS_PROGRAM = 0xC0
_PROGRAMS = 128


def _playback(definition: Record | None) -> Expression | None:
    """What a definition plays, as an expression with no text; `None` without a definition.

    A `.mus` definition says what its value is (`playType`): beats per minute, the beat being
    `beat` EDU long, a key velocity or a General MIDI program from 0. The others (transposition,
    controllers, pressure, pitch wheel) are not carried. A `.musx` value is kept as `velocity`,
    without the claim that it plays.
    """
    if definition is None:
        return None
    value = field_int(definition.fields.get("value"))
    kind = field_int(definition.fields.get("playType"))
    if kind is None:
        return Expression(text="", category="", velocity=value)
    if value and kind == _PLAYS_VELOCITY:
        return Expression(text="", category="", velocity=value, plays_velocity=True)
    if kind == _PLAYS_PROGRAM and value is not None and value < _PROGRAMS:
        return Expression(text="", category="", program=value)
    if value and kind == _PLAYS_TEMPO:
        beat = field_int(definition.fields.get("beat")) or _EDU_PER_QUARTER
        tempo = (2 * value * beat + _EDU_PER_QUARTER) // (2 * _EDU_PER_QUARTER)
        if 0 < tempo <= _MAX_TEMPO:
            return Expression(text="", category="", tempo=tempo)
    return Expression(text="", category="")


def _drawn(played: Expression, definition: Record | None, record: Record) -> Expression:
    """`played` with what the drawing of a shape expression shows, as far as it has a name."""
    sign = str(definition.fields.get("drawnSign") or "") if definition is not None else ""
    played = replace(
        played,
        hairpin=_hairpin(definition, record),
        bracket=_bracket(definition, record),
        drawn_sign=sign,
        register=str(definition.fields.get("register") or "") if definition is not None else "",
    )
    text = str(definition.fields.get("drawnText") or "") if definition is not None else ""
    frame = str(definition.fields.get("drawnFrame") or "") if definition is not None else ""
    bits = field_int(definition.fields.get("drawnStyle")) if definition is not None else None
    style = style_of_bits(bits or 0)
    played = replace(played, **style._asdict())
    if frame and _is_rehearsal_label(text):
        rounded = frame if frame == "circle" else None
        return replace(played, text=text, is_rehearsal=True, enclosure=rounded)
    if text and not frame:
        return replace(played, text=text)
    return played


def _shows(expression: Expression) -> bool:
    return bool(
        expression.text
        or expression.drawn_sign
        or expression.register
        or expression.hairpin
        or expression.bracket
    )


def _hairpin(definition: Record | None, record: Record) -> DrawnHairpin | None:
    """The hairpin a shape expression draws, with the shift of this use of it."""
    if definition is None or "hairpin" not in definition.fields:
        return None
    shift = field_int(record.fields.get("shift")) or 0
    left, right = (
        field_int(definition.fields.get(name)) or 0 for name in ("hairpinLeft", "hairpinRight")
    )
    return DrawnHairpin(str(definition.fields["hairpin"]), left + shift, right + shift)


def _bracket(definition: Record | None, record: Record) -> DrawnBracket | None:
    if definition is None or "bracketLeft" not in definition.fields:
        return None
    shift = field_int(record.fields.get("shift")) or 0
    left, right = (
        field_int(definition.fields.get(name)) or 0 for name in ("bracketLeft", "bracketRight")
    )
    ends = str(definition.fields.get("bracketEnds") or "")
    return DrawnBracket(left + shift, right + shift, opens="[" in ends, closes="]" in ends)


def _plays(expression: Expression) -> bool:
    return bool(expression.tempo or expression.plays_velocity or expression.program is not None)


def _with_value(printed: str, definition: Record) -> str:
    """A `.mus` text that is only `#` prints the definition's playback value (`DT` +4)."""
    value = field_int(definition.fields.get("value"))
    if printed != "#" or not value or "playType" not in definition.fields:
        return printed
    return str(value)


_FERMATAS = {"U": "upright", "u": "inverted"}
"""The music font's fermata, above and below the staff: a text of this one letter puts a fermata
on a note (NotePad writes one in 772 of 781 measures with such a mark)."""


_JUMP_SIGNS = {"%": "segno", "\xde": "coda"}
"""The same two music-font characters as in a text repeat (`mus_document._REPEAT_SIGNS`)."""


_TEMPO_TAIL = re.compile(
    "^(.*?)\\s*([whqex\xa9](?: ?k)?\\s*\xc8"
    "\\s*[0-9\xbc\xc1\xaa\xa3\xa2\xb0\xa4\xa6\xa5\xbb]{1,3})$",
    re.DOTALL,
)
"""Words followed by a Maestro tempo sign in the same text (`Tranquillo qÈÁ¼¼`: `Tranquillo` in
the text font, then quarter = 100 in Maestro). 0xC8 is Maestro's equals sign, no letter of these
texts' words; NotePad 2012 writes the words and a `<metronome>`."""


def _split_tempo_tail(text: str) -> tuple[str, MetronomeMark | None]:
    """`text` as its words and the tempo sign that ends it, if one does."""
    found = _TEMPO_TAIL.match(text)
    if found is None:
        return text, None
    mark = parse_metronome(found.group(2).encode("latin-1"))
    return (found.group(1), mark) if mark is not None else (text, None)


_MAX_TEMPO = 400
_MAX_LABEL = 2


def _is_rehearsal_label(printed: str) -> bool:
    """Is this text, which has a frame, a rehearsal mark rather than framed words?

    A `.mus` stores a rehearsal mark's letter as plain text and says only that there is a frame
    around it (`DT` flag 0x08, `De`). One or two characters (`A`, `12`, `1.`) are a label, more
    (`Vers 1`, `Solo`) are words: so NotePad 2012 has them, 3,419 of 3,419.
    """
    return 0 < len(printed) <= _MAX_LABEL and any(c.isalnum() for c in printed)


def staff_expressions_by_entry(document: EnigmaDocument) -> dict[int, tuple[Expression, ...]]:
    """Staff expressions (ETF `ED`): markings attached to one entry, keyed by entry number.

    A `staffExprAssign` names the same definition and text as a score expression
    (`measExprAssign.textExprID`): `ED(0,1460) 4 -3 -171` is expression 4, offset (-3, -171). It
    belongs to an entry rather than a measure, so it sits on that note. A rehearsal mark is not
    read here (its label is a measure property), and nor is an entry that no staff places.
    """
    categories = _categories(document)
    definitions = _definitions(document)
    shapes = _definitions(document, _SHAPE_DEF)
    texts = _texts(document)
    out: dict[int, list[Expression]] = {}
    for record in document.details.of_tag(_STAFF_ASSIGN):
        high = field_int(record.attrs.get("cmper1"))
        low = field_int(record.attrs.get("cmper2"))
        entry = None if high is None or low is None else (high << 16) | low
        expr_id = field_int(record.fields.get("textExprID"))
        if entry is None:
            continue
        if expr_id is None:
            shape = shapes.get(field_int(record.fields.get("shapeExprID")) or 0)
            played = _playback(shape)
            if played is not None:
                played = _drawn(played, shape, record)
                if _plays(played) or _shows(played):
                    out.setdefault(entry, []).append(played)
            continue
        definition = definitions.get(expr_id)
        found = texts.get(expr_id)
        if definition is None or (found is not None and found.is_rehearsal):
            continue
        category = categories.get(field_int(definition.fields.get("categoryID")), "")
        items = _expressions(definition, found, None, category)
        if items:
            out.setdefault(entry, []).extend(items)
    return {entry: tuple(items) for entry, items in out.items()}


def _rehearsal_labels(
    document: EnigmaDocument, definitions: dict[int, Record], texts: dict[int, _Text]
) -> dict[int, str]:
    """Measure -> the label its rehearsal mark prints.

    A mark placed on several staves of one measure is **one** mark, so the label
    is keyed by measure: numbering per assignment would give the same bar two
    different letters.

    Three styles, and only one of them needs a convention:

    * `measNum` -- the label *is* the measure number. 99 of the corpus's 113
      marks, and nothing is guessed.
    * `numbers` -- the mark's position, counting from 1.
    * `letters` -- A, B, C in measure order. 12 corpus marks. This is the
      convention, and it is Finale's own; past Z it continues AA, AB.

    A mark whose definition gives no style is left out rather than defaulted:
    two corpus marks are that shape, and inventing a label for them would put a
    letter in the score that the file does not ask for.
    """
    styles: dict[int, str] = {}
    for record in document.others.of_tag(_ASSIGN):
        if "part" in record.attrs:
            continue
        measure = field_int(record.attrs.get("cmper"))
        expr_id = field_int(record.fields.get("textExprID"))
        if measure is None or expr_id is None or expr_id not in texts:
            continue
        if not texts[expr_id].is_rehearsal:
            continue
        definition = definitions.get(expr_id)
        style = str(definition.fields.get("rehearsalMarkStyle")) if definition else ""
        if style in (_MEASURE_NUMBER_STYLE, _LETTER_STYLE, _NUMBER_STYLE):
            styles.setdefault(measure, style)

    out: dict[int, str] = {}
    for position, measure in enumerate(sorted(styles)):
        style = styles[measure]
        if style == _MEASURE_NUMBER_STYLE:
            out[measure] = str(measure)
        elif style == _NUMBER_STYLE:
            out[measure] = str(position + 1)
        else:
            out[measure] = _letter(position)
    return out


def _letter(position: int) -> str:
    """A, B, ... Z, AA, AB -- the spreadsheet-column sequence Finale uses."""
    letters = ""
    position += 1
    while position:
        position, remainder = divmod(position - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


def _staffed(
    document: EnigmaDocument, placed_staves: set[int] | None = None
) -> set[tuple[int, int]]:
    """(measure, expression id) pairs already assigned to a real staff.

    A score expression is drawn once; where the document also assigns the same
    expression to a staff in that measure, the score-wide copy is redundant.
    """
    out: set[tuple[int, int]] = set()
    known = {field_int(r.attrs.get("cmper")) for r in document.others.of_tag("staffSpec")}
    for record in document.others.of_tag(_ASSIGN):
        if "part" in record.attrs:
            continue
        staff = field_int(record.fields.get("staffAssign"))
        measure = field_int(record.attrs.get("cmper"))
        expr_id = field_int(record.fields.get("textExprID"))
        if staff is None or staff < 0 or measure is None or expr_id is None:
            continue
        if staff and placed_staves is not None and staff not in placed_staves:
            # A copy on a staff no part is made from (a part file keeps the whole score's marks)
            # shows nothing, so the score-wide copy beside it is not redundant.
            continue
        if staff and known and staff not in known:
            # A staff-list number no `DC` defines (file 118: 41), not a staff: it does not
            # stand for the score-wide copy beside it, which NotePad prints (`Vers I`).
            continue
        out.add((measure, expr_id))
    return out


def _categories(document: EnigmaDocument) -> dict[int | None, str]:
    """categoryID -> the type the document itself gives it.

    `dynamics`, `tempoMarks`, `techniqueText` and the rest are the file's own
    words. Nothing here is inferred from what a marking looks like.
    """
    out: dict[int | None, str] = {}
    for record in document.others.of_tag(_CATEGORY):
        kind = record.fields.get("categoryType")
        if isinstance(kind, str):
            out[field_int(record.attrs.get("cmper"))] = kind
    return out


def _definitions(document: EnigmaDocument, tag: str = _DEF) -> dict[int, Record]:
    out: dict[int, Record] = {}
    for record in document.others.of_tag(tag):
        if "part" in record.attrs:
            continue
        cmper = field_int(record.attrs.get("cmper"))
        if cmper is not None:
            out[cmper] = record
    return out


def _marking(text: str, *, category: str, in_music_font: bool, description: str) -> str | None:
    """The readable dynamic this expression is, or None if it is not one.

    Three signals, strongest first:

    1. **The description names it.** `'fortissimo (velocity = 101)'` is the file
       saying which dynamic this is, in words. No glyph or font reasoning can
       beat that, and it is what named the table in the first place. It is also
       the only signal a `.mus` document offers: that container has no
       `^fontMus` markup and its category is not decoded.
    2. **The glyph is in the table and set in a music font.** For a `.musx`,
       where the markup distinguishes.
    3. **The glyph is in the table and the document's own category is
       `dynamics`.**

    Anything else is left unnamed -- see "When a glyph counts as a dynamic" in
    the module docstring for the counts behind the rule.
    """
    described = described_dynamic(description)
    if described is not None:
        return described.marking
    entry = dynamic_for(text)
    if entry is None:
        return None
    if in_music_font or category == DYNAMICS_CATEGORY:
        return entry.marking
    return None


@dataclass(frozen=True)
class _Text:
    """What one expression text record says, once its markup has been read."""

    printed: str
    """The literal characters, markup stripped. Empty for a rehearsal mark,
    whose text is only an insert command."""

    in_music_font: bool
    """The font matters because five dynamics are plain letters."""

    is_rehearsal: bool
    """The text is the `^rehearsal()` insert, so the label has to be worked out."""

    metronome: MetronomeMark | None = None
    """A `.mus` tempo mark set in a music font (`enigma.metronome`)."""

    symbol: bool = False
    """A `.mus` text of one glyph set in a music-symbol font. One that names no dynamic (the
    fermata `u`, the tempo-change signs, the accent `S`) is a sign, not a word
    (`mus_document._in_symbol_font`)."""

    literal: bool = False
    """A `.mus` text of punctuation in a text font: printed as words, not taken for a glyph."""

    style: TextStyle = TextStyle()
    """The definition's own (`style`, a `.mus` up to 2003) or the markup's."""

    runs: tuple[TextRun, ...] = ()


def _texts(document: EnigmaDocument) -> dict[int, _Text]:
    """Expression number -> what its text record says.

    The markup is kept long enough to answer both questions it decides -- which
    font, and whether the label is an insert -- and then discarded.
    """
    fonts = font_names(document)
    out: dict[int, _Text] = {}
    for record in document.texts.records:
        if record.tag != _TEXT or "part" in record.attrs:
            continue
        number = field_int(record.attrs.get("number"))
        if number is None:
            continue
        markup = record.text or ""
        bits = field_int(record.fields.get("style"))
        out[number] = _Text(
            printed=plain_text(markup),
            runs=text_runs(markup, plain_text(markup), fonts=fonts) if bits is None else (),
            in_music_font=bool(_MUSIC_FONT.search(markup)),
            is_rehearsal=bool(_REHEARSAL.search(markup)),
            symbol=record.fields.get("symbol") == "1",
            literal=record.fields.get("literal") == "1",
            style=text_style(markup, fonts)
            if bits is None
            else style_of_bits(
                bits,
                str(record.fields.get("font", "")),
                field_int(record.fields.get("size")) or 0,
            ),
            metronome=_read_metronome(str(record.fields.get("metronome") or "")),
        )
    return out


def _read_metronome(field: str) -> MetronomeMark | None:
    """The `;`-joined mark `mus_document._metronome_field` stores in an expression record."""
    if not field:
        return None
    unit, dots, per_minute, unit2, dots2, parentheses = field.split(";")
    return MetronomeMark(
        unit,
        int(dots),
        int(per_minute) if per_minute else None,
        unit2 or None,
        int(dots2),
        parentheses == "1",
    )
