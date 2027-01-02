"""The page layout a document records: paper, margins, systems, page text, measure widths.

Only the row-era (`.mus` 1997-2006) readers produce these records so far (`pageSpec`,
`staffSystemSpec`, `staffGap`, `pageCredit`, and `measSpec.width`); a `.musx` yields no layout.
Units stay EVPU, 288 to the inch; turning them into tenths is the exporter's choice.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import replace

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.ir import Layout, PageGeometry, PageText, SystemGeometry, TextRun

__all__ = [
    "folded_bars",
    "measure_spaces",
    "measure_widths",
    "multi_rests",
    "read_layout",
    "staff_gaps",
    "staff_sizes",
    "system_numbers",
    "system_ranges",
]

_PERCENT = 100
_UNSTRETCHED = 10_000
_NOMINAL_STAFF_HEIGHT = 96
_DEFAULT_MARGIN = 144
_PO_SHOWN_RIGHT = 68
"""Half an inch in EVPU."""


def _int(record: Record, name: str, default: int = 0) -> int:
    value = field_int(record.fields.get(name))
    return default if value is None else value


def _cmper(record: Record) -> int:
    return field_int(record.attrs.get("cmper")) or 0


_STAFF_HEIGHT_RANGE = (60, 200)
"""Stored staff heights outside this are not heights (piece 1716: 2, 32 sixteenths;
the others are 79 to 125): the nominal one is used."""


def _staff_height(stored: int) -> int:
    low, high = _STAFF_HEIGHT_RANGE
    return stored if low <= stored <= high else _NOMINAL_STAFF_HEIGHT


def _staff_tops(record: Record | None, name: str = "tops") -> tuple[tuple[int, int], ...]:
    """The staves of an instrument list, each with the depth of its top line, from the top down."""
    if record is None or not record.fields.get(name):
        return ()
    slots = [slot.split(":") for slot in str(record.fields[name]).split(",")]
    tops = ((int(a), int(b)) for a, b in slots)
    return tuple(sorted((top for top in tops if top[0]), key=lambda staff: staff[1]))


def _systems(document: EnigmaDocument) -> tuple[SystemGeometry, ...]:
    records = sorted(document.others.of_tag("staffSystemSpec"), key=_cmper)
    listed = {_cmper(r): r for r in document.others.of_tag("systemStaves")}
    stacks = {number: _int(r, "stack") for number, r in listed.items()}
    return tuple(
        SystemGeometry(
            stack=stacks.get(_cmper(r)) or None,
            staff_tops=_staff_tops(listed.get(_cmper(r))),
            first_measure=_int(r, "firstMeasure"),
            next_measure=_int(r, "nextMeasure"),
            stretch=_int(r, "horzPercent") or _UNSTRETCHED,
            top=abs(_int(r, "top")),
            left=abs(_int(r, "left")),
            right=abs(_int(r, "right")),
            bottom=abs(_int(r, "bottom")),
            above=abs(_int(r, "above")),
            percent=_int(r, "percent") or _PERCENT,
            staff_height=_staff_height(_int(r, "staffHeight")),
            above_stored=_int(r, "above"),
            top_stored=_int(r, "top"),
            bottom_stored=_int(r, "bottom"),
        )
        for r in records
    )


_AUTO_LINE_START = 140
"""EVPU a later system's first measure spends on its clef, key and time signature when Finale
fills the line itself (measured on 53 files whose systems the file leaves wholly to Finale)."""

_AUTO_FIRST_START = 320
"""The same for the first system, which also carries the staff names."""


def _geometry(systems: tuple[SystemGeometry, ...], index: int) -> SystemGeometry:
    """System `index`'s spacing: the file's own, or the last one stored (a system Finale added)."""
    if systems:
        return systems[min(index, len(systems) - 1)]
    return SystemGeometry(
        stack=None,
        first_measure=0,
        next_measure=0,
        stretch=_UNSTRETCHED,
        top=0,
        left=0,
        right=0,
        bottom=200,
        above=0,
        percent=_PERCENT,
        staff_height=_NOMINAL_STAFF_HEIGHT,
        bottom_stored=-200,
    )


def _without_stale(
    systems: tuple[SystemGeometry, ...], spaces: dict[int, int]
) -> tuple[SystemGeometry, ...]:
    """A file whose only stored system ends before the piece does holds a record Finale has not
    recalculated (piece 1989, piece 6823: measure 1 alone at 321 %, NotePad two or three
    measures a line from the start): its spacing becomes the template `auto_flow` fills."""
    if len(systems) != 1 or not spaces:
        return systems
    only = systems[0]
    if only.first_measure != 1 or not only.next_measure or only.next_measure > max(spaces):
        return systems
    template = replace(only, next_measure=0, stretch=_UNSTRETCHED)
    return (template, replace(template, first_measure=0))


def auto_flow(
    systems: tuple[SystemGeometry, ...],
    spaces: dict[int, int],
    page: PageGeometry | None,
) -> list[tuple[int, int | None]] | None:
    """The systems of a file that leaves them all to Finale, `(first, first of the next)` each.

    That is a file with no system specs at all, or one whose only stored system is the first and
    names no end (the spec list is a template: piece 5373, 25 specs, 39 systems). Finale then
    puts as many measures on a line as its stored widths fill (the first system after the clef,
    key and staff names, the later ones after the clef and key). Exact in 42 of 53 such files,
    the rest off by a measure. None for any other file.
    """
    if page is None or not page.width or not spaces:
        return None
    if systems and (
        len(systems) < 2
        or systems[0].first_measure != 1
        or systems[0].next_measure
        or systems[0].stretch != _UNSTRETCHED
        or any(system.first_measure or system.next_measure for system in systems[1:])
    ):
        return None
    last = max(spaces)
    out: list[tuple[int, int | None]] = []
    measure = min(spaces)
    while measure <= last:
        system = _geometry(systems, len(out))
        scale = page.percent * system.percent * system.staff_height / (_PERCENT * _PERCENT * 96)
        room = _text_area(page, system)
        used: float = _AUTO_LINE_START if out else _AUTO_FIRST_START
        start = measure
        while measure <= last:
            width = spaces.get(measure, 0) * scale
            if width and used + width > room and measure > start:
                break
            used += width
            measure += 1
        out.append((start, measure if measure <= last else None))
    return out


_OVERFLOW = 1.05
"""Slack before a system's widths count as too wide for its line."""

