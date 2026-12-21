"""Chord symbols: which chord sits on which entry, and what it is called.

Two records, as usual. A `chordAssign` entry detail (ETF `CH`) places a chord on an entry:

    chordAssign(entnum) -> root, bass, suffix
    chordSuffix(suffix) -> text, intervals

**The root is a scale degree of the key, not a note name.** Its low three bits are the degree
(0 = tonic, 6 = seventh), so the letter is the key's tonic letter moved up that many steps and
the accidental is the one the key signature gives that letter -- in D major `0xE3` is G, and the
same chord in a minor key counts from the minor tonic (`A` in A minor). Bits 8-11 are a signed
chromatic alteration (`0x1E3` raises degree 3 by a semitone, `0xFE0` lowers degree 0). Bit 6
(0x40) means the chord is *shown* -- ETF's own example, `^CH(0,1) 97 99 1 0 10`, reads "shown and
played" for `0x61`, `0x63`, which are bits 6 and 5 -- and a chord without it is playback only.
The same layout holds for the bass word (second word), where bit 6 again means shown.

**The quality comes from the suffix's playback, not from its letters.** `IV` (a suffix) is a run
of characters drawn in a font the file does not let us resolve (`m`, `Maj`, `7`, but also
characters in a jazz font), while `IK` -- the suffix's playback -- lists the sounding notes as
semitone offsets from the root. Those name the quality unambiguously: `{0, 3, 7, 10}` is a
minor seventh whatever symbol the file draws for it. The printed characters are kept as `text`
only where they are plain ASCII.

Not read, and deliberately skipped rather than guessed: a chord whose root word has bits other
than the degree, the shown/played flags, bit 13 and the alteration nibble (bits 3-4, 12, 14, 15);
learned chords (`hC`), which carry a hash of the notes instead of a suffix.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.key import KeySignature, Mode
from finale_file_parser.ir import Harmony

__all__ = [
    "WORDS_KIND",
    "ChordSymbol",
    "chord_symbols_by_entry",
    "harmony_in_key",
    "kind_for_intervals",
]

WORDS_KIND = "words"
"""A chord whose suffix has no playback: shown as words, not as a harmony."""

_ASSIGN = "chordAssign"
_SUFFIX = "chordSuffix"

_SHOWN = 0x40
_DEGREE = 0x07
_ALTER_SHIFT = 8
_KNOWN_ROOT_BITS = _DEGREE | 0x20 | _SHOWN | 0x80 | 0x2000 | 0x4000 | 0x8000 | (0xF << _ALTER_SHIFT)
_KNOWN_BASS_BITS = _DEGREE | 0x20 | _SHOWN | 0x80 | (0xF << _ALTER_SHIFT)

_LETTERS = "CDEFGAB"
_SHARP_ORDER = "FCGDAEB"
_FLAT_ORDER = "BEADGCF"

_KINDS: dict[frozenset[int], str] = {
    frozenset({0, 4, 7}): "major",
    frozenset({0, 3, 7}): "minor",
    frozenset({0, 3, 6}): "diminished",
    frozenset({0, 4, 8}): "augmented",
    frozenset({0, 5, 7}): "suspended-fourth",
    frozenset({0, 2, 7}): "suspended-second",
    frozenset({0, 7}): "power",
    frozenset({0, 4, 7, 11}): "major-seventh",
    frozenset({0, 3, 7, 10}): "minor-seventh",
    frozenset({0, 4, 7, 10}): "dominant",
    frozenset({0, 3, 6, 9}): "diminished-seventh",
    frozenset({0, 3, 6, 10}): "half-diminished",
    frozenset({0, 3, 7, 11}): "major-minor",
    frozenset({0, 4, 8, 10}): "augmented-seventh",
    frozenset({0, 4, 7, 9}): "major-sixth",
    frozenset({0, 3, 7, 9}): "minor-sixth",
    frozenset({0, 2, 4, 7, 10}): "dominant-ninth",
    frozenset({0, 2, 4, 7, 11}): "major-ninth",
    frozenset({0, 2, 3, 7, 10}): "minor-ninth",
    frozenset({0, 2, 4, 5, 7, 10}): "dominant-11th",
    frozenset({0, 2, 4, 7, 9, 10}): "dominant-13th",
}
"""Pitch-class sets (semitones above the root) -> MusicXML `kind-value`."""

_TEXT_KINDS: dict[str, str] = {
    "m": "minor",
    "m6": "minor-sixth",
    "6": "major-sixth",
    "7": "dominant",
    "m7": "minor-seventh",
    "dim": "diminished",
    "aug": "augmented",
    "sus": "suspended-fourth",
}
"""A suffix with no playback (`IK`) whose printed text names a quality outright. Finale 3.x files
keep no playback for their suffixes; `Wohin soll ich jetzt gehen.MUS` draws `m` for the minor
chords, and NotePad 2012 exports them as `minor` with the text `m` (16 of 16)."""

_MAX_TEXT = 16


@dataclass(frozen=True)
class ChordSymbol:
    """One chord on one entry, relative to the key it was written in."""

    root_degree: int
    root_alter: int
    kind: str
    text: str | None
    bass_degree: int | None = None
    bass_alter: int = 0
    diatonic: bool = False
    """The chord names no suffix, so it is the triad the key builds on that degree."""


def kind_for_intervals(intervals: tuple[int, ...]) -> str:
    """The MusicXML kind for a playback list (semitones from the root); `other` if unnamed.

    The root is always part of the chord, and the pitch classes are taken mod 12.
    """
    return _KINDS.get(frozenset({0, *(value % 12 for value in intervals)}), "other")


def _signed_nibble(word: int) -> int:
    value = (word >> _ALTER_SHIFT) & 0xF
    return value - 16 if value > 7 else value


def chord_symbols_by_entry(document: EnigmaDocument) -> dict[int, tuple[ChordSymbol, ...]]:
    """Every shown, fully understood chord, keyed by entry number, in incidence order."""
    suffixes = {
        int(r.attrs["cmper"]): r for r in document.others.of_tag(_SUFFIX) if "cmper" in r.attrs
    }
    out: dict[int, list[ChordSymbol]] = {}
    for record in document.details.of_tag(_ASSIGN):
        high = field_int(record.attrs.get("cmper1"))
        low = field_int(record.attrs.get("cmper2"))
        entnum = None if high is None or low is None else (high << 16) | low
        root = field_int(record.fields.get("root"))
        bass = field_int(record.fields.get("bass")) or 0
        suffix_id = field_int(record.fields.get("suffix")) or 0
        if entnum is None or root is None or not root & _SHOWN or root & ~_KNOWN_ROOT_BITS:
            continue
        if bass & ~_KNOWN_BASS_BITS:
            continue
        suffix = suffixes.get(suffix_id)
        if suffix_id and suffix is None:
            continue
        intervals = _intervals(suffix) if suffix is not None else (4, 7)
        diatonic = suffix is None
        if intervals is None:
            # A suffix with a printed text and no playback (`n`, `M7` in `005mel.MUS`) names no
            # quality: NotePad prints the root letter and the text as words, in the chord's font.
            printed = _text(suffix) if suffix is not None else None
            if suffix is not None and not printed:
                raw = suffix.fields.get("printed")
                printed = raw if isinstance(raw, str) and len(raw) <= _MAX_TEXT else None
            if not printed:
                continue
            named = _TEXT_KINDS.get(printed)
            if named is not None:
                out.setdefault(entnum, []).append(
                    ChordSymbol(
                        root_degree=root & _DEGREE,
                        root_alter=_signed_nibble(root),
                        kind=named,
                        text=printed,
                        bass_degree=bass & _DEGREE if bass & _SHOWN else None,
                        bass_alter=_signed_nibble(bass) if bass & _SHOWN else 0,
                    )
                )
                continue
            out.setdefault(entnum, []).append(
                ChordSymbol(
                    root_degree=root & _DEGREE,
                    root_alter=_signed_nibble(root),
                    kind=WORDS_KIND,
                    text=printed,
                )
            )
            continue
        kind = kind_for_intervals(intervals)
        # A plain major triad prints nothing; a lone letter there (kc400 draws `n`) is a glyph
        # from the suffix font read as ASCII, so the text is dropped rather than shown wrongly.
        text = "" if suffix is None or kind == "major" else _text(suffix)
        out.setdefault(entnum, []).append(
            ChordSymbol(
                root_degree=root & _DEGREE,
                root_alter=_signed_nibble(root),
                kind=kind,
                text=text,
                bass_degree=bass & _DEGREE if bass & _SHOWN else None,
                bass_alter=_signed_nibble(bass) if bass & _SHOWN else 0,
                diatonic=diatonic,
            )
        )
    return {entnum: tuple(chords) for entnum, chords in out.items()}


def _intervals(suffix: Record) -> tuple[int, ...] | None:
    raw = suffix.fields.get("intervals")
    if not isinstance(raw, str):
        return None
    try:
        return tuple(int(part) for part in raw.split(",") if part)
    except ValueError:
        return None


def _text(suffix: Record) -> str | None:
    raw = suffix.fields.get("text")
    return raw if isinstance(raw, str) and len(raw) <= _MAX_TEXT else None


def _letter_alteration(letter: str, fifths: int) -> int:
    """What the key signature does to `letter`: +1 sharp, -1 flat, 0 natural."""
    if fifths > 0 and letter in _SHARP_ORDER[:fifths]:
        return 1
    if fifths < 0 and letter in _FLAT_ORDER[:-fifths]:
        return -1
    return 0


def _note(tonic: str, fifths: int, degree: int, alter: int) -> tuple[str, int]:
    step = _LETTERS[(_LETTERS.index(tonic[0]) + degree) % 7]
    return step, _letter_alteration(step, fifths) + alter


_DIATONIC_MAJOR = ("major", "minor", "minor", "major", "major", "minor", "diminished")
_DIATONIC_MINOR = ("minor", "diminished", "major", "minor", "minor", "major", "major")
"""The triad each scale degree builds in a major key and in the natural minor."""


def harmony_in_key(symbol: ChordSymbol, key: KeySignature) -> Harmony:
    """The chord's letter names, resolved against the key it sits in.

    A chord with no suffix is the key's own triad on its degree, not always a major one: in a
    minor key `Ich danke Dir, o Herr (d-Moll)` has `G minor` where the file names no quality
    (NotePad 2012: `minor`), and `Wohin soll ich jetzt gehen` has `D major` on the third
    degree of B minor.
    """
    if symbol.diatonic and not symbol.root_alter and key.mode is Mode.MINOR:
        table = _DIATONIC_MINOR
        symbol = replace(symbol, kind=table[symbol.root_degree], text="")
    root, root_alter = _note(key.tonic, key.fifths, symbol.root_degree, symbol.root_alter)
    bass: tuple[str, int] | None = None
    if symbol.bass_degree is not None:
        bass = _note(key.tonic, key.fifths, symbol.bass_degree, symbol.bass_alter)
    return Harmony(
        root_step=root,
        root_alter=root_alter,
        kind=symbol.kind,
        text=symbol.text,
        bass_step=bass[0] if bass else None,
        bass_alter=bass[1] if bass else 0,
    )
