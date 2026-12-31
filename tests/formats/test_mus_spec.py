"""The `.mus` tag table checker, on synthetic data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mus_spec.__main__ import main
from mus_spec.check import check, offsets
from mus_spec.render import render_export, render_into


def _field(offset: int, size: int, name: str, **extra: Any) -> dict[str, Any]:
    base = {"offset": offset, "size": size, "type": "u16", "name": name, "meaning": name}
    return base | {"evidence": "synthetic", "support": None} | extra


def _entry(*fields: dict[str, Any], status: str = "partly", size: int = 12) -> dict[str, Any]:
    return {
        "pool": "others",
        "tag": "AA",
        "name": "sample",
        "meaning": "synthetic record",
        "kind": "music",
        "status": status,
        "key": "cmper = number",
        "files": 3,
        "versions": ["2000"],
        "record_size": {"min": size, "common": size, "max": size},
        "fields": list(fields),
        "tag2012": None,
        "notes": None,
    }


def _census(varying: str, size: int = 12, tag: str = "AA") -> dict[str, Any]:
    record = {"pool": "others", "tag": tag, "files": 3, "varying": varying}
    return {"tags": [record | {"size_min": size, "size_max": size}]}


def test_offsets_reads_ranges() -> None:
    assert offsets("0-2,5") == {0, 1, 2, 5}
    assert offsets("") == set()


def test_coverage_counts_varying_bytes_with_a_meaning() -> None:
    unnamed = _field(4, 2, "unused") | {"meaning": None}
    report = check([_entry(_field(0, 2, "width"), unnamed)], _census("0-5"))
    assert report.problems == []
    assert report.coverage[("others", "music")] == [6, 2, 0]


def test_repeating_field_covers_every_slot() -> None:
    report = check([_entry(_field(0, 2, "staff", repeat=4), status="partly")], _census("0-1,4,8"))
    assert report.coverage[("others", "music")] == [4, 4, 0]


def test_missing_tag_and_wrong_size_are_problems() -> None:
    report = check([_entry(size=24)], _census("0", size=12))
    assert any("size" in text for text in report.problems)
    missing = check([], _census("0"))
    assert any("not listed" in text for text in missing.problems)


def test_overlap_and_overrun_are_problems() -> None:
    bad = _entry(_field(0, 4, "a"), _field(2, 2, "b"), _field(10, 4, "c"))
    problems = check([bad], _census("0")).problems
    assert any("overlap" in text for text in problems)
    assert any("ends at 14" in text for text in problems)


def test_fields_of_different_versions_may_share_bytes() -> None:
    entry = _entry(_field(0, 2, "a", versions=["3.5"]), _field(0, 2, "b", versions=["2000"]))
    assert check([entry], _census("0-1")).problems == []


def test_decoded_needs_every_varying_byte() -> None:
    entry = _entry(_field(0, 2, "a"), status="decoded")
    assert any("decoded" in text for text in check([entry], _census("0-3")).problems)


def test_render_and_check_commands(tmp_path: Path) -> None:
    tags, census, spec = tmp_path / "t.json", tmp_path / "c.json", tmp_path / "s.md"
    tags.write_text(json.dumps([_entry(_field(0, 2, "width"))]), encoding="utf-8")
    census.write_text(json.dumps(_census("0-1")), encoding="utf-8")
    text = "a\n<!-- tags:begin -->old<!-- tags:end -->\n<!-- status:begin --><!-- status:end -->\n"
    spec.write_text(text, encoding="utf-8")
    assert main(["--tags", str(tags), "render", "--spec", str(spec)]) == 0
    written = spec.read_text(encoding="utf-8")
    assert "synthetic record" in written and "old" not in written
    assert render_into(written, json.loads(tags.read_text(encoding="utf-8"))) == written
    assert main(["--tags", str(tags), "check", str(census)]) == 0


def test_the_export_table_lists_what_is_missing_first() -> None:
    carried = _field(0, 2, "word", export=[["", 4, "yes", "`key`"], ["bit 0x1", 9, "e", "lost"]])
    out = render_export([_entry(carried)], [["entry flag", "SPLITBIT", 20, "e", "split stem"]])
    missing = out.split("### All fields")[0]
    assert missing.index("SPLITBIT") < missing.index("word (+0), bit 0x1")
    assert "`key`" not in missing
    assert "| (e) MISSING | 2 |" in out


def test_every_music_field_says_what_the_export_carries() -> None:
    tags = json.loads(
        (Path(__file__).parents[2] / "docs" / "formats" / "mus-tags.json").read_text("utf-8")
    )
    bare = [
        (entry["tag"], field["name"])
        for entry in tags
        if entry["kind"] == "music"
        for field in entry["fields"]
        if "export" not in field
    ]
    assert not bare
