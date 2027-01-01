"""Articulation records read as the signs they draw, with their side."""

from __future__ import annotations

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
from finale_file_parser.enigma.note_signs import (
    _Definition,
    _signs,
    _Stem,
    note_signs_by_entry,
)
from finale_file_parser.enigma.to_ir import _stem
from finale_file_parser.ir import Sign

ABOVE, BELOW, NOTEHEAD, STEM = 2, 3, 0, 1


def document(
    main: int,
    *,
    alt: int | None = None,
    side: int = ABOVE,
    play: int = 0,
    text_font: bool = False,
    entry: tuple[str, ...] = (),
    offset: int = 0,
) -> EnigmaDocument:
    fields = {
        "charMain": str(main),
        "charAlt": str(main if alt is None else alt),
        "sideFlags": str(side),
        "playFlags": str(play),
    }
    if text_font:
        fields["textFont"] = ""
    definition = Record(tag="articDef", attrs={"cmper": "1"}, text="", fields=fields)
    assign = Record(
        tag="articAssign",
        attrs={"entnum": "7", "inci": "0"},
        text="",
        fields={"articDef": "1", "vertOff": str(offset)},
    )
    record = Record(
        tag="entry",
        attrs={"entnum": "7"},
        text="",
        fields={"numNotes": "1", **dict.fromkeys(entry, "")},
    )
    empty: tuple[Record, ...] = ()
    return EnigmaDocument(
        version="test",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=OptionsPool(records=empty),
        others=OthersPool(records=(definition,)),
        details=DetailsPool(records=(assign,)),
        entries=EntriesPool(records=(record,)),
        texts=TextsPool(records=empty),
    )


def signs(main: int, **kwargs: object) -> tuple[Sign, ...]:
    return note_signs_by_entry(document(main, **kwargs)).get(7, ())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("side", "entry", "placement"),
    [
        (ABOVE, (), "above"),
        (BELOW, ("upStem",), "below"),
        (NOTEHEAD, ("upStem",), "below"),
        (NOTEHEAD, (), "above"),
        (STEM, ("upStem",), "above"),
        (STEM, (), "below"),
    ],
)
def test_the_side_rule(side: int, entry: tuple[str, ...], placement: str) -> None:
    assert signs(46, side=side, entry=entry) == (
        Sign("articulation", "staccato", placement=placement),
    )


def test_a_fermata_below_takes_the_other_character_and_is_inverted() -> None:
    assert signs(85, alt=117, side=NOTEHEAD, entry=("upStem",)) == (
        Sign("fermata", "fermata", type="inverted"),
    )
    assert signs(85, alt=117, side=NOTEHEAD) == (Sign("fermata", "fermata", type="upright"),)


def test_strong_accent_up_and_down() -> None:
    assert signs(94, alt=118, side=ABOVE)[0].type == "up"
    assert signs(94, alt=118, side=BELOW)[0].type == "down"


def test_a_strong_accent_points_as_it_is_drawn_not_to_its_side() -> None:
    assert (signs(94, alt=94, side=BELOW)[0].type, signs(118, side=ABOVE)[0].type) == ("up", "down")


def test_combined_character_gives_both_signs() -> None:
    assert [s.name for s in signs(249)] == ["accent", "staccato"]


@pytest.mark.parametrize(
    ("character", "kind", "name", "text"),
    [
        (178, "technical", "up-bow", ""),
        (64, "ornament", "tremolo", "2"),
        (320, "ornament", "tremolo", "2"),
        (103, "arpeggiate", "arpeggiate", ""),
        (217, "ornament", "trill-mark", ""),
        (0x4046, "dynamic", "mf", ""),
        (51, "technical", "fingering", "3"),
        (34, "articulation", "caesura", ""),
    ],
)
def test_characters(character: int, kind: str, name: str, text: str) -> None:
    (sign,) = signs(character)
    assert (sign.kind, sign.name, sign.text) == (kind, name, text)


def test_shapes_and_text_font_letters_name_nothing() -> None:
    assert signs(62, play=2) == ()
    assert signs(112, text_font=True) == ()
    assert [s.text for s in signs(50, text_font=True)] == ["2"]


def test_a_negative_distance_crosses_the_note() -> None:
    assert signs(46, side=NOTEHEAD, entry=("upStem",), offset=-90)[0].placement == "above"
    assert signs(46, side=STEM, entry=("upStem",), offset=-90)[0].placement == "below"
    assert signs(46, side=STEM, offset=-90)[0].placement == "above"
    assert signs(85, alt=117, side=NOTEHEAD, offset=-90)[0].type == "inverted"
    assert signs(46, side=ABOVE, offset=-90)[0].placement == "above"


@pytest.mark.parametrize(
    ("flags", "stem"),
    [
        ((), ""),
        (("upStem",), ""),
        (("upStem", "freezeStem"), "up"),
        (("freezeStem",), "down"),
        (("dblStem", "freezeStem"), "double"),
    ],
)
def test_only_fixed_stems_are_read(flags: tuple[str, ...], stem: str) -> None:
    record = Record(tag="entry", attrs={}, text="", fields=dict.fromkeys(flags, ""))
    assert _stem(record) == stem


@pytest.mark.parametrize(("distance", "placement"), [(-20, "above"), (-90, "below")])
def test_a_sign_crosses_the_note_only_when_moved_past_it(distance: int, placement: str) -> None:
    assert signs(46, side=NOTEHEAD, offset=distance)[0].placement == placement
    assert signs(85, alt=117, side=NOTEHEAD, offset=distance)[0].type == "inverted"


def test_another_sign_does_not_stand_in_for_a_shape() -> None:
    assert signs(112, alt=46, side=BELOW, play=2) == ()
    assert signs(94, alt=118, side=BELOW, play=2)[0].type == "down"


@pytest.mark.parametrize(("character", "text"), [(40, "("), (41, ")"), (163, "3"), (296, "(")])
def test_signs_without_an_element_are_words(character: int, text: str) -> None:
    assert signs(character) == (Sign("words", "words", placement="above", text=text),)


def test_the_drawn_stem_counts_not_the_stored_bit() -> None:
    doc = document(46, side=NOTEHEAD, entry=("upStem",))
    assert note_signs_by_entry(doc)[7][0].placement == "below"
    assert note_signs_by_entry(doc, {7: False})[7][0].placement == "above"


@pytest.mark.parametrize(
    ("drawing", "expected"),
    [
        ("rectangle:12", Sign("rehearsal", "rehearsal", type="rectangle", text="12")),
        ("circle:3", Sign("rehearsal", "rehearsal", type="circle", text="3")),
        ("rectangle:a2", Sign("words", "words", type="rectangle", text="a2")),
        ("register:accdnRH3RanksOboe", Sign("register", "register", text="accdnRH3RanksOboe")),
        ("character:217", Sign("ornament", "trill-mark", placement="above")),
        ("character:62", None),
        ("", None),
    ],
)
def test_the_shape_of_an_articulation_says_what_it_is(drawing: str, expected: Sign | None) -> None:
    definition = _Definition(
        main=9, alt=9, flags=2, play=6, text_font=False, drawings=(drawing, drawing)
    )
    found = _signs(definition, _Stem(up=True, rest=False), 0)
    assert found == ([expected] if expected else [])
