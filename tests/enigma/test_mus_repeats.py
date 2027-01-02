"""Text repeats and endings of a row-era `.mus` (`RT`, `RS`, `RU`, `ES`, `ET`): synthetic data."""

from __future__ import annotations

import struct
from dataclasses import replace
from fractions import Fraction

import pytest

from finale_file_parser.enigma import mus_document as adapter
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
from finale_file_parser.enigma.jumps import jumps_by_measure
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.repeats import Repeats, repeats_for
from finale_file_parser.enigma.to_ir import _shown_jumps
from finale_file_parser.ir import Jump

WIDTH = 600
SEGNO, CODA, WORDS, BLANK = 1, 2, 3, 4


def _words(*values: int) -> bytes:
    return b"".join(struct.pack("<H", value & 0xFFFF) for value in values)


def _document(entries: dict[tuple[str, int], bytes], year: int | None) -> EnigmaDocument:
    entries = {
        ("FN", 0): bytes(12) + b"Maestro\0",
        ("FN", 2): bytes(12) + b"Times New Roman\0",
        **entries,
    }
    rows = MusRows(
        others={
            key: MusRowRecord(tag=key[0], cmper=key[1], payload=payload, incidences=1)
            for key, payload in entries.items()
        }
    )
    others = tuple(adapter._rows_others(rows, {}))
    others += adapter._text_repeats(rows, "cp1252", year)
    empty: tuple[Record, ...] = ()
    return EnigmaDocument(
        version="test",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=OptionsPool(records=empty),
        others=OthersPool(records=adapter._with_ending_details(rows, others, "cp1252", year)),
        details=DetailsPool(records=empty),
        entries=EntriesPool(records=empty),
        texts=TextsPool(records=empty),
    )


def _placed(
    definition: int, *, on_pass: int = 0, target: int = 0, flags: int = 0, year: int | None = 2001
) -> list[Jump]:
    """The text repeat of a file with one placement, at measure 20."""
    entries = {
        ("MS", 20): _words(WIDTH, 0, 4, 1024, 0, 0),
        ("RU", 20): _words(0, on_pass, target, definition, 0, flags),
    }
    palette = {SEGNO: (b"%", 0), CODA: (b"\xde", 0), WORDS: (b"D.S. al #", 2), BLANK: (b"  ", 2)}
    for number, (text, font) in palette.items():
        entries["RT", number] = text.ljust(12, b"\0")
        entries["RS", number] = _words(10, 0, font, 24, 0, 0)
    jumps = jumps_by_measure(_document(entries, year)).get(20, ())
    assert {jump.size for jump in jumps} <= {24}
    assert {jump.font for jump in jumps} <= {"", "Times New Roman"}
    return [replace(jump, size=0, font="") for jump in jumps]


def test_a_sign_without_a_jump_names_its_own_measure() -> None:
    assert _placed(SEGNO) == [Jump(sign="segno", sound=(("segno", "20"),))]
    assert _placed(CODA) == [Jump(sign="coda", sound=(("coda", "20"),))]


def test_words_without_a_jump_only_print_and_lose_the_number_sign() -> None:
    assert _placed(WORDS) == [Jump("D.S. al")]


@pytest.mark.parametrize(
    ("year", "flags", "on_pass", "target", "sound"),
    [
        (2001, 0x0400, 1, 1, (("dacapo", "yes"),)),
        (2001, 0x0400, 1, 5, (("dalsegno", "5"),)),
        (2001, 0x1400, 1, -15, (("dalsegno", "5"),)),
        (2001, 0x1400, 2, 3, (("tocoda", "23"),)),
        (2001, 0x1400, 3, 3, (("tocoda", "23"), ("time-only", "3"))),
        (2001, 0x0C40, 2, 0, (("fine", "yes"),)),
        (2006, 0x0410, 1, 5, (("dalsegno", "5"),)),
        (2006, 0x0420, 1, -15, (("dalsegno", "5"),)),
        (2006, 0x0440, 2, 0, (("fine", "yes"),)),
        (None, 0x0880, 2, 1, (("dacapo", "yes"),)),
    ],
)
def test_a_jump_plays_what_its_flag_word_says(
    year: int | None, flags: int, on_pass: int, target: int, sound: tuple[tuple[str, str], ...]
) -> None:
    found = _placed(WORDS, on_pass=on_pass, target=target, flags=flags, year=year)
    assert found == [Jump("D.S. al", sound=sound, at_end=True)]


