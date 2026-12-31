"""Drawn lines and note-to-note lines (`Sx` types 6-26 and 39), on synthetic records."""

from __future__ import annotations

from fractions import Fraction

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
from finale_file_parser.enigma.lines import lines_by_measure
from finale_file_parser.enigma.location import EntryLocation
from finale_file_parser.enigma.lyrics import Lyric, LyricKind, Syllabic, with_extension_ends
from finale_file_parser.enigma.slurs import slides_by_entry
from finale_file_parser.ir import LineEnd, SlideEnd


def _document(*shapes: Record) -> EnigmaDocument:
    return EnigmaDocument(
        version="test",
        header=Pool(records=()),
        mappings=Pool(records=()),
        options=OptionsPool(records=()),
        others=OthersPool(records=shapes),
        details=DetailsPool(records=()),
        entries=EntriesPool(records=()),
        texts=TextsPool(records=()),
    )


def _line(start: tuple[int, int], end: tuple[int, int], **fields: str) -> Record:
    placed = {
        "staff": "1",
        "startMeasure": str(start[0]),
        "startEdu": str(start[1]),
        "startY": "60",
        "endMeasure": str(end[0]),
        "endEdu": str(end[1]),
    }
    return Record(tag="line", attrs={"cmper": f"{start}"}, text="", fields={**placed, **fields})


def _shape(**fields: str) -> Record:
    ends = {"startEntry": "1", "endEntry": "2"}
    return Record(tag="smartShape", attrs={"cmper": "5"}, text="", fields={**ends, **fields})


def test_a_line_keeps_its_places_hooks_and_side() -> None:
    lines = lines_by_measure(
        _document(_line((1, 1024), (2, 2048), dashed="1", endHook="down", startY="-90"))
    )
    assert lines == {
        (1, 1): (LineEnd("start", 1, Fraction(1, 4), dashed=True, above=False),),
        (1, 2): (LineEnd("stop", 1, Fraction(1, 2), dashed=True, hook="down", above=False),),
    }


def test_only_a_dashed_line_without_hooks_is_plain() -> None:
    def plain(**fields: str) -> bool:
        return lines_by_measure(_document(_line((1, 0), (1, 9), **fields)))[1, 1][0].plain

    assert plain(dashed="1")
    assert not plain(dashed="1", endHook="up")
    assert not plain()


def test_lines_that_overlap_have_numbers_of_their_own() -> None:
    lines = lines_by_measure(_document(_line((1, 0), (3, 0)), _line((2, 0), (3, 0))))
    assert [(end.role, end.number) for end in lines[1, 3]] == [("stop", 1), ("stop", 2)]


def test_a_slide_names_a_note_at_each_end() -> None:
    location: dict[int, tuple[EntryLocation, ...]] = {
        n: (EntryLocation(n, 1, 1, 0, 1),) for n in (1, 2)
    }
    document = _document(_shape(kind="glissando", startNote="2", endNote="1"))
    assert slides_by_entry(document, location, {1: 0, 2: 1}) == {
        1: ((2, SlideEnd("start", 5, 0, True)),),
        2: ((1, SlideEnd("stop", 5, 0, True)),),
    }


def test_a_slide_stored_backwards_starts_at_the_first_note() -> None:
    location: dict[int, tuple[EntryLocation, ...]] = {
        n: (EntryLocation(n, 1, 1, 0, 1),) for n in (1, 2)
    }
    document = _document(_shape(kind="slide", startNote="2", endNote="1"))
    ends = slides_by_entry(document, location, {2: 0, 1: 1})
    assert ends[2] == ((1, SlideEnd("start", 5, 0)),)
    assert ends[1] == ((2, SlideEnd("stop", 5, 0)),)


def test_a_word_extension_shape_names_the_last_note_held() -> None:
    sung: dict[int, tuple[Lyric, ...]] = {
        1: (
            Lyric(LyricKind.VERSE, 1, "ah", Syllabic.SINGLE, True, 1),
            Lyric(LyricKind.VERSE, 2, "oh", Syllabic.SINGLE, False),
        )
    }
    shape = _shape(kind="wordExtension", verse="1", lyric="verse", endEntry="4")
    ended = with_extension_ends(sung, _document(shape), {1: 0, 2: 1, 3: 2, 4: 3})
    assert [lyric.extend_events for lyric in ended[1]] == [3, 0]
