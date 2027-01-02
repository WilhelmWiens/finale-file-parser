"""Unit tests for the page layout of a `.mus`: the byte decoders and `read_layout`.

Payloads are synthetic; the offsets they use were checked against three Finale ETF text exports
(see docs/DECISIONS.md). The field values below are those of one real system and page.
"""

from __future__ import annotations

import struct

import pytest

from finale_file_parser.enigma.document import (
    DetailsPool,
    EnigmaDocument,
    EntriesPool,
    OptionsPool,
    OthersPool,
    Pool,
    Record,
    TextsPool,
)
from finale_file_parser.enigma.layout import (
    _page_stack,
    _without_stale,
    auto_flow,
    folded_bars,
    measure_widths,
    multi_rests,
    read_layout,
    staff_gaps,
    staff_hidden,
    staff_sizes,
    system_ranges,
)
from finale_file_parser.enigma.mus_document import (
    _page_or_system_spec,
    _rows_others,
    _staff_gap,
)
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.ir import PageGeometry, SystemGeometry


def _words(*values: int, order: str = "<") -> bytes:
    return b"".join(struct.pack(f"{order}h" if v < 0 else f"{order}H", v) for v in values)


def _document(*others: Record, details: tuple[Record, ...] = ()) -> EnigmaDocument:
    empty: tuple[Record, ...] = ()
    return EnigmaDocument(
        version="test",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=OptionsPool(records=empty),
        others=OthersPool(records=others),
        details=DetailsPool(records=details),
        entries=EntriesPool(records=empty),
        texts=TextsPool(records=empty),
    )


def _rec(tag: str, cmper: int, **fields: object) -> Record:
    return Record(
        tag=tag,
        attrs={"cmper": str(cmper)},
        text="",
        fields={k: str(v) for k, v in fields.items()},
    )


def test_a_page_spec_is_height_width_first_system_then_margins_and_percent() -> None:
    # ^PS(1) 3367 2381 1 2 / ^PS(1) -186 217 30 -117 50 0
    payload = struct.pack("<II", 3367, 2381) + _words(1, 2) + _words(-186, 217, 30, -117, 50, 0)
    tag, fields = _spec("PS", payload, "little")
    assert tag == "pageSpec"
    assert fields == {
        "height": "3367",
        "width": "2381",
        "firstSystem": "1",
        "top": "-186",
        "left": "217",
        "bottom": "30",
        "right": "-117",
        "percent": "50",
    }


def test_a_big_endian_page_spec_reads_the_same() -> None:
    payload = (
        struct.pack(">II", 3367, 2381)
        + _words(1, 2, order=">")
        + _words(-186, 217, 30, -117, 50, 0, order=">")
    )
    _, fields = _spec("PS", payload, "big")
    assert (fields["height"], fields["top"], fields["percent"]) == ("3367", "-186", "50")


def test_a_short_page_spec_has_no_margins() -> None:
    payload = struct.pack("<II", 3367, 2381) + _words(1, 2)
    _, fields = _spec("PS", payload, "little")
    assert fields == {"height": "3367", "width": "2381", "firstSystem": "1"}


@pytest.mark.parametrize("size", [(0, 2381), (3367, 10), (3367, 10**9)])
def test_a_page_spec_with_an_implausible_paper_size_is_not_one(size: tuple[int, int]) -> None:
    payload = struct.pack("<II", *size) + _words(1, 2) + _words(0, 0, 0, 0, 100, 0)
    assert _page_or_system_spec("PS", payload, "little") is None


def test_a_system_spec_reads_margins_first_measure_stretch_and_percent() -> None:
    # ^SS(2) 0 0 0 -96 8 0 / ^SS(2) 15 0 10360 100 -340 1536
    payload = _words(0, 0, 0, -96, 8, 0) + _words(15, 0, 10360, 100, -340, 1536)
    tag, fields = _spec("SS", payload, "little")
    assert tag == "staffSystemSpec"
    assert fields == {
        "top": "0",
        "left": "0",
        "right": "0",
        "bottom": "-96",
        "firstMeasure": "8",
        "nextMeasure": "15",
        "horzPercent": "10360",
        "percent": "100",
        "above": "-340",
        "staffHeight": "96",
    }


