"""Tests for tuplet ratios and sounded durations."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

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
from finale_file_parser.enigma.models import CorruptScoreError
from finale_file_parser.enigma.tuplet import (
    EntryChain,
    Tuplet,
    entry_chain,
    place_tuplets,
    read_tuplet,
    sounded_durations,
)

EIGHTH = 512
QUARTER = 1024


def triplet(unit: int = EIGHTH) -> Tuplet:
    """Three in the time of two."""
    return Tuplet(
        symbolic_number=3, symbolic_duration=unit, reference_number=2, reference_duration=unit
    )


def test_triplet_ratio_and_span() -> None:
    tuplet = triplet()
    assert tuplet.ratio == Fraction(2, 3)
    assert tuplet.span == 3 * EIGHTH


def test_ratio_handles_differing_units() -> None:
    """Five sixteenths in the time of one eighth."""
    tuplet = Tuplet(
        symbolic_number=5, symbolic_duration=256, reference_number=1, reference_duration=EIGHTH
    )
    assert tuplet.ratio == Fraction(512, 1280) == Fraction(2, 5)


def test_untupleted_entries_keep_their_written_duration() -> None:
    chain = EntryChain(order=[1, 2], written_edu={1: QUARTER, 2: EIGHTH})
    assert sounded_durations(chain, {}) == {1: QUARTER, 2: EIGHTH}


def test_triplet_scales_exactly_its_span() -> None:
    """The tuplet covers three eighths; the fourth entry is outside it."""
    chain = EntryChain(
        order=[1, 2, 3, 4],
        written_edu={1: EIGHTH, 2: EIGHTH, 3: EIGHTH, 4: QUARTER},
    )
    got = sounded_durations(chain, {1: (triplet(),)})
    assert got[1] == got[2] == got[3] == Fraction(2 * EIGHTH, 3)
    assert sum([got[1], got[2], got[3]]) == 2 * EIGHTH, "a triplet must occupy two eighths"
    assert got[4] == QUARTER, "the entry after the tuplet must be unscaled"


def test_tuplet_span_is_measured_in_time_not_entries() -> None:
    """A triplet of unequal notes (quarter + two eighths) still spans three eighths.

    Retiring the tuplet after a fixed number of entries instead of by accumulated
    written time scales the wrong notes here.
    """
    chain = EntryChain(order=[1, 2, 3], written_edu={1: QUARTER, 2: EIGHTH, 3: QUARTER})
    got = sounded_durations(chain, {1: (triplet(),)})
    assert got[1] == Fraction(2 * QUARTER, 3)
    assert got[2] == Fraction(2 * EIGHTH, 3)
    assert got[3] == QUARTER, "the tuplet's span is used up before entry 3"


def test_entry_that_exhausts_the_span_is_still_scaled() -> None:
    """Off-by-one guard: retiring before scaling drops the last note of a tuplet."""
    chain = EntryChain(order=[1, 2], written_edu={1: EIGHTH, 2: 2 * EIGHTH})
    got = sounded_durations(chain, {1: (triplet(),)})
    assert got[2] == Fraction(2 * 2 * EIGHTH, 3), "the entry completing the span is inside it"


def test_nested_tuplets_multiply() -> None:
    chain = EntryChain(order=[1], written_edu={1: EIGHTH})
    got = sounded_durations(chain, {1: (triplet(), triplet())})
    assert got[1] == EIGHTH * Fraction(2, 3) * Fraction(2, 3)


def test_missing_written_duration_raises() -> None:
    chain = EntryChain(order=[1], written_edu={})
    with pytest.raises(CorruptScoreError, match="written duration"):
        sounded_durations(chain, {})


@pytest.mark.parametrize(
    "fields",
    [
        {"symbolicNum": "0", "symbolicDur": "512", "refNum": "2", "refDur": "512"},
        {"symbolicNum": "3", "symbolicDur": "512", "refNum": "2"},
        {"symbolicNum": "x", "symbolicDur": "512", "refNum": "2", "refDur": "512"},
    ],
)
def test_malformed_tuplet_definition_raises(fields: dict[str, str]) -> None:
    from finale_file_parser.enigma.document import Record
    from finale_file_parser.enigma.tuplet import read_tuplet

    record = Record(tag="tupletDef", attrs={"entnum": "1"}, text="", fields=fields)
    with pytest.raises(CorruptScoreError):
        read_tuplet(record)


def test_grace_notes_sound_for_no_time() -> None:
    """A grace note has a written duration but occupies no time.

    Treating one as ordinary overflows its measure: four grace notes push a 4/4
    measure to 6144 EDU against a capacity of 4096, which is exactly what was
    observed in the corpus before this was handled.
    """
    chain = EntryChain(
        order=[1, 2],
        written_edu={1: EIGHTH, 2: QUARTER},
        grace_notes=frozenset({1}),
    )
    got = sounded_durations(chain, {})
    assert got[1] == 0
    assert got[2] == QUARTER


def test_grace_notes_do_not_consume_a_tuplet_span() -> None:
    """A grace note inside a triplet must not eat part of its span."""
    chain = EntryChain(
        order=[1, 2, 3, 4],
        written_edu={1: EIGHTH, 2: EIGHTH, 3: EIGHTH, 4: EIGHTH},
        grace_notes=frozenset({1}),
    )
    got = sounded_durations(chain, {2: (triplet(),)})
    assert got[1] == 0
    assert got[2] == got[3] == got[4] == Fraction(2 * EIGHTH, 3)


def test_a_linked_part_tuplet_override_is_not_read_as_a_tuplet() -> None:
    """A part variant carries only what it overrides.

    All 12 in the corpus are `shared="true"` and hold bracket-hook geometry and
    nothing else -- no `symbolicNum`, because the score record has it. Reading one
    as a tuplet definition raised, which cost three documents; reading one that
    *did* carry a ratio would be worse, since an entry's tuplets are a tuple and
    the override would arrive as a second, nested tuplet.
    """
    from finale_file_parser.enigma.document import DetailsPool, EnigmaDocument, Pool, Record
    from finale_file_parser.enigma.tuplet import tuplets_by_entry

    score = Record(
        tag="tupletDef",
        attrs={"entnum": "1", "inci": "0"},
        text="",
        fields={"symbolicNum": "3", "symbolicDur": "512", "refNum": "2", "refDur": "512"},
    )
    override = Record(
        tag="tupletDef",
        attrs={"entnum": "1", "inci": "0", "part": "2", "shared": "true"},
        text="",
        fields={"leftHookLen": "-18", "rightHookLen": "-18"},
    )
    empty: tuple[Record, ...] = ()
    document = EnigmaDocument(
        version="test",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=Pool(records=empty),  # type: ignore[arg-type]
        others=Pool(records=empty),  # type: ignore[arg-type]
        details=DetailsPool(records=(score, override)),
        entries=Pool(records=empty),  # type: ignore[arg-type]
        texts=Pool(records=empty),  # type: ignore[arg-type]
    )
    by_entry = tuplets_by_entry(document)
    assert len(by_entry[1]) == 1
    assert by_entry[1][0].symbolic_number == 3


def test_a_tuplet_cut_short_by_its_frame_does_not_scale_the_next_frame() -> None:
    """Two eighths of a triplet before the barline: the next frame's first entry stays unscaled."""
    chain = EntryChain(order=[1, 2, 3], written_edu={1: EIGHTH, 2: EIGHTH, 3: EIGHTH})
    frames = {1: (1, 1, 1), 2: (1, 1, 1), 3: (1, 2, 1)}
    got = sounded_durations(chain, {1: (triplet(),)}, frames)
    assert got[1] == got[2] == Fraction(2 * EIGHTH, 3)
    assert got[3] == EIGHTH
    assert sounded_durations(chain, {1: (triplet(),)})[3] == Fraction(2 * EIGHTH, 3)


