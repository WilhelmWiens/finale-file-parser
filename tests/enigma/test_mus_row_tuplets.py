"""`TP` details of a 3.x / 2000-2006 file become `tupletDef` records (synthetic records)."""

from __future__ import annotations

import struct

from finale_file_parser.enigma.mus_document import _rows_tuplets
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.tuplet import read_tuplet


def _tp(num: int, dur: int, ref_num: int, ref_dur: int) -> bytes:
    return struct.pack("<4H", num, dur, ref_num, ref_dur) + bytes(22)


def test_a_triplet_row_is_read_as_3_in_the_time_of_2() -> None:
    rows = MusRows(details={("TP", 0, 55): MusRowRecord("TP", 0, 55, _tp(3, 512, 2, 512), 3)})
    (record,) = _rows_tuplets(rows)
    assert record.tag == "tupletDef"
    assert record.attrs["entnum"] == "55"
    tuplet = read_tuplet(record)
    assert (tuplet.symbolic_number, tuplet.reference_number) == (3, 2)
    assert tuplet.span == 1536


def test_a_5_in_4_row_and_a_big_endian_row_and_a_long_entry_key() -> None:
    payload = struct.pack(">4H", 5, 256, 4, 256) + bytes(22)
    rows = MusRows(details={("TP", 1, 2): MusRowRecord("TP", 1, 2, payload, 3)}, byte_order="big")
    (record,) = _rows_tuplets(rows)
    assert record.attrs["entnum"] == str((1 << 16) | 2)
    assert str(read_tuplet(record).ratio) == "4/5"


def test_other_details_and_short_payloads_are_ignored() -> None:
    rows = MusRows(
        details={
            ("IM", 0, 1): MusRowRecord("IM", 0, 1, _tp(3, 512, 2, 512), 3),
            ("TP", 0, 2): MusRowRecord("TP", 0, 2, b"\x03\x00", 1),
        }
    )
    assert _rows_tuplets(rows) == []
