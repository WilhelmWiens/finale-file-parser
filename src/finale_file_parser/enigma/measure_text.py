"""Measure text blocks (ETF `mt`): words a person attached to one measure of one staff.

    measureText(staff, measure) -> textBlock cmper, x, y

`^mt(1,1) 1 224 -236 0 0` attaches text block 1 to measure 1 of instrument 1 at an offset from the
measure's top left (etfspec.pdf). The block is the same `TX` -> `^block(N)` chain a staff name uses
(`enigma.text.text_block`). It is a rehearsal-like label -- "Vorspiel", "Vers 1", "Coda" -- that
belongs to one staff, so it is returned as an `Expression` of category `measureText` and exported
as `<words>`, as a text expression is. The offset is not used. A block with no literal text (only
inserts such as `^title()`) or that does not resolve is skipped.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, field_int
from finale_file_parser.enigma.text import plain_text, text_block
from finale_file_parser.enigma.text_style import font_names, text_runs, text_style
from finale_file_parser.ir import Expression

__all__ = ["measure_texts_by_staff"]

_TAG = "measureText"
CATEGORY = "measureText"


def measure_texts_by_staff(
    document: EnigmaDocument,
) -> dict[tuple[int, int], tuple[Expression, ...]]:
    """The text blocks the score attaches, keyed by `(staff, measure)`, in document order."""
    fonts = font_names(document)
    out: dict[tuple[int, int], list[Expression]] = {}
    for record in document.details.of_tag(_TAG):
        staff = field_int(record.attrs.get("cmper1"))
        measure = field_int(record.attrs.get("cmper2"))
        block = field_int(record.fields.get("textBlock"))
        if staff is None or measure is None or block is None:
            continue
        markup = text_block(document, block)
        text = " ".join(plain_text(markup).split()) if markup else ""
        if text:
            style = text_style(markup or "", fonts)
            out.setdefault((staff, measure), []).append(
                Expression(
                    text=text,
                    category=CATEGORY,
                    runs=text_runs(markup or "", text, fonts=fonts),
                    **style._asdict(),
                )
            )
    return {key: tuple(items) for key, items in out.items()}
