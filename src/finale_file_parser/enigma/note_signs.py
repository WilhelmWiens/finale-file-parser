"""Every sign an articulation record draws on a note, and on which side of it.

    IM (entry detail) -> IX (definition): two characters, a font, a side rule

Finale has one object for staccato dots, bows, fermatas, tremolo strokes, trills, fingerings and
note dynamics: the *articulation*. Which sign it is, is a character of the music font
(`charMain`; `charAlt` is its form for the other side). The side rule is the low three bits of the
flag word at `IX` +10: 0 notehead side, 1 stem side, 2 always above, 3 always below (spec 7.3,
`IX`). A sign drawn as a shape instead of a character (play flags 0x02 / 0x04) is named by
its lines (`enigma.drawn_signs`), if at all.

`enigma.articulations` and `enigma.fingerings` read a narrower table and no side; this module is
what `to_ir` uses.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.drawn_signs import ACCENT, ACCENT_TENUTO, POINT_DOWN, POINT_UP
from finale_file_parser.ir import Sign

__all__ = ["SIGN_CHARACTERS", "note_signs_by_entry", "sign_names"]


def _art(*names: str) -> tuple[tuple[str, str], ...]:
    return tuple(("articulation", name) for name in names)


def _one(kind: str, name: str, text: str = "") -> tuple[tuple[str, str, str], ...]:
    return ((kind, name, text),)


_TABLE: dict[int, tuple[tuple[str, str, str], ...]] = {
    46: _one("articulation", "staccato"),
    62: _one("articulation", "accent"),
    45: _one("articulation", "tenuto"),
    94: _one("articulation", "strong-accent"),
    118: _one("articulation", "strong-accent"),
    249: (("articulation", "accent", ""), ("articulation", "staccato", "")),
    223: (("articulation", "accent", ""), ("articulation", "staccato", "")),
    172: (("articulation", "strong-accent", ""), ("articulation", "staccato", "")),
    232: (("articulation", "strong-accent", ""), ("articulation", "staccato", "")),
    60: _one("articulation", "detached-legato"),
    248: _one("articulation", "detached-legato"),
    171: _one("articulation", "staccatissimo"),
    216: _one("articulation", "staccatissimo"),
    44: _one("articulation", "breath-mark"),
    34: _one("articulation", "caesura"),
    85: _one("fermata", "fermata"),
    117: _one("fermata", "fermata"),
    178: _one("technical", "up-bow"),
    179: _one("technical", "down-bow"),
    43: _one("technical", "stopped"),
    111: _one("technical", "harmonic"),
    33: _one("ornament", "tremolo", "1"),
    64: _one("ornament", "tremolo", "2"),
    190: _one("ornament", "tremolo", "3"),
    103: _one("arpeggiate", "arpeggiate"),
    217: _one("ornament", "trill-mark"),
    126: (("ornament", "wavy-line", ""),),
    109: _one("ornament", "inverted-mordent"),
    77: _one("ornament", "mordent"),
    84: _one("ornament", "turn"),
    112: _one("dynamic", "p"),
    185: _one("dynamic", "pp"),
    184: _one("dynamic", "ppp"),
    80: _one("dynamic", "mp"),
    70: _one("dynamic", "mf"),
    102: _one("dynamic", "f"),
    196: _one("dynamic", "ff"),
    236: _one("dynamic", "fff"),
    234: _one("dynamic", "fp"),
    **{code: _one("technical", "fingering", chr(code)) for code in range(48, 54)},
    40: _one("words", "words", "("),
    41: _one("words", "words", ")"),
    163: _one("words", "words", "3"),
}
"""Music-font character (low byte of `charMain`) -> (kind, MusicXML element, text).

