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
from finale_file_parser.enigma.layout import measure_widths, read_layout, system_ranges
from finale_file_parser.enigma.mus_document import _page_or_system_spec, _staff_gap


def _words(*values: int, order: str = "<") -> bytes:
    return b"".join(struct.pack(f"{order}h" if v < 0 else f"{order}H", v) for v in values)


def _document(*others: Record) -> EnigmaDocument:
    empty: tuple[Record, ...] = ()
    return EnigmaDocument(
        version="test",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=OptionsPool(records=empty),
        others=OthersPool(records=others),
        details=DetailsPool(records=empty),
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
    }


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
            horzPercent=10000,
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


def test_a_system_whose_widths_overflow_the_text_area_gets_none() -> None:
    document = _document(
        _rec(
            "pageSpec", 1, height=3367, width=2381, firstSystem=1, left=144, right=144, percent=100
        ),
        _rec("staffSystemSpec", 1, firstMeasure=1, nextMeasure=3, horzPercent=10000, percent=100),
        _rec("staffSystemSpec", 2, firstMeasure=3, nextMeasure=5, horzPercent=10000, percent=100),
        _rec("measSpec", 1, width=1500),
        _rec("measSpec", 2, width=1500),
        _rec("measSpec", 3, width=500),
        _rec("measSpec", 4, width=500),
    )
    assert measure_widths(document, read_layout(document)) == {3: 500, 4: 500}


def test_no_layout_means_no_widths() -> None:
    assert measure_widths(_document(_rec("measSpec", 1, width=600)), None) == {}