def test_the_last_word_of_a_system_spec_is_the_staff_height_in_sixteenths() -> None:
    # NotePad's exports show 1312 -> 82, 1290 -> 81 EVPU staves; 0 means the nominal 96
    for word, height in ((1312, "82"), (1290, "81")):
        payload = _words(0, 0, 0, 0, 1, 0) + _words(5, 0, 10000, 100, 0, word)
        assert _spec("SS", payload, "little")[1]["staffHeight"] == height
    payload = _words(0, 0, 0, 0, 1, 0) + _words(5, 0, 10000, 100, 0, 0)
    assert "staffHeight" not in _spec("SS", payload, "little")[1]


def test_a_stretch_split_over_two_words_is_recombined() -> None:
    payload = _words(0, 0, 0, 0, 1, 0) + _words(5, 1, 0x2000, 75, 0, 0)
    _, fields = _spec("SS", payload, "little")
    assert fields["horzPercent"] == str((1 << 16) | 0x2000)


def test_a_one_incidence_system_spec_has_only_its_first_words() -> None:
    _, fields = _spec("SS", _words(-80, 0, 0, -193, 1, 0x4001), "little")
    assert fields["firstMeasure"] == "1"
    assert "nextMeasure" not in fields


def test_a_payload_shorter_than_one_incidence_is_not_a_spec() -> None:
    assert _page_or_system_spec("SS", bytes(10), "little") is None


def _spec(tag: str, payload: bytes, order: str) -> tuple[str, dict[str, object]]:
    result = _page_or_system_spec(tag, payload, order)  # type: ignore[arg-type]
    assert result is not None
    return result  # type: ignore[return-value]


def _iu(*tops: int) -> bytes:
    """An instrument list: per staff `[staff, 0, 0, 0, distance, -1]` plus a 12-byte tail."""
    out = b""
    for index, top in enumerate(tops, start=1):
        out += _words(index, 0, 0, 0, -top, -1) + _words(1, 0, 32767, 0xFFFF, 0x7FFF, 0)
    return out


def test_the_staff_gap_is_the_median_step_less_a_staff_height() -> None:
    # ^Iu(0) tops 0, 194, 436, 655, 880, 1158: steps 194 242 219 225 278, median 225
    assert _staff_gap(_iu(0, 194, 436, 655, 880, 1158), "little") == 225 - 96


def test_one_staff_has_no_gap() -> None:
    assert _staff_gap(_iu(0), "little") is None


def test_steps_no_taller_than_a_staff_give_no_gap() -> None:
    assert _staff_gap(_iu(0, 90), "little") is None


def test_an_instrument_list_gives_the_depth_of_every_staffs_top_line() -> None:
    rows = MusRows(
        others={
            ("Iu", n): MusRowRecord("Iu", n, payload=_iu(*tops), incidences=4)
            for n, tops in ((0, (0, 248)), (1, (0, 300)))
        }
    )
    records = _rows_others(rows, {})
    document = _document(
        *records,
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=2, horzPercent=10001, percent=100),
        _rec("measSpec", 1, width=300),
    )
    layout = read_layout(document)
    assert layout is not None
    assert layout.staff_tops == ((1, 0), (2, 248))
    assert layout.systems[0].staff_tops == ((1, 0), (2, 300))


def _full_document() -> EnigmaDocument:
    return _document(
        _rec(
            "pageSpec",
            1,
            height=3367,
            width=2381,
            firstSystem=1,
            top=-186,
            left=217,
            bottom=30,
            right=-117,
            percent=50,
        ),
        _rec(
            "pageSpec",
            2,
            height=3367,
            width=2381,
            firstSystem=3,
            top=-186,
            left=217,
            bottom=144,
            right=-144,
            percent=50,
        ),
        _rec(
            "staffSystemSpec",
            1,
            top=0,
            left=0,
            right=0,
            bottom=-96,
            firstMeasure=1,
            nextMeasure=3,
            horzPercent=10001,
            percent=100,
            above=-227,
        ),
        _rec(
            "staffSystemSpec",
            2,
            top=0,
            left=0,
            right=0,
            bottom=-96,
            firstMeasure=3,
            nextMeasure=5,
            horzPercent=5000,
            percent=100,
            above=-340,
        ),
        _rec(
            "staffSystemSpec",
            3,
            top=0,
            left=0,
            right=0,
            bottom=-96,
            firstMeasure=0,
            nextMeasure=0,
            horzPercent=10000,
            percent=100,
            above=-340,
        ),
        _rec("staffGap", 0, gap=129),
        _rec("measSpec", 1, width=600),
        _rec("measSpec", 2, width=640),
        _rec("measSpec", 3, width=600),
        _rec("measSpec", 4, width=600),
        Record(
            tag="pageCredit",
            attrs={"cmper": "0"},
            text="Title",
            fields={"x": "-48", "y": "185", "size": "22", "align": "center"},
        ),
    )