def test_the_named_last_entry_ends_a_tuplet() -> None:
    """`TP` offset 8 counts from the start of the frame; 0 means "not stated"."""
    chain = EntryChain(order=[1, 2, 3, 4, 5], written_edu=dict.fromkeys(range(1, 6), EIGHTH))
    named = place_tuplets(chain, {2: (replace(triplet(), last_entry=2),)})
    assert named.stops == {3: [1]}
    unnamed = place_tuplets(chain, {2: (triplet(),)})
    assert unnamed.stops == {4: [1]}
    assert set(unnamed.covering) == {2, 3, 4}


def test_a_tuplet_closes_at_the_end_of_its_frame() -> None:
    chain = EntryChain(order=[1, 2, 3], written_edu=dict.fromkeys(range(1, 4), EIGHTH))
    placed = place_tuplets(chain, {1: (triplet(),)}, {1: "a", 2: "a", 3: "b"})
    assert placed.stops == {2: [1]} and 3 not in placed.covering


def test_nested_tuplets_have_levels_and_close_inner_first() -> None:
    chain = EntryChain(order=[1, 2, 3], written_edu=dict.fromkeys(range(1, 4), EIGHTH))
    placed = place_tuplets(chain, {1: (triplet(), triplet())})
    assert [level for level, _ in placed.starts[1]] == [1, 2]
    assert placed.stops == {3: [2, 1]}


