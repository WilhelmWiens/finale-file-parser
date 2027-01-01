"""Instruments of a row-based `.mus`: `PL`, `OC`, `MP`, `oc`, `CP` rows to parts and voices."""

from __future__ import annotations

import struct

from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.mus_document import _rows_program_changes
from finale_file_parser.enigma.mus_playback import instrument_records
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows


def _others(tag: str, cmper: int, *words: int) -> MusRowRecord:
    return MusRowRecord(tag, cmper, payload=struct.pack(f"<{len(words)}H", *words))


def _name(cmper: int, name: bytes) -> MusRowRecord:
    return MusRowRecord("oc", cmper, payload=name + b"\0")


def _records(*rows: MusRowRecord, one_word: bool = False) -> tuple[Record, ...]:
    found = MusRows(others={(r.tag, r.cmper): r for r in rows}, details={})
    return tuple(
        instrument_records(found, one_word_programs=one_word, decode=lambda raw: raw.decode())
    )


def _instrument(*rows: MusRowRecord, one_word: bool = False) -> dict[str, object]:
    (record,) = [r for r in _records(*rows, one_word=one_word) if r.tag == "playInstrument"]
    return dict(record.fields)


STAFF = _others("PL", 3, 4, 4, 4, 4, 0, 0)


def test_a_layer_names_its_instrument_from_zero() -> None:
    staff, *_ = _records(_others("PL", 3, 4, 6, 4, 4, 0, 0))
    assert staff.attrs == {"cmper": "3"}
    assert dict(staff.fields) == {"layer1": "5", "layer2": "7", "layer3": "5", "layer4": "5"}


def test_2006_keeps_the_layers_in_the_slots_after_the_second() -> None:
    words = [0] * 24
    words[8], words[12], words[16], words[20] = 4, 5, 6, 7
    staff, *_ = _records(_others("PL", 3, *words))
    assert list(staff.fields.values()) == ["5", "6", "7", "8"]


def test_the_program_is_the_channels_own_with_the_top_bit() -> None:
    rows = (STAFF, _name(5, b"Alpha"), _others("MP", 0, 1, 0, 2, 0, 60, 0))
    assert _instrument(_others("OC", 5, 0x8002, 9), *rows) == {
        "channel": "2",
        "program": "60",
        "name": "Alpha",
    }
    assert _instrument(_others("OC", 5, 2, 9), *rows)["program"] == "9"


def test_a_channel_past_a_cut_list_has_program_0() -> None:
    assert _instrument(STAFF, _others("OC", 5, 0x8007, 9), _others("MP", 0, 1, 0))["program"] == "0"


def test_finale_3_5_lists_one_word_a_channel() -> None:
    rows = (STAFF, _others("OC", 5, 0x8002, 0), _others("MP", 0, 1, 2, 3, 4, 5, 6))
    assert _instrument(*rows, one_word=True)["program"] == "3"
    assert _instrument(*rows)["program"] == "5"


def test_a_bank_counts_only_where_the_program_word_says_so() -> None:
    rows = (STAFF, _others("OC", 5, 0x8000, 0))
    assert _instrument(*rows, _others("MP", 0, 0x0120, 0x0400))["bank"] == str(0x0400)
    assert "bank" not in _instrument(*rows, _others("MP", 0, 0x0020, 0x0400))


def test_volume_and_pan_belong_to_the_channel() -> None:
    rows = (STAFF, _others("OC", 5, 2, 9))
    fields = _instrument(*rows, _others("CP", 2, 101, 33, 32, 17, 0, 16))
    assert (fields["volume"], fields["pan"]) == ("101", "32")
    assert "volume" not in _instrument(*rows, _others("CP", 1, 101, 33, 32, 17, 0, 16))


def _changes(*events: tuple[int, tuple[int, ...]]) -> list[tuple[str, str, str]]:
    details = {
        ("ME", 1, measure): MusRowRecord(
            "ME", 1, measure, payload=struct.pack(f"<{len(words)}H", *words)
        )
        for measure, words in events
    }
    return [
        (r.attrs["cmper2"], str(r.fields["position"]), str(r.fields["program"]))
        for r in _rows_program_changes(MusRows(others={}, details=details))
    ]


def test_the_midi_tool_changes_the_sound_inside_the_piece() -> None:
    volume = (0, 0, 0xB0, 7, 90)
    assert _changes((9, (*volume, 2560, 0, 0xC0, 49, 0))) == [("9", "2560", "49")]
    assert _changes((9, volume)) == []


def test_the_program_of_measure_1_and_a_repeated_one_change_nothing() -> None:
    same = (0, 0, 0xC0, 5, 0)
    assert _changes((3, same), (2, same), (1, same)) == []
    assert _changes((1, same), (2, (0, 0, 0xC0, 6, 0))) == [("2", "0", "6")]