_FILL = 0.92
"""How much of its line a justified system's measures fill, at stored widths times stretch, page
and system reduction (they omit the clef, key and time signature a system opens with).
Measured over 560 systems whose ends the file fixes: 0.92 names the true last measure of 517."""


def _text_area(page: PageGeometry | None, system: SystemGeometry) -> float:
    """EVPU of paper between the margins and the system's own margins, at the later pages'."""
    if page is None or not page.width:
        return 0.0
    left, right = page.line or (
        page.later_margins[1] if page.later_margins else page.left,
        page.right,
    )
    return page.width - left - right - system.left - system.right


def _inferred_end(
    system: SystemGeometry,
    start: int,
    spaces: dict[int, int],
    page: PageGeometry | None,
) -> int | None:
    """Where a stretched system with no stored end stops: the measure count whose stretched
    widths fill the line best. None for an unstretched one (the last system is not justified)."""
    area = _text_area(page, system)
    if system.stretch == _UNSTRETCHED or area <= 0 or page is None or not spaces:
        return None
    scale = page.percent * system.percent * system.staff_height / (_PERCENT * _PERCENT * 96)
    last = max(spaces)
    best: tuple[float, int] | None = None
    total = 0.0
    for measure in range(start, last + 1):
        width = spaces.get(measure, 0)
        total += width * system.stretch / _UNSTRETCHED * scale / area
        miss = abs(total - _FILL)
        # Bars folded into a rest drawn as one have no width: the line does not end before them.
        if best is None or miss < best[0] or (not width and best[1] == measure):
            best = (miss, measure + 1)
        if total > _FILL + 0.3:
            break
    return best[1] if best else None