def test_a_layout_collects_page_systems_starts_gap_and_text() -> None:
    layout = read_layout(_full_document())
    assert layout is not None
    assert layout.page is not None
    assert (layout.page.height, layout.page.top, layout.page.right, layout.page.percent) == (
        3367,
        186,
        117,
        50,
    )
    assert [s.first_measure for s in layout.systems] == [1, 3, 0]
    assert layout.systems[1].stretch == 5000
    assert layout.systems[0].above == 227
    assert layout.system_starts == (1, 3, 5)
    assert layout.page_starts == (5,)  # page 2 starts with system 3, which begins at measure 5
    assert layout.staff_gap == 129
    assert [(t.text, t.x, t.y, t.align) for t in layout.page_text] == [
        ("Title", -48, 185, "center")
    ]


def test_a_document_without_layout_records_gives_none() -> None:
    assert read_layout(_document()) is None


def test_a_system_with_no_first_measure_starts_where_the_last_ended() -> None:
    layout = read_layout(
        _document(
            _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=4),
            _rec("staffSystemSpec", 2, firstMeasure=0, nextMeasure=0),
        )
    )
    assert layout is not None
    assert system_ranges(layout.systems) == [(1, 4), (4, None)]


def test_measure_widths_are_stored_space_times_the_systems_stretch() -> None:
    document = _full_document()
    widths = measure_widths(document, read_layout(document))
    # system 1 (m1-2) at 100 %, system 2 (m3-4) at 50 %; system 3 has no fixed end
    assert widths == {1: 600, 2: 640, 3: 300, 4: 300}


def test_a_stretched_system_whose_widths_overflow_the_text_area_gets_none() -> None:
    document = _document(
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=3, horzPercent=10001, percent=100),
        _rec("staffSystemSpec", 2, firstMeasure=3, nextMeasure=5, horzPercent=10001, percent=100),
        _rec("measSpec", 1, width=1500),
        _rec("measSpec", 2, width=1500),
        _rec("measSpec", 3, width=500),
        _rec("measSpec", 4, width=500),
    )
    assert measure_widths(document, read_layout(document)) == {3: 500, 4: 500}


def test_no_layout_means_no_widths() -> None:
    assert measure_widths(_document(_rec("measSpec", 1, width=600)), None) == {}


def _page_record(**extra: object) -> Record:
    return _rec("pageSpec", 1, height=3367, width=2381, firstSystem=1, percent=100, **extra)


def test_a_system_without_a_stored_end_stops_where_its_measures_fill_the_line() -> None:
    # text area 2381 - 144 - 144 = 2093; 500 per measure at 90 % stretch is 450: four measures
    # fill 86 %, five 108 %, and 92 % is the fill the layout aims at
    document = _document(
        _page_record(),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=0, horzPercent=9000, percent=100),
        _rec("staffSystemSpec", 2, firstMeasure=0, nextMeasure=0, horzPercent=10000, percent=100),
        *[_rec("measSpec", n, width=500) for n in range(1, 9)],
    )
    layout = read_layout(document)
    assert layout is not None
    assert layout.system_starts == (1, 5)
    ranges = system_ranges(layout.systems, {n: 500 for n in range(1, 9)}, layout.page)
    assert ranges == [(1, 5), (5, None)]  # the last system is not justified: no end to infer


