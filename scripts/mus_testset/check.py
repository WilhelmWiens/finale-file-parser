"""Hold MusicXML against the words of the cases.

`KNOWN` and `KNOWN_NOTEPAD` list where our converter and Finale NotePad 2012 say something else than
a case, with the reason. An entry that no longer happens is reported too, so the lists stay true.
"""

from __future__ import annotations

import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from finale_file_parser import build_score, to_musicxml
from finale_file_parser.enigma.mus_document import read_mus_document

from .cases import CASES, make
from .observe import observe
from .piece import RELEASES

__all__ = ["KNOWN", "KNOWN_NOTEPAD", "Known", "converted", "differences", "report"]

Known = dict[tuple[str, str], tuple[str, str]]
"""(case, kind of fact) to (releases, reason); the releases as `3.5`, `2004-2006` or `all`."""

KNOWN: Known = {
    ("groups", "group"): (
        "3.5",
        "3.5 does not say whether the barline joins a group; for a bracket over two staves the "
        "converter follows 73 of 76 real files, which have none",
    ),
    ("system-locks", "break"): (
        "3.5-3.7",
        "3.x: the converter starts no system where one is to be worked out again; what Finale "
        "would do is not stored",
    ),
    ("lyric-lines", "lyric"): (
        "2004-2006",
        "the converter does not read the extension line of `Lx`; NotePad does not write it either",
    ),
}

_STYLE = "NotePad transposes inside a part too; MuseScore would play the written notes"
KNOWN_NOTEPAD: Known = {
    ("articulations", "sign"): ("all", "a fermata above is upright for NotePad, whatever is drawn"),
    ("chord-looks", "harmony"): ("all", "NotePad draws it but does not write how"),
    ("drawn-barline-and-registers", "bar"): ("all", "NotePad leaves drawings out"),
    ("drawn-barline-and-registers", "rehearsal"): ("all", "NotePad leaves drawings out"),
    ("drawn-barline-and-registers", "symbol"): ("all", "NotePad leaves drawings out"),
    ("drawn-endings", "ending"): ("all", "NotePad leaves drawings out"),
    ("drawn-endings", "words"): ("all", "NotePad leaves drawings out; the numbers are words"),
    ("drawn-hairpins", "wedge"): ("all", "NotePad leaves drawings out"),
    ("drawn-signs", "sign"): ("all", "NotePad leaves drawings out"),
    ("drawn-vibrato", "bracket"): ("all", "NotePad leaves drawings out"),
    ("drawn-vibrato", "words"): ("all", "NotePad leaves drawings out"),
    ("performance", "cue"): ("all", "NotePad writes nothing of the recorded playing"),
    ("performance", "loudness"): ("all", "NotePad writes nothing of the recorded playing"),
    ("text-styles", "words"): ("all", "NotePad writes this text behind the first note"),
    ("sound-changes-of-the-midi-tool", "program"): ("all", "NotePad writes only the first sound"),
    ("staff-without-the-key", "key"): ("all", "NotePad marks the key of C as not printed"),
    ("chords", "harmony"): ("all", "NotePad writes no text for the kind of a major chord"),
    ("bare-staff", "bar"): ("all", "NotePad writes no hidden barline"),
    ("bare-staff", "clef"): ("all", "NotePad does not say that the clef is hidden"),
    ("drawn-texts", "rehearsal"): ("all", "NotePad leaves drawings out"),
    ("drawn-texts", "words"): ("all", "NotePad leaves drawings out"),
    ("endings", "ending"): ("3.5-98", "NotePad does not end the last ending of old files"),
    ("glissandos", "glissando"): ("3.5-98", "no real file before 2001 has one"),
    ("glissandos", "slide"): ("3.5-98", "no real file before 2001 has one"),
    ("hidden-notes", "notes"): ("all", "NotePad leaves a hidden rest out"),
    ("jumps", "words"): ("all", "NotePad puts the words at the start of the measure"),
    ("every-page", "credit"): ("all", "NotePad lays the pages out anew"),
    ("jump-distance", "words"): ("all", "NotePad puts the words at the start of the measure"),
    ("keyboard-cyrillic", "lyric"): ("all", "NotePad writes the letters as they are stored"),
    ("lyric-lines", "lyric"): ("2004-2006", "NotePad does not write a line of `Lx`"),
    ("page-inserts", "credit"): ("97-2006", "NotePad writes the flat sign as `b`"),
    ("verse-endings", "bar"): ("all", "NotePad writes no number of passes beside endings"),
    ("verse-endings", "ending"): ("all", "NotePad writes the pass list as it is stored"),
    ("repeat-counts", "bar"): ("3.5-98", "NotePad writes no number of passes for old files"),
    ("repeat-counts", "ending"): ("all", "NotePad also ends a long ending at its first measure"),
    ("staff-ignores-key", "key"): ("3.5", "NotePad marks the key of C as not printed"),
    ("rare-signs", "sign"): ("all", "NotePad leaves the drawing out and names the `x`"),
    ("rare-signs", "words"): ("all", "NotePad writes the parentheses at a note as words"),
    ("tempo-tool", "tempo"): (
        "97-2006",
        "NotePad leaves out a later Tempo Tool change, as in some real files",
    ),
    ("melisma", "lyric"): ("2004-2006", "from 2004 on the line is a smart shape (`Lx`)"),
    ("percussion", "instrument"): ("all", "NotePad names the sounds from a list of its own"),
    ("sound-changes", "words"): ("all", "NotePad prints the hidden marking"),
    ("staff-styles", "key"): ("2000-2006", _STYLE),
    ("staff-styles", "notes"): ("2000-2006", _STYLE),
    ("staff-styles", "transpose"): ("2000-2006", _STYLE),
    ("tempos", "tempo"): ("all", "NotePad takes the beat as a quarter; it scales in 35 real files"),
    ("words", "words"): ("all", "NotePad reads the list for parts (`dc`), spec 7.4 item 6"),
}


