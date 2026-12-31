"""Chord symbols: which chord sits on which entry, and what it is called.

Two records, as usual. A `chordAssign` entry detail (ETF `CH`) places a chord on an entry:

    chordAssign(entnum) -> root, bass, suffix
    chordSuffix(suffix) -> text, intervals

**The root is a scale degree of the key, not a note name.** Its low five bits are the degree (0 =
tonic, 6 = seventh; 7 and more go on in the next octave: 11 is degree 4), so the letter is the
key's tonic letter moved up that many steps and the accidental is the one the key signature gives
that letter -- in D major `0xE3` is G, and the same chord in a minor key counts from the minor
tonic (`A` in A minor). On a transposing staff the key is the written one. Bits 8-11 are a signed
chromatic alteration (`0x1E3` raises degree 3 by a semitone, `0xFE0` lowers degree 0). Bit 6
(0x40) means the root's *letter* is drawn -- ETF's own example, `^CH(0,1) 97 99 1 0 10`, reads
"shown and played" for `0x61`, `0x63`, which are bits 6 and 5. Without it the chord is still
there: NotePad 2012 writes it with `<root-step text="">`, in 945 of 945 files exactly as many as
have the bit clear. The same layout holds for the bass word (second word), where a bass without
bit 6 is none at all.

**The quality comes from the suffix's playback, not from its letters.** `IV` (a suffix) is a run
of characters drawn in a font the file does not let us resolve (`m`, `Maj`, `7`, but also
characters in a jazz font), while `IK` -- the suffix's playback -- lists the sounding notes as
semitone offsets from the root. Those name the quality unambiguously: `{0, 3, 7, 10}` is a
minor seventh whatever symbol the file draws for it. The printed characters are kept as `text`
only where they are plain ASCII.

**A chord without a suffix is a major triad, or a minor one where bit 15 of the root word is set.**
NotePad 2012 writes `minor` for 513 of 513 such chords with the bit and `major` for 21,183 of
21,183 without it, whatever the key. A suffix number whose records are missing reads the same way.

**How it is drawn** (`looks`; seen in NotePad 2012 on made files of every release from 3.7 on):
without bit 13 (0x2000) of the root word the suffix is not printed -- a `Dm` reads `D` and still
sounds minor -- and bit 15 draws the root as a small letter. In the bass word bit 15 is the small
letter, bit 7 puts the bass under a line below the root and bit 14 puts it at a slant. A 3.5 file
has none of these: its chords (5,923 of them with a suffix) never carry bit 13 and NotePad prints
every suffix. Root bits 7, 12 and 14 change nothing in the picture. Not read:
learned chords (`hC`), which carry a hash of the notes instead of a suffix.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.key import KeySignature
from finale_file_parser.ir import Harmony, HarmonyDegree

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
_DEGREE = 0x1F
_ALTER_SHIFT = 8
_SIGN_BITS = 0xF000
_MINOR = 0x8000
_SMALL = 0x8000
_SUFFIX_SHOWN = 0x2000
_BASS_UNDER = 0x80
_BASS_SLANTED = 0x4000

_LETTERS = "CDEFGAB"
_NATURALS = (0, 2, 4, 5, 7, 9, 11)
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
    frozenset({0, 2, 3, 7, 9}): "minor-ninth",
    frozenset({0, 2, 4, 7, 10}): "dominant-ninth",
    frozenset({0, 2, 4, 7, 11}): "major-ninth",
    frozenset({0, 2, 3, 7, 10}): "minor-ninth",
    frozenset({0, 2, 4, 5, 7, 10}): "dominant-11th",
    frozenset({0, 2, 4, 7, 9, 10}): "dominant-13th",
    # Chords without the fifth (or without the third), named by the notes they do have.
    frozenset({0, 4}): "major",
    frozenset({0, 3}): "minor",
    frozenset({0, 5}): "suspended-fourth",
    frozenset({0, 10}): "dominant",
    frozenset({0, 4, 10}): "dominant",
    frozenset({0, 3, 10}): "minor-seventh",
    frozenset({0, 4, 9}): "major-sixth",
    frozenset({0, 4, 5, 7, 10}): "dominant",
    frozenset({0, 3, 5, 7, 10}): "minor-11th",
}
"""Pitch-class sets (semitones above the root) -> MusicXML `kind-value`."""

_DEGREE_KINDS: dict[frozenset[int], tuple[str, tuple[HarmonyDegree, ...]]] = {
    frozenset({0, 1, 4, 7, 10}): ("dominant", (HarmonyDegree(9, -1, "add"),)),
    frozenset({0, 3, 4, 7, 10}): ("dominant", (HarmonyDegree(9, 1, "add"),)),
    frozenset({0, 2, 4, 7}): ("major", (HarmonyDegree(2, 0, "add"),)),
    frozenset({0, 2, 4, 7, 9}): ("major-sixth", (HarmonyDegree(9, 0, "add"),)),
    frozenset({0, 5, 7, 10}): ("suspended-fourth", (HarmonyDegree(7, 0, "add"),)),
    frozenset({0, 6}): ("major", (HarmonyDegree(5, -1, "alter"),)),
}
"""Sets that no `kind-value` names alone: the nearest kind and the notes that differ from it."""

_TEXT_KINDS: dict[str, str] = {
    "m": "minor",
    "m6": "minor-sixth",
    "6": "major-sixth",
    "7": "dominant",
    "m7": "minor-seventh",
    "dim": "diminished",
    "aug": "augmented",
    "sus": "suspended-fourth",
    "\N{DEGREE SIGN}": "diminished",
    "4": "major",
    "m4": "minor",
}
"""A suffix with no playback (`IK`) whose printed text names a quality outright. Finale 3.x files
keep no playback for their suffixes; file 5251 draws `m` for the minor
chords, and NotePad 2012 exports them as `minor` with the text `m` (16 of 16)."""

_FULLER_TEXTS = {("m9", "minor"): "minor-ninth"}
"""A printed text that names more notes than the playback has: `m9` over a plain minor triad
(file 110) is read as printed, as NotePad 2012 does."""

_TEXT_DEGREES = {"4": (HarmonyDegree(4, 0, "add"),), "m4": (HarmonyDegree(4, 0, "add"),)}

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
    degrees: tuple[HarmonyDegree, ...] = ()
    root_shown: bool = True
    suffix_shown: bool = True
    root_small: bool = False
    bass_small: bool = False
    bass_placed: str | None = None


def kind_for_intervals(intervals: tuple[int, ...]) -> str:
    """The MusicXML kind for a playback list (semitones from the root); `other` if unnamed.

    The root is always part of the chord, and the pitch classes are taken mod 12.
    """
    return _named(intervals)[0]


def _degree(word: int) -> int:
    """The scale degree of a root or bass word: its low five bits, counted on past the octave."""
    return (word & _DEGREE) % len(_LETTERS)


def _named(intervals: tuple[int, ...]) -> tuple[str, tuple[HarmonyDegree, ...]]:
    notes = frozenset({0, *(value % 12 for value in intervals)})
    return _DEGREE_KINDS.get(notes) or (_KINDS.get(notes, "other"), ())


def _has(word: int, bit: int) -> bool:
    """A drawing bit; four set top bits are the sign of a lowered note, not flags."""
    return bool(word & bit) and word & _SIGN_BITS != _SIGN_BITS


def _drawn(symbol: ChordSymbol, root: int, bass: int) -> ChordSymbol:
    """`symbol` with what the high bits of its two words say about its looks."""
    placed = None
    if symbol.bass_degree is not None:
        if bass & _BASS_UNDER:
            placed = "vertical"
        elif _has(bass, _BASS_SLANTED):
            placed = "diagonal"
    return replace(
        symbol,
        suffix_shown=bool(root & _SUFFIX_SHOWN) or symbol.text == "",
        root_small=_has(root, _SMALL),
        bass_small=symbol.bass_degree is not None and _has(bass, _SMALL),
        bass_placed=placed,
    )


def _signed_nibble(word: int) -> int:
    value = (word >> _ALTER_SHIFT) & 0xF
    return value - 16 if value > 7 else value


def chord_symbols_by_entry(document: EnigmaDocument) -> dict[int, tuple[ChordSymbol, ...]]:
    """Every chord with a readable quality, keyed by entry number, in incidence order."""
    suffixes = {
        int(r.attrs["cmper"]): r for r in document.others.of_tag(_SUFFIX) if "cmper" in r.attrs
    }
    out: dict[int, list[ChordSymbol]] = {}
    looks: dict[int, list[tuple[int, int] | None]] = {}
    for record in document.details.of_tag(_ASSIGN):
        high = field_int(record.attrs.get("cmper1"))
        low = field_int(record.attrs.get("cmper2"))
        entnum = None if high is None or low is None else (high << 16) | low
        root = field_int(record.fields.get("root"))
        bass = field_int(record.fields.get("bass")) or 0
        suffix_id = field_int(record.fields.get("suffix")) or 0
        if entnum is None or root is None:
            continue
        shown = bool(root & _SHOWN)
        words = (root, bass) if record.fields.get("looks") else None
        # A suffix number without a record draws nothing, like no suffix at all.
        suffix = suffixes.get(suffix_id)
        intervals = _intervals(suffix) if suffix is not None else _plain_triad(root)
        if intervals is None:
            # A suffix with a printed text and no playback (`n`, `M7` in file 103) names no
            # quality: NotePad prints the root letter and the text as words, in the chord's font.
            printed = _text(suffix) if suffix is not None else None
            if suffix is not None and not printed:
                raw = suffix.fields.get("printed")
                printed = raw if isinstance(raw, str) and len(raw) <= _MAX_TEXT else None
            if not printed:
                continue
            named = _TEXT_KINDS.get(printed)
            if named is not None:
                looks.setdefault(entnum, []).append(words)
                out.setdefault(entnum, []).append(
                    ChordSymbol(
                        root_degree=_degree(root),
                        root_alter=_signed_nibble(root),
                        kind=named,
                        text=printed,
                        bass_degree=_degree(bass) if bass & _SHOWN else None,
                        bass_alter=_signed_nibble(bass) if bass & _SHOWN else 0,
                        degrees=_TEXT_DEGREES.get(printed, ()),
                        root_shown=shown,
                    )
                )
                continue
            looks.setdefault(entnum, []).append(words)
            out.setdefault(entnum, []).append(
                ChordSymbol(
                    root_degree=_degree(root),
                    root_alter=_signed_nibble(root),
                    kind=WORDS_KIND,
                    text=printed,
                    root_shown=shown,
                )
            )
            continue
        kind, degrees = _named(intervals)
        if suffix is not None:
            kind = _FULLER_TEXTS.get((_text(suffix) or "", kind), kind)
        # A plain major triad prints nothing; a lone letter there (piece 6499 draws `n`) is a glyph
        # from the suffix font read as ASCII, so the text is dropped rather than shown wrongly.
        text = "" if suffix is None or (kind == "major" and not degrees) else _text(suffix)
        looks.setdefault(entnum, []).append(words)
        out.setdefault(entnum, []).append(
            ChordSymbol(
                root_degree=_degree(root),
                root_alter=_signed_nibble(root),
                kind=kind,
                text=text,
                bass_degree=_degree(bass) if bass & _SHOWN else None,
                bass_alter=_signed_nibble(bass) if bass & _SHOWN else 0,
                degrees=degrees,
                root_shown=shown,
            )
        )
    return {
        entnum: tuple(
            chord if words is None else _drawn(chord, *words)
            for chord, words in zip(chords, looks[entnum], strict=True)
        )
        for entnum, chords in out.items()
    }


def _plain_triad(root: int) -> tuple[int, ...]:
    """The triad of a chord with no suffix. Four set top bits are the sign of a lowered root
    (`0xFFE4`), not the minor bit."""
    return (3, 7) if root & _MINOR and root & _SIGN_BITS != _SIGN_BITS else (4, 7)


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
    alter += _letter_alteration(step, fifths)
    if abs(alter) <= 2:
        return step, alter
    # Three signs cannot be written: A raised by three semitones is a C (file 2405, NotePad too).
    sound = (_NATURALS[_LETTERS.index(step)] + alter) % 12
    if sound in _NATURALS:
        return _LETTERS[_NATURALS.index(sound)], 0
    return _LETTERS[_NATURALS.index(sound - 1)], 1


def harmony_in_key(symbol: ChordSymbol, key: KeySignature) -> Harmony:
    """The chord's letter names, resolved against the key it sits in."""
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
        degrees=symbol.degrees,
        root_shown=symbol.root_shown,
        suffix_shown=symbol.suffix_shown,
        root_small=symbol.root_small,
        bass_small=symbol.bass_small,
        bass_placed=symbol.bass_placed,
    )