def system_ranges(
    systems: tuple[SystemGeometry, ...],
    spaces: dict[int, int] | None = None,
    page: PageGeometry | None = None,
) -> list[tuple[int, int | None]]:
    """The measures each system covers, `(first, first of the next system or None)`.

    A system whose `first_measure` is 0 starts where the one before it ends. With the measure
    spaces and the page, a justified system whose end the file leaves to Finale ends where its
    measures fill the line. One whose start cannot be worked out comes back as `(0, None)`.
    """
    out: list[tuple[int, int | None]] = []
    previous_end: int | None = 0
    for index, system in enumerate(systems):
        start = system.first_measure or previous_end or 0
        end: int | None = system.next_measure or None
        if end is None and start and index + 1 < len(systems) and systems[index + 1].first_measure:
            end = systems[index + 1].first_measure
        if end is None and start and spaces:
            end = _inferred_end(system, start, spaces, page)
        out.append((start, end))
        previous_end = end
    return out


def _margins(record: Record) -> tuple[int, int, int, int]:
    """Top, left, bottom and right margin of a page spec, as stored."""
    return (
        abs(_int(record, "top")),
        abs(_int(record, "left")),
        abs(_int(record, "bottom")),
        abs(_int(record, "right")),
    )


def _own_margins(
    pages: list[Record],
) -> tuple[tuple[int, tuple[int, int, int, int]], ...]:
    """Each page's own margins by its number, top and right turned from their stored sign. A spec
    numbered 0 belongs to no page (17 files)."""
    out = []
    for record in pages:
        prefix = "" if "top" in record.fields else "po"
        names = [
            prefix + (side.capitalize() if prefix else side)
            for side in ("top", "left", "bottom", "right")
        ]
        if "stored" in record.fields or names[0] not in record.fields or not _cmper(record):
            continue
        top, left, bottom, right = (_int(record, name) for name in names)
        out.append((_cmper(record), (-top, left, bottom, -right)))
    return tuple(out)


def _shown_top(record: Record) -> int:
    """The top margin NotePad exports for a page spec.

    A stored top above half an inch is shown as half an inch, or as the right margin when that
    is wider (444 of 473 files; the stored top alone fits 342); a top within half an inch, and
    the top of a file whose bottom is stored with the sign a margin never has (negative), are
    shown as stored.
    """
    top, right = abs(_int(record, "top")), abs(_int(record, "right"))
    if _int(record, "bottom") < 0 or top <= _DEFAULT_MARGIN:
        return top
    return max(_DEFAULT_MARGIN, right)


