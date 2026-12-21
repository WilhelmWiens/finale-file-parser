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
from dataclasses import dataclass
from enum import Enum

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.text import plain_text
from finale_file_parser.enigma.text_fonts import symbol_font_of_text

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

    font: str = ""
    """The font of a verse set in a music-symbol font (`New_1`: number-notation glyphs), else ''."""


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
    cache: dict[tuple[LyricKind, int], tuple[tuple[str, bool], ...]] = {}
    out: dict[int, list[Lyric]] = {}
    for tag, kind_name in _LYRIC_DETAILS.items():
        kind = LyricKind(kind_name)
        for record in document.details.of_tag(tag):
            resolved = _resolve(document, record, kind, cache)
            if resolved is None:
                continue
            entnum, lyric = resolved
            out.setdefault(entnum, []).append(lyric)
    return {entnum: tuple(items) for entnum, items in out.items()}


def _resolve(
    document: EnigmaDocument,
    record: Record,
    kind: LyricKind,
    cache: dict[tuple[LyricKind, int], tuple[tuple[str, bool], ...]],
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
        cache[key] = _tokenise(document, kind, number)
    syllables = cache[key]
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
        font=_verse_font(document, kind, number),
    )


def _verse_font(document: EnigmaDocument, kind: LyricKind, number: int) -> str:
    """The symbol font a verse is set in, else ''."""
    record = document.texts.get(kind.value, number)
    return symbol_font_of_text(record.text) if record is not None else ""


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
            # A hyphen that opens a word ("Fol - ge", "al \xa0 -le-zeit") joins it to the syllable
            # before and is no syllable of its own: the notes then take "Fol" and "ge" in turn,
            # and NotePad shows them so (`Folge früh dem Herrn`: 85 syllables read as empty text;
            # `O Herr, verweile bei uns`: the last index never assigned). A lone NBSP stays one.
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
        # A doubled hyphen ("ge--we") leaves an empty part: not a syllable either (`Das ist der
        # Tag`, `Immer muß ich wieder lesen`, `Hoch tut euch auf`: the last index never assigned).
        parts = [part for part in parts if part]
        for position, part in enumerate(parts):
            last = position == len(parts) - 1
            out.append((part, trailing if last else True))
    # "1. Bit-ter" with an ordinary space, and a range "1.-4.<NBSP>Mei-ne" anywhere: the notes
    # take the syllable before the word and the one after it, never the number's own (30 of 30
    # such verses in 7 files; the 2 ranges of `Meine Seele ist stille zu Gott (2)`), and NotePad
    # writes the word on the first note, with no "1.". So the number's index sings the word.
    for at in range(len(out) - 1):
        if _VERSE_NUMBER.fullmatch(out[at][0]) and (at == 0 or out[at][1]):
            out[at] = out[at + 1]
    return tuple(out)
