"""Write `docs/formats/mus-features.json`: each feature, its real files and its cases."""

from __future__ import annotations

import json
import multiprocessing
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .cases import CASES, make
from .features import FEATURES, ORDER, features_of

__all__ = ["catalogue"]

_MANY = 10
"""From this number of cases on the list just says `most`."""


def _cases() -> dict[str, list[str]]:
    """The cases that contain each feature, in any release."""
    found: defaultdict[str, set[str]] = defaultdict(set)
    with tempfile.TemporaryDirectory() as folder:
        for name, case in CASES.items():
            path = Path(folder) / f"{name}.mus"
            for release in case.releases:
                path.write_bytes(make(name, release).piece.build())
                for feature in features_of(path)[1]:
                    found[feature].add(name)
    return {f: ["most"] if len(n) >= _MANY else sorted(n) for f, n in found.items()}


def _one(path: str) -> tuple[str, set[str]] | None:
    try:
        return features_of(Path(path))
    except Exception:  # A damaged file is counted, with no feature.
        return None


def catalogue(target: Path, files: Path | None) -> None:
    """Rewrite `target`; the counts stay as they are unless `files` lists the real files."""
    old: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    total = old["files"]
    counted = {f["id"]: (f["files"], f["releases"]) for f in old["features"]}
    if files is not None:
        paths = files.read_text(encoding="utf-8").splitlines()
        with multiprocessing.get_context("fork").Pool(6) as pool:
            results = [r for r in pool.map(_one, paths, chunksize=10) if r]
        count = Counter(f for _, features in results for f in features)
        releases: defaultdict[str, set[str]] = defaultdict(set)
        for release, features in results:
            for feature in features:
                releases[feature].add(release)
        total = len(paths)
        counted = {f: (count[f], [r for r in ORDER if r in releases[f]]) for f in FEATURES}
        print(f"{len(results)} of {len(paths)} files read")
    cases = _cases()
    rows = []
    for name, entry in FEATURES.items():
        number, releases_of = counted.get(name, (0, []))
        row = {"id": name, "meaning": entry.meaning, "cause": entry.cause, "files": number,
               "releases": releases_of, "cases": cases.get(name, [])}  # fmt: skip
        rows.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
    target.write_text(
        f'{{"files":{total},"features":[\n' + ",\n".join(rows) + "\n]}\n", encoding="utf-8"
    )
    missing = [f for f in FEATURES if not cases.get(f) and counted.get(f, (0, []))[0]]
    print(f"{len(FEATURES)} features, {len(missing)} without a case: {' '.join(missing)}")