def _page(document: EnigmaDocument) -> PageGeometry | None:
    pages = sorted(document.others.of_tag("pageSpec"), key=_cmper)
    if not pages:
        return None
    first = pages[0]
    # NotePad scales the whole score by the last page's reduction (piece 2311:
    # 75, 75, 44 -> 44; 7 of the 7 files whose pages differ).
    percent = _int(pages[-1], "percent") or _int(first, "percent") or _PERCENT
    defaults = next(iter(document.others.of_tag("pageDefaults")), None)
    default_margins = _margins(defaults) if defaults is not None else None
    default_sign = -1 if defaults is not None and _int(defaults, "bottom") < 0 else 1
    mirrored = defaults is not None and _int(defaults, "mirrored") == 1
    if "top" not in first.fields:
        # A 3.x page spec stores no margins: its `PO` record (merged in as `po*`) holds them.
        # The staves are laid out between those, but NotePad exports half an inch each side
        # unless the right margin is 68 (all 5 such files; none of the 7 others: file 6466 has
        # `PO` left 216 and exports 144).
        po = (
            abs(_int(first, "poTop")),
            abs(_int(first, "poLeft")),
            abs(_int(first, "poBottom")),
            abs(_int(first, "poRight")),
        )
        shown = po if "poTop" in first.fields and po[3] == _PO_SHOWN_RIGHT else None
        # Only pages after the first are fitted, so a second page's own `PO` counts there
        # (piece 7189: page 1 starts 1675 EVPU down, under its title; pages 2 on, 144).
        fitted = po
        if len(pages) > 1 and "poTop" in pages[1].fields:
            second = pages[1]
            fitted = (
                abs(_int(second, "poTop")),
                abs(_int(second, "poLeft")),
                abs(_int(second, "poBottom")),
                abs(_int(second, "poRight")),
            )
        top, left, bottom, right = shown or (_DEFAULT_MARGIN,) * 4
        return PageGeometry(
            height=_int(first, "height"),
            width=_int(first, "width"),
            top=top,
            left=left,
            bottom=bottom,
            right=right,
            percent=percent,
            line=(po[1], po[3]) if "poTop" in first.fields else None,
            text_margins=po if "poTop" in first.fields else None,
            fit_margins=fitted if "poTop" in first.fields else None,
            own_margins=_own_margins(pages),
            default_margins=default_margins,
            default_bottom_sign=default_sign,
            mirrored=mirrored,
        )
    later = _margins(pages[1]) if len(pages) > 1 else None
    top, left, bottom, right = _margins(first)
    # A page rebuilt from a 3.x file's own rows (no `PS`) shows the margins as stored.
    shown_top = (
        None if "stored" in first.fields else _shown_top(pages[1] if len(pages) > 1 else first)
    )
    return PageGeometry(
        height=_int(first, "height"),
        width=_int(first, "width"),
        top=top,
        left=left,
        bottom=bottom,
        right=right,
        percent=percent,
        later_margins=later,
        shown_top=shown_top,
        default_margins=default_margins,
        default_bottom_sign=default_sign,
        mirrored=mirrored,
        below_bottom=max(0, -_int(pages[1] if len(pages) > 1 else first, "bottom")),
        own_margins=_own_margins(pages),
    )


def _page_starts(
    document: EnigmaDocument,
    ranges: list[tuple[int, int | None]],
    systems: tuple[SystemGeometry, ...],
    page: PageGeometry | None,
    stack: int | None,
    *,
    legacy: bool = False,
    flowed: bool = False,
) -> tuple[int, ...]:
    """The first measure of each page after the first.

    A page spec names its first system, or leaves it to Finale (0): a page Finale had not laid
    out when the file was saved. Neither had it the systems of that page, which name no first
    measure, so the page begins at the first such system; when every system is laid out there is
    no such page. Later pages begin where the one before ran out of room: systems are added
    while their staves, their own spacing above and the page's text height allow. A 3.x file
    (`legacy`) stores one page spec only; Finale adds the pages the systems need, and so do we.
    """
    specs = sorted(document.others.of_tag("pageSpec"), key=_cmper)
    starts: list[int] = []
    system = 1
    for index, record in enumerate(specs):
        named = _int(record, "firstSystem")
        if index and named:
            system = named
        elif (
            index
            and not legacy
            and 0 < system <= len(systems)
            and systems[system - 1].first_measure
        ):
            unplaced = (
                number
                for number, later in enumerate(systems[system:], system + 1)
                if not later.first_measure
            )
            if not (following := next(unplaced, None)):
                continue
            system = following
        elif (
            index
            and (
                fit := _systems_per_page(
                    systems, page, stack, system - 1, legacy, flowed, specs[index - 1]
                )
            )
            is not None
        ):
            system += fit
        elif index:
            continue
        if index and 1 < system <= len(ranges) and ranges[system - 1][0]:
            starts.append(ranges[system - 1][0])
    while legacy and specs:
        fit = _systems_per_page(systems, page, stack, system - 1, legacy, flowed)
        if fit is None:
            break
        system += fit
        if not 1 < system <= len(ranges) or not ranges[system - 1][0]:
            break
        starts.append(ranges[system - 1][0])
    return tuple(starts)


_LEGACY_SLACK = 1.01
"""A 3.x page takes systems while their sum stays within the page's text height. One-staff files:
the pages that held their systems sum to at most 0.99 of it, those that did not to 1.03 or more
(60 of 61 pages; piece 4232 is the exception at 1.15)."""


