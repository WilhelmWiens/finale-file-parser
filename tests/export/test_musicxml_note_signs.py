"""Signs drawn on a note: accidentals, stems, grace slash, lyric elision."""

from __future__ import annotations

from fractions import Fraction
from xml.etree import ElementTree as ET

import pytest

from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Beam, Event, Lyric, Measure, Part, Pitch, Score, Sign, Voice

QUARTER = Fraction(1, 4)


def notes_of(*events: Event) -> list[ET.Element]:
    measure = Measure(number=1, voices=(Voice(number=1, events=events),))
    score = Score(parts=(Part(id="P1", name="A", measures=(measure,)),))
    return ET.fromstring(to_musicxml(score)).findall("part/measure/note")


def note(**kwargs: object) -> Event:
    values: dict[str, object] = {
        "duration": QUARTER,
        "written_duration": QUARTER,
        "pitches": (Pitch("C", 4, 0),),
    }
    return Event(**{**values, **kwargs})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("alteration", "name"),
    [(-2, "flat-flat"), (-1, "flat"), (0, "natural"), (1, "sharp"), (2, "double-sharp")],
)
def test_a_shown_accidental_follows_the_alteration(alteration: int, name: str) -> None:
    (out,) = notes_of(note(pitches=(Pitch("C", 4, alteration, accidental_shown=True),)))
    sign = out.find("accidental")
    assert sign is not None
    assert (sign.text, sign.get("parentheses")) == (name, None)


def test_parentheses_and_an_unshown_accidental() -> None:
    shown = Pitch("F", 4, 0, accidental_shown=True, accidental_parentheses=True)
    first, second = notes_of(note(pitches=(shown, Pitch("A", 4, 1))))
    assert first.find("accidental").get("parentheses") == "yes"  # type: ignore[union-attr]
    assert second.find("accidental") is None


def test_signs_reach_the_musicxml_notations() -> None:
    marks = (
        Sign("articulation", "staccato", placement="below"),
        Sign("technical", "up-bow", placement="above"),
        Sign("ornament", "tremolo", text="3"),
        Sign("ornament", "wavy-line"),
        Sign("dynamic", "mf", placement="below"),
        Sign("fermata", "fermata", type="inverted"),
        Sign("arpeggiate", "arpeggiate"),
    )
    (out,) = notes_of(note(signs=marks))
    notations = out.find("notations")
    assert notations is not None
    text = "".join(line.strip() for line in ET.tostring(notations, encoding="unicode").splitlines())
    for expected in (
        '<staccato placement="below" />',
        '<up-bow placement="above" />',
        '<tremolo type="single">3</tremolo>',
        '<wavy-line type="stop" number="1" />',
        '<dynamics placement="below"><mf /></dynamics>',
        '<fermata type="inverted" />',
        "<arpeggiate />",
    ):
        assert expected in text


def test_a_fixed_stem_is_written_on_notes_only() -> None:
    first, rest = notes_of(note(stem="down"), note(pitches=(), stem="down"))
    assert first.findtext("stem") == "down"
    assert rest.find("stem") is None


def test_a_grace_slash_is_written_on_an_unbeamed_note_only() -> None:
    grace = {"is_grace": True, "grace_slash": True, "duration": Fraction(0)}
    alone, beamed = notes_of(note(**grace), note(**grace, beams=(Beam(1, "begin"),)))
    assert alone.find("grace").get("slash") == "yes"  # type: ignore[union-attr]
    assert beamed.find("grace").get("slash") is None  # type: ignore[union-attr]


def test_only_the_tied_note_of_a_chord_is_tied() -> None:
    pitches = (Pitch("C", 4, 0), Pitch("E", 4, 0, tie_start=True))
    low, high = notes_of(note(pitches=pitches, tie_start=True))
    assert low.find("tie") is None and high.find("tie") is not None


def test_a_hard_space_is_an_elision() -> None:
    (out,) = notes_of(note(lyrics=(Lyric(number=1, text="ge\xa0und", syllabic="middle"),)))
    lyric = out.find("lyric")
    assert lyric is not None
    assert [(c.tag, c.text) for c in lyric] == [
        ("syllabic", "end"),
        ("text", "ge"),
        ("elision", " "),
        ("syllabic", "begin"),
        ("text", "und"),
    ]


def _word(text: str) -> Sign:
    return Sign("words", "words", placement="below", text=text)


def test_two_parentheses_on_a_note_enclose_its_head() -> None:
    chord = (Pitch("C", 4, 0), Pitch("E", 4, 0))
    out = notes_of(note(pitches=chord, signs=(_word("("), _word(")"))))
    heads = [n.find("notehead") for n in out]
    assert [(h.text, h.get("parentheses")) for h in heads if h is not None] == [
        ("normal", "yes")
    ] * 2
    assert all(n.find("notations") is None for n in out)


def test_a_sign_without_an_element_is_words_before_its_note() -> None:
    measure = Measure(number=1, voices=(Voice(number=1, events=(note(signs=(_word("3"),)),)),))
    score = Score(parts=(Part(id="P1", name="A", measures=(measure,)),))
    bar = ET.fromstring(to_musicxml(score)).find("part/measure")
    assert bar is not None
    tags = [child.tag for child in bar]
    assert tags.index("direction") < tags.index("note")
    direction = bar.find("direction")
    assert direction is not None
    assert direction.get("placement") == "below"
    assert direction.findtext("direction-type/words") == "3"
    assert bar.find("note/notehead") is None