def test_a_line_does_not_end_inside_a_rest_drawn_as_one() -> None:
    def starts(rest: int, after: int, *, stored: bool) -> tuple[int, ...]:
        systems = (
            _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=0, horzPercent=9000),
            _rec("staffSystemSpec", 2, firstMeasure=0, nextMeasure=0, horzPercent=10000),
        )
        layout = read_layout(
            _document(
                _page_record(),
                *(systems if stored else ()),
                _rec("multiMeasRest", rest, nextMeas=after, width=500),
                *[_rec("measSpec", n, width=500) for n in range(1, 9)],
            )
        )
        assert layout is not None
        return layout.system_starts

    assert starts(4, 7, stored=True) == (1, 7)  # four widths fill the line
    assert starts(4, 9, stored=True) == (1, 9)  # the piece ends with the rest
    assert starts(3, 7, stored=False) == (1, 7)


def _unplaced_pages(
    count: int, *, placed: int = 1, specs: int = 3, **system: int
) -> tuple[int, ...]:
    """Page starts of `count` one-bar systems on pages of 3367 with margins of 144, of which Finale
    had laid out the first `placed`; only the first page names its system."""
    bottom = system.pop("page_bottom", 144)
    margins = {"top": -144, "left": 144, "bottom": bottom, "right": -144}
    document = _document(
        _page_record(**margins),
        *(
            _rec("pageSpec", n, height=3367, width=2381, firstSystem=0, **margins)
            for n in range(2, specs + 1)
        ),
        _rec("staffGap", 0, stack=96),
        *(
            _rec(
                "staffSystemSpec",
                n,
                firstMeasure=n if n <= placed else 0,
                nextMeasure=n + 1,
                percent=100,
                **system,
            )
            for n in range(1, count + 1)
        ),
    )
    layout = read_layout(document)
    assert layout is not None
    return layout.page_starts


def test_an_unnamed_page_begins_at_the_first_system_not_laid_out() -> None:
    # there is room for 30 systems, but Finale had laid out a first page of five
    assert _unplaced_pages(20, placed=5, specs=2, top=-100) == (6,)


def test_an_unnamed_page_after_the_last_laid_out_system_does_not_exist() -> None:
    # 40 systems are more than fit, yet Finale has them all on the first page
    assert _unplaced_pages(40, placed=40, specs=2, top=-100) == ()


def test_pages_not_laid_out_take_as_many_systems_as_fit() -> None:
    # one staff; a system takes its top 100 (the lowest staff's own height is not counted) and the
    # page offers 3367 - 144 - 144 = 3079, so 30 fit
    assert _unplaced_pages(41, top=-100) == (2, 32)


def test_a_system_takes_its_top_and_its_bottom_margin() -> None:
    # 100 + 300 each: 7 systems fit in 3079
    assert _unplaced_pages(41, top=-100, bottom=-300) == (2, 9)


def test_a_negative_bottom_margin_gives_a_page_more_room() -> None:
    # 400 a system: 3367 - 144 + 288 = 3511 holds 8, with the margin taken away it would be 7
    assert _unplaced_pages(13, top=-100, bottom=-300, page_bottom=-288) == (2, 10)


def test_the_last_systems_stay_on_a_page_that_holds_their_stored_heights() -> None:
    # margins 10 and 300: 9 systems (2790) fit in 3079, 12 (3720) do not
    assert _unplaced_pages(10, top=-10, bottom=-300) == (2,)
    assert _unplaced_pages(13, top=-10, bottom=-300) == (2, 11)


def test_page_margins_come_from_the_second_page_when_there_is_one() -> None:
    document = _document(
        _page_record(top=-144, left=100, bottom=144, right=-144),
        _rec("pageSpec", 2, height=3367, width=2381, top=-144, left=227, bottom=144, right=-144),
    )
    layout = read_layout(document)
    assert layout is not None and layout.page is not None
    assert layout.page.left == 100
    assert layout.page.later_margins == (144, 227, 144, 144)


def test_a_page_spec_without_margins_gets_half_an_inch_each() -> None:
    document = _document(_page_record())
    layout = read_layout(document)
    assert layout is not None and layout.page is not None
    assert (layout.page.top, layout.page.left, layout.page.bottom, layout.page.right) == (144,) * 4