def _system_height(system: SystemGeometry, page: PageGeometry, stack: int) -> float:
    """What a system of a file from 4.x on takes of its page, in EVPU of the paper.

    Its top margin (stored negative), the space above it, the offset of its lowest staff (the
    stack less that staff's own height) and its bottom margin.
    """
    return (
        (
            (system.stack or stack)
            - _NOMINAL_STAFF_HEIGHT
            - system.top_stored
            - system.bottom_stored
            - system.above_stored
        )
        * (page.percent * system.percent * system.staff_height)
        / (_PERCENT * _PERCENT * 96)
    )


def _systems_per_page(
    systems: tuple[SystemGeometry, ...],
    page: PageGeometry | None,
    stack: int | None,
    first: int,
    legacy: bool = False,
    flowed: bool = False,
    spec: Record | None = None,
) -> int | None:
    """How many systems, counting from index `first`, fit on a page; None when unknowable.

    A 3.x system (`legacy`, `stack` the top of its lowest staff) takes that, its own `top` and
    `bottom` and `above`, all times the page's and system's reduction.
    """
    if page is None or stack is None or not page.height or not systems:
        return None
    if legacy:
        top, _, bottom, _ = page.fit_margins or (page.top, 0, page.bottom, 0)
        room = (page.height - top - bottom) * _LEGACY_SLACK
        used = 0.0
        count = 0
        for system in systems[first:]:
            scale = page.percent * system.percent / (_PERCENT * _PERCENT)
            size = (system.stack or stack) + system.top + system.bottom + system.above
            if used + size * scale > room:
                break
            used += size * scale
            count += 1
        # A system taller than the page is one Finale shows with fewer staves ("optimize staves":
        # piece 3632, piece 5354): which staves it keeps is not stored, but NotePad puts one such
        # system on each page in every file whose systems Finale flows itself (14 of 14).
        return count or (1 if flowed else None)
    # Each page is filled between its own margins, as they are stored for it: the top one is
    # negative, and a negative bottom one gives room below the page's text area.
    if spec is not None:
        room = page.height + _int(spec, "top") - _int(spec, "bottom")
    else:
        room = page.height - page.top - page.bottom
    used = 0.0
    count = 0
    for system in systems[first:]:
        used += _system_height(system, page, stack)
        if used > room:
            break
        count += 1
    return max(count, 1)


def _runs(records: object) -> tuple[TextRun, ...]:
    return tuple(
        TextRun(
            text=r.text,
            bold=bool(_int(r, "bold")),
            italic=bool(_int(r, "italic")),
            underline=bool(_int(r, "underline")),
            font=str(r.fields.get("font", "")),
            fixed=bool(_int(r, "fixed")),
            size=_int(r, "size"),
        )
        for r in (records if isinstance(records, tuple) else ())
        if isinstance(r, Record)
    )