Each row but 77 (the other mordent glyph, seen on no note) is what Finale NotePad 2012 writes for
notes carrying that character; the counts are in the spec, 7.3. MusicXML has no element for the
last three: NotePad writes them as words at the note."""

SIGN_CHARACTERS = frozenset(_TABLE)

_FINGERINGS = frozenset(range(48, 54))
"""The only characters read from a text font."""

_LOW_BYTE = 0xFF
"""A character word can carry bits above the character (0x4046 is `F`)."""

_SIDE_BITS = 0x07
_SIDE_NOTEHEAD = 0
_SIDE_STEM = 1
_SIDE_ABOVE = 2
_SIDE_BELOW = 3
_ABOVE_USES_ALT = 0x2000
_MAIN_IS_SHAPE = 0x02
_ALT_IS_SHAPE = 0x04
_ACROSS_THE_NOTE = 48
"""EVPU: two staff spaces. Of 438 signs nearer than that 427 stay on their side."""
_DOWN_FORMS = {117: "inverted", 118: "down", 232: "down"}
_UP_ACCENTS = frozenset({94, 172})


@dataclass(frozen=True)
class _Definition:
    main: int
    alt: int
    flags: int
    play: int
    text_font: bool
    drawings: tuple[str, str] = ("", "")
    """The signs drawn with lines instead of the two characters (`enigma.drawn_signs`)."""


@dataclass(frozen=True)
class _Stem:
    up: bool
    rest: bool


def note_signs_by_entry(
    document: EnigmaDocument, stems: Mapping[int, bool] = MappingProxyType({})
) -> dict[int, tuple[Sign, ...]]:
    """The signs of each entry, in the order its assignments are stored.

    `stems`: whether the stem of an entry points up on the page (`stem_sides`); an entry it does
    not name counts with its stored bit.

    One definition counts once per entry (a `.mus` stores an assignment twice); two definitions
    that draw the same sign give it twice, as NotePad writes it."""
    definitions = _definitions(document)
    entries = {
        number: _stem(record, stems.get(number))
        for record in document.entries.of_tag("entry")
        if record.attrs
        for number in (int(record.attrs["entnum"]),)
    }
    out: dict[int, dict[tuple[int, str, str, str], Sign]] = {}
    for record in document.details.of_tag("articAssign"):
        entnum = field_int(record.attrs.get("entnum"))
        number = field_int(record.fields.get("articDef"))
        definition = definitions.get(number) if number is not None else None
        if entnum is None or number is None or definition is None:
            continue
        offset = field_int(record.fields.get("vertOff")) or 0
        for sign in _signs(definition, entries.get(entnum, _Stem(False, False)), offset):
            key = (number, sign.kind, sign.name, sign.text)
            out.setdefault(entnum, {}).setdefault(key, sign)
    return {entnum: tuple(signs.values()) for entnum, signs in out.items()}


def sign_names(signs: tuple[Sign, ...]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(articulation and fermata names, fingerings), as `Event` lists them."""
    marks = tuple(s.name for s in signs if s.kind in ("articulation", "fermata"))
    return marks, tuple(s.text for s in signs if s.name == "fingering")


def _placement(definition: _Definition, stem: _Stem, offset: int) -> str:
    """`above` or `below`.

    Sides 2 and 3 are fixed (99 % of NotePad's placements). Sides 0 (notehead) and 1 (stem)
    follow the stem as it is drawn (`stem_sides`), not its stored bit. A negative distance in the
    assignment (`IM` +6) puts the sign across the note, on the other side: any for a fermata, for
    the others one long enough to pass the notehead."""
    side = definition.flags & _SIDE_BITS
    if side == _SIDE_ABOVE:
        return "above"
    if side == _SIDE_BELOW:
        return "below"
    if side not in (_SIDE_NOTEHEAD, _SIDE_STEM):
        return ""
    if stem.rest:
        return "above"
    above = stem.up if side == _SIDE_STEM else not stem.up
    fermata = "fermata" in _names(definition.main)
    if offset < 0 if fermata else offset <= -_ACROSS_THE_NOTE:
        above = not above
    return "above" if above else "below"


