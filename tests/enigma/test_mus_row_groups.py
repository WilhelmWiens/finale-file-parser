"""Which `NG` records of a 2001-2005 file are written as groups (synthetic records)."""

from __future__ import annotations

import struct

from finale_file_parser.enigma.mus_document import _rows_groups
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows

_BARLINE = 0x0400
_HIDDEN = 0x8000


def _ng(
    start: int, end: int, kind: int, flags: int = _BARLINE | 0x40, alone: int = 0, name: int = 0
) -> bytes:
    """An `NG` payload: staves, name block, bracket type at +10, the word at +18, flags at +20."""
    words = [start, end, name, 0, 0, kind, 0, 0, 0, alone, flags, 0]
    return struct.pack("<12H", *words)


def _rows(*records: tuple[int, bytes]) -> MusRows:
    details = {
        ("NG", 0, number): MusRowRecord(tag="NG", cmper=0, cmper2=number, payload=payload)
        for number, payload in records
    }
    return MusRows(details=details)


def _spans(rows: MusRows) -> list[tuple[str, str, str]]:
    found = []
    for record in _rows_groups(rows):
        bracket = record.fields["bracket"]
        found.append(
            (
                str(record.fields["startInst"]),
                str(record.fields["endInst"]),
                getattr(bracket, "fields", {})["id"],
            )
        )
    return found


def test_multi_staff_groups_are_all_written_including_square_and_line() -> None:
    rows = _rows((1, _ng(1, 4, 6)), (2, _ng(1, 2, 8)), (3, _ng(3, 4, 1)))
    assert _spans(rows) == [("1", "4", "6"), ("1", "2", "8"), ("3", "4", "1")]


def test_a_one_staff_group_needs_a_bracket_or_line_and_the_word_at_18() -> None:
    rows = _rows(
        (1, _ng(2, 2, 2, alone=1)),
        (2, _ng(3, 3, 2, alone=0)),
        (3, _ng(4, 4, 8, alone=1)),
        (4, _ng(5, 5, 1, alone=1)),
    )
    assert _spans(rows) == [("2", "2", "2"), ("5", "5", "1")]


def test_a_repeated_one_staff_bracket_is_written_once() -> None:
    rows = _rows((1, _ng(1, 1, 2, alone=1)), (3, _ng(1, 1, 2, alone=1)))
    assert _spans(rows) == [("1", "1", "2")]


def test_a_group_with_no_symbol_is_a_barline_group_and_needs_the_barline_bit() -> None:
    rows = _rows((1, _ng(1, 2, 0, flags=_BARLINE)), (2, _ng(3, 4, 0, flags=0x40)))
    assert _spans(rows) == [("1", "2", "0")]


def test_the_hide_name_pair_next_to_a_hide_name_record_is_stale() -> None:
    rows = _rows(
        (1, _ng(1, 3, 0, flags=_HIDDEN | _BARLINE)),
        (2, _ng(1, 3, 0, flags=_HIDDEN)),
        (3, _ng(4, 5, 0, flags=_HIDDEN | _BARLINE)),
    )
    assert _spans(rows) == [("4", "5", "0")]


def test_a_hidden_name_is_marked_not_dropped() -> None:
    (record,) = _rows_groups(_rows((1, _ng(1, 2, 6, flags=_HIDDEN | _BARLINE, name=5))))
    assert record.fields["nameHidden"] == "true"
    assert record.fields["fullID"] == "5"


def test_unknown_bracket_ids_and_other_parts_are_ignored() -> None:
    rows = _rows((1, _ng(1, 2, 5)))
    rows.details[("NG", 3, 1)] = MusRowRecord(tag="NG", cmper=3, cmper2=1, payload=_ng(1, 2, 6))
    assert _spans(rows) == []


def test_staves_come_in_the_order_of_their_vertical_offsets() -> None:
    from finale_file_parser.enigma.mus_document import _rows_others

    def slot(staff: int, offset: int) -> bytes:
        return struct.pack("<HHHHi", staff, 0, 0, 0, offset) + bytes(12)

    payload = slot(18, -260) + slot(12, 0)
    rows = MusRows(others={("Iu", 0): MusRowRecord(tag="Iu", cmper=0, payload=payload)})
    used = [r for r in _rows_others(rows, {}) if r.tag == "instUsed"]
    ranked = sorted(used, key=lambda r: int(r.attrs["inci"]))
    assert [r.fields["inst"] for r in ranked] == ["12", "18"]


def test_the_view_names_the_list_it_shows() -> None:
    from finale_file_parser.enigma.mus_document import _rows_others

    def rows(view: int) -> MusRows:
        def slot(staff: int, offset: int) -> bytes:
            return struct.pack("<HHHHi", staff, 0, 0, 0, offset) + bytes(12)

        payloads = {
            ("Iu", 0): slot(1, 0) + slot(5, -1680),
            ("Iu", 65528): slot(1, 0) + slot(5, -220),
            ("23", 65534): struct.pack("<6H", 60, 0, 0, 0, view, 0),
        }
        return MusRows(
            others={
                key: MusRowRecord(tag=key[0], cmper=key[1], payload=payload)
                for key, payload in payloads.items()
            }
        )

    def shown(view: int) -> object:
        gap = next(r for r in _rows_others(rows(view), {}) if r.tag == "staffGap")
        return gap.fields.get("viewTops")

    assert shown(0) is None
    assert shown(65528) == "1:0,5:220"
