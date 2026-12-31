"""Compare the tag table with `census.json` and measure what has a meaning.

A varying byte is an offset that differs between records of one tag somewhere in
the surveyed files. It is *covered* when some field with a meaning includes it.
Coverage is the union over all versions and record sizes of a tag.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

Entry = dict[str, Any]


@dataclass
class Report:
    problems: list[str] = field(default_factory=list)
    coverage: dict[tuple[str, str], list[int]] = field(
        default_factory=lambda: defaultdict(lambda: [0, 0, 0])
    )
    """(pool, kind) -> [varying, covered, covered by a partial field only]."""

    def lines(self) -> list[str]:
        out = [f"problem: {text}" for text in self.problems]
        out.append(f"{len(self.problems)} problem(s)")
        out.append("pool kind varying covered share partial-only")
        totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        for (pool, kind), counts in sorted(self.coverage.items()):
            out.append(_line(pool, kind, counts))
            for name in (pool, "all"):
                totals[name] = [a + b for a, b in zip(totals[name], counts, strict=True)]
        out.extend(_line(pool, "total", counts) for pool, counts in sorted(totals.items()))
        return out


def _line(pool: str, kind: str, counts: list[int]) -> str:
    varying, covered, partial = counts
    share = covered / varying if varying else 0.0
    return f"{pool} {kind} {varying} {covered} {share:.1%} {partial}"


def offsets(spec: str) -> set[int]:
    """The offsets of a census range list such as `0-3,6`."""
    out: set[int] = set()
    for part in filter(None, spec.split(",")):
        first, _, last = part.partition("-")
        out.update(range(int(first), int(last or first) + 1))
    return out


def field_offsets(item: Entry, length: int) -> set[int]:
    """Every offset a field takes in a record of `length` bytes."""
    start, size, step = item["offset"], item["size"], item.get("repeat")
    if not step:
        return set(range(start, start + size))
    return {
        offset
        for base in range(0, length, step)
        for offset in range(base + start, base + start + size)
        if offset < length
    }


def _shared(first: Entry, second: Entry, key: str) -> bool:
    """Can both fields apply to one record, going by `versions` or `sizes`?"""
    return not (key in first and key in second and not set(first[key]) & set(second[key]))


def _field_problems(entry: Entry) -> list[str]:
    name = f"{entry['pool']} {entry['tag']}"
    length = entry["record_size"]["max"]
    out: list[str] = []
    fields = entry["fields"]
    for index, item in enumerate(fields):
        end = item["offset"] + item["size"]
        limit = min(item.get("sizes", [length]))
        if item.get("repeat"):
            if 1 < item["repeat"] < end:
                out.append(f"{name}: field {item['name']} is longer than its repeat step")
        elif end > limit:
            out.append(f"{name}: field {item['name']} ends at {end}, record has {limit}")
        for other in fields[index + 1 :]:
            if not (_shared(item, other, "versions") and _shared(item, other, "sizes")):
                continue
            if field_offsets(item, length) & field_offsets(other, length):
                out.append(f"{name}: fields {item['name']} and {other['name']} overlap")
    return out


def check(tags: list[Entry], census: Entry) -> Report:
    report = Report()
    table: dict[tuple[str, str], Entry] = {}
    for entry in tags:
        key = (entry["pool"], entry["tag"])
        if key in table:
            report.problems.append(f"{key[0]} {key[1]}: listed twice")
        table[key] = entry
    seen = set()
    for record in census["tags"]:
        key = (record["pool"], record["tag"])
        seen.add(key)
        name = f"{key[0]} {key[1]}"
        found = table.get(key)
        if found is None:
            report.problems.append(f"{name}: in the census ({record['files']} files), not listed")
            continue
        size = found["record_size"]
        if (size["min"], size["max"]) != (record["size_min"], record["size_max"]):
            report.problems.append(
                f"{name}: size {size['min']}..{size['max']}, "
                f"census {record['size_min']}..{record['size_max']}"
            )
        report.problems.extend(_field_problems(found))
        varying = offsets(record["varying"])
        length = max(found["record_size"]["max"], max(varying, default=0) + 1)
        full: set[int] = set()
        partial: set[int] = set()
        for item in found["fields"]:
            if item["meaning"] is None:
                continue
            (partial if item.get("partial") else full).update(field_offsets(item, length))
        covered = varying & (full | partial)
        if found["status"] == "decoded" and (varying - covered or varying & (partial - full)):
            report.problems.append(f"{name}: marked decoded, but not every varying byte is")
        counts = report.coverage[(key[0], found["kind"])]
        counts[0] += len(varying)
        counts[1] += len(covered)
        counts[2] += len(varying & (partial - full))
    for key in table.keys() - seen:
        report.problems.append(f"{key[0]} {key[1]}: listed, not in the census")
    return report