def read_layout(document: EnigmaDocument) -> Layout | None:
    """The document's layout, or None when it records none."""
    page = _page(document)
    spaces = measure_spaces(document)
    systems = _without_stale(_systems(document), spaces)
    texts = tuple(
        PageText(
            text=r.text,
            x=_int(r, "x"),
            y=_int(r, "y"),
            size=_int(r, "size"),
            align=str(r.fields.get("align", "left")),
            first_page=_int(r, "first", 1),
            last_page=_int(r, "last"),
            parity=_int(r, "parity"),
            bottom=bool(_int(r, "bottom")),
            baseline=bool(_int(r, "baseline")),
            bold=bool(_int(r, "bold")),
            italic=bool(_int(r, "italic")),
            underline=bool(_int(r, "underline")),
            font=str(r.fields.get("font", "")),
            fixed=bool(_int(r, "fixed")),
            runs=_runs(r.fields.get("runs")),
        )
        for r in document.others.of_tag("pageCredit")
    )
    gaps = document.others.of_tag("staffGap")
    if page is None and not systems and not texts and not gaps:
        return None
    flow = auto_flow(systems, spaces, page)
    ranges = flow or system_ranges(systems, spaces, page)
    if flow:
        systems_fit = tuple(_geometry(systems, index) for index in range(len(flow)))
    else:
        systems_fit = systems
    system_starts = sorted({m for start, end in ranges for m in (start, end) if m})
    # Every placed system has its own staff list (3.x `IU(n)`), so each one's height is known.
    listed = all(s.stack for s, (start, _) in zip(systems_fit, ranges, strict=False) if start)
    staff_tops = _staff_tops(gaps[0]) if gaps else ()
    view_tops = (
        _staff_tops(gaps[0], "viewTops")
        if gaps and not any(system.staff_tops for system in systems)
        else ()
    )
    return Layout(
        page=page,
        systems=_with_last_sizes(document, systems, view_tops or staff_tops),
        system_starts=tuple(system_starts),
        flow=tuple(flow or ()),
        page_starts=_page_starts(
            document,
            ranges,
            systems_fit,
            page,
            _page_stack(gaps, page, flowed=bool(flow), listed=bool(ranges) and listed),
            legacy=bool(gaps and gaps[0].fields.get("rows")),
            flowed=bool(flow),
        ),
        staff_gap=(_int(gaps[0], "gap") or None) if gaps else None,
        staff_stack=_int(gaps[0], "stack") or None
        if gaps and not gaps[0].fields.get("rows")
        else None,
        page_text=texts,
        staff_tops=staff_tops,
        view_tops=view_tops,
        new_system=_new_system(document),
    )


def system_numbers(document: EnigmaDocument, layout: Layout) -> dict[int, int]:
    """The number of the system each measure stands in, as far as the file fixes the systems."""
    ranges = layout.flow or system_ranges(layout.systems, measure_spaces(document), layout.page)
    last = max(measure_spaces(document), default=0)
    out: dict[int, int] = {}
    for number, (start, end) in enumerate(ranges, 1):
        if start:
            out.update(dict.fromkeys(range(start, end or last + 1), number))
    return out


def _with_last_sizes(
    document: EnigmaDocument,
    systems: tuple[SystemGeometry, ...],
    usual: tuple[tuple[int, int], ...],
) -> tuple[SystemGeometry, ...]:
    sizes = _stored_sizes(document)
    if not sizes:
        return systems
    return tuple(
        replace(system, last_percent=sizes.get((tops[-1][0], number)) or _PERCENT)
        if (tops := system.staff_tops or usual)
        else system
        for number, system in enumerate(systems, 1)
    )


def _stored_sizes(document: EnigmaDocument) -> dict[tuple[int, int], int]:
    """The percent of each staff in a system that has one, by `(staff, system number)`."""
    return {
        (_int_attr(record, "cmper2"), _int_attr(record, "cmper1")): _int(record, "percent")
        for record in document.details.of_tag("staffSize")
    }


def staff_sizes(
    document: EnigmaDocument, layout: Layout | None, staves: Sequence[int]
) -> dict[int, tuple[tuple[int, int], ...]]:
    """By staff, the measures where its size changes and the percent from there on: that of the
    staff in the system (`LP`, one record for a system and a staff; 100 without one) times the
    system's own, as far as that differs from the score's."""
    if layout is None or not layout.systems:
        return {}
    stored = _stored_sizes(document)
    whole = layout.system_percent
    if not stored and all(system.percent == whole for system in layout.systems):
        return {}
    ranges = layout.flow or system_ranges(layout.systems, measure_spaces(document), layout.page)
    out = {}
    for staff in staves:
        changes: list[tuple[int, int]] = []
        before = _PERCENT
        for number, (start, _) in enumerate(ranges, 1):
            system = _geometry(layout.systems, number - 1)
            percent = round((stored.get((staff, number)) or _PERCENT) * system.percent / whole)
            if start and percent != before:
                changes.append((start, percent))
                before = percent
        if changes:
            out[staff] = tuple(changes)
    return out


def _new_system(document: EnigmaDocument) -> SystemGeometry | None:
    for record in document.options.of_tag("defaultSystem"):
        return SystemGeometry(
            first_measure=0,
            top_stored=_int(record, "top"),
            bottom_stored=_int(record, "bottom"),
            above_stored=_int(record, "distance"),
        )
    return None


