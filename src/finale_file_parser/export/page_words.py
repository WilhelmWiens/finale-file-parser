"""Which page text belongs to the music, and to which measure of which staff.

A Finale file keeps words typed on the page (`pT`, 3.x `HS`) apart from the music, at a distance
from the page's margins. MusicXML has two places for them: `<credit>` for the page and `<words>`
in a measure. The staves of a page run from the top line of its first staff to the top line of
its last one; a block whose top lies between the two is words over the music, everything else is
a credit (NotePad: 306 of 306 blocks between, 4,413 of 4,417 credits outside). Words belong to the
nearest bar start, measured from the block's left top corner to where the bar meets the top line
of a staff.

All distances are EVPU on paper, down from the page's top margin and right from the paper's edge.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from finale_file_parser.ir import Layout, Measure, PageGeometry, Score, SystemGeometry

__all__ = ["BarStart", "bar_starts", "nearest", "over_the_music"]

_NOMINAL_STAFF = 96
_DEFAULT_GAP = 160
"""EVPU between two staves where the file gives neither their tops nor their gap."""


@dataclass(frozen=True)
class BarStart:
    """Where a bar meets the top line of one staff."""

    page: int
    part: int
    """Index in `Score.parts`."""

    measure: int
    """Index in the part's measures."""

    x: float
    y: float


def margins(page: PageGeometry, number: int) -> tuple[int, int, int, int]:
    """Top, left, bottom, right margins page `number`'s text and systems are set from."""
    for own, (top, left, bottom, right) in page.own_margins:
        if own == number:
            return abs(top), abs(left), abs(bottom), abs(right)
    if page.text_margins:
        return page.text_margins
    if number > 1 and page.later_margins:
        return page.later_margins
    return page.top, page.left, page.bottom, page.right


def bar_starts(score: Score, lead: Callable[[int], float], *, view: bool = False) -> list[BarStart]:
    """The bars of every staff on every page, by the systems the file stores.

    With `view` only the staves the score's view shows. NotePad judges by the score's own list
    whether a text stands over the music, and looks for its bar on the staves it shows.

    `lead(measure index)` is the room, in EVPU of the staff's own scale, that clef and signatures
    take at the start of a system. The room above a system shrinks with the page alone; its
    staves and the room below them also with the system and the staff height. The bars inside a
    multi-measure rest are not drawn and not listed.
    """
    layout = score.layout
    if layout is None or layout.page is None or not layout.systems or not score.parts:
        return []
    measures = score.parts[0].measures
    page = layout.page
    folded = _folded(measures)
    firsts = [i for i, m in enumerate(measures) if not i or m.new_system or m.new_page]
    out: list[BarStart] = []
    number, cursor = 1, 0.0
    for index, start in enumerate(firsts):
        system = layout.systems[min(index, len(layout.systems) - 1)]
        if start and measures[start].new_page:
            number, cursor = number + 1, 0.0
        reduction = page.percent / 100
        scale = reduction * system.percent / 100 * system.staff_height / _NOMINAL_STAFF
        end = firsts[index + 1] if index + 1 < len(firsts) else len(measures)
        bars = [i for i in range(start, end) if i not in folded]
        tops = _staves(score, layout, system, view=view)
        cursor -= (system.above_stored + system.top_stored) * reduction
        _, left, _, right = margins(page, number)
        x = left + system.left * scale
        line = (page.width - right - x) / scale - lead(start)
        for bar, width in zip(bars, _widths([measures[i] for i in bars], line), strict=True):
            out.extend(BarStart(number, part, bar, x, cursor + top * scale) for part, top in tops)
            x += (width + (lead(start) if bar == start else 0.0)) * scale
        lowest = max((top for _, top in tops), default=0)
        cursor += (lowest - system.bottom_stored) * scale
    return out


def over_the_music(starts: Sequence[BarStart], y: float) -> bool:
    """Whether a block with its top at `y` lies between the page's first and last staff."""
    return bool(starts) and min(s.y for s in starts) <= y < max(s.y for s in starts)


def nearest(starts: Sequence[BarStart], x: float, y: float) -> BarStart:
    """The bar start nearest to a block's left top corner; of equals the first."""
    return min(starts, key=lambda s: (s.x - x) ** 2 + (s.y - y) ** 2)


def _folded(measures: Sequence[Measure]) -> set[int]:
    return {
        index + bar
        for index, measure in enumerate(measures)
        for bar in range(1, measure.multi_rest or 1)
    }


def _widths(bars: Sequence[Measure], line: float) -> list[float]:
    """The bars' widths; where the file leaves one open, equal shares of the line."""
    known = [bar.width for bar in bars if bar.width is not None]
    if len(known) == len(bars):
        return [float(width) for width in known]
    return [line / len(bars)] * len(bars)


def _staves(
    score: Score, layout: Layout, system: SystemGeometry, *, view: bool
) -> list[tuple[int, int]]:
    """`(part index, depth of its top line)` for each part the system shows."""
    index = {part.id: i for i, part in enumerate(score.parts)}
    tops = layout.tops_of(system) if view else system.staff_tops or layout.staff_tops
    listed = [(index[f"P{staff}"], top) for staff, top in tops if f"P{staff}" in index]
    if listed:
        return listed
    step = _NOMINAL_STAFF + (layout.staff_gap or _DEFAULT_GAP)
    return [(i, i * step) for i in range(len(score.parts))]
