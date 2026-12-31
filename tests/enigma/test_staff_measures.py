"""The key and the time signature a staff has for itself (`FL` rows, `floats` records)."""

from __future__ import annotations

import struct

import pytest

from finale_file_parser import build_score, parse_enigma
from finale_file_parser.enigma.mus_payload import ByteOrder
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.staff_measures import floating_records

OWN_KEY, OWN_TIME = 0x8000, 0x4000


def _rows(flags: int, switches: int, order: ByteOrder = "little") -> MusRows:
    def pack(*words: int) -> bytes:
        return struct.pack(f"{'<' if order == 'little' else '>'}{len(words)}H", *words)

    own = MusRowRecord("FL", 2, 5, pack(0x00FE, 3, 1024, 0, flags))
    staff = MusRowRecord("IS", 2, payload=pack(*[0] * 11, switches, *[0] * 6))
    return MusRows({("IS", 2): staff}, {("FL", 2, 5): own}, order)


@pytest.mark.parametrize("order", ["little", "big"])
def test_an_fl_row_gives_the_key_and_time_its_flags_name(order: ByteOrder) -> None:
    (record,) = floating_records(_rows(0x0C00, OWN_KEY | OWN_TIME, order))
    assert record.attrs == {"cmper1": "2", "cmper2": "5"}
    assert record.fields["keySig"].fields == {"key": "254"}  # type: ignore[union-attr]
    assert (record.fields["beats"], record.fields["divbeat"]) == ("3", "1024")
    (record,) = floating_records(_rows(0x0800, OWN_KEY | OWN_TIME, order))
    assert "hasKey" in record.fields and "hasTime" not in record.fields


def test_an_fl_row_counts_only_where_the_staff_allows_it() -> None:
    assert floating_records(_rows(0x0C00, 0x0400)) == []
    (record,) = floating_records(_rows(0x0C00, OWN_TIME))
    assert "hasKey" not in record.fields and "hasTime" in record.fields


def _score(floats: str) -> bytes:
    holds = "".join(
        f'<gfhold cmper1="{staff}" cmper2="{measure}"><clefID>0</clefID>'
        f"<frame1>{staff * 10 + measure}</frame1></gfhold>"
        for staff in (1, 2)
        for measure in (1, 2)
    )
    frames = "".join(
        f'<frameSpec cmper="{staff * 10 + measure}"><startEntry>{staff * 10 + measure}</startEntry>'
        f"<endEntry>{staff * 10 + measure}</endEntry></frameSpec>"
        for staff in (1, 2)
        for measure in (1, 2)
    )
    order = [11, 12, 21, 22]
    entries = "".join(
        f'<entry entnum="{number}" prev="{before}" next="{after}"><dura>4096</dura>'
        "<numNotes>1</numNotes><isValid/><isNote/>"
        '<note id="1"><harmLev>0</harmLev><harmAlt>0</harmAlt></note></entry>'
        for before, number, after in zip([0, *order], order, [*order[1:], 0], strict=False)
    )
    measures = "".join(
        f'<measSpec cmper="{measure}"><keySig><key>2</key></keySig><beats>4</beats>'
        "<divbeat>1024</divbeat></measSpec>"
        for measure in (1, 2)
    )
    return (
        '<?xml version="1.0"?><finale version="27.0"><header/><mappings/><options/>'
        f"<others>{frames}{measures}</others><details>{holds}{floats}</details>"
        f"<entries>{entries}</entries><texts/></finale>"
    ).encode()


def test_the_staff_s_own_key_and_time_hold_for_its_measure_only() -> None:
    score = build_score(
        parse_enigma(
            _score(
                '<floats cmper1="2" cmper2="1"><hasKey/><keySig><key>255</key></keySig>'
                "<hasTime/><beats>2</beats><divbeat>2048</divbeat></floats>"
            )
        )
    )
    upper, lower = score.parts
    assert [m.key_fifths for m in upper.measures] == [2, None]
    assert [m.key_fifths for m in lower.measures] == [-1, 2]
    assert [m.voices[0].events[0].pitches[0].step for m in lower.measures] == ["F", "D"]
    assert [(m.time.beats, m.time.beat_type) for m in lower.measures if m.time] == [(2, 2), (4, 4)]
    assert [m.time is not None for m in upper.measures] == [True, False]


def test_an_own_key_without_a_signature_is_c_major() -> None:
    score = build_score(parse_enigma(_score('<floats cmper1="2" cmper2="1"><hasKey/></floats>')))
    assert score.parts[1].measures[0].key_fifths == 0
