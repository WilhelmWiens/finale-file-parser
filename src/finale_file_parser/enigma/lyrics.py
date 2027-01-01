"""Resolve a document's lyrics: which syllable each entry sings.

Enigma splits a lyric in two. The **text** is one blob per verse in the `texts`
pool, syllabified with hyphens (`An-gels we have heard on high`). The
**assignment** is an entry detail carrying a verse number and a 1-based index
into that verse's syllables. Nothing stores the syllables themselves, so the
join is: tokenise the verse, then index it.

    lyrDataVerse(entnum) -> lyricNumber, syll  ->  verse(number) syllable syll

Verified against the corpus: the syllables of "O Holy Night" verse 1 land on
consecutive entries in playing order, exactly as sung.

**`syllabic` is derived, not stored.** MusicXML needs to know whether a syllable
begins, continues or ends a word, and Enigma records only the hyphens. A hyphen
after a syllable means the word continues; one before means it was continued
into. That derivation is the part of this module most likely to be subtly wrong,
so it is what the tests concentrate on.

Both containers reach here through the same `EnigmaDocument`, so this module
knows nothing about either.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from enum import Enum

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.text import plain_text
from finale_file_parser.enigma.text_fonts import symbol_font_of_text
from finale_file_parser.enigma.text_style import TextStyle, font_names, text_style

__all__ = ["Lyric", "LyricKind", "Syllabic", "lyrics_by_entry", "verse_syllables"]

_LYRIC_DETAILS = {
    "lyrDataVerse": "verse",
    "lyrDataChorus": "chorus",
    "lyrDataSection": "section",
}
"""Each entry-detail tag and the texts-pool tag it indexes into.

`lyrDataChorus` is included for symmetry with Enigma's own vocabulary; no corpus
document uses one, so that path is exercised only by unit tests.
"""

_HYPHEN = "-"
_VERSE_NUMBER = re.compile(r"\d+\.")

_BLANK = " \xa0"

_WORDS = re.compile(r"[ \t\r\n]+")
"""Where a syllable ends: ASCII whitespace, **not** the non-breaking space.

Finale joins words with a non-breaking space into one syllable, so `1.<NBSP>Weiß` is a single
syllable sung on one note -- the verse number rides on the first word. Across 7,397 files, with
the text's tokens counted this way the highest syllable any note references equals the token count
in 2,700 of 2,787 verses (97%); splitting on the NBSP as `str.split()` does is one syllable too
many in 2,078 of them, which put the first word on the second note."""


class LyricKind(Enum):
    """Which of Enigma's three parallel lyric tracks a syllable belongs to."""

    VERSE = "verse"
    CHORUS = "chorus"
    SECTION = "section"


class Syllabic(Enum):
    """Where a syllable sits within its word, in MusicXML's vocabulary."""

    SINGLE = "single"
    BEGIN = "begin"
    MIDDLE = "middle"
    END = "end"


@dataclass(frozen=True)
class Lyric:
    """One syllable sung by one entry, in one verse."""

    kind: LyricKind
    number: int
    """Verse number, as Enigma's `lyricNumber`. MusicXML's `<lyric number=...>`."""

    text: str
    syllabic: Syllabic
    extend: bool
    """A word extension -- the line drawn under a held syllable (a melisma)."""

    extend_length: int = 0
    """The line's length in EVPUs where the file states one (the row-based eras), else 0."""

    extend_events: int = 0
    """How many entries after this one the line covers, where a shape names the last, else 0."""

    offset: tuple[int, int] = (0, 0)
    """How far right and up of its place the syllable was moved, EVPU."""

    line: int = 0
    """0 for the verse's own line; 1, 2 ... for further lines of the same verse under this note."""

    track: tuple[str, int] = ("", 0)
    """`kind` and `number` as stored, whatever number it is shown with."""

    style: TextStyle = TextStyle()
    """How the verse is set."""


def verse_syllables(document: EnigmaDocument, kind: LyricKind, number: int) -> tuple[str, ...]:
    """The syllables of one verse, in order, ready to index by `syll`.

    Words split on whitespace, then each word on hyphens. An empty result means
    the verse is absent or holds no text.
    """
    return tuple(text for text, _ in _tokenise(document, kind, number))


def lyrics_by_entry(document: EnigmaDocument) -> dict[int, tuple[Lyric, ...]]:
    """Every syllable assignment, grouped by the entry that sings it.

    An entry can carry several: one per verse, and a document may use verse,
    chorus and section tracks at once. Assignments whose syllable index falls
    outside its verse are dropped rather than guessed at -- a verse can be
    shortened after the notes are entered, which leaves the index dangling.
    """
    cache: _Verses = {}
    fonts = font_names(document)
    out: dict[int, list[Lyric]] = {}
    for tag, kind_name in _LYRIC_DETAILS.items():
        kind = LyricKind(kind_name)
        for record in document.details.of_tag(tag):
            resolved = _resolve(document, record, kind, cache, fonts)
            if resolved is None:
                continue
            entnum, lyric = resolved
            out.setdefault(entnum, []).append(lyric)
    return {entnum: _on_lines(items) for entnum, items in out.items()}


