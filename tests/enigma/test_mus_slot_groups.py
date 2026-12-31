"""Staff groups kept in the instrument list of a 2001-2005 file that has no `NG` records."""

from __future__ import annotations

import struct

from finale_file_parser.enigma.mus_document import _rows_slot_groups
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows


def _rows(slots: list[tuple[int, int]], groups: dict[int, int]) -> MusRows:
    iu = b"".join(struct.pack("<HHHHi", staff, group, 0, 0, -80) for staff, group in slots)
    others = {("IU", 0): MusRowRecord(tag="IU", cmper=0, payload=iu, incidences=len(slots))}
    for number, kind in groups.items():
        payload = struct.pack("<HhHHHH", kind, -20, 0, 0, 0, 0)
        others[("GS", number)] = MusRowRecord(tag="GS", cmper=number, payload=payload)
    return MusRows(others=others)


def test_neighbouring_slots_with_one_group_number_form_a_group() -> None:
    found = _rows_slot_groups(_rows([(1, 0), (10, 4), (7, 4), (2, 0)], {4: 3}))
    assert [(r.fields["startInst"], r.fields["endInst"]) for r in found] == [("10", "7")]
    bracket = found[0].fields["bracket"]
    assert getattr(bracket, "fields", {})["id"] == "3"


def test_a_group_number_without_a_gs_record_draws_nothing() -> None:
    assert _rows_slot_groups(_rows([(1, 10), (2, 0)], {})) == []


def test_barline_joins_every_group_but_a_two_staff_plain_bracket() -> None:
    rows = _rows([(1, 3), (2, 3), (3, 5), (4, 5), (5, 5), (6, 7)], {3: 2, 5: 2, 7: 2})
    barlines = ["groupBarlineStyle" in r.fields for r in _rows_slot_groups(rows)]
    assert barlines == [False, True, True]