def test_a_3x_page_and_system_reduction_come_from_pp_and_sp() -> None:
    # the 3.x PS and SS hold no percent; a PP (page) and an SP (system) hold it in two words
    ps = struct.pack("<II", 3368, 2381) + _words(1, 0)
    ss = _words(-60, 100, 0, -200, 1, 0)
    percent = _words(62, 62, 0, 0, 0, 0x6000)
    rows = MusRows(
        others={
            ("PS", 1): MusRowRecord("PS", 1, payload=ps, incidences=1),
            ("SS", 1): MusRowRecord("SS", 1, payload=ss, incidences=1),
            ("PP", 1): MusRowRecord("PP", 1, payload=percent, incidences=1),
            ("SP", 1): MusRowRecord("SP", 1, payload=_words(75, 75, 0, 0, 0, 0x6000), incidences=1),
        }
    )
    records = {r.tag: r for r in _rows_others(rows, {})}
    assert records["pageSpec"].fields["percent"] == "62"
    assert records["staffSystemSpec"].fields["percent"] == "75"


def test_the_last_pages_reduction_scales_the_whole_score() -> None:
    document = _document(
        _page_record(top=-144, left=144, bottom=144, right=-144),
        _rec("pageSpec", 2, height=3367, width=2381, firstSystem=3, percent=44),
    )
    layout = read_layout(document)
    assert layout is not None and layout.page is not None
    assert layout.page.percent == 44


@pytest.mark.parametrize(
    ("top", "bottom", "right", "shown"),
    [
        (-408, 91, -261, 261),  # wider than half an inch: the right margin's value
        (-192, 144, -144, 144),  # no wider right margin: half an inch
        (-113, 147, -144, 113),  # within half an inch: as stored
        (-288, -288, -144, 288),  # a negative bottom keeps the stored top
    ],
)
def test_the_exported_top_margin_follows_the_right_margin(
    top: int, bottom: int, right: int, shown: int
) -> None:
    document = _document(_page_record(top=top, left=144, bottom=bottom, right=right))
    layout = read_layout(document)
    assert layout is not None and layout.page is not None
    assert layout.page.shown_top == shown


def test_a_system_with_no_stored_stretch_is_scaled_to_fill_the_line() -> None:
    document = _document(
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=4, percent=100),
        _rec("measSpec", 1, width=300),
        _rec("measSpec", 2, width=300),
        _rec("measSpec", 3, width=600),
    )
    # line 2093 less 180 for the clef and key: 1913 over 1200 stored, 1.594 times each
    assert measure_widths(document, read_layout(document)) == {1: 478, 2: 478, 3: 956}


def test_a_system_with_no_stretch_whose_widths_overflow_shrinks_them_by_one_factor() -> None:
    document = _document(
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=3, percent=100),
        _rec("measSpec", 1, width=1500),
        _rec("measSpec", 2, width=1500),
    )
    # line 2093, less 180 for the clef and key, less 3000 stored: 1913 / 3000 times each
    assert measure_widths(document, read_layout(document)) == {1: 957, 2: 957}


def test_a_3x_file_gets_the_pages_its_systems_need_from_the_staff_tops() -> None:
    # one page spec, a one-staff list whose staff sits 224 below the system's top, systems at 82 %
    # with a gap (`bottom`) of 200: each takes (224 + 200) * 0.82 = 347.7 of the 3080 * 1.01
    # offered, so eight fit and the ninth system starts page 2
    systems = [
        _rec("staffSystemSpec", n, firstMeasure=n, nextMeasure=n + 1, percent=100, bottom=-200)
        for n in range(1, 13)
    ]
    document = _document(
        _rec(
            "pageSpec",
            1,
            height=3368,
            width=2381,
            firstSystem=1,
            percent=82,
            poTop=-144,
            poLeft=144,
            poBottom=144,
            poRight=-68,
        ),
        _rec("staffGap", 0, stack=224, rows=1, staves=1),
        *systems,
    )
    layout = read_layout(document)
    assert layout is not None
    assert layout.page_starts == (9,)
    assert layout.staff_stack is None  # the 4.x stack is not this number


def test_a_3x_system_taller_than_the_page_leaves_the_pages_unknown() -> None:
    document = _document(
        _rec(
            "pageSpec",
            1,
            height=3368,
            width=2381,
            firstSystem=1,
            percent=100,
            poTop=-144,
            poLeft=144,
            poBottom=144,
            poRight=-68,
        ),
        _rec("staffGap", 0, stack=4000, rows=1, staves=1),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=2, percent=100, bottom=-200),
        _rec("staffSystemSpec", 2, firstMeasure=2, nextMeasure=3, percent=100, bottom=-200),
    )
    layout = read_layout(document)
    assert layout is not None
    assert layout.page_starts == ()