_LINE_HEIGHT = 40
"""EVPU: a line of 10 point text. Syllables of one verse less than this apart stand on one line."""


def _on_lines(items: list[Lyric]) -> tuple[Lyric, ...]:
    """An entry's lyrics with the several syllables one verse can have there put in order.

    Those on one height were moved apart sideways (`4.` left of `Oh`, or `3.` `Him` `mel`) and are
    printed as one text, left to right; one at the very place of another is a leftover under it, and
    the later one counts. Those a line further down are the second half of a strophe printed
    under the first. Blank ones print nothing beside another. (NotePad 2012 writes both lines, but
    of one line only the last syllable.)
    """
    verses: dict[tuple[LyricKind, int], list[Lyric]] = {}
    for item in items:
        verses.setdefault((item.kind, item.number), []).append(item)
    if len(verses) == len(items):
        return tuple(items)
    out: list[Lyric] = []
    for group in verses.values():
        printed = [item for item in group if item.text.strip(_BLANK)] or group[-1:]
        lines: list[dict[int, Lyric]] = []
        for item in sorted(printed, key=lambda lyric: -lyric.offset[1]):
            across, up = item.offset
            if not lines or min(o.offset[1] for o in lines[-1].values()) - up >= _LINE_HEIGHT:
                lines.append({})
            lines[-1][across] = item
        for index, line in enumerate(lines):
            out.append(replace(_joined([line[x] for x in sorted(line)]), line=index))
    return tuple(out)


def _joined(items: list[Lyric]) -> Lyric:
    """Syllables side by side as one, held together by the hard space Finale has for that."""
    first, last = items[0], items[-1]
    after = first.syllabic in (Syllabic.MIDDLE, Syllabic.END)
    before = last.syllabic in (Syllabic.MIDDLE, Syllabic.BEGIN)
    return replace(
        last,
        text="\xa0".join(item.text.strip(_BLANK) for item in items) if items[1:] else last.text,
        syllabic=_syllabic(after, before),
    )


_LENGTH_IN_SHAPE = 1
"""The stored length of a line that is a smart shape."""


def with_extension_ends(
    lyrics: dict[int, tuple[Lyric, ...]], document: EnigmaDocument, order: dict[int, int]
) -> dict[int, tuple[Lyric, ...]]:
    """`lyrics` with the end of each word extension that is a smart shape of its own.

    Later files draw the line from the syllable's entry to the last one held, and the length in
    the lyric is only 1 there; without its shape nothing is drawn. `order` maps an
    entry to its place in its layer.
    """
    covered: dict[tuple[int, LyricKind, int], int] = {}
    named: set[tuple[int, LyricKind, int]] = set()
    for record in document.others.of_tag("smartShape"):
        if record.fields.get("kind") != "wordExtension":
            continue
        start = field_int(record.fields.get("startEntry"))
        end = field_int(record.fields.get("endEntry"))
        verse = field_int(record.fields.get("verse"))
        if start is None or end is None or verse is None:
            continue
        kind = LyricKind(str(record.fields.get("lyric", "verse")))
        named.add((start, kind, verse))
        count = order.get(end, 0) - order.get(start, 0)
        if start in order and end in order and count > 0:
            covered[start, kind, verse] = count
    return {
        entnum: tuple(
            replace(
                lyric,
                extend_events=covered.get((entnum, lyric.kind, lyric.number), 0),
                extend=lyric.extend
                and not (
                    named
                    and lyric.extend_length == _LENGTH_IN_SHAPE
                    and (entnum, lyric.kind, lyric.number) not in named
                ),
            )
            for lyric in items
        )
        for entnum, items in lyrics.items()
    }


def lyric_heights(document: EnigmaDocument) -> dict[tuple[tuple[str, int], int, int], int]:
    """The stored heights by `Lyric.track`, system and staff; 0 stands for all of them."""
    return {
        (
            (kind.value, field_int(record.attrs.get("inci")) or 0),
            field_int(record.attrs.get("cmper1")) or 0,
            field_int(record.attrs.get("cmper2")) or 0,
        ): field_int(record.fields.get("y")) or 0
        for kind in LyricKind
        for record in document.details.of_tag(f"{kind.value}Height")
    }


_Verses = dict[tuple[LyricKind, int], tuple[tuple[tuple[str, bool], ...], TextStyle]]
"""The syllables of each verse and how it is set."""


