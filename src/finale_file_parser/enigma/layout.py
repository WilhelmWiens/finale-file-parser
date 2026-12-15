"""The page layout a document records: paper, margins, systems, page text, measure widths.

Only the row-era (`.mus` 1997-2006) readers produce these records so far (`pageSpec`,
`staffSystemSpec`, `staffGap`, `pageCredit`, and `measSpec.width`); a `.musx` yields no layout.
Units stay EVPU, 288 to the inch; turning them into tenths is the exporter's choice.
"""

from __future__ import annotations

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.ir import Layout, PageGeometry, PageText, SystemGeometry

__all__ = ["measure_widths", "read_layout", "system_ranges"]

_PERCENT = 100
_UNSTRETCHED = 10_000


def _int(record: Record, name: str, default: int = 0) -> int:
    value = field_int(record.fields.get(name))
    return default if value is None else value


def _cmper(record: Record) -> int:
    return field_int(record.attrs.get("cmper")) or 0


def _systems(document: EnigmaDocument) -> tuple[SystemGeometry, ...]:
    records = sorted(document.others.of_tag("staffSystemSpec"), key=_cmper)
    return tuple(
        SystemGeometry(
            first_measure=_int(r, "firstMeasure"),
            next_measure=_int(r, "nextMeasure"),
            stretch=_int(r, "horzPercent") or _UNSTRETCHED,
            top=abs(_int(r, "top")),
            left=abs(_int(r, "left")),
            right=abs(_int(r, "right")),
            bottom=abs(_int(r, "bottom")),
            above=abs(_int(r, "above")),
            percent=_int(r, "percent") or _PERCENT,
        )
        for r in records
    )


def system_ranges(systems: tuple[SystemGeometry, ...]) -> list[tuple[int, int | None]]:
    """The measures each system covers, `(first, first of the next system or None)`.

    A system whose `first_measure` is 0 starts where the one before it ends. One whose start
    cannot be worked out comes back as `(0, None)`.
    """
    starts: list[int] = []
    for index, system in enumerate(systems):
        start = system.first_measure or (systems[index - 1].next_measure if index else 0)
        starts.append(start)
    out: list[tuple[int, int | None]] = []
    for index, system in enumerate(systems):
        end = system.next_measure or (starts[index + 1] if index + 1 < len(systems) else 0)
        out.append((starts[index], end or None))
    return out


def _page(document: EnigmaDocument) -> PageGeometry | None:
    pages = sorted(document.others.of_tag("pageSpec"), key=_cmper)
    if not pages:
        return None
    first = pages[0]
    return PageGeometry(
        height=_int(first, "height"),
        width=_int(first, "width"),
        top=abs(_int(first, "top")),
        left=abs(_int(first, "left")),
        bottom=abs(_int(first, "bottom")),
        right=abs(_int(first, "right")),
        percent=_int(first, "percent") or _PERCENT,
    )


def _page_starts(document: EnigmaDocument, ranges: list[tuple[int, int | None]]) -> tuple[int, ...]:
    starts: list[int] = []
    for record in sorted(document.others.of_tag("pageSpec"), key=_cmper)[1:]:
        system = _int(record, "firstSystem")
        if 1 < system <= len(ranges) and ranges[system - 1][0]:
            starts.append(ranges[system - 1][0])
    return tuple(starts)


def read_layout(document: EnigmaDocument) -> Layout | None:
    """The document's layout, or None when it records none."""
    page = _page(document)
    systems = _systems(document)
    texts = tuple(
        PageText(
            text=r.text,
            x=_int(r, "x"),
            y=_int(r, "y"),
            size=_int(r, "size"),
            align=str(r.fields.get("align", "left")),
        )
        for r in document.others.of_tag("pageCredit")
    )
    gaps = document.others.of_tag("staffGap")
    if page is None and not systems and not texts and not gaps:
        return None
    ranges = system_ranges(systems)
    system_starts = sorted(
        {
            m
            for system, (start, _) in zip(systems, ranges, strict=True)
            for m in (start, system.next_measure)
            if m
        }
    )
    return Layout(
        page=page,
        systems=systems,
        system_starts=tuple(system_starts),
        page_starts=_page_starts(document, ranges),
        staff_gap=_int(gaps[0], "gap") if gaps else None,
        page_text=texts,
    )


def measure_widths(document: EnigmaDocument, layout: Layout | None) -> dict[int, int]:
    """EVPU width per measure number: stored measure space times its system's stretch.

    Only measures inside a system whose first and last measure the file fixes are given a width,
    and none for a system whose widths would overflow the page's text area.
    """
    spaces = {
        _cmper(r): _int(r, "width")
        for r in document.others.of_tag("measSpec")
        if "part" not in r.attrs
    }
    if layout is None:
        return {}
    out: dict[int, int] = {}
    page = layout.page
    for system, (start, end) in zip(layout.systems, system_ranges(layout.systems), strict=True):
        if not start or end is None:
            continue
        widths = {
            number: round(spaces[number] * system.stretch / _UNSTRETCHED)
            for number in range(start, end)
            if spaces.get(number)
        }
        if page is not None and page.width:
            # The widths of a system are laid out to fill the line, so a total that overflows
            # the text area means the staff's scale is not the page's times the system's
            # (a resized staff). Then no width is a safe one.
            scale = page.percent * system.percent / (_PERCENT * _PERCENT)
            area = page.width - page.left - page.right
            if sum(widths.values()) * scale > area:
                continue
        out.update(widths)
    return out