def _signs(definition: _Definition, stem: _Stem, offset: int) -> list[Sign]:
    placement = _placement(definition, stem, offset)
    alternative = placement == "below" or (
        placement == "above" and bool(definition.flags & _ABOVE_USES_ALT)
    )
    main_shape = bool(definition.play & _MAIN_IS_SHAPE)
    alt_shape = bool(definition.play & _ALT_IS_SHAPE)
    drawing = definition.drawings[alternative]
    if drawing and (alt_shape if alternative else main_shape):
        found = _drawn_signs(drawing, placement)
        if found:
            return found
    drawn = definition.alt if alternative else definition.main
    if main_shape:
        # Only the other form of the same sign stands in for it (marcato down for up).
        if not alternative or alt_shape or _names(definition.alt) != _names(definition.main):
            return []
        named = definition.alt
    else:
        named = definition.main
        if alternative and alt_shape:
            drawn = named
    entries = _TABLE.get(named & _LOW_BYTE, ())
    if definition.text_font and named & _LOW_BYTE not in _FINGERINGS:
        return []
    out = []
    for kind, name, text in entries:
        form = ""
        if name == "fermata":
            form = _DOWN_FORMS.get(drawn & _LOW_BYTE, "upright")
        elif name == "strong-accent":
            form = _accent_form(drawn & _LOW_BYTE, placement)
        side = "" if kind in ("fermata", "arpeggiate") else placement
        out.append(Sign(kind=kind, name=name, placement=side, type=form, text=text))
    return out


def _drawn_signs(drawing: str, placement: str) -> list[Sign]:
    """The signs of a shape (`mus_document._artic_drawing`), none where it has no name."""
    if drawing in _DRAWINGS:
        return [Sign("articulation", name, placement, form) for name, form in _DRAWINGS[drawing]]
    kind, _, text = drawing.partition(":")
    if kind == "register":
        return [Sign("register", "register", text=text)]
    if kind == "character":
        return [
            Sign(group, name, placement, text=written)
            for group, name, written in _TABLE.get(int(text), ())
            if group == "ornament"
        ]
    if kind in ("rectangle", "circle"):
        # A number is a rehearsal mark, as in an expression (spec 7.4.3); `a2` is words.
        role = "rehearsal" if text.rstrip(".").isdigit() or len(text) == 1 else "words"
        return [Sign(role, role, type=kind, text=text)]
    return []


_DRAWINGS = {
    POINT_UP: (("strong-accent", "up"),),
    POINT_DOWN: (("strong-accent", "down"),),
    ACCENT: (("accent", ""),),
    ACCENT_TENUTO: (("accent", ""), ("tenuto", "")),
}


def _accent_form(glyph: int, placement: str) -> str:
    """`up` for a drawn `^`, `down` for a `v`, wherever it stands; another glyph says nothing."""
    if glyph in _UP_ACCENTS:
        return "up"
    return "down" if glyph in _DOWN_FORMS or placement == "below" else "up"


def _names(character: int) -> set[str]:
    return {name for _, name, _ in _TABLE.get(character & _LOW_BYTE, ())}


def _stem(record: Record, up: bool | None) -> _Stem:
    return _Stem(
        up="upStem" in record.fields if up is None else up,
        rest=record.fields.get("numNotes") == "0" or "positionedRest" in record.fields,
    )


def _definitions(document: EnigmaDocument) -> dict[int, _Definition]:
    out: dict[int, _Definition] = {}
    for record in document.others.of_tag("articDef"):
        if "part" in record.attrs:
            continue
        cmper = field_int(record.attrs.get("cmper"))
        main = field_int(record.fields.get("charMain"))
        if cmper is None or main is None:
            continue
        alt = field_int(record.fields.get("charAlt"))
        side = field_int(record.fields.get("sideFlags"))
        out[cmper] = _Definition(
            main=main,
            alt=main if alt is None else alt,
            # A definition without the word (a `.musx` record read for its character only)
            # has no side to offer.
            flags=_SIDE_STEM if side is None else side,
            play=field_int(record.fields.get("playFlags")) or 0,
            text_font="textFont" in record.fields,
            drawings=(
                str(record.fields.get("mainDrawing") or ""),
                str(record.fields.get("altDrawing") or ""),
            ),
        )
    return out
