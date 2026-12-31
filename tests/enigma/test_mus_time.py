"""The printed time signature and the measure numbers as the row reader takes them from `.mus`."""

from __future__ import annotations

import struct

from finale_file_parser.enigma import mus_document as reader
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows


def _others(tag: str, cmper: int, *words: int) -> MusRowRecord:
    return MusRowRecord(tag, cmper, payload=struct.pack(f"<{len(words)}H", *words))


def _rows(*records: MusRowRecord) -> MusRows:
    return MusRows(others={(r.tag, r.cmper): r for r in records}, details={})


def _time(measure: MusRowRecord, *more: MusRowRecord) -> dict[str, str]:
    return reader._displayed_time(_rows(measure, *more), measure.cmper, measure.payload)


def test_a_measure_s_own_displayed_signature_needs_its_flag() -> None:
    """1/4 printed 4/4: words 6 and 7 count only with 0x04 of word 8."""
    shown = _time(_others("MS", 1, 300, 0, 1, 1024, 6, 16, 4, 1024, 0xF4))
    assert shown == {"useDisplayTimesig": "", "dispBeats": "4", "dispDivbeat": "1024"}
    assert _time(_others("MS", 1, 300, 0, 1, 1024, 6, 16, 4, 1024, 0xF0)) == {}
    assert "abbrvTime" in _time(_others("MS", 1, 300, 0, 1, 1024, 6, 16, 4, 1024, 0xF6))


def test_a_3x_measure_takes_its_displayed_signature_from_ms() -> None:
    shown = _time(_others("MS", 1, 300, 0, 1, 512, 6, 16), _others("ms", 1, 0, 0, 2, 1536, 2, 0))
    assert shown["dispBeats"] == "2" and shown["dispDivbeat"] == "1536" and "abbrvTime" in shown


def test_a_hidden_change_of_time_is_marked() -> None:
    assert _time(_others("MS", 1, 300, 0, 3, 1024, 0x16, 16)) == {"hideTime": ""}


def test_a_displayed_composite_signature_is_read_from_tu_and_tl() -> None:
    shown = _time(
        _others("MS", 1, 300, 0, 2, 1024, 6, 16, 2, 3, 0x3F4),
        _others("TU", 2, 2, 0, 1, 4, 0, 1),
        _others("TL", 3, 1024, 1, 1024, 1, 0, 0),
    )
    assert shown["dispBeats"] == "6"
    assert shown["dispCompositeGroups"] == "2:1024+4:1024"


def test_an_unusable_displayed_signature_is_ignored() -> None:
    assert _time(_others("MS", 1, 300, 0, 1, 1024, 6, 16, 4, 1000, 0xF4)) == {}
    assert _time(_others("MS", 1, 300, 0, 1, 1024, 6, 16, 2, 2, 0x3F4)) == {}


def test_option_19_abbreviates_4_4_and_2_2_separately() -> None:
    option = _others("19", 65534, 0, 0, 1, 0, 0, 0)
    (record,) = reader._time_options(_rows(option))
    assert set(record.fields) == {"abbrvCommonTime"}


def test_a_numbering_region_counts_from_its_word_plus_one() -> None:
    words = [0] * 42
    words[3], words[4], words[8] = 2, 1000, 0
    words[41] = 0x8080
    (record,) = [
        r for r in reader._rows_others(_rows(_others("MN", 1, *words)), {}) if r.tag != "pageSpec"
    ]
    assert dict(record.fields) == {"first": "2", "end": "1000", "number": "1"}