@pytest.mark.parametrize("flags", [0x0600, 0x0800, 0x0408])
def test_an_unknown_action_a_pass_limit_and_the_unknown_bit_play_nothing(flags: int) -> None:
    assert _placed(WORDS, on_pass=2, target=5, flags=flags) == [Jump("D.S. al")]


@pytest.mark.parametrize(
    ("text", "stored", "numbers"),
    [
        (b"2.", (1,), (2,)),
        (b"1.+2. ", (1,), (1, 2)),
        (b"1 - 3", (1,), (1, 2, 3)),
        (b"1,2,4", (1,), (1, 2, 4)),
        (b"3.", (), (3,)),
        (b"2.", (3,), (2,)),
        (b"1.", (1, 2), (1, 2)),
        (b"2. (3. verse)", (1,), (1,)),
        (b"play twice", (1,), (1,)),
        (b"", (1,), (1,)),
    ],
)
def test_a_printed_number_wins_over_the_pass_list(
    text: bytes, stored: tuple[int, ...], numbers: tuple[int, ...]
) -> None:
    entries = {
        ("ES", 4): _words(*[0] * 12),
        ("EE", 4): _words(*stored, *[0] * (6 - len(stored))),
        ("ET", 4): text + bytes(12 - len(text) if len(text) < 12 else 2),
    }
    (start, _) = repeats_for(_document(entries, 2003)).get(4).endings
    assert start.numbers == numbers


def test_a_blank_text_keeps_its_jump() -> None:
    found = _placed(BLANK, on_pass=2, target=30, flags=0x0400)
    assert found == [Jump(sound=(("tocoda", "30"),), at_end=True)]


def test_a_staff_that_hides_repeats_shows_none_but_the_jump_is_kept() -> None:
    jumps: dict[int, tuple[Jump, ...]] = {
        20: (Jump("Fine", sound=(("fine", "yes"),), at_end=True), Jump("Coda"))
    }
    assert _shown_jumps(jumps, 1, [1, 2], {2}) == jumps
    assert _shown_jumps(jumps, 2, [1, 2], {2}) is None
    assert _shown_jumps(jumps, 1, [1, 2], {1, 2}) == {
        20: (Jump(sound=(("fine", "yes"),), at_end=True),)
    }


FORWARD, BACK, ENDING = 0x08, 0x04, 0x02


def _endings(
    flags: dict[int, int], starts: dict[int, bytes], year: int | None = 2001, passes: int = 2
) -> Repeats:
    entries = {
        ("MS", number): _words(WIDTH, 0, 4, 1024, 0, 0x10 | flags.get(number, 0))
        for number in range(1, 13)
    }
    for number, payload in starts.items():
        entries["ES", number] = payload
        entries["EE", number] = _words(1, 0, 0, 0, 0, 0)
    entries["ET", 5] = b"1.+3.".ljust(12, b"\0")
    for number, bits in flags.items():
        if bits & BACK:
            entries["BR", number] = _words(0, passes, 1, 0, 0, 0x0800, *[0] * 6)
    return repeats_for(_document(entries, year))


def _start(*, target: int = 0, flags: int = 0x0400, hook: int = 0, right: int = 0) -> bytes:
    return _words(0, target, 24, 0, 0, flags, 0, hook, 24, right, 60, 0)


def test_an_ending_has_its_stored_text_or_none() -> None:
    found = _endings({5: ENDING | BACK, 6: ENDING}, {5: _start(), 6: _start()})
    assert [ending.text for ending in found.get(5).endings] == ["1.+3.", None]
    assert found.get(6).endings[0].text == ""


@pytest.mark.parametrize(
    ("start", "year", "closing"),
    [
        (_start(hook=0), 2001, "stop"),
        (_start(hook=60), 2001, "discontinue"),
        (_start(hook=0, right=300), 2001, "discontinue"),
        (_start(hook=60, target=2, flags=0x1400), 2001, "stop"),
        (_start(hook=60), None, "stop"),
    ],
)
def test_a_last_ending_closes_with_its_right_hook(
    start: bytes, year: int | None, closing: str
) -> None:
    found = _endings({5: ENDING | BACK, 6: ENDING}, {5: _start(), 6: start}, year)
    assert found.get(6).endings[-1].type == closing


def test_a_bracket_reaches_the_repeat_its_jump_stands_at() -> None:
    flags = {5: ENDING, 7: BACK, 8: ENDING}
    found = _endings(flags, {5: _start(target=3, flags=0x1400), 8: _start()})
    assert found.get(7).endings[-1].type == "stop"
    assert [ending.type for ending in found.get(5).endings] == ["start"]
    without = _endings(flags, {5: _start(), 8: _start()})
    assert [ending.type for ending in without.get(5).endings] == ["start", "stop"]


