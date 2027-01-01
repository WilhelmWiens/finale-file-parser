"""Page text over the music: which blocks are words, and of which bar of which staff."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import defusedxml.ElementTree as DET

from finale_file_parser import to_musicxml
from finale_file_parser.export.page_words import bar_starts, nearest, over_the_music
from finale_file_parser.ir import (
    Layout,
    Measure,
    PageGeometry,
    PageText,
    Part,
    PartGroup,
    Score,
    SystemGeometry,
)

_BARS = 6
_TOPS = ((1, 0), (2, 300))


def _score(*texts: PageText, **system: Any) -> Score:
    """Two staves, two systems of three bars (400 EVPU each) on a page without a left margin.

    The first staff's top line is 200 EVPU below the top margin in system 1 and 1000 in system 2:
    100 above + 100 top, then 300 depth + 300 bottom.
    """
    measures = tuple(Measure(number=n, width=400, new_system=n == 4) for n in range(1, _BARS + 1))
    one = SystemGeometry(first_measure=1, above_stored=-100, top_stored=-100, bottom_stored=-300)
    systems = tuple(replace(one, first_measure=first, **system) for first in (1, 4))
    layout = Layout(
        page=PageGeometry(height=3000, width=1500),
        systems=systems,
        staff_tops=_TOPS,
        page_text=texts,
    )
    parts = (Part(id="P1", name="A", measures=measures), Part(id="P2", name="B", measures=measures))
    return Score(parts=parts, layout=layout)


def _text(text: str, x: int, depth: int, **more: Any) -> PageText:
    return PageText(text=text, x=x, y=-depth, size=10, align="left", **more)


def _words(score: Score) -> list[tuple[str, str | None, str | None, str | None]]:
    """(part, measure number, text, placement) of every `<words>`."""
    root = DET.fromstring(to_musicxml(score).decode())
    return [
        (part.get("id", ""), measure.get("number"), words.text, direction.get("placement"))
        for part in root.findall("part")
        for measure in part.findall("measure")
        for direction in measure.findall("direction")
        for words in direction.iter("words")
    ]


def _credits(score: Score) -> list[str | None]:
    root = DET.fromstring(to_musicxml(score).decode())
    return [words.text for words in root.iter("credit-words")]


def _ys(score: Score, part: int = 0) -> list[float]:
    return sorted({round(s.y, 2) for s in bar_starts(score, lambda _: 0) if s.part == part})


def test_a_block_between_the_first_and_the_last_staff_is_words() -> None:
    above, first, last = _text("T", 0, 199), _text("A", 0, 200), _text("B", 0, 1299)
    foot = _text("F", 0, 1300)
    score = _score(above, first, last, foot)
    assert _credits(score) == ["T", "F"]
    assert [text for _, _, text, _ in _words(score)] == ["A", "B"]


def test_length_does_not_decide() -> None:
    line = _text("Hier steht eine erste Zeile, die etwas sagt", 0, 700)
    assert _credits(_score(line)) == []


def test_words_go_to_the_nearest_staff_and_bar() -> None:
    score = _score(_text("low", 850, 460), _text("next", 750, 950))
    assert _words(score) == [("P1", "6", "next", "above"), ("P2", "3", "low", "above")]


def test_words_nearer_to_the_next_bar_belong_to_it() -> None:
    assert _words(_score(_text("solo", 350, 210)))[0][1] == "2"


def test_words_under_a_top_line_are_placed_below() -> None:
    assert _words(_score(_text("solo", 0, 260)))[0][3] == "below"


def test_a_block_set_from_the_bottom_margin_stays_a_credit() -> None:
    foot = PageText(text="Seite", x=0, y=2300, size=10, align="left", bottom=True)
    assert _credits(_score(foot)) == ["Seite"]


def test_the_room_above_a_system_shrinks_with_the_page_alone() -> None:
    assert _ys(_score()) == [200, 1000]
    assert _ys(_score(percent=50)) == [200, 700]  # 200 + (300 + 300) / 2 + 200
    assert _ys(_score(staff_height=48)) == [200, 700]
    assert _ys(_score(staff_height=48), part=1) == [350, 850]
    score = _score()
    assert score.layout is not None and score.layout.page is not None
    half = replace(score.layout, page=replace(score.layout.page, percent=50))
    assert _ys(replace(score, layout=half)) == [100, 500]


def test_a_block_for_every_page_stays_a_credit() -> None:
    score = _score(_text("Klingende Seiten", 0, 600, first_page=0))
    assert (_words(score), _credits(score)) == ([], ["Klingende Seiten"])


def test_a_system_with_its_own_staff_list_shows_only_those_staves() -> None:
    starts = bar_starts(_score(staff_tops=((2, 0),)), lambda _: 0)
    assert {start.part for start in starts} == {1}


def test_systems_that_climb_the_page_make_the_title_words() -> None:
    score = _score(
        _text("Kleine Übung", 0, -100), above_stored=0, top_stored=400, bottom_stored=400
    )
    assert _credits(score) == []


def test_bars_inside_a_rest_take_no_words() -> None:
    score = _score()
    bars = list(score.parts[0].measures)
    bars[0] = replace(bars[0], multi_rest=2)
    bars[1] = replace(bars[1], width=None)
    score = replace(score, parts=(replace(score.parts[0], measures=tuple(bars)), score.parts[1]))
    starts = [s for s in bar_starts(score, lambda _: 0) if s.part == 0 and s.y == 200]
    assert [(s.measure, s.x) for s in starts] == [(0, 0), (2, 400)]


def test_bars_without_widths_share_the_line() -> None:
    score = _score()
    bars = tuple(replace(bar, width=None) for bar in score.parts[0].measures)
    score = replace(score, parts=(replace(score.parts[0], measures=bars), score.parts[1]))
    starts = [s for s in bar_starts(score, lambda _: 300) if s.part == 0 and s.y == 200]
    assert [s.x for s in starts] == [0, 700, 1100]


def test_the_lower_staff_of_a_piano_part_is_named() -> None:
    score = replace(
        _score(_text("m.s.", 0, 480)),
        groups=(PartGroup(part_ids=("P1", "P2"), symbol="brace", one_part=True),),
    )
    root = DET.fromstring(to_musicxml(score).decode())
    assert [d.findtext("staff") for d in root.iter("direction")] == ["2"]


def test_a_score_without_systems_has_no_bars_on_the_page() -> None:
    score = _score(_text("solo", 0, 300))
    assert score.layout is not None
    bare = replace(score, layout=replace(score.layout, systems=()))
    assert bar_starts(bare, lambda _: 0) == []
    assert _credits(bare) == ["solo"]


def test_equal_distances_take_the_first_bar() -> None:
    starts = bar_starts(_score(), lambda _: 0)
    assert over_the_music(starts, 200)
    assert nearest(starts, 200, 200).measure == 0


def test_a_positive_room_above_a_system_moves_it_up() -> None:
    score = _score(above_stored=77, top_stored=-62)
    first = bar_starts(score, lambda _: 0.0)[0]
    assert first.y == -15


def test_a_view_shows_the_bars_of_its_staves_only() -> None:
    score = _score()
    assert score.layout is not None
    score = replace(score, layout=replace(score.layout, view_tops=((2, 0),)))
    assert {s.part for s in bar_starts(score, lambda _: 0)} == {0, 1}
    assert {s.part for s in bar_starts(score, lambda _: 0, view=True)} == {1}
