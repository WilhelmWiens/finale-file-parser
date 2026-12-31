"""Write and check the generated files.

python -m mus_testset build DIR [NAME ...]   DIR/<case>/<case>_<release>.mus and .json
python -m mus_testset list                   cases and the releases they exist for
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .cases import CASES, make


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


def main(arguments: list[str]) -> int:
    match arguments:
        case ["build", folder, *names]:
            print(f"{build(Path(folder), names)} files in {folder}")
        case ["list"]:
            for case in CASES.values():
                print(f"{case.name:20} {' '.join(case.releases)}")
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
