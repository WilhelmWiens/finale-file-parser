"""Write the tag sections and the status table of `mus-spec.md`."""

from __future__ import annotations

from collections import Counter
from typing import Any

Entry = dict[str, Any]

KINDS = ("music", "layout", "setting", "unclear")
STATUSES = ("decoded", "partly", "unknown", "setting")


def _cell(value: object) -> str:
    return "" if value is None else str(value).replace("|", "\\|")


def _tag_name(tag: str) -> str:
    return "two spaces" if tag == "  " else f"`{tag}`"


def _sizes(entry: Entry) -> str:
    size = entry["record_size"]
    low, high = size["min"], size["max"]
    return str(low) if low == high else f"{low} to {high} (usually {size['common']})"


def _field_row(item: Entry) -> str:
    where = str(item["offset"])
    notes = []
    if item.get("repeat"):
        notes.append(f"repeats every {item['repeat']}")
    if item.get("sizes"):
        notes.append("records of " + "/".join(str(s) for s in item["sizes"]) + " bytes")
    if item.get("versions"):
        notes.append("versions " + ", ".join(item["versions"]))
    if item.get("partial"):
        notes.append("not fully known")
    meaning = item["meaning"] or ""
    if notes:
        meaning += f" [{'; '.join(notes)}]"
    evidence = item["evidence"]
    if item["support"] is not None:
        evidence += f", {item['support']}"
    cells = (where, item["size"], item["type"], item["name"], meaning, evidence)
    return "| " + " | ".join(_cell(c) for c in cells) + " |"


def _tag_section(entry: Entry) -> list[str]:
    title = f"#### {_tag_name(entry['tag'])} ({entry['pool']}): {entry['name']}"
    out = [title, ""]
    if entry["meaning"]:
        out += [entry["meaning"], ""]
    out.append(
        f"Kind {entry['kind']}, status {entry['status']}. {entry['files']} files. "
        f"Record {_sizes(entry)} bytes. Key: {entry['key']}. "
        f"Versions: {', '.join(entry['versions'])}."
        + (f" 2012 tag {entry['tag2012']}." if entry["tag2012"] is not None else "")
    )
    out.append("")
    if entry["fields"]:
        out += [
            "| offset | size | type | name | meaning | evidence (files) |",
            "|---|---|---|---|---|---|",
            *[_field_row(item) for item in entry["fields"]],
            "",
        ]
    if entry["notes"]:
        out += [entry["notes"], ""]
    return out


def _compact_table(entries: list[Entry]) -> list[str]:
    out = [
        "| tag | pool | name | kind | status | files | bytes | 2012 tag |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for entry in entries:
        cells = (
            _tag_name(entry["tag"]),
            entry["pool"],
            entry["name"],
            entry["kind"],
            entry["status"],
            entry["files"],
            _sizes(entry),
            entry["tag2012"],
        )
        out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    return out


def _by_files(entry: Entry) -> tuple[int, str, str]:
    return (-int(entry["files"]), entry["pool"], entry["tag"])


def render_tags(tags: list[Entry]) -> str:
    """Section 8: one block per tag with fields, then a table of the rest."""
    described = sorted((e for e in tags if e["fields"]), key=_by_files)
    bare = sorted((e for e in tags if not e["fields"]), key=_by_files)
    out = ["### 8.1 Tags with known fields", ""]
    for kind in KINDS:
        for entry in described:
            if entry["kind"] == kind:
                out += _tag_section(entry)
    out += [
        "### 8.2 Tags with no known field",
        "",
        "Notes on single tags are in `mus-tags.json`.",
        "",
        *_compact_table(bare),
    ]
    return "\n".join(out)


def render_status(tags: list[Entry]) -> str:
    """Section 9: counts per status and kind, and what is still open."""
    counts = Counter((e["kind"], e["status"]) for e in tags)
    out = [
        "| kind | " + " | ".join(STATUSES) + " | total |",
        "|---|" + "---|" * (len(STATUSES) + 1),
    ]
    for kind in KINDS:
        row = [counts[(kind, status)] for status in STATUSES]
        out.append(f"| {kind} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    total = [sum(counts[(k, s)] for k in KINDS) for s in STATUSES]
    out.append("| all | " + " | ".join(map(str, total)) + f" | {len(tags)} |")
    for kind in ("music", "layout"):
        for status in ("unknown", "partly"):
            chosen = sorted(
                (e for e in tags if e["kind"] == kind and e["status"] == status), key=_by_files
            )
            names = ", ".join(
                f"{_tag_name(e['tag'])} {e['pool'][0]} ({e['files']})" for e in chosen
            )
            out += ["", f"**{kind}, {status}** (pool o/d, files): {names or 'none'}."]
    return "\n".join(out)


CARRIED = {
    "yes": "exported",
    "part": "exported in part",
    "a": "(a) no MusicXML form, or only a link between records",
    "b": "(b) meaning not known",
    "c": "(c) playback detail MuseScore ignores",
    "d": "(d) layout or look, goal 3",
    "e": "(e) MISSING",
}


def render_export(tags: list[Entry], entry_rows: list[list[Any]]) -> str:
    """Section 10: what of every music field and entry flag reaches the MusicXML.

    A field's `export` rows are `[bits, files, class, element or reason]`; `entry_rows` are
    `[record, field, files, class, element or reason]`.
    """
    rows: list[tuple[str, str, Any, str, str]] = []
    for entry in sorted((e for e in tags if e["kind"] == "music"), key=_by_files):
        for item in entry["fields"]:
            for part, files, carried, where in item.get("export", []):
                label = f"{item['name']} (+{item['offset']})" + (f", {part}" if part else "")
                record = f"{_tag_name(entry['tag'])} ({entry['pool']})"
                rows.append((record, label, files, carried, where))
    rows += [(record, field, files, c, w) for record, field, files, c, w in entry_rows]
    head = "| record | field | files | carried | MusicXML element, or why not |"
    rule = "|---|---|---|---|---|"
    out = ["| class | rows |", "|---|---|"]
    counts = Counter(row[3] for row in rows)
    out += [f"| {text} | {counts[key]} |" for key, text in CARRIED.items()]
    missing = sorted((row for row in rows if row[3] == "e"), key=lambda row: -(row[2] or 0))
    for title, chosen in (("Missing, by number of files", missing), ("All fields", rows)):
        out += ["", f"### {title}", "", head, rule]
        for record, field, files, carried, where in chosen:
            cells = (record, field, files, "yes" if carried == "yes" else carried, where)
            out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    return "\n".join(out)


def _replace(text: str, name: str, body: str) -> str:
    begin, end = f"<!-- {name}:begin -->", f"<!-- {name}:end -->"
    head, found, rest = text.partition(begin)
    _, closed, tail = rest.partition(end)
    if not found or not closed:
        raise ValueError(f"the spec has no {begin} ... {end} block")
    return f"{head}{begin}\n\n{body}\n\n{end}{tail}"


def render_into(text: str, tags: list[Entry], entry_rows: list[list[Any]] | None = None) -> str:
    """`text` with the generated blocks rewritten; the export block only with `entry_rows`."""
    out = _replace(_replace(text, "tags", render_tags(tags)), "status", render_status(tags))
    if entry_rows is None:
        return out
    return _replace(out, "export", render_export(tags, entry_rows))
