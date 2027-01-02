"""Write a `Score` as MusicXML.

Consumes the IR only -- nothing from `enigma` or `container` -- so any reader that
produces a `Score` exports for free (`docs/DECISIONS.md`, 2026-07-20).

Output is `score-partwise`, the more widely supported of the two MusicXML
orderings, and is validated against the official W3C schema in the tests.
"""

from __future__ import annotations

import math
import re
import statistics
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, replace
from fractions import Fraction

from finale_file_parser.errors import FinaleFileError
from finale_file_parser.export.note_values import with_storable_lengths
from finale_file_parser.export.page_words import (
    BarStart,
    bar_starts,
    margins,
    nearest,
    over_the_music,
)
from finale_file_parser.formats.general_midi import instrument_sound
from finale_file_parser.ir import (
    Ending,
    Event,
    Expression,
    Harmony,
    Instrument,
    Jump,
    Layout,
    Lyric,
    Measure,
    MetronomeMark,
    MidClef,
    PageText,
    Part,
    PartGroup,
    Pitch,
    Score,
    Sign,
    SlideEnd,
    SlurEnd,
    SystemGeometry,
    Tempo,
    TextRun,
    TimeSignature,
    TupletMark,
    Voice,
    Wedge,
)

__all__ = ["MUSICXML_VERSION", "ExportError", "prints_as_words", "to_musicxml"]

MUSICXML_VERSION = "4.0"

_INVALID_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

_DOCTYPE = (
    '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML '
    f'{MUSICXML_VERSION} Partwise//EN" '
    f'"http://www.musicxml.org/dtds/{MUSICXML_VERSION}/partwise.dtd">'
)

_BREVE = Fraction(2, 1)
"""A breve is two whole notes, so it is the one note value whose fraction is not
`1/n` -- see `_note_type`."""

_NOTE_TYPES = {
    1: "whole",
    2: "half",
    4: "quarter",
    8: "eighth",
    16: "16th",
    32: "32nd",
    64: "64th",
    128: "128th",
    256: "256th",
    512: "512th",
    1024: "1024th",
}
"""Denominator of the written value as a fraction of a whole note -> MusicXML type."""

_MAX_DIVISIONS = 1_000_000
"""Guard against a pathological duration forcing an absurd divisions value."""


class ExportError(FinaleFileError):
    """The score cannot be represented as MusicXML."""


_LOWER_VOICE_BASE = 4
"""Voice numbers of a grand staff's lower staff start after the upper's four layers."""

_LOWER_NUMBER_BASE = 8
"""Numbers of wedges and drawn lines on the lower staff start here, so the two staves of one part
never share a number while both have one open."""


@dataclass(frozen=True)
class _Unit:
    """One `<part>` of the output: a part, and the part written as its lower staff if any."""

    part: Part
    lower: Part | None = None
    group: int | None = None
    """Index in `Score.groups` of the brace this unit's two staves came from."""


def _units(score: Score, *, grand_staff: bool) -> list[_Unit]:
    """The score's parts as output parts: each `one_part` brace pair merged into one unit.

    A pair is merged only where the two parts are neighbours with the same measures and the
    same transposition; otherwise they stay separate and the brace is written as a group.
    """
    merge: dict[str, tuple[str, int]] = {}
    if grand_staff:
        for index, group in enumerate(score.groups):
            if group.one_part and len(group.part_ids) == 2:
                merge[group.part_ids[0]] = (group.part_ids[1], index)
    units: list[_Unit] = []
    skip: set[str] = set()
    for position, part in enumerate(score.parts):
        if part.id in skip:
            continue
        pair = merge.get(part.id)
        nxt = score.parts[position + 1] if position + 1 < len(score.parts) else None
        if (
            pair is not None
            and nxt is not None
            and nxt.id == pair[0]
            and len(nxt.measures) == len(part.measures)
            and nxt.transpose == part.transpose
        ):
            skip.add(nxt.id)
            units.append(_Unit(part, nxt, pair[1]))
        else:
            units.append(_Unit(part))
    return units


def to_musicxml(
    score: Score, *, layout: bool = True, grand_staff: bool = True, staff_sized_text: bool = False
) -> bytes:
    """Render `score` as a MusicXML document.

    With `layout` (the default) the page layout the file records is written too: paper size,
    margins and staff scaling, system spacing, where systems and pages break, measure widths
    and the positions of page 1's text. `layout=False` leaves all of that to the reader.

    With `grand_staff` (the default) a piano brace pair whose second staff is unnamed is written
    as one part of two staves, as Finale NotePad does; without it every staff is its own part.

    The sizes of words and lyrics are points on the paper, as MusicXML has them and NotePad writes
    them. MuseScore 4.7 takes them as points at its own default staff size and scales them with
    the staff once more; `staff_sized_text` writes the sizes that come out right there.

    Raises:
        ExportError: a duration has no MusicXML note type, or the divisions
            needed to express the score's durations exceed the guard.
    """
    root = ET.Element("score-partwise", version=MUSICXML_VERSION)
    _append_identification(root, score, layout=layout)
    if layout and score.layout is not None:
        _append_defaults(root, score.layout)
        dropped = _append_credits(root, score.layout, score)
    else:
        dropped = []
    fonts = _Fonts(score, layout=layout, staff_sized=staff_sized_text)
    fonts.append_defaults(root)

    units = _units(score, grand_staff=grand_staff)
    _append_part_list(root, score, units)

    unit = _STAFF_UNIT if layout else None
    widest_keys = _widest_keys(score)
    for item in units:
        _append_part(root, item.part, item.lower, unit=unit, widest_keys=widest_keys)
    if layout and score.layout is not None:
        _append_system_distances(root, score.layout)
        _append_staff_distances(root, units, score.layout)
        _append_page_margins(root, score.layout)
    if dropped and score.layout is not None:
        _append_page_words(root, score, units, dropped)
    fonts.finish(root)

    ET.indent(root, space="  ")
    # Text from a `.mus` can carry control bytes no XML 1.0 document may hold; one would make the
    # whole file unreadable, so they are dropped here whatever field they reached.
    body = _INVALID_XML.sub("", ET.tostring(root, encoding="unicode"))
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{_DOCTYPE}\n{body}\n'.encode()


_STAFF_HEIGHT = 96
"""EVPU from a staff's top line to its bottom line, at the staff's own scale."""

_TENTHS_PER_STAFF = 40
_EVPU_PER_INCH = 288
_MM_PER_INCH = 25.4