def staff_gaps(
    document: EnigmaDocument, layout: Layout | None, staves: Sequence[int]
) -> dict[int, tuple[tuple[int, int], ...]]:
    """By staff, `Part.staff_gaps`: `(first measure, EVPU)` of every system with a staff above,
    from the bottom line of that one at its own size in the system."""
    if layout is None or not layout.systems:
        return {}
    sizes = _stored_sizes(document)
    ranges = layout.flow or system_ranges(layout.systems, measure_spaces(document), layout.page)
    out: dict[int, list[tuple[int, int]]] = {}
    for number, (start, _) in enumerate(ranges):
        tops = layout.tops_of(_geometry(layout.systems, number))
        # The first staff of a view and those it leaves out stand where the score has them.
        below = {staff for staff, _ in [top for top in tops if top[0] in staves][1:]}
        left_out = layout.staff_tops if layout.view_tops else ()
        if start:
            for listed in (tops, left_out):
                shown = [top for top in listed if top[0] in staves]
                for (above, upper), (staff, lower) in itertools.pairwise(shown):
                    if listed is tops or staff not in below:
                        percent = sizes.get((above, number + 1)) or _PERCENT
                        gap = lower - upper - _NOMINAL_STAFF_HEIGHT * percent // _PERCENT
                        out.setdefault(staff, []).append((start, gap))
    return {staff: tuple(gaps) for staff, gaps in out.items()}


def staff_hidden(
    document: EnigmaDocument, layout: Layout | None, staves: Sequence[int]
) -> dict[int, tuple[tuple[int, bool], ...]]:
    """By staff, `Part.staff_hidden`: a system that lists its staves hides all the others, and so
    does a view with a list of its own."""
    if layout is None or not (
        layout.view_tops or any(system.staff_tops for system in layout.systems)
    ):
        return {}
    ranges = layout.flow or system_ranges(layout.systems, measure_spaces(document), layout.page)
    out = {}
    for staff in staves:
        changes: list[tuple[int, bool]] = []
        before = False
        for number, (start, _) in enumerate(ranges):
            listed = _geometry(layout.systems, number).staff_tops or layout.view_tops
            hidden = bool(listed) and staff not in {shown for shown, _ in listed}
            if start and hidden != before:
                changes.append((start, hidden))
                before = hidden
        if changes:
            out[staff] = tuple(changes)
    return out


def _int_attr(record: Record, name: str) -> int:
    return field_int(record.attrs.get(name)) or 0


def _page_stack(
    gaps: Sequence[Record],
    page: PageGeometry | None,
    *,
    flowed: bool = False,
    listed: bool = False,
) -> int | None:
    """The stack the page fit works with: a 4.x file's, or a 3.x file's lowest staff top when the
    file has one staff and the 3.x page spec (`PO` margins) -- with two or more staves the sum of
    the staves' tops does not separate the pages that held their systems from those that did not
    (a ratio of 0.9 to 1.2 on both sides of 53 pages), with one it does (at most 0.99 against at
    least 1.03 on 60 of 61). Where every system lists its own staves (`listed`), each one's
    height is stored and the fit works with any staff count."""
    if not gaps:
        return None
    if not gaps[0].fields.get("rows"):
        return _int(gaps[0], "stack") or None
    one_staff = page is not None and page.line is not None and _int(gaps[0], "staves") == 1
    if page is None or not (flowed or listed or one_staff):
        return None
    return _int(gaps[0], "stack") or None


def folded_bars(document: EnigmaDocument) -> set[int]:
    """The measure numbers drawn inside a multi-measure rest, bar 2 onward of each: NotePad lays
    them out with width 0 (`XI` rows: the first bar, the first bar after the rest)."""
    out: set[int] = set()
    for record in document.others.of_tag("multiMeasRest"):
        if "part" not in record.attrs:
            out.update(range(_cmper(record) + 1, _int(record, "nextMeas")))
    return out