def test_a_3x_file_with_two_staves_gets_no_inferred_pages() -> None:
    systems = [
        _rec("staffSystemSpec", n, firstMeasure=n, nextMeasure=n + 1, percent=100, bottom=-200)
        for n in range(1, 13)
    ]
    page = _rec(
        "pageSpec",
        1,
        height=3368,
        width=2381,
        firstSystem=1,
        percent=100,
        poTop=-144,
        poLeft=144,
        poBottom=144,
        poRight=-68,
    )
    layout = read_layout(
        _document(page, _rec("staffGap", 0, stack=224, rows=1, staves=2), *systems)
    )
    assert layout is not None
    assert layout.page_starts == ()


def test_the_default_page_margins_are_row_16_and_the_mirror_flag_is_row_02() -> None:
    # list 65534: row 16 is [-top, left, bottom, -right]; word 4 of row 02 is 1 for mirrored pages
    ps = struct.pack("<II", 3368, 2381) + _words(1, 2) + _words(-288, 144, -288, -144, 100, 0)
    rows = MusRows(
        others={
            ("PS", 1): MusRowRecord("PS", 1, payload=ps, incidences=2),
            ("16", 65534): MusRowRecord(
                "16", 65534, payload=_words(-144, 227, -72, -144, 0, 1), incidences=1
            ),
            ("02", 65534): MusRowRecord(
                "02", 65534, payload=_words(-144, 98, 72, -173, 1, 0), incidences=1
            ),
        }
    )
    document = _document(*_rows_others(rows, {}))
    layout = read_layout(document)
    assert layout is not None and layout.page is not None
    # the page spec's own margins stay as read; the exported ones are the default page's
    assert (layout.page.top, layout.page.left) == (288, 144)
    assert layout.page.default_margins == (144, 227, 72, 144)
    assert layout.page.default_bottom_sign == -1
    assert layout.page.mirrored


def test_an_xi_row_is_a_multi_measure_rest_from_its_bar_to_the_one_before_nextmeas() -> None:
    # ^XI(6): width 360, then the first bar after the rest (14): bars 7 to 13 are folded into it
    payload = _words(360, 14, 0xFFF8, 1, 2, 9, 0x30, 0, 0, 0, 0, 0)
    rows = MusRows(others={("XI", 6): MusRowRecord("XI", 6, payload=payload, incidences=2)})
    records = [r for r in _rows_others(rows, {}) if r.tag == "multiMeasRest"]
    assert [(r.attrs["cmper"], r.fields["nextMeas"]) for r in records] == [("6", "14")]
    assert folded_bars(_document(*records)) == set(range(7, 14))


def test_a_multi_measure_rest_counts_its_bars_from_the_first_to_the_next() -> None:
    document = _document(
        _rec("multiMeasRest", 6, nextMeas=14),
        _rec("multiMeasRest", 20, nextMeas=21),  # one bar is no rest
        _rec("multiMeasRest", 30, nextMeas=32),
    )
    assert multi_rests(document) == {6: 8, 30: 2}


def test_bars_folded_into_a_multi_measure_rest_take_no_space_from_their_system() -> None:
    document = _document(
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=6, horzPercent=10001, percent=100),
        _rec("measSpec", 1, width=300),
        _rec("measSpec", 2, width=360),
        _rec("measSpec", 3, width=360),
        _rec("measSpec", 4, width=360),
        _rec("measSpec", 5, width=400),
        _rec("multiMeasRest", 2, nextMeas=5),
    )
    # without the fold the 1780 stored EVPU overflow nothing here, but bars 3 and 4 must not count
    assert measure_widths(document, read_layout(document)) == {1: 300, 2: 360, 5: 400}


def test_the_first_bar_of_a_multi_measure_rest_has_the_width_of_the_rest() -> None:
    document = _document(
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=6, horzPercent=10001, percent=100),
        *(_rec("measSpec", n, width=360) for n in range(1, 6)),
        _rec("multiMeasRest", 2, nextMeas=5, width=500),
    )
    assert measure_widths(document, read_layout(document)) == {1: 360, 2: 500, 5: 360}