def _number(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _staff_height(layout: Layout | None) -> int:
    """EVPU from top line to bottom line of the first system's staff before any reduction."""
    return layout.systems[0].staff_height if layout and layout.systems else _STAFF_HEIGHT


_STAFF_UNIT = _TENTHS_PER_STAFF / _STAFF_HEIGHT
"""Tenths per EVPU of a measure's width or a gap between staves. NotePad uses the nominal 96 here
whatever the staff's own height: 82 EVPU staves give widths 0.854 times what 40 / 82 would."""


def _staff_scale(layout: Layout) -> float:
    """How large the staff is drawn compared with the nominal 96 EVPU: its own height, the page
    reduction and the first system's own reduction (1.0 when the file records none of them)."""
    page = layout.page.percent if layout.page else 100
    system = layout.system_percent
    return _staff_height(layout) / _STAFF_HEIGHT * page * system / 10_000 or 1.0


def _system_scale(system: SystemGeometry) -> float:
    """The system's own reduction, which its staves and the distances between them share; the room
    above it is stored without."""
    return (system.percent or 100) * system.staff_height / (100 * _STAFF_HEIGHT)


def _top_distance(layout: Layout, index: int) -> float:
    """Tenths from the top margin to the first staff of system `index` at the head of a page."""
    system = layout.systems[index]
    tops = system.staff_tops or layout.staff_tops
    first = tops[0][1] if tops else 0
    above = system.top_stored + system.above_stored
    return (first - above / _system_scale(system)) * _STAFF_UNIT


def _system_distance(layout: Layout, index: int) -> float:
    """Tenths from the last staff of the system before to the first staff of system `index`.

    The room below the system before counts from its last staff's top line.
    """
    before = layout.systems[index - 1]
    below = before.bottom_stored * _system_scale(before) / _system_scale(layout.systems[index])
    staff = _STAFF_HEIGHT * before.last_percent / 100
    return _top_distance(layout, index) - (below + staff) * _STAFF_UNIT


_SAME_DISTANCE = 0.5
"""Tenths a staff's distance can differ from the usual one without being written."""


def _staff_distance(layout: Layout) -> float:
    """Tenths between two staves of a system: the usual distance over all systems, 0 when there is
    none. A system's reduction shrinks its staves and their distances alike."""
    gaps = [
        (lower - upper - _STAFF_HEIGHT) * _STAFF_UNIT
        for system in layout.systems
        for tops in [[top for _, top in system.staff_tops or layout.staff_tops]]
        for upper, lower in zip(tops, tops[1:], strict=False)
    ]
    return statistics.median_low(gaps) if gaps else (layout.staff_gap or 0) * _STAFF_UNIT


def _append_system_distances(root: ET.Element, layout: Layout) -> None:
    """The distance of each system in its `<print>`, and the usual one in `<defaults>`. Where the
    breaks are not the file's systems they are laid out anew, with the source's default distances.
    """
    prints = root.findall("part[1]/measure/print")
    if len(prints) + 1 != len(layout.systems):
        if layout.new_system is None:
            return
        percent, height = layout.system_percent, _staff_height(layout)
        anew = replace(layout.new_system, percent=percent, staff_height=height)
        layout = replace(layout, systems=(anew,) * (len(prints) + 1))
    between = []
    for index, printed in enumerate(prints, 1):
        system_layout = ET.Element("system-layout")
        if printed.get("new-page") == "yes":
            tag, distance = "top-system-distance", _top_distance(layout, index)
        else:
            tag, distance = "system-distance", _system_distance(layout, index)
            between.append(distance)
        ET.SubElement(system_layout, tag).text = _number(distance)
        printed.insert(0, system_layout)
    defaults = root.find("defaults/system-layout")
    if between and defaults is not None:
        # Most systems' distance: MuseScore reads only this one, not the ones of `<print>`.
        usual = ET.Element("system-distance")
        usual.text = _number(statistics.median_low(between))
        top = defaults.find("top-system-distance")
        defaults.insert(len(defaults) if top is None else list(defaults).index(top), usual)


_SAME_MARGIN = 0.5
"""Tenths a page's margin can differ from the usual one without being written."""


def _append_page_margins(root: ET.Element, layout: Layout) -> None:
    """The margins of every page that has others than `<defaults>`, in its `<print>`, as NotePad."""
    page = layout.page
    usual = root.findall("defaults/page-layout/page-margins")
    if page is None or not usual:
        return
    per_paper = _TENTHS_PER_STAFF / (_STAFF_HEIGHT * _staff_scale(layout))
    by_kind = {
        margins.get("type"): [float(margins.findtext(f"{side}-margin") or 0) for side in _SIDES]
        for margins in usual
    }
    own = dict(page.own_margins)
    number = 0
    for index, measure in enumerate(root.findall("part[1]/measure")):
        printed = measure.find("print")
        if index and (printed is None or printed.get("new-page") != "yes"):
            continue
        number += 1
        if number not in own:
            continue
        top, left, bottom, right = own[number]
        edges = [edge * per_paper for edge in (left, right, top, bottom)]
        default = by_kind.get("both") or by_kind["odd" if number % 2 else "even"]
        if all(abs(a - b) < _SAME_MARGIN for a, b in zip(edges, default, strict=True)):
            continue
        if printed is None:
            printed = ET.Element("print")
            measure.insert(0, printed)
        page_layout = ET.Element("page-layout")
        # MusicXML wants the size of the page wherever it has margins.
        ET.SubElement(page_layout, "page-height").text = _number(page.height * per_paper)
        ET.SubElement(page_layout, "page-width").text = _number(page.width * per_paper)
        margins = ET.SubElement(page_layout, "page-margins", type="both")
        for side, edge in zip(_SIDES, edges, strict=True):
            ET.SubElement(margins, f"{side}-margin").text = _number(edge)
        printed.insert(0, page_layout)


_SIDES = ("left", "right", "top", "bottom")
"""The order of `<page-margins>`."""


def _append_staff_distances(root: ET.Element, units: list[_Unit], layout: Layout) -> None:
    """Each staff's distance to the one above, in the `<print>` of every system where it is not
    that of `<defaults>`."""
    usual = _staff_distance(layout)
    for element, unit in zip(root.findall("part"), units, strict=True):
        measures = dict(
            zip((m.number for m in unit.part.measures), element.findall("measure"), strict=True)
        )
        for number, part in enumerate((unit.part, unit.lower), 1):
            for start, gap in part.staff_gaps if part is not None else ():
                distance = gap * _STAFF_UNIT
                measure = measures.get(start)
                if measure is None or abs(distance - usual) < _SAME_DISTANCE:
                    continue
                printed = measure.find("print")
                if printed is None:
                    printed = ET.Element("print")
                    measure.insert(0, printed)
                staff_layout = ET.SubElement(printed, "staff-layout", number=str(number))
                ET.SubElement(staff_layout, "staff-distance").text = _number(distance)


def _append_defaults(root: ET.Element, layout: Layout) -> None:
    """`<defaults>`: staff size, paper, system and staff spacing, all in tenths.

    A staff is 40 tenths high, so its height on paper in millimetres is the scaling; paper
    EVPU then convert at `40 / (96 * scale)` tenths each. Page-level distances (page text,
    the space above a system) are stored already scaled by the page reduction alone.
    """
    scale = _staff_scale(layout)
    unit = _STAFF_UNIT
    per_paper = _TENTHS_PER_STAFF / (_STAFF_HEIGHT * scale)
    defaults = ET.SubElement(root, "defaults")
    scaling = ET.SubElement(defaults, "scaling")
    mm = _STAFF_HEIGHT * scale * _MM_PER_INCH / _EVPU_PER_INCH
    ET.SubElement(scaling, "millimeters").text = _number(mm)
    ET.SubElement(scaling, "tenths").text = str(_TENTHS_PER_STAFF)
    page = layout.page
    if page is not None:
        page_layout = ET.SubElement(defaults, "page-layout")
        ET.SubElement(page_layout, "page-height").text = _number(page.height * per_paper)
        ET.SubElement(page_layout, "page-width").text = _number(page.width * per_paper)
        top, left, bottom, right = (
            page.default_margins
            or page.later_margins
            or (
                page.top,
                page.left,
                page.bottom,
                page.right,
            )
        )
        if page.default_margins is None and page.shown_top is not None:
            top = page.shown_top
        # NotePad writes the default page's margins; a mirrored file has them for the even
        # pages and the first page's own for the odd ones.
        sets = [("both", (top, left, bottom, right))]
        if page.default_margins is not None and page.mirrored:
            sets = [
                ("even", (top, left, bottom, right)),
                ("odd", (page.top, page.left, page.bottom, page.right)),
            ]
        for kind, (top, left, bottom, right) in sets:
            margins = ET.SubElement(page_layout, "page-margins", type=kind)
            for side, edge in (("left", left), ("right", right), ("top", top), ("bottom", bottom)):
                ET.SubElement(margins, f"{side}-margin").text = _number(edge * per_paper)
    if layout.systems:
        system_layout = ET.SubElement(defaults, "system-layout")
        first = layout.systems[0]
        margins = ET.SubElement(system_layout, "system-margins")
        ET.SubElement(margins, "left-margin").text = _number(first.left * unit)
        ET.SubElement(margins, "right-margin").text = _number(first.right * unit)
        ET.SubElement(system_layout, "top-system-distance").text = _number(_top_distance(layout, 0))
    if (between_staves := _staff_distance(layout)) > 0:
        staff_layout = ET.SubElement(defaults, "staff-layout")
        ET.SubElement(staff_layout, "staff-distance").text = _number(between_staves)


_ASCENT = 0.91
_DESCENT_BOTTOM = 0.27
"""How far *below* a 3.x block's baseline, in em, NotePad puts the `default-y` of a block set from
the bottom (`valign="bottom"`: the foot of its box). 9 of 9 blocks of 7 files, stored y 27 to 150 at
62 to 100 % (piece 2087: 57 + 150 x 0.68 - 8.8 = 150.2 EVPU against NotePad's 150.1). The first
build took the 3.x bottom y as a distance *below* the margin plus 0.86 em: right only at y 27."""

_EVPU_PER_POINT = 4
_JUSTIFY = {"left": "left", "center": "center", "right": "right"}


def _append_page_words(
    root: ET.Element,
    score: Score,
    units: list[_Unit],
    blocks: list[tuple[BarStart, bool, PageText]],
) -> None:
    """The page text that lies over the music, as words of the bar it is nearest to; each block
    is `(bar, whether it lies below the staff's top line, text)`."""
    where = {}
    for number, unit in enumerate(units):
        where[unit.part.id] = (number, None if unit.lower is None else 1)
        if unit.lower is not None:
            where[unit.lower.id] = (number, 2)
    parts = root.findall("part")
    for bar, below, block in blocks:
        number, staff = where[score.parts[bar.part].id]
        measure = parts[number].findall("measure")[bar.measure]
        direction = ET.Element("direction", placement="below" if below else "above")
        kind = ET.SubElement(direction, "direction-type")
        _put_words(kind, block, {})
        _put_staff(direction, staff)
        at = next(
            (
                i
                for i, child in enumerate(measure)
                if child.tag in ("direction", "harmony", "note", "backup", "forward")
            ),
            len(measure),
        )
        measure.insert(at, direction)


def _append_credits(
    root: ET.Element, layout: Layout, score: Score
) -> list[tuple[BarStart, bool, PageText]]:
    """Page text blocks as `<credit>`s, placed from the paper's bottom-left corner.

    A block set on the pages after the first (running head, page number) is written once per
    page, with `{page}` replaced by that page's number. The blocks that lie over the music are
    returned for `_append_page_words` (see `export.page_words`).
    """
    page = layout.page
    dropped: list[tuple[BarStart, bool, PageText]] = []
    if page is None or not page.height:
        return dropped
    keys = _widest_keys(score)

    def lead(bar: int) -> float:
        return _line_start_width(keys[bar], bar == 0) / _STAFF_UNIT

    starts = bar_starts(score, lead)
    shown_starts = bar_starts(score, lead, view=True) if layout.view_tops else starts
    reduction = page.percent / 100
    per_paper = _TENTHS_PER_STAFF / (_STAFF_HEIGHT * _staff_scale(layout))
    pages = 1 + sum(m.new_page for m in score.parts[0].measures) if score.parts else 1
    for number in range(1, pages + 1):
        # NotePad shows the later pages' margins for the whole score; a block sits on its own.
        top, left, bottom, right = margins(page, number)
        bars = [start for start in starts if start.page == number]
        area = page.width - left - right
        anchors = {"left": left, "center": left + area / 2, "right": page.width - right}
        for text in layout.page_text:
            if text.first_page == 1 and number != 1 or number < text.first_page:
                continue
            if text.last_page and number > text.last_page:
                continue
            if text.parity and number % 2 != text.parity % 2:
                continue
            edge = (
                (-page.below_bottom if page.below_bottom else bottom)
                if text.bottom
                else page.height - top
            )
            size = text.size * reduction
            y = (edge + text.y * reduction) * per_paper
            if text.baseline:
                # y places the baseline; NotePad's `default-y` is the top of the box, 0.91 em above
                # it, or from the bottom the foot of the box, 0.27 em below it.
                lift = -_DESCENT_BOTTOM if text.bottom else _ASCENT
                y += lift * size * _EVPU_PER_POINT * per_paper
            align = text.align
            if align == "alternate":
                # Left on even pages, right on odd ones (a page number): the right-hand block sits
                # at the margin whatever its x; the left-hand one is x from the paper's edge, but
                # not inside the margin (piece 838: x 328 -> 178 tenths, x 0 -> the margin).
                align = "right" if number % 2 else "left"
                x = (
                    anchors["right"]
                    if align == "right"
                    else max(anchors["left"], text.x * reduction)
                ) * per_paper
            else:
                x = (anchors[align] + text.x * reduction) * per_paper
            depth = page.height - top - edge - text.y * reduction
            # A block for every page (`pT(0)`, `HS(0)`) is a running head wherever it stands.
            if text.first_page and not text.bottom and over_the_music(bars, depth):
                on_page = [start for start in shown_starts if start.page == number]
                bar = nearest(on_page or bars, x / per_paper, depth)
                shown = replace(
                    text,
                    text=text.text.replace("{page}", str(number)),
                    runs=tuple(
                        replace(run, text=run.text.replace("{page}", str(number)))
                        for run in text.runs
                    ),
                )
                dropped.append((bar, depth > bar.y, shown))
                continue
            if not (0 <= y <= page.height * per_paper and 0 <= x <= page.width * per_paper):
                # A block whose position is off the paper is not exported (a title stored 7680
                # EVPU above the top beside the real one: piece 6195, 9 files;
                # a `Seite 2` 13 tenths below the paper). Nor one set past the paper's right edge
                # (4 of 4 in the three NotePad sets: piece 7047's two
                # letters at 1640 tenths of 1161, a date at 1433 of 1323).
                continue
            credit = ET.SubElement(root, "credit", page=str(number))
            if "{page}" in text.text:
                # NotePad types a block with the page-number insert.
                ET.SubElement(credit, "credit-type").text = "page number"
            for index, run in enumerate(_runs(text)):
                words = ET.SubElement(credit, "credit-words")
                if not index:
                    words.set("default-x", _number(x))
                    words.set("default-y", _number(y))
                # Each piece states its size: MuseScore carries the one before on.
                words.set(
                    "font-size", _number((run.size or text.size) * (1 if run.fixed else reduction))
                )
                for name, value in _style(run).items():
                    words.set(name, value)
                if not index:
                    words.set("justify", _JUSTIFY[align])
                    words.set("valign", "bottom" if text.bottom else "top")
                words.text = run.text.replace("{page}", str(number))
    return dropped


def _append_part_list(root: ET.Element, score: Score, units: list[_Unit]) -> None:
    """The part list, with each group's brace or bracket wrapped around it.

    MusicXML expresses a group as a matched pair of `<part-group>` elements
    surrounding the `<score-part>`s it covers, identified by a `number` rather
    than by nesting. The number is reused once a group closes, which is what
    lets an arbitrarily deep score use few of them.
    """
    part_list = ET.SubElement(root, "part-list")
    starting, stopping = _group_edges(score, units)
    open_numbers: dict[int, str] = {}
    for index, item in enumerate(units):
        part = item.part
        for group_index in starting.get(index, ()):
            number = _lowest_free(open_numbers)
            open_numbers[group_index] = number
            _append_group(part_list, score.groups[group_index], number, "start")
        score_part = ET.SubElement(part_list, "score-part", id=part.id)
        name = part.name or part.id
        merged = score.groups[item.group] if item.group is not None else None
        # A piano brace written as one part is named after the group where the group has a name:
        # 4 of 4 merged parts whose group and staff names differ take the group's (`Klavier` over a
        # staff named "Violine"; the staff's abbreviation "Piano" under the group's "Klv.").
        if merged is not None and merged.name:
            name = merged.name
        # A positional placeholder ("Staff 3") is an identifier, not a name worth printing. An
        # empty <part-name/> is what hides the label in MuseScore (checked by rendering):
        # `print-object="no"` and <part-name-display> are both ignored there.
        placeholder = re.fullmatch(r"Staff \d+", name) is not None
        _append_part_names(
            score_part,
            part,
            "" if placeholder else name,
            placeholder,
            merged.abbreviation if merged is not None and merged.name else "",
        )
        _append_instruments(score_part, part, item.lower)
        # Innermost first, so groups close in the reverse of the order they
        # opened even where several end on the same part.
        for group_index in reversed(stopping.get(index, ())):
            number = open_numbers.pop(group_index)
            ET.SubElement(part_list, "part-group", number=number, type="stop")


def _append_part_names(
    score_part: ET.Element, part: Part, name: str, placeholder: bool, fallback: str = ""
) -> None:
    """`<part-name>`, `<part-abbreviation>` and their displays, as NotePad 2012 writes them.

    `print-object="no"` where the source switches the staff name off, and on the empty name of an
    unnamed staff (NotePad writes the text "MusicXML Part" there; an empty name is what hides the
    label in MuseScore, so the text is not copied). The display elements carry the line breaks of
    a name set over several lines.
    """
    shown = part.name_printed and not placeholder
    element = ET.SubElement(score_part, "part-name")
    element.text = name
    if not shown:
        element.set("print-object", "no")
    if part.name_display and name == part.name_display.replace("\n", " "):
        display = ET.SubElement(ET.SubElement(score_part, "part-name-display"), "display-text")
        display.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        display.text = part.name_display
    if fallback or part.abbreviation:
        abbreviation = ET.SubElement(score_part, "part-abbreviation")
        abbreviation.text = fallback or part.abbreviation
        if not shown:
            abbreviation.set("print-object", "no")
        if part.abbreviation_display and not fallback:
            display = ET.SubElement(
                ET.SubElement(score_part, "part-abbreviation-display"), "display-text"
            )
            display.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            display.text = part.abbreviation_display


def _instruments(part: Part, lower: Part | None) -> list[Instrument]:
    """What plays the output part; two staves of one part share an instrument they both name."""
    both = part.instruments + (lower.instruments if lower is not None else ())
    return list({instrument.id: instrument for instrument in both}.values())


def _leaves_sound_open(part: Part, instruments: list[Instrument]) -> bool:
    """Whether the part's name, not the stored program, should choose the sound.

    Program 0, the grand piano, is what Finale gives a staff nobody chose a sound for: it stands on
    thousands of flute, violin and voice parts. A reader that knows the name does better with it.
    """
    if len(instruments) != 1 or not part.name.strip():
        return False
    only = instruments[0]
    return only.program == 0 and only.bank is None and only.key is None


def _append_instruments(score_part: ET.Element, part: Part, lower: Part | None) -> None:
    """`<score-instrument>` and `<midi-instrument>` of each instrument of the part.

    The sound names the stored General MIDI program, for MuseScore: from the bare program it takes
    the first instrument that uses it. Volume and pan only where stored (Finale 2006): NotePad
    writes 80 and 0 without them, which are its own defaults.

    A part left on program 0, with a name of its own, gets that name and no sound or program: see
    `_leaves_sound_open`.
    """
    instruments = _instruments(part, lower)
    by_name = _leaves_sound_open(part, instruments)
    for instrument in instruments:
        element = ET.SubElement(
            score_part, "score-instrument", id=_instrument_id(part.id, instrument.id)
        )
        ET.SubElement(element, "instrument-name").text = part.name if by_name else instrument.name
        # A percussion part's program is that of its channel, not of the single sounds.
        sound = instrument_sound(instrument.program) if instrument.key is None else None
        if sound is not None and not by_name:
            ET.SubElement(element, "instrument-sound").text = sound
    for instrument in instruments:
        element = ET.SubElement(
            score_part, "midi-instrument", id=_instrument_id(part.id, instrument.id)
        )
        channel = instrument.channel % _MIDI_CHANNELS + 1
        ET.SubElement(element, "midi-channel").text = str(channel)
        if instrument.bank is not None:
            ET.SubElement(element, "midi-bank").text = str(instrument.bank + 1)
        if not by_name:
            ET.SubElement(element, "midi-program").text = str(instrument.program + 1)
        if instrument.key is not None:
            ET.SubElement(element, "midi-unpitched").text = str(instrument.key + 1)
        if instrument.volume is not None:
            ET.SubElement(element, "volume").text = str(round(instrument.volume / 1.27))
        if instrument.pan is not None:
            ET.SubElement(element, "pan").text = str(_pan_degrees(instrument.pan))


_MIDI_CHANNELS = 16


def _pan_degrees(pan: int) -> int:
    """-90 (left) to 90 (right) for 0 to 127; the centre is 64, so the right side has 63 steps."""
    return round((pan - 64) / (64 if pan < 64 else 63) * 90)


def _instrument_id(part_id: str, instrument: str) -> str:
    return f"{part_id}-{instrument}"


def _with_instrument_ids(part: Part, lower: Part | None, owner: str) -> Part:
    """`part` with the document-wide ids of `owner`, the output part, on what names an instrument.

    A voice keeps its instrument only where the output part has several: `<instrument>` on every
    note of a part with one says nothing.
    """
    several = len(_instruments(part, lower)) > 1

    def named(instrument: str) -> str:
        return _instrument_id(owner, instrument) if instrument else ""

    def marks(expressions: tuple[Expression, ...]) -> tuple[Expression, ...]:
        return tuple(
            replace(e, instrument=named(e.instrument)) if e.instrument else e for e in expressions
        )

    def event(event: Event) -> Event:
        if not event.expressions and not any(p.instrument for p in event.pitches):
            return event
        return replace(
            event,
            expressions=marks(event.expressions),
            pitches=tuple(replace(p, instrument=named(p.instrument)) for p in event.pitches),
        )

    return replace(
        part,
        measures=tuple(
            replace(
                measure,
                expressions=marks(measure.expressions),
                voices=tuple(
                    replace(
                        voice,
                        instrument=named(voice.instrument) if several else "",
                        events=tuple(event(e) for e in voice.events),
                    )
                    for voice in measure.voices
                ),
            )
            for measure in part.measures
        ),
    )


def _group_edges(
    score: Score, units: list[_Unit]
) -> tuple[dict[int, list[int]], dict[int, list[int]]]:
    """Which groups start and stop at each output part index, in opening order.

    A brace that became one part is not written: it would enclose a single part."""
    at: dict[str, int] = {}
    for index, item in enumerate(units):
        at[item.part.id] = index
        if item.lower is not None:
            at[item.lower.id] = index
    merged = {item.group for item in units if item.group is not None}
    starting: dict[int, list[int]] = {}
    stopping: dict[int, list[int]] = {}
    for group_index, group in enumerate(score.groups):
        if group_index in merged:
            continue
        positions = [at[part_id] for part_id in group.part_ids if part_id in at]
        if not positions:
            continue
        starting.setdefault(min(positions), []).append(group_index)
        stopping.setdefault(max(positions), []).append(group_index)
    return starting, stopping


def _lowest_free(open_numbers: dict[int, str]) -> str:
    taken = set(open_numbers.values())
    number = 1
    while str(number) in taken:
        number += 1
    return str(number)


def _append_group(part_list: ET.Element, group: PartGroup, number: str, kind: str) -> None:
    element = ET.SubElement(part_list, "part-group", number=number, type=kind)
    # Schema order: group-name, group-abbreviation, group-symbol, group-barline.
    if group.name and group.name_shown:
        ET.SubElement(element, "group-name").text = group.name
    if group.abbreviation and group.name_shown:
        ET.SubElement(element, "group-abbreviation").text = group.abbreviation
    if group.symbol:
        ET.SubElement(element, "group-symbol").text = group.symbol
    if group.barline:
        ET.SubElement(element, "group-barline").text = "yes"


def _shown_words(score: Score) -> set[str]:
    """The page text this score writes as credits, words only, for what it need not repeat."""
    if score.layout is None or score.layout.page is None or not score.layout.page.height:
        return set()
    return {" ".join(text.text.split()).casefold() for text in score.layout.page_text}


def _append_identification(root: ET.Element, score: Score, *, layout: bool = True) -> None:
    title = score.title
    if score.title_derived and layout and " ".join(title.split()).casefold() in _shown_words(score):
        title = ""
    if title or score.work_number:
        # Schema order: work-number before work-title. MuseScore shows the number as the subtitle.
        work = ET.SubElement(root, "work")
        if score.work_number:
            ET.SubElement(work, "work-number").text = score.work_number
        if title:
            ET.SubElement(work, "work-title").text = title
    creators = [
        ("composer", score.composer),
        ("lyricist", score.lyricist),
        ("arranger", score.arranger),
    ]
    if not any(name for _, name in creators):
        return
    identification = ET.SubElement(root, "identification")
    for kind, name in creators:
        if name:
            ET.SubElement(identification, "creator", type=kind).text = name


def _divisions_for(part: Part, lower: Part | None = None) -> int:
    """Divisions per quarter note that make every duration in `part` an integer.

    MusicXML durations are integers, so the denominators have to be cleared. A
    triplet eighth is 1/12 of a whole note, which needs divisions divisible by 3 --
    picking 1 (or any power of two) silently truncates it to zero.
    """
    denominator = 1
    for staff in (part,) if lower is None else (part, lower):
        for measure in staff.measures:
            for voice in measure.voices:
                denominator = math.lcm(denominator, (voice.offset * 4).denominator)
                for event in voice.events:
                    if event.is_grace:
                        continue
                    # duration is a fraction of a whole note; a quarter is 1/4, so
                    # duration * 4 * divisions must be a whole number.
                    denominator = math.lcm(denominator, (event.duration * 4).denominator)
    if denominator > _MAX_DIVISIONS:
        raise ExportError(f"durations require {denominator} divisions per quarter; refusing")
    return denominator


def _duration_in_divisions(duration: Fraction, divisions: int) -> int:
    value = duration * 4 * divisions
    if value.denominator != 1:
        raise ExportError(f"duration {duration} is not expressible in {divisions} divisions")
    return int(value)


def _has_type(event: Event) -> bool:
    """Is the written duration a note value? A hidden entry's need not be."""
    undotted = event.written_duration / (2 - Fraction(1, 2**event.dots))
    return undotted == _BREVE or (undotted.numerator == 1 and undotted.denominator in _NOTE_TYPES)


def _note_type(event: Event) -> str:
    """MusicXML note type from the written duration, undotting first.

    `written_duration` includes the augmentation dots, so a dotted quarter is 3/8
    -- which is not a note value. Removing the dots recovers the base 1/4.
    """
    undotted = event.written_duration / (2 - Fraction(1, 2**event.dots))
    if undotted == _BREVE:
        # The table below is keyed by denominator, which assumes a note value is
        # a whole note or shorter. A breve is the exception.
        return "breve"
    if undotted.numerator != 1:
        raise ExportError(f"written duration {event.written_duration} is not a note value")
    name = _NOTE_TYPES.get(undotted.denominator)
    if name is None:
        raise ExportError(f"written duration {event.written_duration} has no MusicXML type")
    return name


def _value_name(value: Fraction) -> tuple[str, int] | None:
    """A note value as (MusicXML type, dots), or None where it is none."""
    for dots in range(3):
        undotted = value / (2 - Fraction(1, 2**dots))
        if undotted == _BREVE:
            return "breve", dots
        if undotted.numerator == 1 and undotted.denominator in _NOTE_TYPES:
            return _NOTE_TYPES[undotted.denominator], dots
    return None


_INVISIBLE_TEXT = "\u200b"
"""A zero-width space: text for a lyric that exists only to end the line before it."""


def _with_extension_roles(
    part: Part,
    slurs: dict[int, tuple[SlurEnd, ...]],
    slides: dict[int, tuple[SlideEnd, ...]] | None = None,
) -> Part:
    """`part` with its slurs numbered and each lyric extension given its extent: start, continue,
    stop.

    The source marks a syllable as extended (a held word, a melisma) without saying where the
    line ends, and a bare `<extend/>` makes a reader draw it to the end of the system -- in a
    real file, across several bars. The line runs along the notes that follow in the same voice
    until a rest, a note that sings a syllable of its own in that verse, the end of its stored
    length (see `_reached`) or the end of the part.

    A line under one held note starts and has no stop: MusicXML has no way to end it on its own
    note, and MuseScore ends it at the next syllable. Where no syllable follows but notes do, it
    would run on under them, so there it is left out.
    """
    streams: dict[int, list[tuple[int, int, Event]]] = {}
    places: dict[int, list[float | None]] = {}
    left: float | None = 0.0
    for m_index, measure in enumerate(part.measures):
        length = max((_ends_at(voice) for voice in measure.voices), default=Fraction(0))
        for v_index, voice in enumerate(measure.voices):
            onset = voice.offset
            for event in voice.events:
                streams.setdefault(voice.number, []).append((m_index, v_index, event))
                known = left is not None and measure.width is not None and length
                places.setdefault(voice.number, []).append(
                    (left or 0.0) + (measure.width or 0) * float(onset / length) if known else None
                )
                onset += event.duration
        left = None if left is None or measure.width is None else left + measure.width

    replaced: dict[int, tuple[Lyric, ...]] = {}

    def add(event: Event, lyric: Lyric) -> None:
        base = replaced.get(id(event), event.lyrics)
        replaced[id(event)] = tuple(sorted((*base, lyric), key=lambda item: item.number))

    for voice_number, stream in streams.items():
        for position, (_m, _v, event) in enumerate(stream):
            for lyric in event.lyrics:
                if not lyric.extend or event.is_rest:
                    continue
                limit = lyric.extend_events or _reached(
                    places[voice_number], position, lyric.extend_length
                )
                held: list[Event] = []
                ended_at: int | None = None
                for index in range(position + 1, len(stream)):
                    later = stream[index][2]
                    if later.is_rest or any(item.number == lyric.number for item in later.lyrics):
                        break
                    crosses_bar = (
                        stream[index][0] != stream[index - 1][0]
                        and part.measures[stream[index - 1][0]].barline_style is not None
                    )
                    if crosses_bar or len(held) >= limit:
                        ended_at = index
                        break
                    held.append(later)
                after = [later for _m, _v, later in stream[position + 1 :]] if not held else []
                sung_on = any(item.number == lyric.number for e in after for item in e.lyrics)
                drawn = bool(held) or sung_on or all(later.is_rest for later in after)
                replaced[id(event)] = _swap(
                    replaced.get(id(event), event.lyrics), lyric, "start" if drawn else ""
                )
                for index, later in enumerate(held):
                    role = "stop" if index == len(held) - 1 else "continue"
                    add(later, Lyric(number=lyric.number, text="", extend=True, extend_role=role))
                if held and ended_at is not None:
                    # MuseScore draws the line until the verse's next lyric, whatever `stop`
                    # says (checked by rendering): a hidden one on the next note ends it there.
                    # The text must be real: a blank hidden lyric is dropped on import. A zero-
                    # width space is kept and shows nothing even where MuseScore draws invisible
                    # items in grey (an `x` did, under every verse of a refrain).
                    add(
                        stream[ended_at][2],
                        Lyric(number=lyric.number, text=_INVISIBLE_TEXT, hidden=True),
                    )
    _offset_verse_numbers(streams, replaced)
    if not replaced and not slurs and not slides:
        return part
    return replace(
        part,
        measures=tuple(
            replace(
                measure,
                voices=tuple(
                    replace(
                        voice,
                        events=tuple(
                            _rebuilt(event, replaced, slurs, slides or {}) for event in voice.events
                        ),
                    )
                    for voice in measure.voices
                ),
            )
            for measure in part.measures
        ),
    )


def _rebuilt(
    event: Event,
    lyrics: dict[int, tuple[Lyric, ...]],
    slurs: dict[int, tuple[SlurEnd, ...]],
    slides: dict[int, tuple[SlideEnd, ...]],
) -> Event:
    changes: dict[str, object] = {}
    if id(event) in lyrics:
        changes["lyrics"] = lyrics[id(event)]
    if id(event) in slurs:
        changes["slurs"] = slurs[id(event)]
    if id(event) in slides:
        changes["slides"] = slides[id(event)]
    return replace(event, **changes) if changes else event  # type: ignore[arg-type]


_MAX_SLUR_NUMBER = 16
"""MusicXML allows slur numbers 1-16."""


_Moment = tuple[int, Fraction]
"""A place in a part: index of the measure, onset in it."""


@dataclass(frozen=True)
class _SlurPlace:
    """One stored end of a slur or slide: when it is, in which voice, and where in writing order."""

    end: SlurEnd | SlideEnd
    moment: _Moment
    voice: tuple[int, int]
    written: int
    event: int


def _slur_places(parts: tuple[Part, ...], slides: bool) -> list[_SlurPlace]:
    """Every slur end of one output part, or every slide end, in writing order."""
    out: list[_SlurPlace] = []
    for index in range(max((len(part.measures) for part in parts), default=0)):
        for staff, part in enumerate(parts):
            if index >= len(part.measures):
                continue
            for voice in part.measures[index].voices:
                onset = voice.offset
                for event in voice.events:
                    for end in event.slides if slides else event.slurs:
                        moment = (index, onset)
                        line = (staff, voice.number)
                        out.append(_SlurPlace(end, moment, line, len(out), id(event)))
                    onset += event.duration
    return out


def _slur_spans(places: list[_SlurPlace]) -> list[tuple[_SlurPlace, _SlurPlace]]:
    """Each start with its stop. A slur that runs backwards or never closes is left out: a
    reader would drop or stretch it. An entry shown in several places gives one span at each."""
    by_shape: dict[int, list[_SlurPlace]] = {}
    for place in places:
        by_shape.setdefault(place.end.number, []).append(place)
    spans: list[tuple[_SlurPlace, _SlurPlace]] = []
    for ends in by_shape.values():
        start: _SlurPlace | None = None
        for place in sorted(ends, key=lambda p: (p.moment, p.end.role != "start", p.written)):
            if place.end.role == "start":
                start = place
            elif start is not None:
                spans.append((start, place))
                start = None
    return spans


def _number_slurs(*parts: Part) -> dict[int, tuple[SlurEnd, ...]]:
    """Slur ends of one output part (`parts`: its staves) with MusicXML numbers, by event.

    Ids arrive from the source; the number is the lowest that no slur holds between its first
    and its last end in writing order. So two slurs open at once never share one, also where a
    slur into an earlier voice has its stop written before its start, and a part with no overlap
    uses 1 throughout. A slur that finds all 16 taken is dropped.
    """
    return {
        event: tuple(end for end in ends if isinstance(end, SlurEnd))
        for event, ends in _numbered(_slur_places(parts, slides=False)).items()
    }


def _number_slides(*parts: Part) -> dict[int, tuple[SlideEnd, ...]]:
    """As `_number_slurs`, for the glissando and slide lines."""
    return {
        event: tuple(end for end in ends if isinstance(end, SlideEnd))
        for event, ends in _numbered(_slur_places(parts, slides=True)).items()
    }


def _numbered(places: list[_SlurPlace]) -> dict[int, tuple[SlurEnd | SlideEnd, ...]]:
    spans = _slur_spans(places)
    busy_until: dict[int, int] = {}
    order: dict[int, int] = {}
    for place in places:
        order.setdefault(place.event, len(order))
    out: dict[int, list[SlurEnd | SlideEnd]] = {event: [] for event in order}
    alone: dict[int, list[SlurEnd | SlideEnd]] = {}

    def reach(span: tuple[_SlurPlace, _SlurPlace]) -> tuple[int, int]:
        # Two steps to an event: its stops are written before its starts.
        ends = sorted(2 * order[place.event] + (place.end.role == "start") for place in span)
        return ends[0], ends[1]

    for span in sorted(spans, key=reach):
        first, last = reach(span)
        number = next(
            (n for n in range(1, _MAX_SLUR_NUMBER + 1) if busy_until.get(n, -1) < first), None
        )
        if number is None:
            continue
        busy_until[number] = last
        # A slur of one note keeps its start before its stop.
        one_note = span[0].event == span[1].event
        for place in span:
            ends = alone.setdefault(place.event, []) if one_note else out[place.event]
            ends.append(place.end._replace(number=number))
    # Stops first, so a note that ends one slur and begins another can reuse its number.
    return {
        event: (
            *(end for end in ends if end.role == "stop"),
            *alone.get(event, ()),
            *(end for end in ends if end.role == "start"),
        )
        for event, ends in out.items()
    }


_VERSE_NUMBER = re.compile(r"\d{1,2}\.")
_VERSE_NUMBER_OFFSET = -20
"""Tenths of a staff space (two spaces) to move a verse number left of its note.

MuseScore centres a lyric under its note, so a verse number set as the first syllable sits
*under* the first note; hymn books print it *before* it. `relative-x` is honoured by MuseScore
(checked by rendering); `justify` and `default-x` are not."""


def _offset_verse_numbers(
    streams: dict[int, list[tuple[int, int, Event]]], replaced: dict[int, tuple[Lyric, ...]]
) -> None:
    """Move each verse's leading number ("1.") before its note, in `replaced`."""
    seen: set[int] = set()
    for stream in streams.values():
        for _m, _v, event in stream:
            lyrics = replaced.get(id(event), event.lyrics)
            changed = False
            updated = []
            for lyric in lyrics:
                first = lyric.number not in seen and not lyric.hidden and bool(lyric.text.strip())
                if first:
                    seen.add(lyric.number)
                if first and _VERSE_NUMBER.fullmatch(lyric.text):
                    lyric = replace(lyric, offset_x=_VERSE_NUMBER_OFFSET)
                    changed = True
                updated.append(lyric)
            if changed:
                replaced[id(event)] = tuple(updated)


_LINE_START_EVPU = 40
"""How far right of its note, at most, a lyric's line starts: half a short syllable and a gap."""


_EVPU_PER_HELD_NOTE = 70
"""What one held note is taken to cover where the measures have no stored width."""


def _reached(places: list[float | None], position: int, length: int) -> int:
    """How many notes after the one at `position` a line of `length` EVPU reaches.

    The file gives a length and no last note. A note's place is taken as its onset's share of
    the measure's stored width, and the line reaches the notes that begin before its end; at
    least the next one, since a line was drawn. Without a length (a 2011-era file) a line is
    not capped except by a rest or the next syllable.
    """
    here = places[position]
    if not length:
        return len(places)
    if here is None:
        return max(1, -(-length // _EVPU_PER_HELD_NOTE))
    end = here + _LINE_START_EVPU + length
    count = 0
    for place in places[position + 1 :]:
        if place is None or place > end:
            break
        count += 1
    return max(1, count)


def _ends_at(voice: Voice) -> Fraction:
    return voice.offset + sum((event.duration for event in voice.events), Fraction(0))


def _swap(lyrics: tuple[Lyric, ...], target: Lyric, role: str) -> tuple[Lyric, ...]:
    """`lyrics` with `target` given `role` as its extension role."""
    return tuple(
        replace(item, extend_role=role)
        if item.number == target.number and item.text == target.text
        else item
        for item in lyrics
    )


def _is_pickup(part: Part) -> bool:
    """Is the first measure shorter than its time signature -- an upbeat?"""
    first = part.measures[0] if part.measures else None
    if first is None or first.time is None or not first.voices:
        return False
    nominal = Fraction(first.time.beats, first.time.beat_type)
    actual = max(
        (sum((e.duration for e in voice.events), Fraction(0)) for voice in first.voices),
        default=nominal,
    )
    return 0 < actual < nominal


_LINE_START_BASE = 41.0
_LINE_START_PER_ACCIDENTAL = 17.0
_LINE_START_TIME = 30.0


def _line_start_width(key: int, first_of_piece: bool) -> float:
    """Tenths NotePad adds to the width of a measure that opens a system: the clef, the key
    signature (per accidental) and, on the piece's first measure, the time signature. Medians
    over the 140 NotePad exports: 41 + 17 per accidental, and 30 more for the time signature."""
    return (
        _LINE_START_BASE
        + _LINE_START_PER_ACCIDENTAL * abs(key)
        + (_LINE_START_TIME if first_of_piece else 0.0)
    )


def _widest_keys(score: Score) -> list[int]:
    """The widest key signature (accidentals) any part shows at each measure.

    A system's first measure is as wide on every staff, and NotePad makes room for the widest key
    signature of its staves: file 223 exports 330 tenths for a first measure whose top staff
    has no key and whose trumpets have two sharps, where the top staff alone gives 291.
    """
    widest = [0] * max((len(part.measures) for part in score.parts), default=0)
    for part in score.parts:
        key = 0
        for index, measure in enumerate(part.measures):
            key = key if measure.key_fifths is None else measure.key_fifths
            widest[index] = max(widest[index], abs(key))
    return widest


def _append_part(
    root: ET.Element,
    part: Part,
    lower: Part | None = None,
    *,
    unit: float | None = None,
    widest_keys: list[int] | None = None,
) -> None:
    """One `<part>`; with `lower`, a grand staff: `part` is staff 1 and `lower` staff 2."""
    element = ET.SubElement(root, "part", id=part.id)
    part, lower = (
        _with_instrument_ids(part, lower, part.id),
        _with_instrument_ids(lower, part, part.id) if lower is not None else None,
    )
    pickup = _is_pickup(part)
    # The divisions of the lengths as stored: markings keep their exact places beside the grid.
    stored_divisions = _divisions_for(part, lower)
    # Before the slurs are numbered: they are found again by the event that carries them.
    part = with_storable_lengths(part)
    lower = with_storable_lengths(lower) if lower is not None else None
    staves = (part,) if lower is None else (part, lower)
    slurs, slides = _number_slurs(*staves), _number_slides(*staves)
    part = _with_extension_roles(part, slurs, slides)
    if lower is not None:
        lower = _with_extension_roles(lower, slurs, slides)
    divisions = math.lcm(stored_divisions, _divisions_for(part, lower))
    first = True
    key = 0
    for index, measure in enumerate(part.measures):
        key = key if measure.key_fifths is None else measure.key_fifths
        _append_measure(
            element,
            measure,
            divisions,
            lead=(
                _line_start_width(max(abs(key), widest_keys[index]) if widest_keys else key, first)
                if measure.new_system or first
                else 0.0
            ),
            emit_divisions=first,
            transpose=part.transpose if first else None,
            pickup=first and pickup,
            unit=unit,
            lower=lower.measures[index] if lower is not None else None,
        )
        first = False
    _cross_staves(element, {} if lower is None else {part.id: "1", lower.id: "2"})
    _renumber_voices(element)
    for number, each in ((None if lower is None else "1", part), ("2", lower)):
        if each is not None:
            sizes = dict(each.staff_sizes) if unit is not None else {}
            hides = dict(each.staff_hidden) if unit is not None else {}
            for index, (bar, written) in enumerate(
                zip(each.measures, element.findall("measure"), strict=True)
            ):
                size, lines = sizes.get(bar.number), None if index else each.staff_lines
                hidden = hides.get(bar.number)
                if size is not None or lines is not None or hidden is not None:
                    _append_staff_details(written, number, lines=lines, size=size, hidden=hidden)
        if each is not None and each.clefs_hidden:
            for clef in element.iterfind("measure/attributes/clef"):
                if clef.get("number") == number:
                    clef.set("print-object", "no")
    if all(each.barlines_hidden for each in staves):
        _hide_barlines(element)
    _set_loudness(element)
    _round_offsets(element)


_TICKS = 480
"""MuseScore's time steps in a quarter note."""


def _round_offsets(part: ET.Element) -> None:
    """Offsets on a time MuseScore has a step for (at most 1/64 of a quarter away).

    It rounds the place of a hairpin but not that of a text. With both between two steps
    its saved bar no longer adds up and the score is "damaged" (file 590).
    """
    step = 1
    for measure in part.findall("measure"):
        if divisions := measure.findtext("attributes/divisions"):
            step = int(divisions) // math.gcd(int(divisions), _TICKS)
        if step > 1:
            for offset in measure.iterfind(".//offset"):
                offset.text = str(round(int(offset.text or 0) / step) * step)


_USUAL_VELOCITY = 64
"""What Finale plays before the first marking."""


def _set_loudness(part: ET.Element) -> None:
    """The `dynamics` of notes played louder or softer than marked: from the change of their
    velocity to percent of 90, on top of the last marking on their staff."""
    if part.find("measure/note[@dynamics]") is None:
        return
    in_force: dict[str | None, float] = {}
    for measure in part.findall("measure"):
        at = onset = 0
        marks: list[tuple[int, str | None, float]] = []
        notes: list[tuple[int, str | None, ET.Element]] = []
        for child in measure:
            length = int(child.findtext("duration") or 0)
            if child.tag == "backup":
                at -= length
            elif child.tag == "forward":
                at += length
            elif child.tag == "note":
                if child.find("chord") is None:
                    onset = at
                    at += length
                if child.get("dynamics"):
                    notes.append((onset, child.findtext("staff"), child))
            elif child.tag == "direction":
                sound = child.find("sound[@dynamics]")
                if sound is not None:
                    offset = child.findtext("offset") or sound.findtext("offset") or 0
                    velocity = float(sound.get("dynamics", 0)) * _FORTE_VELOCITY / 100
                    marks.append((at + int(offset), child.findtext("staff"), velocity))
        marks.sort(key=lambda mark: mark[0])
        for place, staff, note in sorted(notes, key=lambda each: each[0]):
            while marks and marks[0][0] <= place:
                _, marked, loud = marks.pop(0)
                in_force[marked] = loud
            base = in_force.get(staff, _USUAL_VELOCITY)
            velocity = min(127, max(1, base + int(note.get("dynamics", 0))))
            note.set("dynamics", f"{velocity * 100 / _FORTE_VELOCITY:.2f}")
        for _, staff, velocity in marks:
            in_force[staff] = velocity


def _hide_barlines(part: ET.Element) -> None:
    """`none` for every right barline; a repeat keeps its lines, which a reader needs."""
    for measure in part.findall("measure"):
        barline = measure.find("barline[@location='right']")
        if barline is None:
            barline = ET.SubElement(measure, "barline", location="right")
        if barline.find("repeat") is not None:
            continue
        style = barline.find("bar-style")
        if style is None:
            style = ET.Element("bar-style")
            barline.insert(0, style)
        style.text = "none"


def _append_staff_details(
    measure: ET.Element,
    number: str | None,
    *,
    lines: int | None = None,
    size: int | None = None,
    hidden: bool | None = None,
) -> None:
    """`<staff-details>` with the staff's lines, its size in percent and whether the systems from
    here on leave it out.

    A display octave counts from the bottom line, so a reader has to know which line that is.
    """
    attributes = measure.find("attributes")
    if attributes is None:
        attributes = ET.Element("attributes")
        measure.insert(1 if len(measure) and measure[0].tag == "print" else 0, attributes)
    details = ET.Element("staff-details", {"number": number} if number else {})
    if hidden is not None:
        details.set("print-object", "no" if hidden else "yes")
    if lines is not None:
        ET.SubElement(details, "staff-lines").text = str(lines)
    if size is not None:
        ET.SubElement(details, "staff-size").text = str(size)
    after = ("transpose", "measure-style")
    at = next((i for i, child in enumerate(attributes) if child.tag in after), len(attributes))
    attributes.insert(at, details)


_ON_PART = "on-part"
_HOME = "home-staff"
"""Attributes a `<note>` carries only while its part is being written."""


def _cross_staves(part: ET.Element, staves: dict[str, str]) -> None:
    """Move cross-staff notes to their `<staff>`. `staves` maps the `Part.id` of each staff of a
    grand staff to its number. A note sent to a staff of another part has no MusicXML form and
    stays where it is."""
    for note in part.iter("note"):
        target = staves.get(note.attrib.pop(_ON_PART, ""))
        staff = note.find("staff")
        if target is not None and staff is not None and staff.text != target:
            note.set(_HOME, staff.text or "1")
            staff.text = target


def _renumber_voices(part: ET.Element) -> None:
    """Number the voices a part uses from 1 without gaps, staff by staff, as Finale NotePad does.

    A `<voice>` is only a label within its part: layers 1 and 3 are written as voices 1 and 2,
    and the lower staff of a grand staff counts on from the upper's last voice.
    """
    # A cross-staff note keeps the voice of the staff it belongs to.
    used = [
        ((note.attrib.pop(_HOME, note.findtext("staff", "1")), int(voice.text or "1")), voice)
        for note in part.iter("note")
        for voice in note.findall("voice")
    ]
    numbers = {key: str(n) for n, key in enumerate(sorted({key for key, _ in used}), start=1)}
    for key, voice in used:
        voice.text = numbers[key]


_DYNAMICS_PLACEMENT = "below"
"""Where dynamics are engraved, and where a reader expects them. Tempo and
technique words go above; dynamics do not."""

_MAX_GLYPH = 2
"""Text this short with no letters or digits is a music-font character rather
than words. Printing it literally puts an A-umlaut in the score where a
fortissimo belongs -- the same guard `enigma.jumps` applies to the segno."""

_MUSICXML_DYNAMICS = frozenset(
    """p pp ppp pppp ppppp pppppp f ff fff ffff fffff ffffff mp mf
       sf sfp sfpp fp rf rfz sfz sffz fz n pf sfzp""".split()
)
"""The element names MusicXML's `<dynamics>` accepts.

A marking outside this set is not an element -- `subito p` is a real library
entry whose name has a space in it, and emitting `<subito p/>` would produce a
document no parser can read. Those go to `<other-dynamics>`, which is what it
is for.
"""


def _append_expressions(
    element: ET.Element, measure: Measure, divisions: int, staff: int | None = None
) -> None:
    onsets, total = [], 0
    if measure.voices:
        for event in measure.voices[0].events:
            onsets.append(total)
            total += _duration_in_divisions(event.duration, divisions)
    _append_expression_list(element, measure.expressions, staff, divisions, tuple(onsets), total)


def _put_staff(parent: ET.Element, staff: int | None) -> None:
    """`<staff>` where the schema wants it, as the last child of a direction or harmony."""
    if staff is not None:
        ET.SubElement(parent, "staff").text = str(staff)


def _append_expression_list(
    element: ET.Element,
    expressions: tuple[Expression, ...],
    staff: int | None = None,
    divisions: int = 1,
    onsets: tuple[int, ...] = (),
    total: int = 0,
) -> None:
    """Emit this staff's markings.

    Three cases, and the third is why they are not all `<words>`:

    * a dynamic this project has named becomes a real `<dynamics>` element, so a
      consumer gets `<ff/>` rather than a character it would have to recognise;
    * anything else that reads as words -- tempo marks, technique text -- is
      emitted as `<words>`;
    * an unidentified music-font glyph is **dropped**, because printing it
      literally is worse than omitting it. The IR keeps it either way.

    What a marking plays (`_put_playback`) goes into its direction, or stands alone as
    `<sound>` where nothing is printed. A `velocity` without `plays_velocity` is not emitted.

    `onsets` and `total` are the note starts and the length of the measure's first voice in
    divisions, for `_direction_offset`.
    """
    places = [_direction_offset(item, divisions, onsets, total) for item in expressions]
    for expression, at in zip(_one_tempo_each(expressions, places), places, strict=True):
        if expression.register:
            direction = ET.SubElement(element, "direction", placement="above")
            _put_register(direction, expression.register)
            if at:
                ET.SubElement(direction, "offset").text = str(at)
            _put_staff(direction, staff)
            expression = replace(expression, register="")
        kind = _direction_type(expression)
        if expression.tempo:
            _put_tempo_direction(element, kind, at, staff, expression)
            continue
        if kind is None:
            _put_playback(element, expression, at)
            continue
        dynamic = kind.find("dynamics") is not None
        direction = ET.SubElement(
            element, "direction", placement=_DYNAMICS_PLACEMENT if dynamic else "above"
        )
        direction.append(kind)
        if at:
            # `sound="yes"`: what the marking plays starts there as well.
            ET.SubElement(direction, "offset", sound="yes").text = str(at)
        _put_staff(direction, staff)
        _put_playback(direction, expression)


def _one_tempo_each(
    expressions: tuple[Expression, ...], places: list[int]
) -> tuple[Expression, ...]:
    """`expressions` with one tempo at each place: the one the file puts last.

    MuseScore 4.7 takes the first tempo of a place and drops a second one with its words, so the
    others keep their words only. Copies of one mark stay as they are.
    """
    last: dict[int, Expression] = {}
    for item, at in zip(expressions, places, strict=True):
        if item.tempo and (at not in last or item.offset > last[at].offset):
            last[at] = item
    return tuple(
        replace(item, tempo=None)
        if item.tempo and (item.tempo, item.text) != (last[at].tempo, last[at].text)
        else item
        for item, at in zip(expressions, places, strict=True)
    )


def _put_tempo_direction(
    element: ET.Element,
    kind: ET.Element | None,
    at: int,
    staff: int | None,
    played: Expression | Tempo,
) -> None:
    """A marking that sets a tempo, written at its own place in the measure.

    The cursor goes there (`<forward>`, `<backup>`) and no `<offset>` is used: MuseScore 4.7 ignores
    the offset of a bare `<sound>`, and of two directions written from one place it keeps only
    the first tempo, dropping the words of the second as well (checked by import).
    """
    if at:
        ET.SubElement(ET.SubElement(element, "forward"), "duration").text = str(at)
    dynamic = kind is not None and kind.find("dynamics") is not None
    direction = ET.SubElement(
        element, "direction", placement=_DYNAMICS_PLACEMENT if dynamic else "above"
    )
    if kind is None:
        # Nothing printed: the empty `<words>` is the `<direction-type>` the schema asks for.
        kind = ET.Element("direction-type")
        ET.SubElement(kind, "words")
    direction.append(kind)
    _put_staff(direction, staff)
    if isinstance(played, Tempo):
        ET.SubElement(direction, "sound", tempo=f"{played.bpm:g}")
    else:
        _put_playback(direction, played)
    if at:
        _append_backup(element, at)


def _style(text: Expression | Jump | PageText | TextRun) -> dict[str, str]:
    """`font-style`, `font-weight` and `underline` of a text that is italic, bold or underlined."""
    italic = {"font-style": "italic"} if text.italic else {}
    weight = {"font-weight": "bold"} if text.bold else {}
    font = {"font-family": text.font} if text.font else {}
    return font | italic | weight | ({"underline": "1"} if text.underline else {})


def _stored_size(text: Expression | Jump | TextRun | Lyric) -> str:
    """The points as stored, with a mark where no reduction applies to them."""
    return f"{text.size} fixed" if text.fixed else str(text.size)


def _sized_style(text: Expression | Jump | TextRun) -> dict[str, str]:
    """`_style` of words in a measure, with the stored points: `_Fonts.finish` scales them."""
    return _style(text) | {"font-size": _stored_size(text)}


_STAFF_SIZED = (20 / 72 * _MM_PER_INCH) / (_STAFF_HEIGHT / _EVPU_PER_INCH * _MM_PER_INCH)
"""MuseScore's default staff (20 points high) over Finale's (24 points)."""


_DEFAULT_POINTS = 12


class _Fonts:
    """The default fonts of a score, and the sizes its words and lyrics are written in."""

    def __init__(self, score: Score, *, layout: bool, staff_sized: bool) -> None:
        self.staff_sized = staff_sized
        shown = _staff_scale(score.layout) if score.layout is not None else 1.0
        self.scale = _STAFF_SIZED if staff_sized else shown if layout else 1.0
        self.fixed_scale = _STAFF_SIZED / shown if staff_sized and layout else 1.0
        font, points, fixed = score.text_font
        self.text = (font, self._points(points or _DEFAULT_POINTS, fixed))
        font, points, fixed = score.lyric_font
        stored = self._points(points, fixed) if points else self.text[1]
        self.stored_lyric = (font or self.text[0], stored)
        used = Counter(
            (lyric.font or self.stored_lyric[0], self._lyric_points(lyric))
            for part in score.parts
            for measure in part.measures
            for voice in measure.voices
            for event in voice.events
            for lyric in event.lyrics
            if lyric.text
        )
        self.has_lyrics = bool(used)
        # The font most syllables have, so that few need one of their own.
        self.lyric = used.most_common(1)[0][0] if used else self.stored_lyric

    def _points(self, points: int, fixed: bool) -> str:
        return _number(points * (self.fixed_scale if fixed else self.scale))

    def _lyric_points(self, lyric: Lyric) -> str:
        return self._points(lyric.size, lyric.fixed) if lyric.size else self.stored_lyric[1]

    def _size_of(self, stored: str, default: str) -> str:
        """The size of a text from what `_stored_size` noted."""
        points, _, fixed = stored.partition(" ")
        return self._points(int(points), bool(fixed)) if int(points or 0) else default

    def append_defaults(self, root: ET.Element) -> None:
        """`<word-font>` and `<lyric-font>`. The size of words is left out with `staff_sized`:
        MuseScore would give it to measure numbers and page headers, which it does not scale."""
        defaults = root.find("defaults")
        if defaults is None:
            defaults = ET.SubElement(root, "defaults")
        for tag, (font, size) in (("word-font", self.text), ("lyric-font", self.lyric)):
            look = {"font-family": font} if font else {}
            if tag == "word-font" and not self.staff_sized or tag == "lyric-font":
                look["font-size"] = size
            if look and (tag == "word-font" or self.has_lyrics):
                ET.SubElement(defaults, tag, look)

    def finish(self, root: ET.Element) -> None:
        """Scale the stored points, and leave out what the defaults say already."""
        for words in root.iter("credit-words"):
            if words.get("font-family") == self.text[0]:
                del words.attrib["font-family"]
        for part in root.iter("part"):
            for words in part.iter("words"):
                if "font-size" in words.attrib:
                    words.set("font-size", self._size_of(words.attrib["font-size"], self.text[1]))
                if words.get("font-family") == self.text[0]:
                    del words.attrib["font-family"]
            for text in part.iterfind(".//lyric/text"):
                family = text.attrib.pop("font-family", "") or self.stored_lyric[0]
                size = self._size_of(text.attrib.pop("font-size", ""), self.stored_lyric[1])
                if family and family != self.lyric[0]:
                    text.set("font-family", family)
                if size != self.lyric[1]:
                    text.set("font-size", size)


def _runs(text: Expression | PageText) -> tuple[TextRun, ...]:
    """The pieces of a text; the whole text in its one style where it has none or was changed
    after they were read."""
    if "".join(run.text for run in text.runs) == text.text and text.runs:
        return text.runs
    return (
        TextRun(
            text.text, text.bold, text.italic, text.underline, text.font, text.size, text.fixed
        ),
    )


def _put_words(kind: ET.Element, text: Expression | PageText, frame: dict[str, str]) -> None:
    """`<words>`, one for each stretch of the same style."""
    for run in _joined(_runs(text)):
        ET.SubElement(kind, "words", frame | _sized_style(run)).text = run.text


def _joined(runs: tuple[TextRun, ...]) -> list[TextRun]:
    """`runs` with neighbours of the same look in one piece."""
    out: list[TextRun] = []
    for run in runs:
        if out and replace(out[-1], text="") == replace(run, text=""):
            out[-1] = replace(run, text=out[-1].text + run.text)
        else:
            out.append(run)
    return out


def _direction_type(expression: Expression) -> ET.Element | None:
    """The `<direction-type>` a marking prints, or None where it prints nothing."""
    kind = ET.Element("direction-type")
    frame = {"enclosure": expression.enclosure} if expression.enclosure else {}
    if expression.is_rehearsal:
        # `<rehearsal>`, not `<words>`: the two are different elements and a
        # consumer treats them differently -- a rehearsal mark is a
        # navigation target, and players jump to it.
        frame |= _style(expression)
        ET.SubElement(kind, "rehearsal", frame).text = expression.text
    elif expression.sign:
        ET.SubElement(kind, expression.sign)
    elif expression.marking:
        dynamics = ET.SubElement(kind, "dynamics")
        if expression.marking in _MUSICXML_DYNAMICS:
            ET.SubElement(dynamics, expression.marking)
        else:
            ET.SubElement(dynamics, "other-dynamics").text = expression.marking
    elif expression.metronome is not None:
        _put_metronome(kind, expression.metronome)
    elif expression.text and prints_as_words(expression):
        _put_words(kind, expression, frame)
    else:
        return None
    return kind


def _direction_offset(
    expression: Expression, divisions: int, onsets: tuple[int, ...], total: int
) -> int:
    """Divisions from the start of the measure to the marking.

    The file's position is where the mark was put by hand, a little beside the beat; rounding to
    the score's divisions brings most of them back on it. One at or past the end of the
    measure goes to the last note: an offset of the whole measure would be the next one's start.
    That is what a change of sound with no words means there.
    """
    at = round(expression.offset * 4 * divisions)
    if expression.program is not None and not expression.text:
        return min(at, total) if total else at
    return at if at < total or not at else max(onsets, default=0)


def _put_playback(parent: ET.Element, expression: Expression, at: int = 0) -> None:
    """`<sound>` for what a marking plays: a tempo, a key velocity in percent of 90, or another
    program for an instrument of the part."""
    sound = {}
    if expression.tempo:
        sound["tempo"] = str(expression.tempo)
    if expression.plays_velocity and expression.velocity:
        sound["dynamics"] = str(round(expression.velocity * 100 / _FORTE_VELOCITY))
    changes = expression.program is not None and expression.instrument
    if sound or changes:
        played = ET.SubElement(parent, "sound", sound)
        if changes:
            midi = ET.SubElement(played, "midi-instrument", id=expression.instrument)
            ET.SubElement(midi, "midi-program").text = str((expression.program or 0) + 1)
        if at:
            ET.SubElement(played, "offset").text = str(at)


_FORTE_VELOCITY = 90
"""MusicXML: `<sound dynamics>` is a percentage of the default forte value, 90 for MIDI."""


def _put_metronome(direction_type: ET.Element, mark: MetronomeMark) -> None:
    """A printed `<metronome>`: `q. = 55`, or a metric modulation `q. = q`."""
    attributes = {"parentheses": "yes"} if mark.parentheses else {}
    metronome = ET.SubElement(direction_type, "metronome", attributes)
    ET.SubElement(metronome, "beat-unit").text = mark.beat_unit
    for _ in range(mark.dots):
        ET.SubElement(metronome, "beat-unit-dot")
    if mark.per_minute is not None:
        ET.SubElement(metronome, "per-minute").text = str(mark.per_minute)
    elif mark.beat_unit2 is not None:
        ET.SubElement(metronome, "beat-unit").text = mark.beat_unit2
        for _ in range(mark.dots2):
            ET.SubElement(metronome, "beat-unit-dot")


def _append_tempos(
    element: ET.Element, measure: Measure, divisions: int, staff: int | None = None
) -> None:
    """Playback tempo changes (the Tempo tool) as `<sound tempo>`, with nothing printed.

    The score does not print them (a printed `q = 60` is a text expression, exported as words),
    so there is no `<metronome>`, hidden or not. See `_put_tempo_direction` for the place.
    """
    spoken = {e.tempo for e in measure.expressions if e.tempo and not e.offset}
    for tempo in measure.tempos:
        if not tempo.offset and round(tempo.bpm) in spoken:
            # A tempo word at the start of the measure already carries this tempo in its own
            # `<sound tempo>` (Finale NotePad 2012 writes no metronome at all).
            continue
        at = min(int(tempo.offset * 4 * divisions), _music_end(measure, divisions))
        _put_tempo_direction(element, None, at, staff, tempo)


def _wedge_positions(measure: Measure, divisions: int) -> list[tuple[Wedge, int, bool]]:
    """Each wedge end as `(wedge, position in divisions, at the measure's end)`, in stored order.

    The stored position is written as it is, on a note or between two: Finale NotePad 2012 does
    so (22,574 of 22,589 ends within a 64th of it). A position past the end of
    the measure is the measure's end. Two ends that fall on one division keep the order the file
    gives them, a stop before a start where even that is equal.
    """
    total = _music_end(measure, divisions)
    out: list[tuple[Wedge, int, bool]] = []
    for wedge in sorted(measure.wedges, key=lambda end: (end.offset, end.kind != "stop")):
        at = min(round(wedge.offset * 4 * divisions), total)
        out.append((wedge, at, at >= total and wedge.kind == "stop"))
    return out


def _append_wedges(
    element: ET.Element,
    measure: Measure,
    divisions: int,
    *,
    late: bool,
    staff: int | None = None,
) -> None:
    """Emit this staff's hairpin ends as `<wedge>` directions.

    A stop at the end of the measure is written `late`, after the notes; the others come before
    them with an `<offset>` to their position.
    """
    for wedge, at, at_end in _wedge_positions(measure, divisions):
        if at_end != late:
            continue
        direction = ET.SubElement(element, "direction", placement=_DYNAMICS_PLACEMENT)
        mark = ET.SubElement(ET.SubElement(direction, "direction-type"), "wedge")
        mark.set("type", wedge.kind)
        mark.set("number", str(wedge.number + (_LOWER_NUMBER_BASE if staff == 2 else 0)))
        moved = at - _cursor_after(measure, divisions) if at_end else at
        if moved:
            ET.SubElement(direction, "offset").text = str(moved)
        _put_staff(direction, staff)


def _append_lines(
    element: ET.Element,
    measure: Measure,
    divisions: int,
    *,
    late: bool,
    staff: int | None = None,
) -> None:
    """Emit this staff's drawn line ends: `<dashes>` for a dashed line without hooks, else
    `<bracket>`, both as Finale NotePad 2012 writes them. Placed like a hairpin's ends."""
    total = _music_end(measure, divisions)
    for line in sorted(measure.lines, key=lambda end: (end.offset, end.role != "stop")):
        at = min(round(line.offset * 4 * divisions), total)
        at_end = at >= total and line.role == "stop"
        if at_end != late:
            continue
        direction = ET.SubElement(
            element, "direction", placement="above" if line.above else "below"
        )
        if line.text and line.role == "start":
            words = ET.SubElement(direction, "direction-type")
            ET.SubElement(words, "words").text = line.text
        kind = ET.SubElement(direction, "direction-type")
        mark = ET.SubElement(kind, "dashes" if line.plain else "bracket", type=line.role)
        mark.set("number", str(line.number + (_LOWER_NUMBER_BASE if staff == 2 else 0)))
        if not line.plain:
            mark.set("line-end", line.hook or "none")
            if line.role == "start":
                mark.set("line-type", "dashed" if line.dashed else "solid")
        moved = at - _cursor_after(measure, divisions) if at_end else at
        if moved:
            ET.SubElement(direction, "offset").text = str(moved)
        _put_staff(direction, staff)


def _append_octave_shifts(
    element: ET.Element,
    measure: Measure,
    divisions: int,
    *,
    late: bool,
    staff: int | None = None,
) -> None:
    """Emit this staff's 8va/8vb line ends as `<octave-shift>` directions.

    A stop at or after the end of the measure is written `late`, after the notes; the others come
    before them with an `<offset>` to their position.
    """
    total = _music_end(measure, divisions)
    for mark in measure.octave_shifts:
        at = round(mark.offset * 4 * divisions)
        at_end = mark.kind == "stop" and at >= total
        if at_end != late:
            continue
        direction = ET.SubElement(element, "direction", placement="above")
        shift = ET.SubElement(ET.SubElement(direction, "direction-type"), "octave-shift")
        shift.set("type", mark.kind)
        shift.set("size", "8")
        shift.set("number", str(mark.number + (_LOWER_NUMBER_BASE if staff == 2 else 0)))
        moved = total - _cursor_after(measure, divisions) if at_end else at
        if moved:
            ET.SubElement(direction, "offset").text = str(moved)
        _put_staff(direction, staff)


def prints_as_words(expression: Expression) -> bool:
    """Whether this expression is emitted as `<words>`.

    False for a rehearsal mark, which gets `<rehearsal>` instead.

    Public because the export audit counts against it: the completeness sweep
    asserts that everything this predicate calls printable *is* printed, and one
    rule stated once is what makes that check mean anything. Whether the rule
    itself is right is pinned by the unit tests, not here.
    """
    return (
        not expression.is_rehearsal
        and not expression.marking
        and not expression.sign
        and expression.metronome is None
        and (expression.literal or not _is_glyph(expression.text))
    )


def _is_glyph(text: str) -> bool:
    return len(text) <= _MAX_GLYPH and not any(character.isalnum() for character in text)


def _append_measure(
    parent: ET.Element,
    measure: Measure,
    divisions: int,
    *,
    emit_divisions: bool,
    transpose: tuple[int, int, int] | None = None,
    pickup: bool = False,
    unit: float | None = None,
    lead: float = 0.0,
    lower: Measure | None = None,
) -> None:
    """One measure; with `lower`, the same bar of a grand staff's second staff follows the
    first, after a `<backup>` to the bar's start. Marks that belong to the bar (repeats,
    barlines, text jumps, tempo, layout) are taken from the upper staff only."""
    upper = 1 if lower is not None else None
    if measure.label is not None:
        element = ET.SubElement(parent, "measure", number=measure.label)
        if not measure.counted:
            element.set("implicit", "yes")
    elif pickup:
        # An upbeat is measure 0 and "implicit": MuseScore then neither numbers it nor flags it
        # as an irregular measure, and the last bar completes it.
        element = ET.SubElement(parent, "measure", number="0", implicit="yes")
    else:
        element = ET.SubElement(parent, "measure", number=str(measure.number))
    if unit is not None:
        if measure.width is not None:
            element.set("width", _number(measure.width * unit + lead if measure.width else 0))
        if measure.new_system or measure.new_page:
            ET.SubElement(
                element, "print", {"new-page" if measure.new_page else "new-system": "yes"}
            )
    _append_barline(element, measure, "left")
    _append_attributes(
        element,
        measure,
        divisions,
        emit_divisions=emit_divisions,
        transpose=transpose,
        lower=lower,
        multi_rest=measure.multi_rest if unit is not None else None,
    )
    # A two-staff part whose upper staff hides text repeats shows them from the lower one.
    jumps = measure.directions or (lower.directions if lower is not None else ())
    end = _music_end(measure, divisions)
    early = [(jump, _jump_offset(jump, divisions, end)) for jump in jumps]
    _append_jumps(element, [(jump, at) for jump, at in early if at is not None])
    _append_staff_body(element, measure, divisions, upper, tempos=True)
    if lower is not None:
        spent = _voice_end(measure.voices[-1], divisions) if measure.voices else 0
        _append_backup(element, spent)
        _append_staff_body(element, lower, divisions, 2)

    _append_jumps(element, [(jump, 0) for jump, at in early if at is None])
    _append_barline(element, measure, "right")


def _jump_offset(jump: Jump, divisions: int, end: int) -> int | None:
    """Where in the measure a text repeat is written, in divisions; None for after its music."""
    if jump.at is not None:
        at = jump.at * 4 * divisions
        if at >= end:
            return None
        if at.denominator == 1:
            return int(at)
    return None if jump.at_end else 0


def _append_jumps(element: ET.Element, jumps: list[tuple[Jump, int]]) -> None:
    """Text repeats: the segno or coda sign or the words, with what playback does there."""
    for jump, offset in jumps:
        sound = dict(jump.sound)
        if not jump.words and not jump.sign:
            ET.SubElement(element, "sound", sound)
            continue
        direction = ET.SubElement(element, "direction", placement="above")
        kind = ET.SubElement(direction, "direction-type")
        if jump.sign:
            ET.SubElement(kind, jump.sign)
        else:
            ET.SubElement(kind, "words", _sized_style(jump)).text = jump.words
        if offset:
            ET.SubElement(direction, "offset").text = str(offset)
        if sound:
            ET.SubElement(direction, "sound", sound)


def _voice_length(voice: Voice, divisions: int) -> int:
    return sum((_duration_in_divisions(e.duration, divisions) for e in voice.events), 0)


def _voice_end(voice: Voice, divisions: int) -> int:
    """Where the cursor stands after the voice: its offset in the measure plus its length."""
    return _duration_in_divisions(voice.offset, divisions) + _voice_length(voice, divisions)


def _music_end(measure: Measure, divisions: int) -> int:
    """Where the longest voice of the measure ends."""
    return max((_voice_end(voice, divisions) for voice in measure.voices), default=0)


def _cursor_after(measure: Measure, divisions: int) -> int:
    """Where the cursor stands once every voice of the measure is written."""
    return _voice_end(measure.voices[-1], divisions) if measure.voices else 0


def _append_backup(element: ET.Element, spent: int) -> None:
    if spent:
        backup = ET.SubElement(element, "backup")
        ET.SubElement(backup, "duration").text = str(spent)


def _append_clef(
    attributes: ET.Element, sign: str, line: int | None, octave: int, staff: int | None
) -> None:
    clef = ET.SubElement(attributes, "clef")
    if staff is not None:
        clef.set("number", str(staff))
    ET.SubElement(clef, "sign").text = sign
    if line is not None:
        ET.SubElement(clef, "line").text = str(line)
    if octave:
        ET.SubElement(clef, "clef-octave-change").text = str(octave)


def _append_mid_clef(element: ET.Element, change: MidClef, staff: int | None) -> None:
    attributes = ET.SubElement(element, "attributes")
    _append_clef(attributes, change.sign, change.line, change.octave, staff)


def _append_staff_body(
    element: ET.Element,
    measure: Measure,
    divisions: int,
    staff: int | None,
    *,
    tempos: bool = False,
) -> None:
    """One staff's markings and voices for the measure; `staff` is None outside a grand staff."""
    _append_expressions(element, measure, divisions, staff)
    if tempos:
        _append_tempos(element, measure, divisions, staff)
    _append_wedges(element, measure, divisions, late=False, staff=staff)
    _append_lines(element, measure, divisions, late=False, staff=staff)
    _append_octave_shifts(element, measure, divisions, late=False, staff=staff)
    clefs = list(measure.mid_clefs)
    # A barline goes through the staff at its place, whichever voice it is written in.
    barlines = {line.offset: line.style for line in measure.mid_barlines if staff in (None, 1)}
    for index, voice in enumerate(measure.voices):
        if index:
            # Voices are written in sequence, so the cursor must be rewound to the start of the
            # measure before each one after the first -- or to where a second voice begins.
            start = _duration_in_divisions(voice.offset, divisions)
            moved = start - _voice_end(measure.voices[index - 1], divisions)
            if moved > 0:
                forward = ET.SubElement(element, "forward")
                ET.SubElement(forward, "duration").text = str(moved)
            else:
                _append_backup(element, -moved)
        cursor = voice.offset
        for event in voice.events:
            # A clef change goes before the first note of the first voice at or after it.
            while not index and clefs and clefs[0].offset <= cursor:
                _append_mid_clef(element, clefs.pop(0), staff)
            if cursor in barlines:
                barline = ET.SubElement(element, "barline", location="middle")
                ET.SubElement(barline, "bar-style").text = barlines.pop(cursor)
            _append_event(element, event, voice, divisions, staff)
            cursor += event.duration
        while not index and clefs:
            _append_mid_clef(element, clefs.pop(0), staff)
    _append_wedges(element, measure, divisions, late=True, staff=staff)
    _append_lines(element, measure, divisions, late=True, staff=staff)
    _append_octave_shifts(element, measure, divisions, late=True, staff=staff)


def _append_barline(element: ET.Element, measure: Measure, location: str) -> None:
    """The barline: its style, a repeat, and any ending bracket that meets it.

    Left and right are separate elements at opposite ends of the measure, so a
    forward repeat opens the measure and a backward one closes it -- and a
    one-measure ending, which both opens and closes here, writes one of each.
    """
    left = location == "left"
    endings = [e for e in measure.endings if (e.type == "start") == left]
    repeat = measure.repeat_forward if left else measure.repeat_backward
    # A double or final bar belongs to the right barline only. Where a repeat
    # meets one -- four corpus measures do -- the repeat's own heavy line is
    # what gets drawn, which the `elif` below enforces: two `<bar-style>`
    # elements in one barline is invalid.
    style = None if left else measure.barline_style
    if not endings and not repeat and style is None:
        return

    barline = ET.SubElement(element, "barline", location=location)
    # Schema order within a barline: bar-style, then ending, then repeat.
    if repeat:
        ET.SubElement(barline, "bar-style").text = "heavy-light" if left else "light-heavy"
    elif style is not None:
        ET.SubElement(barline, "bar-style").text = style
    for ending in endings:
        attrs = {"number": ",".join(str(n) for n in ending.numbers), "type": ending.type}
        if ending.hidden:
            attrs["print-object"] = "no"
        ET.SubElement(barline, "ending", attrs).text = _ending_text(ending)
    if repeat:
        attrs = {"direction": "forward" if left else "backward"}
        # `times` defaults to 2, so it is written only where Finale says
        # otherwise -- a section played three times, say.
        if not left and measure.repeat_passes != 2:
            attrs["times"] = str(measure.repeat_passes)
        ET.SubElement(barline, "repeat", attrs)


def _ending_text(ending: Ending) -> str:
    """What the bracket reads as: "1." for one pass, "1., 2." for several.

    Only the start carries it. The text a `.mus` stores is used as it is, empty where the
    bracket has none; for a `.musx`, whose custom text (`repeatEndingText`, three corpus
    documents) is not read, the form derived from the numbers matches what the others display.
    """
    if ending.type != "start":
        return ""
    if ending.text is not None:
        return ending.text
    return ", ".join(f"{number}." for number in ending.numbers)


def _append_key(attributes: ET.Element, measure: Measure, number: str | None = None) -> None:
    key = ET.SubElement(attributes, "key", {"number": number} if number else {})
    if measure.key_hidden:
        key.set("print-object", "no")
    ET.SubElement(key, "fifths").text = str(measure.key_fifths)
    ET.SubElement(key, "mode").text = "minor" if measure.is_minor else "major"


def _append_attributes(
    element: ET.Element,
    measure: Measure,
    divisions: int,
    *,
    emit_divisions: bool,
    transpose: tuple[int, int, int] | None = None,
    lower: Measure | None = None,
    multi_rest: int | None = None,
) -> None:
    """`<attributes>`; with `lower` (a grand staff) the clefs carry staff numbers and the lower
    staff's own key or time signature is written, numbered, only where it differs. `multi_rest`
    is the bar count of a multi-measure rest that starts here, last in the schema's order."""
    # A second staff's key and time are written only where they differ from the first's.
    lower_key = (
        lower is not None
        and lower.key_fifths is not None
        and (lower.key_fifths, lower.is_minor, lower.key_hidden)
        != (measure.key_fifths, measure.is_minor, measure.key_hidden)
    )
    lower_time = lower is not None and lower.time is not None and lower.time != measure.time
    lower_clef = lower is not None and lower.clef_sign is not None
    needed = (
        emit_divisions
        or transpose is not None
        or measure.key_fifths is not None
        or measure.time is not None
        or measure.clef_sign is not None
        or lower_key
        or lower_time
        or lower_clef
        or multi_rest is not None
    )
    if not needed:
        return
    attributes = ET.SubElement(element, "attributes")
    # Order is fixed by the schema: divisions, key, time, ... clef.
    if emit_divisions:
        ET.SubElement(attributes, "divisions").text = str(divisions)
    if measure.key_fifths is not None:
        _append_key(attributes, measure)
    if lower is not None and lower_key:
        _append_key(attributes, lower, number="2")
    if measure.time is not None:
        _append_time(attributes, measure.time)
    if lower is not None and lower_time and lower.time is not None:
        _append_time(attributes, lower.time, number="2")
    if lower is not None and emit_divisions:
        ET.SubElement(attributes, "staves").text = "2"
    for staff, clef_measure in ((1, measure), (2, lower)):
        if clef_measure is None or clef_measure.clef_sign is None:
            continue
        _append_clef(
            attributes,
            clef_measure.clef_sign,
            clef_measure.clef_line,
            clef_measure.clef_octave,
            staff if lower is not None else None,
        )
    if transpose is not None:
        diatonic, chromatic, octave_change = transpose
        transposing = ET.SubElement(attributes, "transpose")
        ET.SubElement(transposing, "diatonic").text = str(diatonic)
        ET.SubElement(transposing, "chromatic").text = str(chromatic)
        if octave_change:
            ET.SubElement(transposing, "octave-change").text = str(octave_change)
    if multi_rest is not None:
        style = ET.SubElement(attributes, "measure-style")
        ET.SubElement(style, "multiple-rest").text = str(multi_rest)


def _append_event(
    element: ET.Element, event: Event, voice: Voice, divisions: int, staff: int | None = None
) -> None:
    for harmony in event.harmonies:
        _append_harmony(element, harmony, staff)
    _append_expression_list(element, event.expressions, staff)
    _append_sign_directions(element, event, staff)
    if event.is_rest:
        _append_note(element, event, voice, divisions, pitch=None, chord=False, staff=staff)
        return
    for index, pitch in enumerate(event.pitches):
        _append_note(element, event, voice, divisions, pitch=pitch, chord=bool(index), staff=staff)


def _append_harmony(element: ET.Element, harmony: Harmony, staff: int | None = None) -> None:
    """A `<harmony>` before the note it sits over: root, kind, optional bass."""
    if harmony.kind == "words":
        # A chord with no playback to name its quality: root letter and printed suffix, as words.
        accidental = {1: "#", -1: "b", 2: "##", -2: "bb"}.get(harmony.root_alter, "")
        name = harmony.root_step.lower() if harmony.root_small else harmony.root_step
        printed = name + accidental if harmony.root_shown else ""
        if harmony.suffix_shown:
            printed += harmony.text or ""
        if not printed:
            return
        direction = ET.SubElement(element, "direction", placement="above")
        words = ET.SubElement(ET.SubElement(direction, "direction-type"), "words")
        words.text = printed
        _put_staff(direction, staff)
        return
    node = ET.SubElement(element, "harmony")
    root = ET.SubElement(node, "root")
    step = ET.SubElement(root, "root-step")
    step.text = harmony.root_step
    if not harmony.root_shown:
        step.set("text", "")  # MusicXML's way to say that the letter is not drawn
    elif harmony.root_small:
        step.set("text", harmony.root_step.lower())
    if harmony.root_alter:
        ET.SubElement(root, "root-alter").text = str(harmony.root_alter)
    kind = ET.SubElement(node, "kind")
    kind.text = harmony.kind
    # Chord text is the file's own spelling; only plain ASCII survives reading, so it is
    # offered as `text` and the semantic kind stays authoritative.
    if not harmony.suffix_shown or (harmony.root_small and harmony.text == ""):
        kind.set("text", "")  # only the letter is drawn
    elif harmony.text:
        kind.set("text", harmony.text)
    if harmony.bass_step is not None:
        bass = ET.SubElement(node, "bass")
        if harmony.bass_placed:
            bass.set("arrangement", harmony.bass_placed)
        bass_step = ET.SubElement(bass, "bass-step")
        bass_step.text = harmony.bass_step
        if harmony.bass_small:
            bass_step.set("text", harmony.bass_step.lower())
        if harmony.bass_alter:
            ET.SubElement(bass, "bass-alter").text = str(harmony.bass_alter)
    for value, alter, role in harmony.degrees:
        degree = ET.SubElement(node, "degree")
        ET.SubElement(degree, "degree-value").text = str(value)
        ET.SubElement(degree, "degree-alter").text = str(alter)
        ET.SubElement(degree, "degree-type").text = role
    _put_staff(node, staff)


def _in_parentheses(event: Event) -> bool:
    """Whether a note carries both `(` and `)`: they enclose its head."""
    texts = {sign.text for sign in event.signs if sign.kind == "words"}
    return not event.is_rest and {"(", ")"} <= texts


def _append_sign_directions(element: ET.Element, event: Event, staff: int | None) -> None:
    """The signs of a note that MusicXML has no notation for, as directions at it: words, the
    number of a rehearsal mark, an accordion register."""
    enclosed = _in_parentheses(event)
    for sign in event.signs:
        if sign.kind not in _SIGNS_AS_DIRECTIONS or (enclosed and sign.text in ("(", ")")):
            continue
        direction = ET.SubElement(element, "direction", placement=sign.placement or "above")
        if sign.kind == "register":
            _put_register(direction, sign.text)
        else:
            plain = not sign.type or (sign.kind == "rehearsal" and sign.type == "rectangle")
            frame = {} if plain else {"enclosure": sign.type}
            kind = ET.SubElement(direction, "direction-type")
            ET.SubElement(kind, sign.kind, frame).text = sign.text
        _put_staff(direction, staff)


_SIGNS_AS_DIRECTIONS = frozenset({"words", "rehearsal", "register"})


def _put_register(direction: ET.Element, name: str) -> None:
    """An accordion register by its SMuFL name. MuseScore 4.7 drops `<accordion-registration>`;
    both together would say that the sign is printed twice."""
    ET.SubElement(ET.SubElement(direction, "direction-type"), "symbol").text = name


def _append_note(
    element: ET.Element,
    event: Event,
    voice: Voice,
    divisions: int,
    *,
    pitch: Pitch | None,
    chord: bool,
    staff: int | None = None,
) -> None:
    typed = not event.is_measure_rest and (not event.hidden or _has_type(event))
    if pitch is None and event.hidden and not typed and not event.is_measure_rest:
        # A hidden spacer only moves the cursor, as Finale NotePad writes it.
        forward = ET.SubElement(element, "forward")
        ET.SubElement(forward, "duration").text = str(
            _duration_in_divisions(event.duration, divisions)
        )
        return
    note = ET.SubElement(element, "note")
    if event.hidden:
        note.set("print-object", "no")
    # Schema order: grace, chord, pitch or rest, duration, tie, voice, type...
    # A grace note takes no metric time, and the schema requires duration > 0, so
    # it is expressed by omitting duration rather than by writing zero.
    if event.is_grace:
        grace = ET.SubElement(note, "grace")
        if event.grace_slash and not event.beams:
            grace.set("slash", "yes")
    # `<cue/>` is a note that is not played; how large it is drawn is on `<type>`.
    silent = pitch is not None and pitch.silent
    if silent:
        ET.SubElement(note, "cue")
    elif pitch is not None and pitch.velocity_change:
        note.set("dynamics", str(pitch.velocity_change))  # `_set_loudness` adds what is in force
    if chord:
        ET.SubElement(note, "chord")
    if pitch is None:
        # `measure="yes"` is what makes a reader centre one symbol in the bar
        # rather than draw a rest of some particular value -- and it is why the
        # note carries no <type>, since the length is the bar's, not a note's.
        rest = ET.SubElement(note, "rest")
        if event.is_measure_rest:
            rest.set("measure", "yes")
    else:
        prefix = "display-" if pitch.unpitched else ""
        element_pitch = ET.SubElement(note, "unpitched" if pitch.unpitched else "pitch")
        ET.SubElement(element_pitch, f"{prefix}step").text = pitch.step
        if pitch.alteration:
            ET.SubElement(element_pitch, "alter").text = str(pitch.alteration)
        ET.SubElement(element_pitch, f"{prefix}octave").text = str(pitch.octave)
    if not event.is_grace:
        ET.SubElement(note, "duration").text = str(
            _duration_in_divisions(event.duration, divisions)
        )
    # <tie> is the sounding instruction; <tied> inside <notations> is the visual
    # slur. Both are required for a tie to survive a round trip through most
    # applications.
    tie_end, tie_start = _ties(event, pitch)
    if tie_end and not silent:
        ET.SubElement(note, "tie", type="stop")
    if tie_start and not silent:
        ET.SubElement(note, "tie", type="start")
    if pitch is not None and (pitch.instrument or voice.instrument):
        ET.SubElement(note, "instrument", id=pitch.instrument or voice.instrument)
    ET.SubElement(note, "voice").text = str(voice.number + (_LOWER_VOICE_BASE if staff == 2 else 0))
    if typed:
        value = ET.SubElement(note, "type")
        value.text = _note_type(event)
        size = pitch.size if pitch is not None else event.size
        if size or silent:
            value.set("size", size or "full")
    for _ in range(event.dots):
        ET.SubElement(note, "dot")
    if pitch is not None:
        _append_accidental(note, pitch)
    if event.tuplet_ratio is not None:
        modification = ET.SubElement(note, "time-modification")
        # actual-notes over normal-notes is the inverse of the sounded ratio: a
        # triplet sounds 2/3, and is 3 notes in the time of 2.
        actual, normal, counted = event.tuplet_counts or (
            event.tuplet_ratio.denominator,
            event.tuplet_ratio.numerator,
            event.written_duration,
        )
        ET.SubElement(modification, "actual-notes").text = str(actual)
        ET.SubElement(modification, "normal-notes").text = str(normal)
        unit = _value_name(counted) if counted is not None else None
        # The counted note value, where the note itself is another (a quarter in an eighth triplet).
        if unit is not None and typed and unit != (_note_type(event), event.dots):
            ET.SubElement(modification, "normal-type").text = unit[0]
            for _ in range(unit[1]):
                ET.SubElement(modification, "normal-dot")
    if pitch is not None and (pitch.stem or event.stem):
        ET.SubElement(note, "stem").text = pitch.stem or event.stem
    enclosed = pitch is not None and _in_parentheses(event)
    if pitch is not None and (pitch.notehead or enclosed):
        head = ET.SubElement(note, "notehead")
        head.text = pitch.notehead or "normal"
        if enclosed:
            head.set("parentheses", "yes")
        if pitch.notehead_filled is not None:
            head.set("filled", "yes" if pitch.notehead_filled else "no")
    # <staff> follows the notehead elements and precedes <beam>.
    _put_staff(note, staff)
    if pitch is not None and pitch.on_part:
        note.set(_ON_PART, pitch.on_part)  # resolved and removed by `_cross_staves`
    # Schema order puts <beam> after <time-modification> and before
    # <notations>. Only on a chord's principal note: the beam belongs to the
    # stem, and the schema allows at most eight per note.
    if not chord:
        for beam in event.beams:
            ET.SubElement(note, "beam", number=str(beam.number)).text = beam.type
    # One <notations> holds both, in schema order: tied before articulations.
    # A chord's marks belong to the event, so only its principal note carries
    # them -- repeating per pitch would print the staccato three times.
    signs = () if chord else event.signs or _plain_signs(event)
    # An arpeggio runs through the chord, so each of its notes says so.
    arpeggio = pitch is not None and any(s.kind == "arpeggiate" for s in event.signs)
    slurs = () if chord else event.slurs
    slides = [end for end in event.slides if pitch is not None and _is_note(event, end, pitch)]
    ornaments = () if chord else event.ornaments
    wavy = () if chord else event.wavy_lines
    drawn_fermatas = () if chord else event.fermatas
    tuplets = () if chord else event.tuplets
    signs = tuple(sign for sign in signs if sign.kind not in _SIGNS_AS_DIRECTIONS)
    drawn = (signs, slurs, ornaments, wavy, drawn_fermatas, tuplets)
    if tie_start or tie_end or arpeggio or slides or any(drawn):
        notations = ET.SubElement(note, "notations")
        if tie_end:
            ET.SubElement(notations, "tied", type="stop")
        if tie_start:
            tied = ET.SubElement(notations, "tied", type="start")
            if event.tie_side:
                tied.set("orientation", event.tie_side)
        for end in slurs:
            slur = ET.SubElement(notations, "slur", type=end.role, number=str(end.number))
            if end.dashed:
                slur.set("line-type", "dashed")
            if end.placement:
                slur.set("placement", end.placement)
        for mark in tuplets:
            _append_tuplet(notations, mark)
        for line in slides:
            name, style = ("glissando", "wavy") if line.wavy else ("slide", "solid")
            ET.SubElement(
                notations, name, {"type": line.role, "number": str(line.number), "line-type": style}
            )
        _append_signs(notations, signs, ornaments, wavy)
        for kind in drawn_fermatas:
            ET.SubElement(notations, "fermata", type=kind)
        if arpeggio:
            ET.SubElement(notations, "arpeggiate")
    # Schema order puts <lyric> last, after <notations>. Only on a chord's
    # principal note: the syllable is sung once, not once per pitch.
    if not chord:
        for lyric in event.lyrics:
            _append_lyric(note, lyric)


def _is_note(event: Event, end: SlideEnd, pitch: Pitch) -> bool:
    return end.note < len(event.pitches) and event.pitches[end.note] is pitch


def _append_tuplet(notations: ET.Element, mark: TupletMark) -> None:
    """`<tuplet>`; a bracket that depends on the beams is left to the reader, as NotePad does."""
    element = ET.SubElement(notations, "tuplet", type=mark.role, number=str(mark.level))
    if mark.role != "start":
        return
    if mark.bracket is not None:
        element.set("bracket", "yes" if mark.bracket else "no")
    if not mark.show_number:
        element.set("show-number", "none")
    for name, side in (("actual", mark.actual), ("normal", mark.normal)):
        unit = _value_name(side[1]) if side is not None else None
        if side is None or unit is None:
            continue
        node = ET.SubElement(element, f"tuplet-{name}")
        ET.SubElement(node, "tuplet-number").text = str(side[0])
        ET.SubElement(node, "tuplet-type").text = unit[0]
        for _ in range(unit[1]):
            ET.SubElement(node, "tuplet-dot")


_ACCIDENTAL_NAMES = {
    -2: "flat-flat",
    -1: "flat",
    0: "natural",
    1: "sharp",
    2: "double-sharp",
}
"""Alteration of the written pitch -> the sign printed for it."""


def _append_accidental(note: ET.Element, pitch: Pitch) -> None:
    name = _ACCIDENTAL_NAMES.get(pitch.alteration) if pitch.accidental_shown else None
    if name is None:
        return
    accidental = ET.SubElement(note, "accidental")
    accidental.text = name
    if pitch.accidental_parentheses:
        accidental.set("parentheses", "yes")


def _ties(event: Event, pitch: Pitch | None) -> tuple[bool, bool]:
    """(tie ends here, tie starts here) for one note of the event."""
    if pitch is not None and any(p.tie_start or p.tie_end for p in event.pitches):
        return pitch.tie_end, pitch.tie_start
    return event.tie_end, event.tie_start


def _plain_signs(event: Event) -> tuple[Sign, ...]:
    """`articulations` and `fingerings` of an event that was built without `signs`."""
    marks = tuple(
        Sign(kind="fermata", name=name, type="upright")
        if name == "fermata"
        else Sign(kind="articulation", name=name)
        for name in event.articulations
    )
    # All of a chord's fingerings sit on its principal note: Enigma attaches them to the entry,
    # not to a note, and MusicXML allows several <fingering> in one <technical>.
    return marks + tuple(
        Sign(kind="technical", name="fingering", text=digit) for digit in event.fingerings
    )


def _append_signs(
    notations: ET.Element,
    signs: tuple[Sign, ...],
    ornaments: tuple[str, ...],
    wavy_lines: tuple[tuple[str, int], ...] = (),
) -> None:
    """Ornaments, technical marks, articulations, dynamics and fermatas of one note."""
    extra = tuple(
        Sign(kind="ornament", name=name)
        for name in ornaments
        if not any(s.name == name for s in signs)
    )
    for kind, group in (
        ("ornament", "ornaments"),
        ("technical", "technical"),
        ("articulation", "articulations"),
        ("dynamic", "dynamics"),
    ):
        members = [s for s in (*signs, *extra) if s.kind == kind]
        lines = wavy_lines if kind == "ornament" else ()
        if not members and not lines:
            continue
        parent = ET.SubElement(notations, group)
        for sign in members:
            if sign.name == "wavy-line" and not sign.type:
                # The trill line drawn on one note starts and ends there.
                for end in ("start", "stop"):
                    ET.SubElement(parent, sign.name, type=end, number="1")
                continue
            node = ET.SubElement(parent, sign.name)
            if sign.name == "tremolo":
                node.set("type", sign.type or "single")
                node.text = sign.text
            elif sign.name in ("fingering", "breath-mark") and sign.text:
                node.text = sign.text
            elif sign.type:
                node.set("type", sign.type)
                if sign.name == "wavy-line":
                    node.set("number", "1")
            # <dynamics> takes the placement, not its members.
            if sign.placement and kind != "dynamic":
                node.set("placement", sign.placement)
        for role, number in lines:
            ET.SubElement(parent, "wavy-line", type=role, number=str(number))
        if kind == "dynamic" and members[0].placement:
            parent.set("placement", members[0].placement)
    for sign in signs:
        if sign.kind == "fermata":
            ET.SubElement(notations, "fermata", type=sign.type or "upright")


_HARD_SPACE = "\xa0"


def _elided(lyric: Lyric) -> list[tuple[str, str]]:
    """(syllabic, text) of each syllable sung on the note.

    Finale joins elided syllables with a hard space inside one syllable (spec 7.3). Only the
    first can continue a word from before and only the last can go on after the note.
    """
    parts = [part for part in lyric.text.split(_HARD_SPACE) if part]
    if len(parts) < 2:  # noqa: PLR2004
        return [(lyric.syllabic, lyric.text)]
    first = "end" if lyric.syllabic in ("end", "middle") else "single"
    last = "begin" if lyric.syllabic in ("begin", "middle") else "single"
    syllabics = [first, *["single"] * (len(parts) - 2), last]
    return list(zip(syllabics, parts, strict=True))


def _append_lyric(note: ET.Element, lyric: Lyric) -> None:
    element = ET.SubElement(note, "lyric", number=str(lyric.number))
    if lyric.hidden:
        element.set("print-object", "no")
    if lyric.y is not None:
        element.set("default-y", _number(lyric.y))
        if lyric.y > 0:
            element.set("placement", "above")
    if lyric.offset_x:
        element.set("relative-x", str(lyric.offset_x))
    if lyric.text:
        for index, (syllabic, part) in enumerate(_elided(lyric)):
            if index:
                ET.SubElement(element, "elision").text = " "
            ET.SubElement(element, "syllabic").text = syllabic
            text = ET.SubElement(element, "text")
            text.text = part
            if lyric.font:
                text.set("font-family", lyric.font)
            if lyric.size:
                text.set("font-size", _stored_size(lyric))
            if lyric.italic:
                text.set("font-style", "italic")
            if lyric.bold:
                text.set("font-weight", "bold")
    if lyric.extend_role:
        ET.SubElement(element, "extend", type=lyric.extend_role)


def _append_time(attributes: ET.Element, time: TimeSignature, number: str | None = None) -> None:
    """`<beats>`/`<beat-type>`; a composite signature keeps its grouping where it can.

    Groups that share a beat type print as one additive numerator (`<beats>3+4</beats>` over
    4). Groups of different beat types keep the summed form: MusicXML allows a beats and
    beat-type pair per group, but MuseScore 4.7 reads only the last pair (2/4 + 1/8 became a
    1/8 signature over a 5/8 measure when this was tried).
    """
    element = ET.SubElement(attributes, "time")
    if number is not None:
        element.set("number", number)
    if time.symbol is not None:
        element.set("symbol", time.symbol)
    if time.hidden:
        element.set("print-object", "no")
    beat_types = {beat_type for _, beat_type in time.groups}
    if len(beat_types) == 1:
        ET.SubElement(element, "beats").text = "+".join(str(beats) for beats, _ in time.groups)
        ET.SubElement(element, "beat-type").text = str(beat_types.pop())
        return
    ET.SubElement(element, "beats").text = str(time.beats)
    ET.SubElement(element, "beat-type").text = str(time.beat_type)
