"""Fonts, text sizes and staff sizes in the MusicXML."""

from dataclasses import replace
from fractions import Fraction
from xml.etree.ElementTree import Element

from defusedxml import ElementTree

from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import (
    Event,
    Expression,
    Layout,
    Lyric,
    Measure,
    PageGeometry,
    Part,
    Pitch,
    Score,
    Voice,
)

QUARTER = Fraction(1, 4)
HALF_SIZE = Layout(
    page=PageGeometry(height=3168, width=2448, top=144, left=144, bottom=144, right=144, percent=50)
)


def _score(*words: Expression, lyrics: tuple[Lyric, ...] = (), bars: int = 1) -> Score:
    event = Event(
        duration=QUARTER, written_duration=QUARTER, pitches=(Pitch("C", 4, 0),), lyrics=lyrics
    )
    measures = tuple(
        Measure(
            number=n,
            voices=(Voice(number=1, events=(event,)),),
            expressions=words if n == 1 else (),
        )
        for n in range(1, bars + 1)
    )
    return Score(
        parts=(Part(id="P1", name="Flute", measures=measures),),
        layout=HALF_SIZE,
        text_font=("Times", 12, False),
        lyric_font=("Times", 10, False),
    )


def _tree(score: Score, **options: bool) -> Element:
    return ElementTree.fromstring(to_musicxml(score, **options).decode())


def _words(text: str, **look: object) -> Expression:
    return Expression(text=text, category="", **look)  # type: ignore[arg-type]


def test_sizes_are_points_on_the_paper() -> None:
    root = _tree(
        _score(
            _words("default"),
            _words("other", font="Arial", size=14),
            _words("fixed", font="Times", size=14, fixed=True),
        )
    )
    default = root.find("defaults/word-font")
    assert default is not None and default.attrib == {"font-family": "Times", "font-size": "6"}
    assert [w.attrib for w in root.iter("words")] == [
        {"font-size": "6"},
        {"font-family": "Arial", "font-size": "7"},
        {"font-size": "14"},
    ]


def test_sizes_for_musescore_are_scaled_with_the_staff_by_it() -> None:
    root = _tree(
        _score(_words("default"), _words("fixed", size=14, fixed=True)), staff_sized_text=True
    )
    default = root.find("defaults/word-font")
    assert default is not None and default.attrib == {"font-family": "Times"}
    # 12 points at Finale's 24 point staff are 10 at MuseScore's 20 point staff, whatever the
    # reduction; a fixed size makes up for the reduction.
    assert [w.get("font-size") for w in root.iter("words")] == ["10", "23.33"]


def test_most_syllables_need_no_font_of_their_own() -> None:
    lyrics = (
        Lyric(number=1, text="la", font="Arial", size=16),
        Lyric(number=2, text="lo", font="Arial", size=16),
        Lyric(number=3, text="li", italic=True),
    )
    root = _tree(_score(lyrics=lyrics))
    default = root.find("defaults/lyric-font")
    assert default is not None and default.attrib == {"font-family": "Arial", "font-size": "8"}
    assert [t.attrib for t in root.iterfind(".//lyric/text")] == [
        {},
        {},
        {"font-family": "Times", "font-size": "5", "font-style": "italic"},
    ]


def test_a_staff_size_is_written_where_it_changes() -> None:
    score = _score(bars=3)
    part = replace(score.parts[0], staff_sizes=((1, 75), (3, 100)), staff_lines=1)
    root = _tree(replace(score, parts=(part,)))
    found = [
        (m.get("number"), [(e.tag, e.text) for e in d])
        for m in root.iter("measure")
        for d in m.iterfind("attributes/staff-details")
    ]
    assert found == [
        ("1", [("staff-lines", "1"), ("staff-size", "75")]),
        ("3", [("staff-size", "100")]),
    ]
    bare = _tree(replace(score, parts=(part,)), layout=False)
    assert bare.find(".//staff-size") is None


def test_a_lyric_says_its_height() -> None:
    root = _tree(
        _score(lyrics=(Lyric(number=1, text="la", y=-80.0), Lyric(number=2, text="lo", y=42.5)))
    )
    assert [(e.get("default-y"), e.get("placement")) for e in root.iter("lyric")] == [
        ("-80", None),
        ("42.5", "above"),
    ]


def test_a_hidden_staff_is_marked_where_that_changes() -> None:
    score = _score(bars=3)
    part = replace(score.parts[0], staff_hidden=((1, True), (3, False)), staff_sizes=((3, 75),))
    root = _tree(replace(score, parts=(part,)))
    found = [
        (m.get("number"), d.get("print-object"), d.findtext("staff-size"))
        for m in root.iter("measure")
        for d in m.iterfind("attributes/staff-details")
    ]
    assert found == [("1", "no", None), ("3", "yes", "75")]
    bare = _tree(replace(score, parts=(part,)), layout=False)
    assert bare.find(".//staff-details") is None