def _covers(releases: str, name: str) -> bool:
    if releases in ("all", "-"):
        return releases == "all"
    first, _, last = releases.partition("-")
    return RELEASES[first].number <= RELEASES[name].number <= RELEASES[last or first].number


def converted(name: str, release: str) -> dict[str, list[str]]:
    """What our converter makes of a generated file, as facts."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"{name}.mus"
        path.write_bytes(make(name, release).piece.build())
        return observe(to_musicxml(build_score(read_mus_document(path))))


def differences(name: str, release: str, found: dict[str, list[str]]) -> Iterator[tuple[str, str]]:
    """(kind, what is missing or too much) for every kind of fact that is not as the case says."""
    wanted = make(name, release).expected()
    for kind in sorted({*wanted, *found}):
        want, have = wanted.get(kind, []), found.get(kind, [])
        if want != have:
            missing = [line for line in want if line not in have]
            extra = [line for line in have if line not in want]
            if not missing and not extra:
                missing, extra = want, have
            yield kind, f"missing {missing} found {extra}"


def report(
    names: Iterable[str],
    find: Callable[[str, str], dict[str, list[str]] | None],
    known: Known,
    *,
    ignored: frozenset[str] = frozenset(),
) -> list[str]:
    """One line for each unexpected difference, releases with the same one together."""
    grouped: defaultdict[tuple[str, str, str], list[str]] = defaultdict(list)
    for name in names:
        seen: defaultdict[str, set[str]] = defaultdict(set)
        for release in CASES[name].releases:
            found = find(name, release)
            if found is None:
                grouped[name, "file", "nothing came out"].append(release)
                continue
            for kind, text in differences(name, release, found):
                if kind in ignored:
                    continue
                seen[kind].add(release)
                if not _covers(known.get((name, kind), ("-", ""))[0], release):
                    grouped[name, kind, text].append(release)
        for (case, kind), (releases, _) in known.items():
            if case == name:
                gone = [
                    r for r in CASES[name].releases if _covers(releases, r) and r not in seen[kind]
                ]
                if gone:
                    grouped[name, kind, "listed as known, but as the case says"] += gone
    return [
        f"{name} [{' '.join(releases)}] {kind}: {text}"
        for (name, kind, text), releases in grouped.items()
    ]