def test_the_last_system_runs_to_the_last_measure_and_fills_the_line() -> None:
    document = _document(
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=0, percent=100),
        _rec("measSpec", 1, width=300),
        _rec("measSpec", 2, width=300),
        _rec("measSpec", 3, width=600),
    )
    assert measure_widths(document, read_layout(document)) == {1: 478, 2: 478, 3: 956}


def _auto_document(*, with_system: bool) -> EnigmaDocument:
    # text area 2381 - 216 - 144 = 2021 (3.x `PO` margins), 600 EVPU a measure
    page = _rec(
        "pageSpec", 1, height=3367, width=2381, firstSystem=1, poTop=-144, poLeft=216,
        poBottom=144, poRight=-144,
    )  # fmt: skip
    systems = (
        [
            _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=0, left=144, percent=100),
            *[_rec("staffSystemSpec", n, firstMeasure=0, nextMeasure=0) for n in range(2, 6)],
        ]
        if with_system
        else []
    )
    return _document(
        page,
        _rec("staffGap", 0, stack=96, rows=1, staves=1),
        *systems,
        *[_rec("measSpec", n, width=600) for n in range(1, 21)],
    )


def test_systems_the_file_leaves_to_finale_are_filled_with_measures() -> None:
    # piece 5373: a first system of one stored spec holds 2 measures (320 + 144 + 1200 = 1664 of
    # 1877; a third needs 2264), the later ones 3 (140 + 1800 of 2021; a fourth needs 2540)
    layout = read_layout(_auto_document(with_system=True))
    assert layout is not None
    assert layout.system_starts == (1, 3, 6, 9, 12, 15, 18)
    assert layout.flow[0] == (1, 3)
    assert layout.flow[-1] == (18, None)


def test_a_file_with_no_system_specs_is_flowed_too() -> None:
    layout = read_layout(_auto_document(with_system=False))
    assert layout is not None
    assert layout.system_starts == (1, 3, 6, 9, 12, 15, 18)


def test_a_system_taller_than_the_page_takes_a_page_of_its_own_in_a_flowed_file() -> None:
    # 10 staves: the stack of 2240 and the system's own 200 leave room for one system a page
    document = _auto_document(with_system=True)
    gap = _rec("staffGap", 0, stack=2240, rows=1, staves=10)
    others = [r for r in document.others.records if r.tag != "staffGap"]
    layout = read_layout(_document(*others, gap))
    assert layout is not None
    assert layout.page_starts == (3, 6, 9, 12, 15, 18)


def test_a_stored_staff_height_that_is_no_height_is_the_nominal_one() -> None:
    document = _document(
        _page_record(),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=5, staffHeight=2),
        _rec("staffSystemSpec", 2, firstMeasure=5, nextMeasure=9, staffHeight=82),
    )
    layout = read_layout(document)
    assert layout is not None
    assert [s.staff_height for s in layout.systems] == [96, 82]


def test_single_stale_system_is_reflowed() -> None:
    stale = SystemGeometry(
        stack=None,
        first_measure=1,
        next_measure=2,
        stretch=32000,
        top=0,
        left=0,
        right=0,
        bottom=200,
        above=0,
        percent=100,
        staff_height=96,
    )
    page = PageGeometry(
        height=3368, width=2381, top=144, left=144, bottom=144, right=144, percent=100
    )
    spaces = dict.fromkeys(range(1, 10), 600)
    systems = _without_stale((stale,), spaces)
    flow = auto_flow(systems, spaces, page)
    assert flow is not None
    assert flow[0] == (1, 3)
    assert _without_stale((stale,), {1: 600}) == (stale,)


def test_a_3x_file_with_listed_systems_is_page_fitted_for_any_staff_count() -> None:
    gaps = [_rec("staffGap", 0, stack=500, rows=1, staves=3)]
    page = PageGeometry(
        height=3368, width=2381, top=144, left=144, bottom=144, right=144, percent=100
    )
    assert _page_stack(gaps, page) is None
    assert _page_stack(gaps, page, listed=True) == 500