def multi_rests(document: EnigmaDocument) -> dict[int, int]:
    """First bar -> bar count of each multi-measure rest (`XI` rows), as NotePad writes
    `<multiple-rest>` on the first bar."""
    return {
        _cmper(r): _int(r, "nextMeas") - _cmper(r)
        for r in document.others.of_tag("multiMeasRest")
        if "part" not in r.attrs and _int(r, "nextMeas") - _cmper(r) > 1
    }


def measure_spaces(document: EnigmaDocument) -> dict[int, int]:
    """Stored measure space per bar; the first bar of a multi-measure rest has the rest's own
    width (`XI`), the bars folded into it take none."""
    folded = folded_bars(document)
    rests = {
        _cmper(r): _int(r, "width")
        for r in document.others.of_tag("multiMeasRest")
        if "part" not in r.attrs and _int(r, "nextMeas") - _cmper(r) > 1
    }
    return {
        _cmper(r): 0 if _cmper(r) in folded else rests.get(_cmper(r), 0) or _int(r, "width")
        for r in document.others.of_tag("measSpec")
        if "part" not in r.attrs
    }


_LINE_START = 180
"""EVPU a system's first measure spends on its clef, key and time signature (the median export:
75 tenths)."""


def _justified(
    widths: dict[int, int], system: SystemGeometry, page: PageGeometry
) -> dict[int, int] | None:
    """A system that stores no stretch (a 3.x file, or one left unjustified, or the last one) with
    its measures' stored widths all scaled by one factor until they fill the line, as NotePad lays
    it out. A factor fits better than adding one amount to each: on the 19 `DERRUF*` files widths
    0.785 -> 1.000, on 390 piece 164 files 0.933 -> 0.961, none worse. A system whose stored
    widths overflow the line shrinks the same way; None when a measure would have no width left."""
    area = _text_area(page, system)
    if area <= 0:
        return None
    scale = page.percent * system.percent * system.staff_height / (_PERCENT * _PERCENT * 96)
    factor = (area / scale - _LINE_START) / sum(widths.values())
    grown = {number: round(width * factor) for number, width in widths.items()}
    return grown if min(grown.values()) > 0 else None


def measure_widths(document: EnigmaDocument, layout: Layout | None) -> dict[int, int]:
    """EVPU width per measure number: stored measure space times its system's stretch.

    Only measures inside a system whose first and last measure the file fixes are given a width,
    and none for a system whose widths would overflow the page's text area.
    """
    spaces = measure_spaces(document)
    if layout is None:
        return {}
    out: dict[int, int] = {}
    page = layout.page
    ranges = list(layout.flow) or system_ranges(layout.systems, spaces, page)
    systems = (
        tuple(_geometry(layout.systems, index) for index in range(len(ranges)))
        if layout.flow
        else layout.systems
    )
    placed = [index for index, (start, _) in enumerate(ranges) if start]
    for index, (system, (start, end)) in enumerate(zip(systems, ranges, strict=True)):
        if (
            end is None
            and start
            and index == placed[-1]
            and system.stretch == _UNSTRETCHED
            and spaces
        ):
            # NotePad justifies the last system like the others: it runs to the last measure
            # and its measures fill the line.
            end = max(spaces) + 1
        if not start or end is None:
            continue
        widths = {
            number: round(spaces[number] * system.stretch / _UNSTRETCHED)
            for number in range(start, end)
            if spaces.get(number)
        }
        if system.stretch == _UNSTRETCHED and page is not None and widths:
            if (grown := _justified(widths, system, page)) is not None:
                out.update(grown)
                continue
        if page is not None and page.width:
            # The widths of a system are laid out to fill the line, so a total that overflows
            # the text area means the staff's scale is not the page's times the system's
            # (a resized staff). Then no width is a safe one.
            scale = page.percent * system.percent * system.staff_height / (_PERCENT * _PERCENT * 96)
            if sum(widths.values()) * scale > _text_area(page, system) * _OVERFLOW:
                continue
        out.update(widths)
    return out
