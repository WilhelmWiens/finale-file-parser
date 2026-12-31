"""Command line of the `.mus` specification tools.

PYTHONPATH=scripts python -m mus_spec render
PYTHONPATH=scripts python -m mus_spec check CENSUS.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .check import check
from .render import render_into

FORMATS = Path(__file__).resolve().parents[2] / "docs" / "formats"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mus_spec", description=__doc__)
    parser.add_argument("--tags", type=Path, default=FORMATS / "mus-tags.json")
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("render", help="rewrite the generated parts of mus-spec.md")
    render.add_argument("--spec", type=Path, default=FORMATS / "mus-spec.md")
    checker = commands.add_parser("check", help="compare the tag table with a record census")
    checker.add_argument("census", type=Path)
    args = parser.parse_args(argv)

    tags = json.loads(args.tags.read_text(encoding="utf-8"))
    if args.command == "render":
        beside = args.tags.with_name("mus-export-entries.json")
        entries = json.loads(beside.read_text(encoding="utf-8")) if beside.exists() else None
        args.spec.write_text(
            render_into(args.spec.read_text(encoding="utf-8"), tags, entries), encoding="utf-8"
        )
        return 0
    census = json.loads(args.census.read_text(encoding="utf-8"))
    report = check(tags, census)
    print("\n".join(report.lines()))
    return 1 if report.problems else 0


if __name__ == "__main__":
    sys.exit(main())
