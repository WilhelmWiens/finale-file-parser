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
}

_OPEN = "the generated records lack something real files have; not found yet"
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
    ("drawn-texts", "rehearsal"): ("all", "NotePad leaves drawings out"),
    ("drawn-texts", "words"): ("all", "NotePad leaves drawings out"),
    ("endings", "ending"): ("3.5-98", "NotePad does not end the last ending of old files"),
    ("glissandos", "glissando"): ("3.5-98", "no real file before 2001 has one"),
    ("glissandos", "slide"): ("3.5-98", "no real file before 2001 has one"),
    ("hidden-notes", "notes"): ("all", "NotePad leaves a hidden rest out"),
    ("jumps", "words"): ("all", "NotePad puts the words at the start of the measure"),
    ("layers", "notes"): ("all", _OPEN),
    ("melisma", "lyric"): ("2004-2006", "from 2004 on the line is a smart shape (`Lx`)"),
    ("meter-composite", "time"): ("all", _OPEN),
    ("noteheads", "notehead"): ("all", _OPEN),
    ("page-text-35", "credit"): ("3.5", _OPEN),
    ("percussion", "instrument"): ("all", "NotePad names the sounds from a list of its own"),
    ("percussion", "notehead"): ("all", _OPEN),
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
