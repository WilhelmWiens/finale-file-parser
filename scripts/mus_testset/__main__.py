"""Write and check the generated files.

python -m mus_testset build DIR [NAME ...]   DIR/<case>/<case>_<release>.mus and .json
python -m mus_testset list                   cases and the releases they exist for
python -m mus_testset check [NAME ...]       convert them and print what is not as the cases say
python -m mus_testset check-notepad DIR      the same for NotePad's exports of a build, in DIR
python -m mus_testset catalogue JSON [LIST]  bring the cases of `mus-features.json` up to date and,
                                             with a LIST of real files (one path a line), its counts
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .cases import CASES, make
from .catalogue import catalogue
from .check import KNOWN, KNOWN_NOTEPAD, converted, report
from .observe import observe


def build(folder: Path, names: list[str]) -> int:
    count = 0
    for name in names or CASES:
        (folder / name).mkdir(parents=True, exist_ok=True)
        for release in CASES[name].releases:
            sheet = make(name, release)
            target = folder / name / f"{name}_{release.replace('.', '')}.mus"
            target.write_bytes(sheet.piece.build())
            facts = json.dumps(sheet.expected(), ensure_ascii=False, indent=0)
            target.with_suffix(".json").write_text(facts, encoding="utf-8")
            count += 1
    return count


def _check(names: list[str]) -> int:
    lines = report(names or CASES, converted, KNOWN)
    files = sum(len(CASES[name].releases) for name in names or CASES)
    print(*lines, f"{files} generated files, {len(lines)} unexpected difference(s)", sep="\n")
    return int(bool(lines))


def _check_notepad(folder: Path) -> int:
    """The exporter names a file `0000_<case>_<release>_MUS.musicxml` or alike, `-` as `_`."""
    exports = {path.stem: path for path in folder.glob("*.musicxml")}

    def find(name: str, release: str) -> dict[str, list[str]] | None:
        wanted = f"{name}_{release}".replace("-", "_").replace(".", "")
        path = next((p for stem, p in exports.items() if stem.partition("_")[2] == wanted), None)
        return observe(path.read_bytes()) if path else None

    # NotePad builds the systems of these pages anew, so its breaks are not those of the file.
    lines = report(CASES, find, KNOWN_NOTEPAD, ignored=frozenset({"break"}))
    print(*lines, f"{len(exports)} exports, {len(lines)} unexpected difference(s)", sep="\n")
    return int(bool(lines))


def main(arguments: list[str]) -> int:
    match arguments:
        case ["build", folder, *names]:
            print(f"{build(Path(folder), names)} files in {folder}")
        case ["check", *names]:
            return _check(names)
        case ["check-notepad", folder]:
            return _check_notepad(Path(folder))
        case ["catalogue", target, *lists]:
            catalogue(Path(target), Path(lists[0]) if lists else None)
        case ["list"]:
            for case in CASES.values():
                print(f"{case.name:20} {' '.join(case.releases)}")
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