def test_one_pass_is_played_twice_and_an_unset_ending_is_the_last_pass() -> None:
    assert _endings({7: BACK}, {}, passes=1).get(7).passes == 2
    assert _endings({7: BACK}, {}, passes=3).get(7).passes == 3
    found = _endings({7: BACK, 8: ENDING}, {8: _start()}, passes=3)
    assert found.get(7).passes == 3
    assert found.get(8).endings[0].numbers == (3,)


@pytest.mark.parametrize(
    ("named", "hidden"),
    [((1, 3), [False, True, False]), ((0xFFFF,), [False, True, True])],
    ids=["by number", "top staff"],
)
def test_an_ending_is_printed_on_the_staves_of_its_list(
    named: tuple[int, ...], hidden: list[bool]
) -> None:
    found = repeats_for(
        _document(
            {
                ("IU", 0): _words(1, *[0] * 5) + _words(2, *[0] * 5) + _words(3, *[0] * 5),
                ("DC", 10): _words(*named, *[0] * (6 - len(named))),
                ("MS", 5): _words(WIDTH, 0, 4, 1024, 0, 0x10 | ENDING),
                ("ES", 5): _words(10) + _start()[2:],
            },
            2006,
        )
    ).get(5)
    assert [found.endings_on(staff)[0].hidden for staff in (1, 2, 3)] == hidden
    assert found.endings_on(1, hidden=True)[0].hidden


def test_every_stored_barline_is_read_and_the_last_one_is_final_from_2001_on() -> None:
    styles = [0, 1, 2, 3, 4, 5, 1]
    entries = {
        ("MS", number): _words(WIDTH, 0, 4, 1024, 0, style << 4)
        for number, style in enumerate(styles, 1)
    }
    rows = MusRows(
        others={
            key: MusRowRecord(tag=key[0], cmper=key[1], payload=payload, incidences=1)
            for key, payload in entries.items()
        }
    )
    others = tuple(adapter._rows_others(rows, {}))
    shown = ["none", "normal", "double", "dashed", "heavy", "final"]
    for year, last in ((2000, "normal"), (2001, "final"), (None, "normal")):
        found = adapter._with_row_barlines(rows, others, year)
        assert [r.fields["barline"] for r in found if r.tag == "measSpec"] == [*shown, last]


def test_option_09_switches_the_added_final_barline_off() -> None:
    entries = {("MS", 1): _words(WIDTH, 0, 4, 1024, 0, 1 << 4)}
    for option, last in ((1, "final"), (0, "normal")):
        payloads = {**entries, ("09", 65534): _words(228, 197, 168, 244, 183, option)}
        rows = MusRows(
            others={
                key: MusRowRecord(tag=key[0], cmper=key[1], payload=payload, incidences=1)
                for key, payload in payloads.items()
            }
        )
        found = adapter._with_row_barlines(rows, tuple(adapter._rows_others(rows, {})), 2004)
        assert [r.fields["barline"] for r in found if r.tag == "measSpec"] == [last]


@pytest.mark.parametrize(
    ("x", "anchor", "at", "at_end"),
    [
        (30, 0, Fraction(0), True),  # from the left barline
        (310, 0, Fraction(1, 2), True),
        (590, 0, Fraction(1), True),  # the barline is nearer than any note
        (-130, 2, Fraction(1, 4), True),  # from the middle of the bar
        (-5, 1, None, True),  # from the right barline
    ],
)
def test_words_stand_at_the_note_they_are_drawn_at(
    x: int, anchor: int, at: Fraction | None, at_end: bool
) -> None:
    chart = _words(4096, 0, 540, 0, 0, 1)
    for time, place in ((0, 0), (1024, 120), (2048, 240), (3072, 400)):
        chart += _words(time, 0, place, 0, 0, 0)
    document = _document(
        {
            ("MS", 20): _words(WIDTH, 0, 4, 1024, 0, 0),
            ("BC", 20): chart,
            ("RU", 20): _words(0, 2, 30, WORDS, 0, 0x0400),
            ("RT", WORDS): b"Fine".ljust(12, b"\0"),
            ("RS", WORDS): _words(x, 0, 2, 12, 0, anchor),
        },
        2001,
    )
    (jump,) = jumps_by_measure(document)[20]
    assert (jump.at, jump.at_end) == (at, at_end)