def test_a_staff_size_is_that_in_the_system_times_the_systems_own() -> None:
    def system(n: int, percent: int) -> Record:
        return _rec("staffSystemSpec", n, firstMeasure=n * 4 - 3, nextMeasure=0, percent=percent)

    small = tuple(
        Record(
            tag="staffSize",
            attrs={"cmper1": str(n), "cmper2": "7"},
            text="",
            fields={"percent": "75"},
        )
        for n in (1, 2)
    )
    document = _document(
        _page_record(),
        system(1, 100),
        system(2, 100),
        system(3, 80),
        system(4, 100),
        details=small,
    )
    found = staff_sizes(document, read_layout(document), [7, 8])
    assert found == {7: ((1, 75), (9, 80), (13, 100)), 8: ((9, 80), (13, 100))}


def test_staves_of_one_size_have_none() -> None:
    document = _document(
        _page_record(), _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=0, percent=85)
    )
    assert staff_sizes(document, read_layout(document), [1]) == {}


def _system(number: int, **fields: object) -> Record:
    first = number * 4 - 3
    return _rec("staffSystemSpec", number, firstMeasure=first, nextMeasure=first + 4, **fields)


def _reduced(staff: int, system: int, percent: int) -> Record:
    attrs = {"cmper1": str(system), "cmper2": str(staff)}
    return Record(tag="staffSize", attrs=attrs, text="", fields={"percent": str(percent)})


def test_a_system_with_a_list_of_its_own_hides_the_other_staves() -> None:
    document = _document(
        _page_record(),
        *(_system(n) for n in (1, 2, 3)),
        _rec("staffGap", 0, stack=560, tops="1:0,2:240,3:464"),
        _rec("systemStaves", 2, stack=336, tops="1:0,3:240"),
    )
    layout = read_layout(document)
    assert staff_hidden(document, layout, [1, 2, 3]) == {2: ((5, True), (9, False))}
    assert staff_gaps(document, layout, [1, 2, 3]) == {
        2: ((1, 144), (9, 144)),
        3: ((1, 128), (5, 144), (9, 128)),
    }


def test_a_view_hides_the_staves_it_does_not_list() -> None:
    document = _document(
        _page_record(),
        _system(1),
        _rec("staffGap", 0, stack=560, tops="1:0,2:240,3:464", viewTops="1:0,3:220"),
        details=(_reduced(1, 1, 75),),
    )
    layout = read_layout(document)
    assert staff_hidden(document, layout, [1, 2, 3]) == {2: ((1, True),)}
    # Staff 1 is 72 EVPU high; staff 2 stands where the score's own list has it.
    gaps = staff_gaps(document, layout, [1, 2, 3])
    assert gaps == {2: ((1, 168),), 3: ((1, 148),)}


def test_systems_lists_come_before_the_views() -> None:
    document = _document(
        _page_record(),
        _system(1),
        _rec("staffGap", 0, stack=336, tops="1:0,2:240", viewTops="1:0"),
        _rec("systemStaves", 1, stack=336, tops="1:0,2:240"),
        details=(_reduced(2, 1, 80),),
    )
    layout = read_layout(document)
    assert layout is not None
    assert layout.view_tops == ()
    assert layout.systems[0].last_percent == 80
    assert staff_hidden(document, layout, [1, 2]) == {}


def test_every_page_has_the_margins_of_its_own_number() -> None:
    def spec(number: int, top: int, bottom: int = 68) -> Record:
        return _rec(
            "pageSpec", number, height=3368, width=2381, firstSystem=0, percent=90,
            top=top, left=204, bottom=bottom, right=-204,
        )  # fmt: skip

    layout = read_layout(_document(spec(0, -204), spec(1, -351), spec(2, -204, -288)))
    assert layout is not None and layout.page is not None
    assert layout.page.own_margins == ((1, (351, 204, 68, 204)), (2, (204, 204, -288, 204)))


def test_the_margins_of_a_3x_page_are_those_of_its_po() -> None:
    record = _rec(
        "pageSpec", 1, height=3368, width=2381, firstSystem=1,
        poTop=-144, poLeft=216, poBottom=144, poRight=-144,
    )  # fmt: skip
    layout = read_layout(_document(record))
    assert layout is not None and layout.page is not None
    assert layout.page.own_margins == ((1, (144, 216, 144, 144)),)