def test_a_tuplet_its_notes_do_not_fill_is_noted() -> None:
    """Nested: the inner triplet of sixteenths counts as one eighth of the outer one."""
    sixteenths = triplet(EIGHTH // 2)
    lengths = {1: EIGHTH, 2: EIGHTH, 3: 256, 4: 256, 5: 256}
    chain = EntryChain(order=[1, 2, 3, 4, 5], written_edu=lengths)
    outer = replace(triplet(), last_entry=4)
    assert place_tuplets(chain, {1: (outer,), 3: (sixteenths,)}).unfilled == set()
    filled = EntryChain(order=[1, 2, 3], written_edu=dict.fromkeys(range(1, 4), EIGHTH))
    assert place_tuplets(filled, {1: (triplet(),)}).unfilled == set()
    overfull = EntryChain(order=[1, 2], written_edu={1: EIGHTH, 2: EIGHTH})
    assert place_tuplets(overfull, {1: (sixteenths,)}).unfilled == {1, 2}


@pytest.mark.parametrize(
    ("flags", "bracket", "number"),
    [
        (0x2691, "yes", True),
        (0xA691, "unbeamed", True),
        (0x0010, "no", False),
        (0x8691, "no", True),
        (0x1691, "curve", True),
        (None, "unbeamed", True),
    ],
)
def test_the_flag_word_says_how_a_tuplet_is_drawn(
    flags: int | None, bracket: str, number: bool
) -> None:
    drawn = replace(triplet(), flags=flags)
    assert (drawn.bracket, drawn.shows_number) == (bracket, number)


def test_an_unless_beamed_bracket_is_drawn_only_where_nothing_is_beamed() -> None:
    from collections import defaultdict

    from finale_file_parser.enigma.to_ir import _apply_tuplet_brackets, _Cell
    from finale_file_parser.ir import Beam, Event, TupletMark

    eighth = Event(duration=Fraction(1, 12), written_duration=Fraction(1, 8))
    beamed = replace(eighth, beams=(Beam(1, "begin"),))
    start = TupletMark("start", unless_beamed=True)
    first = replace(eighth, tuplets=(start,))
    last = replace(eighth, tuplets=(TupletMark("stop"),))
    layers = defaultdict(list, {1: [first, eighth, last], 2: [first, beamed, last]})
    cell = _Cell(events_by_layer=layers, key_raw=0)
    _apply_tuplet_brackets(cell)
    assert cell.events_by_layer[1][0].tuplets[0].bracket is True
    assert cell.events_by_layer[2][0].tuplets[0].bracket is None


def _linked(links: dict[int, tuple[int, int]], ends: tuple[int, ...] = ()) -> EnigmaDocument:
    """A document of entries with these (prev, next), and a frame ending at each of `ends`."""
    records = tuple(
        Record(
            tag="entry",
            attrs={"entnum": str(number), "prev": str(before), "next": str(after)},
            text="",
            fields={"dura": "1024"},
        )
        for number, (before, after) in links.items()
    )
    frames = tuple(
        Record(tag="frameSpec", attrs={"cmper": str(end)}, text="", fields={"endEntry": str(end)})
        for end in ends
    )
    return EnigmaDocument(
        version="",
        header=Pool(records=()),
        mappings=Pool(records=()),
        options=OptionsPool(records=()),
        others=OthersPool(records=frames),
        details=DetailsPool(records=()),
        entries=EntriesPool(records=records),
        texts=TextsPool(records=()),
    )


def test_an_entry_that_lost_its_prev_stays_behind_the_one_that_leads_to_it() -> None:
    assert entry_chain(_linked({1: (9, 2), 2: (0, 3), 3: (2, 0)})).order == [1, 2, 3]


def test_a_left_over_link_from_the_end_of_a_frame_does_not_move_another_chain() -> None:
    links = {1: (0, 3), 2: (3, 0), 3: (1, 2), 4: (9, 5), 5: (4, 1)}
    assert entry_chain(_linked(links, ends=(5, 2))).order == [1, 3, 2, 4, 5]


@pytest.mark.parametrize(
    ("count", "stored", "read"), [("2", "384", 512), ("1", "384", 384), ("2", "512", 512)]
)
def test_two_dotted_halves_of_the_value_are_two_of_the_value(
    count: str, stored: str, read: int
) -> None:
    """Files 5272 and 5280: with the stored length the bar is too short."""
    fields = {"symbolicNum": "3", "symbolicDur": "512", "refNum": count, "refDur": stored}
    record = Record(tag="tupletDef", attrs={"entnum": "1"}, text="", fields=fields)
    assert read_tuplet(record).reference_duration == read
