"""Lyric records of the row-based files: several slots of one verse on a note, line ends."""

from __future__ import annotations

import struct
from dataclasses import replace
from fractions import Fraction

from finale_file_parser.enigma.lyrics import Lyric, LyricKind, Syllabic, _on_lines
from finale_file_parser.enigma.mus_document import _decode_lyric, _lyric_heights, _lyric_slots
from finale_file_parser.enigma.to_ir import (
    _distinct_lyric_numbers,
    _second_lines,
    _with_lyric_heights,
)
from finale_file_parser.ir import Event, Measure, Part, Voice
from finale_file_parser.ir import Lyric as IrLyric


def _payload(*slots: tuple[int, int, int, int, int]) -> bytes:
    return b"".join(struct.pack("<HHhhh", *slot) for slot in slots)


def _lyric(number: int, text: str, kind: LyricKind = LyricKind.VERSE, **more: object) -> Lyric:
    base = Lyric(kind=kind, number=number, text=text, syllabic=Syllabic.SINGLE, extend=False)
    return replace(base, **more)  # type: ignore[arg-type]


def test_a_slot_stored_twice_is_one_syllable_with_the_later_values() -> None:
    twice = _payload((1, 6, 0, 0, 66), (1, 6, 0, 0, 0))
    assert _lyric_slots(twice, "little") == {(1, 6): (0, 0, 0)}


def test_two_syllables_of_one_verse_are_both_kept() -> None:
    payload = _payload((1, 1, -90, 0, 0), (1, 2, 0, -58, 40))
    assert _lyric_slots(payload, "little") == {(1, 1): (-90, 0, 0), (1, 2): (0, -58, 40)}


def test_the_length_of_a_line_is_signed() -> None:
    assert _lyric_slots(_payload((1, 1, 0, 0, -3)), "little") == {(1, 1): (0, 0, -3)}


def test_syllables_side_by_side_are_one_text() -> None:
    items = [
        _lyric(1, "lo", offset=(0, 0), syllabic=Syllabic.END),
        _lyric(1, "4.", offset=(-170, -4)),
        _lyric(1, "Hal", offset=(-87, 0), syllabic=Syllabic.BEGIN),
    ]
    (joined,) = _on_lines(items)
    assert (joined.text, joined.syllabic) == ("4.\xa0Hal\xa0lo", Syllabic.SINGLE)


def test_blank_and_covered_syllables_do_not_count() -> None:
    assert [i.text for i in _on_lines([_lyric(1, "\xa0"), _lyric(1, "la")])] == ["la"]
    assert [i.text for i in _on_lines([_lyric(1, "la"), _lyric(1, "\xa0")])] == ["la"]
    assert [i.text for i in _on_lines([_lyric(1, "lo"), _lyric(1, "la")])] == ["la"]


def test_a_syllable_a_line_further_down_is_a_line_below_all_verses() -> None:
    lyrics = {
        5: _on_lines([_lyric(1, "la"), _lyric(1, "lo", offset=(0, -58)), _lyric(2, "li")]),
        6: (_lyric(1, "lu"),),
    }
    lined = _second_lines(_distinct_lyric_numbers(lyrics))
    assert [(item.number, item.text) for item in lined[5]] == [(1, "la"), (3, "lo"), (2, "li")]
    assert [item.number for item in lined[6]] == [1]


def test_a_chorus_still_moves_above_the_verses() -> None:
    lyrics: dict[int, tuple[Lyric, ...]] = {5: (_lyric(1, "la"), _lyric(1, "lo", LyricKind.CHORUS))}
    assert [item.number for item in _second_lines(_distinct_lyric_numbers(lyrics))[5]] == [1, 2]


def test_a_short_verse_in_a_russian_font_is_cyrillic() -> None:
    raw = b"^font(Times New Roman,8396)^size(14)" + "Дом".encode("cp1251")
    assert _decode_lyric(raw, "cp1252", None).endswith("Дом")


def test_german_in_a_russian_font_stays() -> None:
    raw = b"^font(Times New Roman,8396)^size(14)" + "für".encode("cp1252")
    assert _decode_lyric(raw, "cp1252", None).endswith("für")


def test_the_heights_of_document_staff_and_system_add_up() -> None:
    verse, chorus = ("verse", 1), ("chorus", 1)
    lyrics = (
        IrLyric(number=1, text="la", track=verse),
        IrLyric(number=1, text="lo", track=verse, lift=-12),
        IrLyric(number=2, text="li", track=chorus),
    )
    event = Event(duration=Fraction(1, 4), written_duration=Fraction(1, 4), lyrics=lyrics)
    measures = tuple(
        Measure(number=n, voices=(Voice(number=1, events=(event,)),)) for n in (1, 2, 3)
    )
    part = Part(id="P1", name="", measures=measures, staff_sizes=((3, 50),))
    heights = {(verse, 0, 0): -144, (verse, 0, 7): -24, (verse, 2, 7): 24, (verse, 0, 8): 99}
    placed = _with_lyric_heights(part, 7, heights, {1: 1, 2: 2, 3: 3})
    assert [
        [lyric.y and round(lyric.y, 2) for lyric in m.voices[0].events[0].lyrics]
        for m in placed.measures
    ] == [[-90, -95, None], [-80, -85, None], [-45, -47.5, None]]


def test_lyric_heights_of_both_kinds_of_records() -> None:
    def words(*values: int) -> bytes:
        return b"".join(v.to_bytes(2, "little", signed=True) for v in values)

    assert list(_lyric_heights("\x80\x03", words(-144, 0), "little")) == [("verse", 3, -144)]
    assert list(_lyric_heights("\xa0\x01", words(12, 0), "little")) == [("section", 1, 12)]
    slots = words(-144, 0, 0, 0, 0, -184, 0, 0, 0, 0)
    assert list(_lyric_heights("Bs", slots, "little")) == [
        ("section", 1, -144),
        ("section", 2, -184),
    ]
    assert list(_lyric_heights("LP", words(75), "little")) == []