def _resolve(
    document: EnigmaDocument,
    record: Record,
    kind: LyricKind,
    cache: _Verses,
    fonts: dict[int, str],
) -> tuple[int, Lyric] | None:
    number = field_int(record.fields.get("lyricNumber"))
    index = field_int(record.fields.get("syll"))
    entnum = field_int(record.attrs.get("entnum"))
    if number is None or index is None or entnum is None:
        # A detail carrying only positioning: real in the corpus, and not a
        # syllable assignment.
        return None
    key = (kind, number)
    if key not in cache:
        cache[key] = (_tokenise(document, kind, number), _verse_style(document, *key, fonts))
    syllables, style = cache[key]
    if not 1 <= index <= len(syllables):
        return None
    text, continues = syllables[index - 1]
    previous_continues = index >= 2 and syllables[index - 2][1]
    return entnum, Lyric(
        kind=kind,
        number=number,
        text=text,
        syllabic=_syllabic(previous_continues, continues),
        extend="wext" in record.fields,
        extend_length=field_int(record.fields.get("wext")) or 0,
        offset=(
            field_int(record.fields.get("horzOff")) or 0,
            field_int(record.fields.get("vertOff")) or 0,
        ),
        track=(kind.value, number),
        style=style,
    )


def _verse_style(
    document: EnigmaDocument, kind: LyricKind, number: int, fonts: dict[int, str]
) -> TextStyle:
    """How a verse is set, by its first syllable; a symbol font (`New_1`) keeps its name here,
    for its letters mean nothing in another one."""
    record = document.texts.get(kind.value, number)
    if record is None:
        return TextStyle()
    style = text_style(record.text, fonts)
    return style._replace(font=symbol_font_of_text(record.text) or style.font)


def _syllabic(after_hyphen: bool, before_hyphen: bool) -> Syllabic:
    if after_hyphen and before_hyphen:
        return Syllabic.MIDDLE
    if after_hyphen:
        return Syllabic.END
    if before_hyphen:
        return Syllabic.BEGIN
    return Syllabic.SINGLE


def _tokenise(
    document: EnigmaDocument, kind: LyricKind, number: int
) -> tuple[tuple[str, bool], ...]:
    """(syllable, does a hyphen follow) for one verse, in order.

    The hyphen is the only thing marking a word as continuing, so it is carried
    alongside each syllable rather than left in the text.
    """
    record = document.texts.get(kind.value, number)
    if record is None:
        return ()
    out: list[tuple[str, bool]] = []
    for word in _WORDS.split(plain_text(record.text)):
        if not word:
            continue
        if word.startswith(_HYPHEN):
            # A hyphen that opens a word ("Zei - le", "im \xa0 -mer-zu") joins it to the syllable
            # before and is no syllable of its own: the notes then take "Fol" and "ge" in turn,
            # and NotePad shows them so (piece 7288: 85 syllables read as empty text;
            # piece 4401: the last index never assigned). A lone NBSP stays one.
            if out:
                out[-1] = (out[-1][0], True)
            word = word.lstrip(_HYPHEN)
            if not word:
                continue
        parts = word.split(_HYPHEN)
        # A trailing hyphen ("shin-") splits to ("shin", ""); the empty tail is
        # the mark that the word continues, not a syllable of its own.
        if parts and not parts[-1]:
            parts = parts[:-1]
            trailing = True
        else:
            trailing = False
        # A doubled hyphen ("ge--we") leaves an empty part: not a syllable either (piece 7189,
        # piece 6286, piece 6681: the last index never assigned).
        parts = [part for part in parts if part]
        for position, part in enumerate(parts):
            last = position == len(parts) - 1
            out.append((part, trailing if last else True))
    # "1. Mus-ter" with an ordinary space, or a range "1.-4.<NBSP>Ei-ne": where no note takes the
    # word's own index, the number's index sings the word, and NotePad writes no "1." (153 files).
    # Where a note does take it, the number is a syllable like the others (14 files).
    sung = _sung_indices(document, kind, number)
    for at in range(len(out) - 1):
        if (
            _VERSE_NUMBER.fullmatch(out[at][0])
            and (at == 0 or out[at][1])
            and at + 1 in sung
            and at + 2 not in sung
        ):
            out[at] = out[at + 1]
    return tuple(out)


def _sung_indices(document: EnigmaDocument, kind: LyricKind, number: int) -> set[int]:
    """The syllables of a verse that some note takes, counted from 1."""
    return {
        index
        for tag, kind_name in _LYRIC_DETAILS.items()
        if kind_name == kind.value
        for record in document.details.of_tag(tag)
        if field_int(record.fields.get("lyricNumber")) == number
        and (index := field_int(record.fields.get("syll"))) is not None
    }
