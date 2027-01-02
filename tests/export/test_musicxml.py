"""Tests for the MusicXML exporter."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import replace
from fractions import Fraction
from typing import Any

import pytest
from defusedxml import ElementTree as DET

from finale_file_parser.export.musicxml import ExportError, prints_as_words, to_musicxml
from finale_file_parser.formats.dynamics import DYNAMICS
from finale_file_parser.ir import (
    Beam,
    Ending,
    Event,
    Expression,
    Jump,
    Layout,
    Lyric,
    Measure,
    MidBarline,
    PageGeometry,
    PageText,
    Part,
    PartGroup,
    Pitch,
    Score,
    Sign,
    SlurEnd,
    SystemGeometry,
    TextRun,
    TimeSignature,
    TupletMark,
    Voice,
)

QUARTER = Fraction(1, 4)
EIGHTH = Fraction(1, 8)
TRIPLET_EIGHTH = Fraction(1, 12)


def _score(*events: Event, **measure_kwargs: object) -> Score:
    measure = Measure(number=1, voices=(Voice(number=1, events=events),), **measure_kwargs)  # type: ignore[arg-type]
    return Score(parts=(Part(id="P1", name="Flute", measures=(measure,)),))


def _tree(score: Score):  # type: ignore[no-untyped-def]
    return DET.fromstring(to_musicxml(score).decode())


def _note(**kwargs: object) -> Event:
    base: dict[str, object] = {
        "duration": QUARTER,
        "written_duration": QUARTER,
        "pitches": (Pitch("C", 4, 0),),
    }
    base.update(kwargs)
    return Event(**base)  # type: ignore[arg-type]


def test_emits_a_well_formed_document() -> None:
    root = _tree(_score(_note()))
    assert root.tag == "score-partwise"
    assert root.findtext("./part-list/score-part/part-name") == "Flute"
    assert root.findtext("./part/measure/note/pitch/step") == "C"


def test_divisions_accommodate_triplets() -> None:
    """A triplet eighth is 1/12 of a whole note.

    With divisions=1 its duration rounds to zero, so the count must clear the
    denominator -- here 3 per quarter.
    """
    root = _tree(
        _score(_note(duration=TRIPLET_EIGHTH, written_duration=EIGHTH, tuplet_ratio=Fraction(2, 3)))
    )
    assert root.findtext("./part/measure/attributes/divisions") == "3"
    assert root.findtext("./part/measure/note/duration") == "1"


def test_tuplet_emits_time_modification_the_right_way_round() -> None:
    """A triplet is 3 notes in the time of 2, while its sounded ratio is 2/3."""
    root = _tree(
        _score(_note(duration=TRIPLET_EIGHTH, written_duration=EIGHTH, tuplet_ratio=Fraction(2, 3)))
    )
    modification = root.find("./part/measure/note/time-modification")
    assert modification is not None
    assert modification.findtext("actual-notes") == "3"
    assert modification.findtext("normal-notes") == "2"


def test_grace_notes_omit_duration_entirely() -> None:
    """The schema requires duration > 0, and a grace note has none.

    Writing zero fails validation -- this is the bug the W3C schema caught on real
    corpus output, not a hypothetical.
    """
    root = _tree(_score(_note(duration=Fraction(0), is_grace=True), _note()))
    notes = root.findall("./part/measure/note")
    assert notes[0].find("grace") is not None
    assert notes[0].find("duration") is None
    assert notes[1].find("grace") is None
    assert notes[1].findtext("duration") == "1"


def test_grace_notes_do_not_affect_divisions() -> None:
    """A zero duration must not drag the divisions calculation."""
    root = _tree(_score(_note(duration=Fraction(0), is_grace=True), _note()))
    assert root.findtext("./part/measure/attributes/divisions") == "1"


def test_chord_marks_only_the_notes_after_the_first() -> None:
    root = _tree(_score(_note(pitches=(Pitch("C", 4, 0), Pitch("E", 4, 1), Pitch("G", 4, 0)))))
    notes = root.findall("./part/measure/note")
    assert [n.find("chord") is None for n in notes] == [True, False, False]
    assert notes[1].findtext("./pitch/alter") == "1"


def test_rest_has_no_pitch() -> None:
    root = _tree(_score(_note(pitches=())))
    note = root.find("./part/measure/note")
    assert note is not None
    assert note.find("rest") is not None
    assert note.find("pitch") is None


def test_ties_emit_both_sound_and_notation() -> None:
    """`<tie>` is the sounding instruction, `<tied>` the visual slur.

    Most applications need both for a tie to survive a round trip.
    """
    root = _tree(_score(_note(tie_start=True, tie_end=True)))
    note = root.find("./part/measure/note")
    assert note is not None
    assert {t.get("type") for t in note.findall("tie")} == {"start", "stop"}
    assert {t.get("type") for t in note.findall("./notations/tied")} == {"start", "stop"}


def test_dotted_note_type_is_the_undotted_base() -> None:
    """A dotted quarter is 3/8 of a whole, which is not a note value."""
    root = _tree(_score(_note(duration=Fraction(3, 8), written_duration=Fraction(3, 8), dots=1)))
    note = root.find("./part/measure/note")
    assert note is not None
    assert note.findtext("type") == "quarter"
    assert len(note.findall("dot")) == 1


def test_attributes_are_emitted_only_where_they_change() -> None:
    first = Measure(
        number=1,
        voices=(Voice(number=1, events=(_note(),)),),
        key_fifths=2,
        time=TimeSignature(4, 4),
        clef_sign="G",
        clef_line=2,
    )
    second = Measure(number=2, voices=(Voice(number=1, events=(_note(),)),))
    score = Score(parts=(Part(id="P1", name="P", measures=(first, second)),))
    measures = _tree(score).findall("./part/measure")
    assert measures[0].find("attributes") is not None
    assert measures[1].find("attributes") is None, "unchanged attributes must not repeat"


@pytest.mark.parametrize(
    ("time", "expected"),
    [
        (TimeSignature(7, 4, groups=((3, 4), (4, 4))), [("beats", "3+4"), ("beat-type", "4")]),
        (
            TimeSignature(5, 8, groups=((2, 4), (1, 8))),
            [("beats", "5"), ("beat-type", "8")],
        ),
        (TimeSignature(6, 8), [("beats", "6"), ("beat-type", "8")]),
    ],
)
def test_a_composite_time_signature_keeps_its_grouping(
    time: TimeSignature, expected: list[tuple[str, str]]
) -> None:
    measure = Measure(number=1, voices=(Voice(number=1, events=(_note(),)),), time=time)
    root = _tree(Score(parts=(Part(id="P1", name="P", measures=(measure,)),)))
    element = root.find("./part/measure/attributes/time")
    assert element is not None
    assert [(child.tag, child.text) for child in element] == expected


def test_second_voice_is_preceded_by_a_backup() -> None:
    measure = Measure(
        number=1,
        voices=(
            Voice(number=1, events=(_note(), _note())),
            Voice(number=2, events=(_note(),)),
        ),
    )
    root = _tree(Score(parts=(Part(id="P1", name="P", measures=(measure,)),)))
    backup = root.find("./part/measure/backup")
    assert backup is not None
    assert backup.findtext("duration") == "2", "must rewind by the first voice's full length"


def test_unrepresentable_duration_raises() -> None:
    with pytest.raises(ExportError, match="note value"):
        to_musicxml(_score(_note(written_duration=Fraction(5, 16))))


def test_a_lyric_is_emitted_with_its_syllabic_and_text() -> None:
    score = _score(
        Event(
            duration=Fraction(1, 4),
            written_duration=Fraction(1, 4),
            pitches=(Pitch(step="C", alteration=0, octave=4),),
            lyrics=(Lyric(number=1, text="ho", syllabic="begin"),),
        )
    )
    xml = to_musicxml(score).decode()
    assert '<lyric number="1">' in xml
    assert "<syllabic>begin</syllabic>" in xml
    assert "<text>ho</text>" in xml


def _held(*events: Event) -> list[str]:
    root = ET.fromstring(to_musicxml(_score(*events)))
    return [
        ",".join(f"{e.get('type')}" for e in note.findall("lyric/extend"))
        for note in root.iter("note")
    ]


def _sung(*lyrics: Lyric, rest: bool = False) -> Event:
    return Event(
        duration=Fraction(1, 4),
        written_duration=Fraction(1, 4),
        pitches=() if rest else (Pitch(step="C", alteration=0, octave=4),),
        lyrics=lyrics,
    )


def test_a_word_extension_runs_over_the_notes_it_holds() -> None:
    """start on the syllable, continue through the held notes, stop on the last."""
    sung = Lyric(number=1, text="ah", syllabic="single", extend=True)
    assert _held(_sung(sung), _sung(), _sung()) == ["start", "continue", "stop"]


def test_a_word_extension_over_one_held_note_starts_and_stops_there() -> None:
    sung = Lyric(number=1, text="ah", syllabic="single", extend=True)
    assert _held(_sung(sung), _sung()) == ["start", "stop"]


def test_a_word_extension_ends_at_a_rest_or_the_next_syllable() -> None:
    sung = Lyric(number=1, text="ah", syllabic="single", extend=True)
    other = Lyric(number=1, text="oh", syllabic="single")
    assert _held(_sung(sung), _sung(), _sung(rest=True), _sung()) == ["start", "stop", "", ""]
    assert _held(_sung(sung), _sung(), _sung(other), _sung()) == ["start", "stop", "", ""]


def test_a_line_under_one_held_note_has_a_start_and_no_stop() -> None:
    sung = Lyric(number=1, text="ah", syllabic="single", extend=True)
    other = Lyric(number=1, text="oh", syllabic="single")
    assert _held(_sung(sung)) == ["start"]
    assert _held(_sung(sung), _sung(rest=True)) == ["start", ""]
    assert _held(_sung(sung), _sung(other)) == ["start", ""]


def test_a_line_that_a_reader_would_draw_on_under_later_notes_is_left_out() -> None:
    sung = Lyric(number=1, text="ah", syllabic="single", extend=True)
    assert _held(_sung(sung), _sung(rest=True), _sung()) == ["", "", ""]


def test_a_line_reaches_the_notes_that_begin_before_its_stored_end() -> None:
    """Quarters 100 EVPU apart: a line of 150, from 40 right of its note, ends before the third."""

    def held(length: int) -> list[str]:
        sung = Lyric(number=1, text="ah", syllabic="single", extend=True, extend_length=length)
        events = (_sung(sung), _sung(), _sung(), _sung())
        measure = Measure(number=1, voices=(Voice(1, events),), width=400)
        root = _tree(Score(parts=(Part(id="P1", name="P", measures=(measure,)),)))
        return [
            n.find("lyric/extend").get("type")
            for n in root.iter("note")
            if n.find("lyric/extend") is not None
        ]

    assert held(20) == ["start", "stop"]
    assert held(150) == ["start", "stop"]
    assert held(170) == ["start", "continue", "stop"]


def test_a_chord_sings_its_syllable_once() -> None:
    """The syllable belongs to the event, not to each pitch: repeating it per
    note of a chord would make the part sing it three times."""
    score = _score(
        Event(
            duration=Fraction(1, 4),
            written_duration=Fraction(1, 4),
            pitches=(
                Pitch(step="C", alteration=0, octave=4),
                Pitch(step="E", alteration=0, octave=4),
            ),
            lyrics=(Lyric(number=1, text="ah", syllabic="single"),),
        )
    )
    assert to_musicxml(score).decode().count("<lyric ") == 1


def test_lyric_comes_after_notations_as_the_schema_requires() -> None:
    score = _score(
        Event(
            duration=Fraction(1, 4),
            written_duration=Fraction(1, 4),
            pitches=(Pitch(step="C", alteration=0, octave=4),),
            tie_start=True,
            lyrics=(Lyric(number=1, text="ah", syllabic="single"),),
        )
    )
    xml = to_musicxml(score).decode()
    assert xml.index("<notations>") < xml.index("<lyric ")


def test_articulations_are_emitted_inside_notations() -> None:
    score = _score(
        Event(
            duration=Fraction(1, 4),
            written_duration=Fraction(1, 4),
            pitches=(Pitch(step="C", alteration=0, octave=4),),
            articulations=("staccato", "accent"),
        )
    )
    xml = to_musicxml(score).decode()
    assert "<articulations>" in xml
    assert xml.index("<staccato />") < xml.index("<accent />")


def test_ties_and_articulations_share_one_notations_element() -> None:
    """The schema allows one <notations> per note, with <tied> before
    <articulations>."""
    score = _score(
        Event(
            duration=Fraction(1, 4),
            written_duration=Fraction(1, 4),
            pitches=(Pitch(step="C", alteration=0, octave=4),),
            tie_start=True,
            articulations=("staccato",),
        )
    )
    xml = to_musicxml(score).decode()
    assert xml.count("<notations>") == 1
    assert xml.index("<tied ") < xml.index("<articulations>")


def test_a_chord_carries_its_articulation_once() -> None:
    score = _score(
        Event(
            duration=Fraction(1, 4),
            written_duration=Fraction(1, 4),
            pitches=(
                Pitch(step="C", alteration=0, octave=4),
                Pitch(step="E", alteration=0, octave=4),
            ),
            articulations=("staccato",),
        )
    )
    assert to_musicxml(score).decode().count("<staccato />") == 1


def test_beams_are_emitted_with_their_level() -> None:
    score = _score(
        Event(
            duration=Fraction(1, 16),
            written_duration=Fraction(1, 16),
            pitches=(Pitch(step="C", alteration=0, octave=4),),
            beams=(Beam(number=1, type="begin"), Beam(number=2, type="begin")),
        )
    )
    xml = to_musicxml(score).decode()
    assert '<beam number="1">begin</beam>' in xml
    assert '<beam number="2">begin</beam>' in xml


def test_a_beam_comes_before_notations() -> None:
    """Schema order: <beam> after <time-modification>, before <notations>."""
    score = _score(
        Event(
            duration=Fraction(1, 8),
            written_duration=Fraction(1, 8),
            pitches=(Pitch(step="C", alteration=0, octave=4),),
            beams=(Beam(number=1, type="begin"),),
            articulations=("staccato",),
        )
    )
    xml = to_musicxml(score).decode()
    assert xml.index("<beam ") < xml.index("<notations>")


def test_a_chord_beams_once() -> None:
    """The beam belongs to the stem, not to each pitch."""
    score = _score(
        Event(
            duration=Fraction(1, 8),
            written_duration=Fraction(1, 8),
            pitches=(
                Pitch(step="C", alteration=0, octave=4),
                Pitch(step="E", alteration=0, octave=4),
            ),
            beams=(Beam(number=1, type="begin"),),
        )
    )
    assert to_musicxml(score).decode().count("<beam ") == 1


def _barline(score: Score, location: str):  # type: ignore[no-untyped-def]
    measure = _tree(score).find("./part/measure")
    assert measure is not None
    return measure.find(f'./barline[@location="{location}"]')


def test_a_forward_repeat_opens_the_measure() -> None:
    barline = _barline(_score(_note(), repeat_forward=True), "left")
    assert barline is not None
    assert barline.findtext("bar-style") == "heavy-light"
    repeat = barline.find("repeat")
    assert repeat is not None and repeat.get("direction") == "forward"


def test_a_backward_repeat_closes_the_measure() -> None:
    barline = _barline(_score(_note(), repeat_backward=True), "right")
    assert barline is not None
    assert barline.findtext("bar-style") == "light-heavy"
    repeat = barline.find("repeat")
    assert repeat is not None and repeat.get("direction") == "backward"


def test_the_repeat_barline_goes_at_the_right_end_of_the_measure() -> None:
    """A left barline before the notes and a right one after them -- swapping
    them turns a repeat into one that sends the player somewhere else."""
    score = _score(_note(), repeat_forward=True, repeat_backward=True)
    xml = to_musicxml(score).decode()
    assert xml.index('location="left"') < xml.index("<note>") < xml.index('location="right"')


def test_total_passes_are_written_only_when_they_are_not_the_default() -> None:
    """MusicXML already defaults to two, so writing `times="2"` says nothing."""
    assert 'times="2"' not in to_musicxml(_score(_note(), repeat_backward=True)).decode()
    assert (
        'times="4"' in to_musicxml(_score(_note(), repeat_backward=True, repeat_passes=4)).decode()
    )


def test_an_ending_bracket_carries_its_number_and_its_text() -> None:
    score = _score(_note(), endings=(Ending(numbers=(1, 2), type="start"),))
    xml = to_musicxml(score).decode()
    assert 'number="1,2"' in xml
    assert 'type="start"' in xml
    assert ">1., 2.<" in xml


def test_an_ending_is_written_before_the_repeat_it_meets() -> None:
    """Schema order inside a barline is bar-style, ending, repeat; the other
    order is rejected outright."""
    score = _score(_note(), repeat_backward=True, endings=(Ending(numbers=(1,), type="stop"),))
    xml = to_musicxml(score).decode()
    assert xml.index("<bar-style>") < xml.index("<ending ") < xml.index("<repeat ")


def test_a_measure_without_repeats_writes_no_barline() -> None:
    assert "<barline" not in to_musicxml(_score(_note())).decode()


def _grouped(*groups: PartGroup, parts: int = 3) -> Score:
    return Score(
        parts=tuple(
            Part(id=f"P{n}", name=f"Staff {n}", measures=(Measure(number=1),))
            for n in range(1, parts + 1)
        ),
        groups=groups,
    )


def _part_list(score: Score):  # type: ignore[no-untyped-def]
    element = _tree(score).find("part-list")
    assert element is not None
    return [
        (child.tag, child.get("type"), child.get("number") or child.get("id")) for child in element
    ]


def test_a_group_wraps_the_parts_it_covers() -> None:
    score = _grouped(PartGroup(part_ids=("P1", "P2"), symbol="brace"))
    assert _part_list(score) == [
        ("part-group", "start", "1"),
        ("score-part", None, "P1"),
        ("score-part", None, "P2"),
        ("part-group", "stop", "1"),
        ("score-part", None, "P3"),
    ]


def test_a_group_carries_its_symbol_barline_and_name() -> None:
    score = _grouped(PartGroup(part_ids=("P1", "P2"), symbol="bracket", barline=True, name="Winds"))
    start = _tree(score).find("./part-list/part-group")
    assert start is not None
    assert start.findtext("group-name") == "Winds"
    assert start.findtext("group-symbol") == "bracket"
    assert start.findtext("group-barline") == "yes"


def test_an_unmapped_symbol_writes_no_group_symbol() -> None:
    score = _grouped(PartGroup(part_ids=("P1", "P2"), symbol=None, barline=True))
    start = _tree(score).find("./part-list/part-group")
    assert start is not None
    assert start.find("group-symbol") is None
    assert start.findtext("group-barline") == "yes"


def test_nested_groups_get_distinct_numbers_and_close_innermost_first() -> None:
    """Two groups open at the same part; the inner one must close first or the
    brackets interleave, which the schema permits and no reader draws."""
    score = _grouped(
        PartGroup(part_ids=("P1", "P2", "P3"), symbol="bracket"),
        PartGroup(part_ids=("P1", "P2"), symbol="brace"),
    )
    assert _part_list(score) == [
        ("part-group", "start", "1"),
        ("part-group", "start", "2"),
        ("score-part", None, "P1"),
        ("score-part", None, "P2"),
        ("part-group", "stop", "2"),
        ("score-part", None, "P3"),
        ("part-group", "stop", "1"),
    ]


def test_groups_ending_together_close_innermost_first() -> None:
    """Both end on the same part, so the closing order is decided here rather
    than by where they start. Closing the outer one first interleaves the
    brackets."""
    score = _grouped(
        PartGroup(part_ids=("P1", "P2", "P3"), symbol="bracket"),
        PartGroup(part_ids=("P2", "P3"), symbol="brace"),
    )
    closes = [n for tag, kind, n in _part_list(score) if tag == "part-group" and kind == "stop"]
    assert closes == ["2", "1"]


def test_a_group_number_is_reused_once_it_closes() -> None:
    score = _grouped(
        PartGroup(part_ids=("P1",), symbol="brace"),
        PartGroup(part_ids=("P2", "P3"), symbol="brace"),
    )
    numbers = [n for tag, kind, n in _part_list(score) if tag == "part-group" and kind == "start"]
    assert numbers == ["1", "1"]


def test_a_score_with_no_groups_writes_a_plain_part_list() -> None:
    assert all(tag == "score-part" for tag, _, _ in _part_list(_grouped()))


def test_a_measure_rest_is_marked_and_carries_no_type() -> None:
    """`measure="yes"` is what centres one symbol in the bar. The `<type>` has
    to go with it: a 3/4 measure rest has no note value, and asking for one
    raises."""
    score = _score(
        Event(duration=Fraction(3, 4), written_duration=Fraction(3, 4), is_measure_rest=True)
    )
    note = _tree(score).find("./part/measure/note")
    assert note is not None
    rest = note.find("rest")
    assert rest is not None and rest.get("measure") == "yes"
    assert note.find("type") is None
    assert note.findtext("duration") == "3"


def test_an_ordinary_rest_is_not_marked_as_a_measure_rest() -> None:
    note = _tree(_score(_note(pitches=()))).find("./part/measure/note")
    assert note is not None
    rest = note.find("rest")
    assert rest is not None and rest.get("measure") is None
    assert note.findtext("type") == "quarter"


def test_a_jump_is_written_behind_the_notes_with_its_sound_and_a_sign_before_them() -> None:
    jumps = (
        Jump(sign="segno", sound=(("segno", "1"),)),
        Jump("To Coda", sound=(("tocoda", "9"), ("time-only", "3")), at_end=True),
        Jump(sound=(("fine", "yes"),), at_end=True),
    )
    measure = Measure(number=1, voices=(Voice(number=1, events=(_note(),)),), directions=jumps)
    element = _tree(Score(parts=(Part(id="P1", name="Flute", measures=(measure,)),))).find(
        "./part/measure"
    )
    assert element is not None
    tags = [child.tag for child in element]
    assert tags == ["attributes", "direction", "note", "direction", "sound"]
    sign, jump = element.findall("direction")
    assert sign.find("./direction-type/segno") is not None
    assert [d.find("sound").attrib for d in (sign, jump)] == [
        {"segno": "1"},
        {"tocoda": "9", "time-only": "3"},
    ]
    assert element.find("sound").attrib == {"fine": "yes"}


def test_an_ending_keeps_its_stored_text_and_is_hidden_where_the_staff_hides_it() -> None:
    start = Ending(numbers=(1, 2), type="start", text="1.+2.", hidden=True)
    xml = to_musicxml(_score(_note(), endings=(start, Ending((1, 2), "stop")))).decode()
    assert '<ending number="1,2" type="start" print-object="no">1.+2.</ending>' in xml
    assert '<ending number="1,2" type="stop"' in xml and ">1., 2.<" not in xml


def test_a_measure_direction_is_written_above_before_the_notes() -> None:
    """A direction placed after the notes reads as belonging to the next bar."""
    measure = Measure(
        number=1, voices=(Voice(number=1, events=(_note(),)),), directions=(Jump("D.C. al Fine"),)
    )
    score = Score(parts=(Part(id="P1", name="Flute", measures=(measure,)),))
    element = _tree(score).find("./part/measure")
    assert element is not None
    assert [child.tag for child in element] == ["attributes", "direction", "note"]
    direction = element.find("direction")
    assert direction is not None
    assert direction.get("placement") == "above"
    assert direction.findtext("./direction-type/words") == "D.C. al Fine"


def test_a_measure_with_no_direction_writes_none() -> None:
    assert "<direction" not in to_musicxml(_score(_note())).decode()


def test_a_double_bar_is_written_on_the_right_barline() -> None:
    barline = _barline(_score(_note(), barline_style="light-light"), "right")
    assert barline is not None
    assert barline.findtext("bar-style") == "light-light"
    assert _barline(_score(_note(), barline_style="light-light"), "left") is None


def test_a_repeat_overrides_the_barline_style() -> None:
    """The repeat's own heavy line is what gets drawn. Four corpus measures ask
    for both, and emitting two bar-styles in one barline is invalid."""
    score = _score(_note(), barline_style="light-light", repeat_backward=True)
    barline = _barline(score, "right")
    assert barline is not None
    assert [child.tag for child in barline] == ["bar-style", "repeat"]
    assert barline.findtext("bar-style") == "light-heavy"


def test_an_ordinary_barline_writes_no_element() -> None:
    assert "<barline" not in to_musicxml(_score(_note())).decode()


def test_a_fingering_is_written_in_technical() -> None:
    score = _score(_note(fingerings=("3",)))
    note = _tree(score).find("./part/measure/note")
    assert note is not None
    assert note.findtext("./notations/technical/fingering") == "3"


def test_a_chords_fingerings_sit_on_its_principal_note() -> None:
    """Enigma attaches them to the entry, not to a note, so which finger goes
    with which pitch is not stored -- and repeating them per pitch would print
    each one once per chord tone."""
    score = _score(
        Event(
            duration=QUARTER,
            written_duration=QUARTER,
            pitches=(
                Pitch(step="C", alteration=0, octave=4),
                Pitch(step="E", alteration=0, octave=4),
            ),
            fingerings=("1", "3"),
        )
    )
    xml = to_musicxml(score).decode()
    assert xml.count("<technical>") == 1
    assert xml.count("<fingering>") == 2


def test_a_note_without_fingerings_writes_no_technical() -> None:
    assert "<technical>" not in to_musicxml(_score(_note())).decode()


BREVE = Fraction(2, 1)
DOTTED_WHOLE = Fraction(3, 2)


def test_a_breve_exports_as_a_breve() -> None:
    """The note-type table is keyed by denominator, which assumes a note value is
    a whole note or shorter. A breve is the one that is not, and one corpus
    document -- a Renaissance motet -- uses it."""
    root = _tree(_score(_note(duration=BREVE, written_duration=BREVE)))
    assert [e.text for e in root.iter("type")] == ["breve"]


def test_a_dotted_whole_exports_as_a_dotted_whole() -> None:
    """It was refused at the reader for exceeding a whole note; the limit belongs
    on the base value, since every dotted note exceeds its own base."""
    root = _tree(_score(_note(duration=DOTTED_WHOLE, written_duration=DOTTED_WHOLE, dots=1)))
    assert [e.text for e in root.iter("type")] == ["whole"]
    assert len(list(root.iter("dot"))) == 1


def _expr(**kwargs: object) -> Expression:
    base: dict[str, object] = {"text": "f", "category": "dynamics", "marking": "f"}
    base.update(kwargs)
    return Expression(**base)  # type: ignore[arg-type]


def test_a_named_dynamic_becomes_a_dynamics_element() -> None:
    """Not `<words>f</words>`: a consumer should get the marking as MusicXML
    models it, so it can transpose, play back, or re-engrave it."""
    root = _tree(_score(_note(), expressions=(_expr(marking="ff", text="Ä"),)))
    direction = root.find("./part/measure/direction")
    assert direction is not None
    assert direction.get("placement") == "below"
    assert direction.find("./direction-type/dynamics/ff") is not None


def test_every_named_dynamic_is_a_legal_musicxml_element() -> None:
    """The guard that matters: `subito p` is a real library entry whose marking
    has a space in it, and `<subito p/>` is a document no parser can read.
    Serialising every marking the table knows proves none of them can.
    """
    for entry in DYNAMICS:
        if not entry.marking:
            continue
        score = _score(_note(), expressions=(_expr(text=entry.glyph, marking=entry.marking),))
        # Round-trips through a real parser, so an illegal name fails here.
        root = DET.fromstring(to_musicxml(score).decode())
        dynamics = root.find("./part/measure/direction/direction-type/dynamics")
        assert dynamics is not None, entry
        assert len(dynamics) == 1, entry


def test_a_marking_musicxml_has_no_element_for_uses_other_dynamics() -> None:
    root = _tree(_score(_note(), expressions=(_expr(text="subito p", marking="subito p"),)))
    assert (
        root.findtext("./part/measure/direction/direction-type/dynamics/other-dynamics")
        == "subito p"
    )


def test_a_tempo_word_is_emitted_as_words_above() -> None:
    root = _tree(
        _score(_note(), expressions=(_expr(text="Adagio", category="tempoMarks", marking=None),))
    )
    direction = root.find("./part/measure/direction")
    assert direction is not None
    assert direction.get("placement") == "above"
    assert direction.findtext("./direction-type/words") == "Adagio"


def test_an_unidentified_glyph_is_not_printed_as_text() -> None:
    """`§` is a music-font character. Emitting it as words puts a section sign
    in the score; the IR still carries it, the exporter declines to print it."""
    root = _tree(_score(_note(), expressions=(_expr(text="§", marking=None),)))
    assert root.find("./part/measure/direction") is None


def test_expressions_are_emitted_before_the_notes() -> None:
    """A direction placed after the notes reads as belonging to the next bar."""
    root = _tree(_score(_note(), expressions=(_expr(),)))
    measure = root.find("./part/measure")
    assert measure is not None
    tags = [child.tag for child in measure]
    assert tags.index("direction") < tags.index("note")


def test_velocity_is_not_exported() -> None:
    """The IR keeps the playback level; MusicXML's `<sound dynamics>` is a
    percentage of MIDI velocity 90, and that conversion is unverified here."""
    root = _tree(_score(_note(), expressions=(_expr(velocity=88),)))
    assert root.find(".//sound") is None


def test_words_that_change_their_style_are_several_words() -> None:
    runs = (TextRun("Lento ", bold=True), TextRun("ma non ", size=9), TextRun("troppo", size=12))
    mark = _expr(text="Lento ma non troppo", category="", marking=None, runs=runs)
    kinds = _tree(_score(_note(), expressions=(mark,))).findall(
        "part/measure/direction/direction-type"
    )
    assert [[(w.text, w.get("font-weight")) for w in kind] for kind in kinds] == [
        [("Lento ", "bold"), ("ma non ", None), ("troppo", None)]
    ]


def test_words_changed_after_their_runs_were_read_have_one_style() -> None:
    runs = (TextRun("Lento ", bold=True), TextRun("ma"))
    mark = _expr(text="Lento", category="", marking=None, bold=True, underline=True, runs=runs)
    (words,) = _tree(_score(_note(), expressions=(mark,))).findall(
        "part/measure/direction/direction-type/words"
    )
    assert (words.text, words.attrib) == (
        "Lento",
        {"font-weight": "bold", "underline": "1", "font-size": "12"},
    )


def test_a_rehearsal_mark_is_not_words() -> None:
    """`<rehearsal>` and `<words>` are different elements and consumers treat
    them differently -- a rehearsal mark is a navigation target."""
    mark = Expression(text="A", category="rehearsalMarks", is_rehearsal=True)
    root = _tree(_score(_note(), expressions=(mark,)))
    direction = root.find("./part/measure/direction")
    assert direction is not None
    assert direction.findtext("./direction-type/rehearsal") == "A"
    assert direction.find("./direction-type/words") is None
    assert prints_as_words(mark) is False


def test_a_word_extension_with_a_length_holds_about_that_many_notes() -> None:
    """54 EVPUs is about one note, 136 about two: the line does not run to the end of the part."""
    short = Lyric(number=1, text="ah", syllabic="single", extend=True, extend_length=54)
    longer = Lyric(number=1, text="ah", syllabic="single", extend=True, extend_length=136)
    assert _held(_sung(short), _sung(), _sung(), _sung()) == ["start", "stop", "", ""]
    assert _held(_sung(longer), _sung(), _sung(), _sung()) == ["start", "continue", "stop", ""]


def _hidden_after(*events: Event) -> list[bool]:
    root = ET.fromstring(to_musicxml(_score(*events)))
    return [
        any(lyric.get("print-object") == "no" for lyric in note.findall("lyric"))
        for note in root.iter("note")
    ]


def test_a_capped_extension_line_is_ended_by_a_hidden_lyric_on_the_next_note() -> None:
    """MuseScore ends a line only where the verse's next lyric begins, whatever `stop` says."""
    short = Lyric(number=1, text="ah", syllabic="single", extend=True, extend_length=54)
    assert _hidden_after(_sung(short), _sung(), _sung()) == [False, False, True]


def test_an_extension_line_that_ends_naturally_needs_no_hidden_lyric() -> None:
    sung = Lyric(number=1, text="ah", syllabic="single", extend=True)
    other = Lyric(number=1, text="oh", syllabic="single")
    assert _hidden_after(_sung(sung), _sung(), _sung(other)) == [False, False, False]


def test_an_extension_line_stops_at_a_double_bar() -> None:
    """The chorus starts after a double bar: a verse's line must not run into it."""
    sung = Lyric(number=2, text="mir", syllabic="single", extend=True)
    first = Measure(
        number=1,
        voices=(Voice(number=1, events=(_sung(sung), _sung())),),
        barline_style="light-light",
    )
    second = Measure(number=2, voices=(Voice(number=1, events=(_sung(), _sung())),))
    root = ET.fromstring(
        to_musicxml(Score(parts=(Part(id="P1", name="Flute", measures=(first, second)),)))
    )
    notes = list(root.iter("note"))
    types = [[e.get("type") for e in n.findall("lyric/extend")] for n in notes]
    assert types == [["start"], ["stop"], [], []]
    assert any(n.get("print-object") == "no" for n in notes[2].findall("lyric"))


def test_a_verse_number_is_moved_before_its_note() -> None:
    """The leading "1." of each verse is shifted left; the same text later in a verse is not."""
    number = Lyric(number=1, text="1.", syllabic="single")
    word = Lyric(number=1, text="Weiß", syllabic="single")
    later = Lyric(number=1, text="2.", syllabic="single")
    root = ET.fromstring(to_musicxml(_score(_sung(number), _sung(word), _sung(later))))
    shifts = [lyric.get("relative-x") for lyric in root.iter("lyric")]
    assert shifts == ["-20", None, None]


def test_a_placeholder_part_name_is_empty_so_no_label_is_printed() -> None:
    """MuseScore ignores `print-object="no"` on a part name; an empty name hides the label."""
    measure = Measure(number=1, voices=(Voice(number=1, events=(_sung(),)),))
    score = Score(
        parts=(
            Part(id="P1", name="Staff 1", measures=(measure,)),
            Part(id="P2", name="Flute", measures=(measure,)),
        )
    )
    root = ET.fromstring(to_musicxml(score))
    assert [p.text for p in root.iter("part-name")] == [None, "Flute"]


def test_a_control_character_in_text_never_reaches_the_xml() -> None:
    """XML 1.0 cannot hold it; one stray byte would make MuseScore refuse the whole file."""
    measure = Measure(number=1, voices=(Voice(number=1, events=(_sung(),)),))
    score = Score(
        parts=(Part(id="P1", name="Horn\x10\x01 1", measures=(measure,)),),
        title="Tuba\x04 2",
    )
    root = ET.fromstring(to_musicxml(score))
    assert root.findtext("work/work-title") == "Tuba 2"
    assert root.findtext("part-list/score-part/part-name") == "Horn 1"


def _slur_marks(*events: Event) -> list[list[tuple[str, int]]]:
    root = ET.fromstring(to_musicxml(_score(*events)))
    return [
        [(s.get("type") or "", int(s.get("number") or 0)) for s in note.findall("notations/slur")]
        for note in root.iter("note")
    ]


def _with_slurs(*marks: tuple[str, int]) -> Event:
    return Event(
        duration=Fraction(1, 4),
        written_duration=Fraction(1, 4),
        pitches=(Pitch(step="C", alteration=0, octave=4),),
        slurs=tuple(SlurEnd(*mark) for mark in marks),
    )


def test_overlapping_slurs_get_different_numbers_and_sequential_ones_reuse_them() -> None:
    assert _slur_marks(
        _with_slurs(("start", 7)),
        _with_slurs(("start", 9)),
        _with_slurs(("stop", 7)),
        _with_slurs(("stop", 9), ("start", 11)),
        _with_slurs(("stop", 11)),
    ) == [[("start", 1)], [("start", 2)], [("stop", 1)], [("stop", 2), ("start", 1)], [("stop", 1)]]


def test_a_slur_that_never_closes_is_dropped() -> None:
    assert _slur_marks(_with_slurs(("start", 3)), _with_slurs()) == [[], []]


def test_a_slur_on_one_note_starts_before_it_stops() -> None:
    assert _slur_marks(
        _with_slurs(("start", 7)), _with_slurs(("start", 9), ("stop", 9), ("stop", 7))
    ) == [[("start", 1)], [("stop", 1), ("start", 2), ("stop", 2)]]


def test_a_slur_into_an_earlier_voice_keeps_a_number_of_its_own() -> None:
    """The stop is written before its start; a slur open in between takes another number."""
    first = Voice(1, (_with_slurs(("start", 1)), _with_slurs(("stop", 1), ("stop", 2))))
    second = Voice(2, (_with_slurs(("start", 2)), _with_slurs()))
    part = Part(id="P1", name="P", measures=(Measure(number=1, voices=(first, second)),))
    root = _tree(Score(parts=(part,)))
    marks = [
        [(s.get("type"), s.get("number")) for s in note.iter("slur")] for note in root.iter("note")
    ]
    assert marks == [[("start", "1")], [("stop", "1"), ("stop", "2")], [("start", "2")], []]


def test_a_slur_that_would_run_backwards_in_time_is_dropped() -> None:
    first = Voice(1, (_with_slurs(("stop", 2)), _with_slurs()))
    second = Voice(2, (_with_slurs(), _with_slurs(("start", 2))))
    part = Part(id="P1", name="P", measures=(Measure(number=1, voices=(first, second)),))
    assert not list(_tree(Score(parts=(part,))).iter("slur"))


def test_a_dashed_slur_with_a_fixed_side() -> None:
    event = replace(_with_slurs(), slurs=(SlurEnd("start", 1, dashed=True, placement="below"),))
    slur = next(_tree(_score(event, _with_slurs(("stop", 1)))).iter("slur"))
    assert (slur.get("line-type"), slur.get("placement")) == ("dashed", "below")


def test_a_fermata_is_its_own_notation_not_an_articulation() -> None:
    event = Event(
        duration=Fraction(1, 4),
        written_duration=Fraction(1, 4),
        pitches=(Pitch(step="C", alteration=0, octave=4),),
        articulations=("fermata", "accent"),
    )
    root = ET.fromstring(to_musicxml(_score(event)))
    notations = root.find(".//notations")
    assert notations is not None
    assert [c.tag for c in notations] == ["fermata", "articulations"] or [
        c.tag for c in notations
    ] == ["articulations", "fermata"]
    articulations = notations.find("articulations")
    assert articulations is not None
    assert [c.tag for c in articulations] == ["accent"]


def test_composer_lyricist_and_arranger_are_creators() -> None:
    from dataclasses import replace

    score = replace(_score(_note()), composer="A", lyricist="B", arranger="C")
    creators = {c.get("type"): c.text for c in _tree(score).iter("creator")}
    assert creators == {"composer": "A", "lyricist": "B", "arranger": "C"}


def test_the_work_number_precedes_the_work_title() -> None:
    from dataclasses import replace

    work = _tree(replace(_score(_note()), title="Song", work_number="Nr. 8")).find("work")
    assert work is not None
    assert [(c.tag, c.text) for c in work] == [("work-number", "Nr. 8"), ("work-title", "Song")]


def test_wedge_ends_stay_where_they_are_stored_and_a_final_stop_follows_the_notes() -> None:
    from finale_file_parser.ir import Wedge

    notes = [_note(duration=Fraction(1, 8), written_duration=Fraction(1, 8)) for _ in range(8)]
    measure = Measure(
        number=1,
        voices=(Voice(number=1, events=tuple(notes)),),
        wedges=(
            Wedge("crescendo", 1, Fraction(1024 + 512, 4096)),  # between two notes
            Wedge("stop", 1, Fraction(4500, 4096)),  # past the measure: its end
        ),
    )
    root = _tree(Score(parts=(Part(id="P1", name="P", measures=(measure,)),)))
    children = [c.tag for c in root.find("part/measure")]
    wedges = list(root.iter("wedge"))
    assert [w.get("type") for w in wedges] == ["crescendo", "stop"]
    assert children.index("direction") < children.index("note")
    assert children[-1] == "direction"  # the stop comes after the notes
    assert [d.findtext("offset") for d in root.iter("direction")] == ["3", None]


def test_a_hairpin_may_end_after_a_first_voice_that_is_short() -> None:
    from finale_file_parser.ir import Wedge

    whole = _note(duration=Fraction(1), written_duration=Fraction(1))
    measure = Measure(
        number=1,
        voices=(Voice(number=1, events=(whole,)), Voice(number=2, events=(_note(),))),
        wedges=(Wedge("crescendo", 1, Fraction(0)), Wedge("stop", 1, Fraction(1))),
    )
    root = _tree(Score(parts=(Part(id="P1", name="P", measures=(measure,)),)))
    # Written after the second voice, which ends at one quarter: three more to the measure's end.
    assert [d.findtext("offset") for d in root.iter("direction")] == [None, "3"]


def test_a_drawn_line_is_dashes_or_a_bracket_with_its_hooks() -> None:
    from finale_file_parser.ir import LineEnd

    half = Fraction(1, 2)
    measure = Measure(
        number=1,
        voices=(Voice(number=1, events=(_note(),)),),
        lines=(
            LineEnd("start", 1, Fraction(0), dashed=True, plain=True),
            LineEnd("stop", 1, half, dashed=True, plain=True),
            LineEnd("start", 2, Fraction(0), above=False),
            LineEnd("stop", 2, half, hook="down", above=False),
        ),
    )
    root = _tree(Score(parts=(Part(id="P1", name="A", measures=(measure,)),)))
    assert [e.attrib for e in root.iter("dashes")] == [
        {"type": "start", "number": "1"},
        {"type": "stop", "number": "1"},
    ]
    assert [e.attrib for e in root.iter("bracket")] == [
        {"type": "start", "number": "2", "line-end": "none", "line-type": "solid"},
        {"type": "stop", "number": "2", "line-end": "down"},
    ]


def test_a_silent_note_is_a_cue_of_its_own_size_without_a_sounding_tie() -> None:
    silent = Pitch(step="C", alteration=0, octave=4, silent=True, tie_start=True)
    small = Pitch(step="C", alteration=0, octave=4, size="cue", tie_end=True)
    root = _tree(_score(replace(_note(), pitches=(silent,)), replace(_note(), pitches=(small,))))
    first, second = list(root.iter("note"))
    assert [child.tag for child in first][:3] == ["cue", "pitch", "duration"]
    assert first.find("tie") is None
    assert first.find("notations/tied") is not None
    sizes = [value.get("size") for note in (first, second) for value in note.iter("type")]
    assert sizes == ["full", "cue"]
    assert second.find("cue") is None


def test_a_slide_stands_on_the_note_it_names() -> None:
    from finale_file_parser.ir import SlideEnd

    chord = (
        Pitch(step="C", alteration=0, octave=4),
        Pitch(step="E", alteration=0, octave=4),
    )
    root = _tree(
        _score(
            replace(_note(), pitches=chord, slides=(SlideEnd("start", 7, 1),)),
            replace(_note(), slides=(SlideEnd("stop", 7, 0),)),
        )
    )
    marks = [
        (note.findtext("pitch/step"), e.get("type"), e.get("number"))
        for note in root.iter("note")
        for e in note.iter("slide")
    ]
    assert marks[0] == ("E", "start", "1")
    assert [mark[1:] for mark in marks[1:]] == [("stop", "1")]


def test_a_word_extension_ends_where_the_source_says() -> None:
    sung = Lyric(number=1, text="ah", extend=True, extend_length=1, extend_events=2)
    assert _held(_sung(sung), _sung(), _sung(), _sung()) == ["start", "continue", "stop", ""]


def test_overlapping_wedges_on_one_staff_get_different_numbers() -> None:
    from finale_file_parser.enigma.document import EnigmaDocument, OthersPool, Pool, Record
    from finale_file_parser.enigma.hairpins import wedges_by_measure

    def hairpin(n: int, start: int, end: int) -> Record:
        return Record(
            tag="hairpin",
            attrs={"cmper": str(n)},
            text="",
            fields={
                "kind": "crescendo",
                "staff": "1",
                "startMeasure": str(start),
                "startEdu": "0",
                "endMeasure": str(end),
                "endEdu": "0",
            },
        )

    empty = Pool(records=())
    document = EnigmaDocument(
        version="",
        header=empty,
        mappings=empty,
        options=empty,  # type: ignore[arg-type]
        others=OthersPool(records=(hairpin(1, 1, 3), hairpin(2, 2, 4))),
        details=empty,  # type: ignore[arg-type]
        entries=empty,  # type: ignore[arg-type]
        texts=empty,  # type: ignore[arg-type]
    )
    wedges = wedges_by_measure(document)
    assert [(w.kind, w.number) for w in wedges[(1, 1)]] == [("crescendo", 1)]
    assert [(w.kind, w.number) for w in wedges[(1, 2)]] == [("crescendo", 2)]


def test_wedge_ends_on_one_division_keep_their_stored_order() -> None:
    """Dotted halves, two divisions to a quarter: the stop at 1.37 and the start at 1.42 meet."""
    from finale_file_parser.ir import Wedge

    long = _note(duration=Fraction(3, 8), written_duration=Fraction(3, 8), dots=1)
    measure = Measure(
        number=1,
        voices=(Voice(number=1, events=(long, long)),),
        wedges=(
            Wedge("crescendo", 1, Fraction(0)),
            Wedge("stop", 1, Fraction(1400, 4096)),
            Wedge("diminuendo", 1, Fraction(1450, 4096)),
            Wedge("stop", 1, Fraction(3000, 4096)),
        ),
    )
    root = _tree(Score(parts=(Part(id="P1", name="P", measures=(measure,)),)))
    ends = [
        (d.find("direction-type/wedge").get("type"), d.findtext("offset"))
        for d in root.iter("direction")
    ]
    assert ends == [("crescendo", None), ("stop", "3"), ("diminuendo", "3"), ("stop", None)]


def test_hairpins_meeting_in_one_measure_get_different_numbers() -> None:
    from finale_file_parser.enigma.document import EnigmaDocument, OthersPool, Pool, Record
    from finale_file_parser.enigma.hairpins import wedges_by_measure

    def hairpin(kind: str, start: int, end: int) -> Record:
        return Record(
            tag="hairpin",
            attrs={"cmper": str(start)},
            text="",
            fields={
                "kind": kind,
                "staff": "1",
                "startMeasure": "1",
                "startEdu": str(start),
                "endMeasure": "1",
                "endEdu": str(end),
            },
        )

    empty = Pool(records=())
    document = EnigmaDocument(
        version="",
        header=empty,
        mappings=empty,
        options=empty,  # type: ignore[arg-type]
        others=OthersPool(
            records=(hairpin("crescendo", 0, 1400), hairpin("diminuendo", 1450, 3000))
        ),
        details=empty,  # type: ignore[arg-type]
        entries=empty,  # type: ignore[arg-type]
        texts=empty,  # type: ignore[arg-type]
    )
    numbers = {(w.kind, w.number) for w in wedges_by_measure(document)[(1, 1)]}
    assert numbers == {("crescendo", 1), ("diminuendo", 2), ("stop", 1), ("stop", 2)}


def test_two_hairpins_over_one_held_note_both_span_it() -> None:
    """A whole note: the diminuendo is not pushed to the measure's end, where it would vanish."""
    from finale_file_parser.ir import Wedge

    whole = _note(duration=Fraction(1, 1), written_duration=Fraction(1, 1))
    measure = Measure(
        number=1,
        voices=(Voice(number=1, events=(whole,)),),
        wedges=(
            Wedge("crescendo", 1, Fraction(0)),
            Wedge("stop", 1, Fraction(1800, 4096)),
            Wedge("diminuendo", 2, Fraction(2000, 4096)),
            Wedge("stop", 2, Fraction(3900, 4096)),
        ),
    )
    root = _tree(Score(parts=(Part(id="P1", name="P", measures=(measure,)),)))
    starts = [w for w in root.iter("wedge") if w.get("type") != "stop"]
    assert [(w.get("type"), w.get("number")) for w in starts] == [
        ("crescendo", "1"),
        ("diminuendo", "2"),
    ]


def test_a_chord_symbol_is_written_before_its_note() -> None:
    from finale_file_parser.ir import Harmony

    harmony = Harmony("B", -1, "minor-seventh", text="m7", bass_step="E", bass_alter=-1)
    root = _tree(_score(_note(harmonies=(harmony,))))
    measure = root.find("part/measure")
    assert measure is not None
    children = [child.tag for child in measure]
    assert children.index("harmony") < children.index("note")
    node = measure.find("harmony")
    assert node is not None
    assert node.findtext("root/root-step") == "B"
    assert node.findtext("root/root-alter") == "-1"
    kind = node.find("kind")
    assert kind is not None
    assert (kind.text, kind.get("text")) == ("minor-seventh", "m7")
    assert node.findtext("bass/bass-step") == "E"
    assert node.findtext("bass/bass-alter") == "-1"


def test_a_chord_note_outside_the_kind_is_a_degree() -> None:
    from finale_file_parser.ir import Harmony, HarmonyDegree

    harmony = Harmony("C", 0, "dominant", degrees=(HarmonyDegree(9, -1, "add"),))
    node = _tree(_score(_note(harmonies=(harmony,)))).find("part/measure/harmony")
    assert node is not None
    assert [child.text for child in node.findall("degree/*")] == ["9", "-1", "add"]


def _laid_out_score() -> Score:
    def measure(number: int, **kwargs: object) -> Measure:
        return Measure(
            number=number,
            voices=(Voice(number=1, events=(_note(),)),),
            **kwargs,  # type: ignore[arg-type]
        )

    layout = Layout(
        page=PageGeometry(
            height=3367, width=2381, top=186, left=217, bottom=30, right=117, percent=50
        ),
        systems=(
            SystemGeometry(first_measure=1, top=0, above=227, percent=100),
            SystemGeometry(first_measure=2, top=0, above=340, percent=100),
        ),
        system_starts=(1, 2),
        staff_gap=129,
        page_text=(PageText(text="Title", x=-48, y=185, size=22, align="center"),),
    )
    part = Part(
        id="P1",
        name="Flute",
        measures=(measure(1, width=600), measure(2, new_system=True), measure(3, new_page=True)),
    )
    return Score(parts=(part,), layout=layout)


def test_layout_off_is_the_export_of_a_score_without_layout() -> None:
    plain = Score(
        parts=tuple(
            Part(
                id=p.id,
                name=p.name,
                measures=tuple(Measure(number=m.number, voices=m.voices) for m in p.measures),
            )
            for p in _laid_out_score().parts
        )
    )
    assert to_musicxml(_laid_out_score(), layout=False) == to_musicxml(plain)


def test_layout_on_writes_defaults_credit_breaks_and_widths() -> None:
    root = _tree(_laid_out_score())
    assert root.findtext("./defaults/scaling/millimeters") == "4.23"
    assert root.findtext("./defaults/page-layout/page-height") == "2805.83"
    assert root.findtext("./defaults/page-layout/page-margins/left-margin") == "180.83"
    assert root.findtext("./defaults/staff-layout/staff-distance") == "53.75"
    credit = root.find("./credit/credit-words")
    assert credit is not None
    assert credit.text == "Title"
    assert credit.get("justify") == "center"
    measures = root.findall("./part/measure")
    # 600 EVPU is 250 tenths, and the piece's first measure also holds the clef, key (none) and
    # time signature NotePad counts into a system's first width: 41 + 30 tenths
    assert measures[0].get("width") == "321"
    assert measures[0].find("print") is None
    assert measures[1].find("print") is not None
    assert measures[1].find("print").get("new-system") == "yes"
    assert measures[2].find("print").get("new-page") == "yes"
    # print is the first child, as the schema requires
    assert measures[1][0].tag == "print"


def _with_systems(*systems: SystemGeometry, **kwargs: object) -> ET.Element:
    base = _laid_out_score()
    assert base.layout is not None
    layout = replace(base.layout, systems=systems, **kwargs)  # type: ignore[arg-type]
    root: ET.Element = _tree(replace(base, layout=layout))
    return root


def test_a_system_distance_counts_the_room_below_the_system_before() -> None:
    """(200 + 80 + 24 - 96) EVPU at 2.4 a tenth; the last system heads a page."""
    root = _with_systems(
        SystemGeometry(first_measure=1, top_stored=-48, bottom_stored=-200),
        SystemGeometry(first_measure=2, top_stored=-80, above_stored=-24, bottom_stored=-200),
        SystemGeometry(first_measure=3, top_stored=-72),
        staff_tops=((1, 0),),
    )
    line, page = root.findall("part/measure/print")
    assert line.findtext("system-layout/system-distance") == "86.67"
    assert page.findtext("system-layout/top-system-distance") == "30"
    assert page.find("system-layout/system-distance") is None
    assert root.findtext("defaults/system-layout/top-system-distance") == "20"


def test_a_small_staff_and_a_first_staff_below_the_systems_top() -> None:
    root = _with_systems(
        SystemGeometry(first_measure=1, bottom_stored=-200, staff_height=80),
        SystemGeometry(first_measure=2, top_stored=-68, staff_height=80),
        SystemGeometry(first_measure=3, staff_height=80),
        staff_tops=((1, 20),),
    )
    assert root.findtext("part/measure/print/system-layout/system-distance") == "85.67"


def test_a_reduced_system_keeps_its_distances_in_its_own_tenths() -> None:
    root = _with_systems(
        SystemGeometry(first_measure=1, bottom_stored=-200, percent=50),
        SystemGeometry(first_measure=2, top_stored=-60, above_stored=-36, percent=50),
        SystemGeometry(first_measure=3, percent=50),
        staff_tops=((1, 0), (2, 240)),
    )
    # the room above, 96 EVPU, is stored unreduced: 192 at half size, and 200 - 96 below
    found = root.findtext("part/measure/print/system-layout/system-distance")
    assert found is not None and round(float(found), 1) == round((192 + 104) / 2.4, 1)
    assert root.findtext("defaults/staff-layout/staff-distance") == "60"


def test_a_reduced_last_staff_leaves_more_room_below() -> None:
    def distance(percent: int) -> float:
        first = SystemGeometry(first_measure=1, bottom_stored=-200, last_percent=percent)
        root = _with_systems(
            first, SystemGeometry(first_measure=2), SystemGeometry(first_measure=3)
        )
        return float(root.findtext("part/measure/print/system-layout/system-distance") or 0)

    assert distance(75) - distance(100) == 10


def test_systems_laid_out_anew_have_the_default_distances() -> None:
    root = _with_systems(
        SystemGeometry(first_measure=1, percent=50),
        staff_tops=((1, 12),),
        new_system=SystemGeometry(
            first_measure=0, top_stored=-60, bottom_stored=-144, above_stored=-24
        ),
    )
    line, page = root.findall("part/measure/print")
    # above: 60 + 24, twice as many at half size, and 12; below: 144 - 96
    assert line.findtext("system-layout/system-distance") == "95"
    assert page.findtext("system-layout/top-system-distance") == "75"
    assert root.findtext("defaults/system-layout/system-distance") == "95"


def test_the_staff_distance_is_the_usual_one() -> None:
    root = _with_systems(
        SystemGeometry(first_measure=1),
        SystemGeometry(first_measure=2, percent=50, staff_tops=((1, 0), (2, 192))),
        staff_tops=((1, 0), (2, 240), (3, 432)),
    )
    # 144 and 96 EVPU in the first system, 96 in the second: 60, 40 and 40 tenths
    assert root.findtext("defaults/staff-layout/staff-distance") == "40"


def test_a_staff_with_another_distance_says_it_where_a_system_starts() -> None:
    def part(name: str, gaps: tuple[tuple[int, int], ...] = ()) -> Part:
        measures = tuple(
            Measure(number=n, voices=(), new_system=n == 2)  # two systems of a bar
            for n in (1, 2)
        )
        return Part(id=name, name=name, measures=measures, staff_gaps=gaps)

    layout = Layout(
        page=PageGeometry(height=3168, width=2448),
        systems=(SystemGeometry(first_measure=1), SystemGeometry(first_measure=2)),
        staff_tops=((1, 0), (2, 192), (3, 384)),
    )
    parts = (part("P1"), part("P2", ((1, 96), (2, 240))), part("P3", ((1, 96), (2, 96))))
    root = ET.fromstring(to_musicxml(Score(parts=parts, layout=layout)).decode())
    found = [
        (p.get("id"), m.get("number"), m.findtext("print/staff-layout/staff-distance"))
        for p in root.iter("part")
        for m in p.iter("measure")
        if m.find("print/staff-layout") is not None
    ]
    assert found == [("P2", "2", "100")]
    bare = ET.fromstring(to_musicxml(Score(parts=parts, layout=layout), layout=False).decode())
    assert bare.find(".//staff-layout") is None


def test_distances_are_left_out_where_the_breaks_are_not_the_files_systems() -> None:
    root = _with_systems(SystemGeometry(first_measure=1), SystemGeometry(first_measure=2))
    assert len(root.findall("part/measure/print")) == 2
    assert root.find("part/measure/print/system-layout") is None


def test_offsets_stand_on_a_time_step_of_musescore() -> None:
    from finale_file_parser.export.musicxml import _round_offsets

    part = ET.fromstring(
        "<part><measure><attributes><divisions>1024</divisions></attributes>"
        "<direction><offset>178</offset></direction><direction><offset>-5</offset></direction>"
        "</measure><measure><attributes><divisions>12</divisions></attributes>"
        "<direction><offset>7</offset></direction></measure></part>"
    )
    _round_offsets(part)
    assert [offset.text for offset in part.iter("offset")] == ["192", "0", "7"]


def test_the_shortest_notes_have_their_value() -> None:
    """Without it MuseScore 4.7.5 takes them for whole bars and its saved score does not open."""
    for length, name in ((512, "512th"), (1024, "1024th")):
        root = _tree(
            _score(_note(duration=Fraction(1, length), written_duration=Fraction(1, length)))
        )
        assert root.findtext("part/measure/note/type") == name


def test_a_smaller_staff_height_shrinks_the_scaling_and_grows_the_page_in_tenths() -> None:
    base = _laid_out_score()
    assert base.layout is not None
    small = Score(
        parts=base.parts,
        layout=Layout(
            page=PageGeometry(height=3367, width=2381, percent=100),
            systems=(SystemGeometry(first_measure=1, staff_height=82),),
        ),
    )
    root = _tree(small)
    assert root.findtext("./defaults/scaling/millimeters") == "7.23"  # 82 / 288 inch
    assert root.findtext("./defaults/page-layout/page-height") == "1642.44"  # 3367 * 40 / 82
    # measure widths keep the nominal 40 / 96 (NotePad does too)
    assert root.find("./part/measure").get("width") == "321"


def test_the_page_margins_are_those_of_the_second_page_when_there_is_one() -> None:
    page = PageGeometry(
        height=2880, width=2880, top=144, left=100, bottom=144, right=144,
        later_margins=(144, 288, 144, 144),
    )  # fmt: skip
    layout = Layout(page=page, systems=(SystemGeometry(first_measure=1),))
    root = _tree(Score(parts=_laid_out_score().parts, layout=layout))
    assert root.findtext("./defaults/page-layout/page-margins/left-margin") == "120"  # 288 evpu


def test_a_page_without_margins_still_writes_them_as_zero() -> None:
    layout = Layout(page=PageGeometry(height=2880, width=2880), systems=())
    root = _tree(Score(parts=_laid_out_score().parts, layout=layout))
    assert root.findtext("./defaults/page-layout/page-margins/top-margin") == "0"


def test_a_score_with_no_layout_exports_the_same_either_way() -> None:
    score = _score(_note())
    assert to_musicxml(score) == to_musicxml(score, layout=False)


def test_a_tempo_tool_change_is_played_and_not_printed() -> None:
    from finale_file_parser.ir import Tempo

    root = _tree(_score(_note(), tempos=(Tempo(Fraction(0), 60.0), Tempo(Fraction(1, 4), 79.5))))
    directions = root.findall("part/measure/direction")
    assert [d.find("sound").get("tempo") for d in directions] == ["60", "79.5"]
    assert root.find(".//metronome") is None
    assert directions[0].findtext("direction-type/words") == ""
    assert directions[0].find("offset") is None
    # The cursor goes to the place and back: a reader keeps one tempo per place it reads from.
    measure = root.find("part/measure")
    assert measure is not None
    order = [child.tag for child in measure]
    assert order[order.index("forward") :][:3] == ["forward", "direction", "backup"]
    assert measure.findtext("forward/duration") == measure.findtext("backup/duration")


def test_two_tempo_words_in_a_measure_stand_at_their_own_places() -> None:
    slow = _expr(text="slower", marking=None, tempo=60, offset=Fraction(1, 4))
    fast = _expr(text="faster", marking=None, tempo=90, offset=Fraction(1, 2))
    root = _tree(_score(_note(), _note(), _note(), expressions=(slow, fast)))
    assert [int(f.findtext("duration")) for f in root.findall("part/measure/forward")] == [1, 2]
    assert root.find(".//direction/offset") is None


def test_one_place_has_one_tempo_and_all_words() -> None:
    marks = (
        _expr(text="slower", marking=None, tempo=60),
        _expr(text="quiet", marking=None, tempo=70, offset=Fraction(1, 64)),
    )
    directions = _tree(_score(_note(), expressions=marks)).findall("part/measure/direction")
    assert [d.findtext("direction-type/words") for d in directions] == ["slower", "quiet"]
    assert [d.find("sound") is not None for d in directions] == [False, True]


def test_a_staff_expression_is_written_before_its_note() -> None:
    root = _tree(_score(_note(expressions=(Expression(text="a2", category=""),))))
    measure = root.find("part/measure")
    assert measure is not None
    children = [child.tag for child in measure]
    assert children.index("direction") < children.index("note")
    assert measure.findtext("direction/direction-type/words") == "a2"


def test_a_trill_line_is_written_in_order_with_its_number() -> None:
    marks = (("start", 1), ("stop", 1))
    root = _tree(_score(_note(ornaments=("trill-mark",), wavy_lines=marks)))
    ornaments = root.find("part/measure/note/notations/ornaments")
    assert [(e.tag, e.get("type"), e.get("number")) for e in ornaments] == [
        ("trill-mark", None, None),
        ("wavy-line", "start", "1"),
        ("wavy-line", "stop", "1"),
    ]


def test_a_trill_mark_is_an_ornament() -> None:
    root = _tree(_score(_note(ornaments=("trill-mark",))))
    assert root.find("part/measure/note/notations/ornaments/trill-mark") is not None


def test_layout_on_repeats_a_later_page_block_with_its_page_number() -> None:
    score = _laid_out_score()
    assert score.layout is not None
    number = PageText(
        text="- {page} -", x=0, y=10, size=12, align="center", first_page=2, bottom=True
    )
    score = replace(
        score, layout=replace(score.layout, page_text=(*score.layout.page_text, number))
    )
    credits = [
        (c.get("page"), c.findtext("credit-words"), c.find("credit-words").get("valign"))
        for c in _tree(score).findall("./credit")
    ]
    assert credits == [("1", "Title", "top"), ("2", "- 2 -", "bottom")]
    # NotePad types a block with the page-number insert, and only that one
    types = [c.findtext("credit-type") for c in _tree(score).findall("./credit")]
    assert types == [None, "page number"]


def test_page_text_states_the_size_of_every_piece() -> None:
    score = _laid_out_score()
    assert score.layout is not None
    runs = (TextRun("Seite ", size=12, bold=True), TextRun("{page}", size=18, underline=True))
    head = PageText(text="Seite {page}", x=0, y=10, size=12, align="left", bottom=True, runs=runs)
    score = replace(score, layout=replace(score.layout, page_text=(head,)))
    first, second = _tree(score).findall("./credit[@page='1']/credit-words")
    assert (first.text, first.get("font-weight"), first.get("underline")) == (
        "Seite ",
        "bold",
        None,
    )
    assert (second.text, second.get("underline"), second.get("default-x")) == ("1", "1", None)
    assert float(second.get("font-size", "")) == 1.5 * float(first.get("font-size", ""))


def _grand(*, one_part: bool = True) -> Score:
    def part(part_id: str, step: str, clef: str, line: int) -> Part:
        measure = Measure(
            number=1,
            clef_sign=clef,
            clef_line=line,
            voices=(Voice(number=1, events=(_note(pitches=(Pitch(step, 4, 0),)),)),),
        )
        return Part(id=part_id, name="Piano" if part_id == "P1" else "Staff 2", measures=(measure,))

    return Score(
        parts=(part("P1", "C", "G", 2), part("P2", "E", "F", 4), part("P3", "G", "G", 2)),
        groups=(PartGroup(part_ids=("P1", "P2"), symbol="brace", one_part=one_part),),
    )


def test_a_one_part_brace_pair_is_one_part_with_two_staves() -> None:
    tree = _tree(_grand())
    assert [p.get("id") for p in tree.findall("part")] == ["P1", "P3"]
    assert len(tree.findall("part-list/score-part")) == 2
    assert tree.find("part-list/part-group") is None
    first = tree.find("part/measure")
    assert first is not None
    assert first.findtext("attributes/staves") == "2"
    assert [(c.get("number"), c.findtext("sign")) for c in first.findall("attributes/clef")] == [
        ("1", "G"),
        ("2", "F"),
    ]
    assert [c.tag for c in first if c.tag in ("note", "backup")] == ["note", "backup", "note"]
    assert [n.findtext("staff") for n in first.findall("note")] == ["1", "2"]
    assert first.findtext("backup/duration") == first.findtext("note/duration")


def test_a_single_staff_part_has_no_staff_numbers() -> None:
    last = _tree(_grand()).findall("part")[1]
    assert last.find("measure/attributes/staves") is None
    assert last.find("measure/note/staff") is None
    assert last.find("measure/attributes/clef").get("number") is None


def test_a_pair_that_is_not_one_part_keeps_its_brace_and_two_parts() -> None:
    tree = _tree(_grand(one_part=False))
    assert len(tree.findall("part")) == 3
    assert tree.find("part-list/part-group") is not None


def test_grand_staff_can_be_turned_off() -> None:
    tree = DET.fromstring(to_musicxml(_grand(), grand_staff=False).decode())
    assert len(tree.findall("part")) == 3
    assert tree.find("part-list/part-group") is not None


def _with_text(*texts: PageText, **page: Any) -> Score:
    score = _laid_out_score()
    assert score.layout is not None and score.layout.page is not None
    layout = replace(score.layout, page_text=texts, page=replace(score.layout.page, **page))
    return replace(score, layout=layout)


def _credits(score: Score) -> list[tuple[str | None, str | None]]:
    return [(c.get("page"), c.findtext("credit-words")) for c in _tree(score).findall("./credit")]


def test_a_3x_block_places_the_baseline_from_the_pos_margins_and_adds_the_ascent() -> None:
    block = PageText(text="T", x=72, y=-75, size=20, align="left", baseline=True)
    score = _with_text(block, percent=100, text_margins=(144, 144, 144, 144))
    words = _tree(score).find("./credit/credit-words")
    assert words is not None
    per_paper = 40 / 96
    assert float(words.get("default-x", "")) == round((144 + 72) * per_paper, 2)
    expected = (3367 - 144 - 75) * per_paper + 0.91 * 20 * 4 * per_paper
    assert abs(float(words.get("default-y", "")) - expected) < 0.01


def test_a_3x_block_set_from_the_bottom_lifts_from_the_margin_and_sits_below_its_baseline() -> None:
    # stored y 75 is 75 EVPU *above* the bottom margin; `default-y` is the foot of the box, 0.27 em
    # below the baseline (piece 2087: 57 + 150 x 0.68 - 8.8 = 150.2 EVPU, NotePad 150.1)
    block = PageText(text="Seite", x=0, y=75, size=12, align="center", bottom=True, baseline=True)
    score = _with_text(block, percent=100, text_margins=(144, 144, 144, 144))
    words = _tree(score).find("./credit/credit-words")
    assert words is not None
    per_paper = 40 / 96
    expected = (144 + 75 - 0.27 * 12 * 4) * per_paper
    assert abs(float(words.get("default-y", "")) - expected) < 0.01


def test_a_block_off_the_paper_is_not_a_credit() -> None:
    above = PageText(text="Twice", x=0, y=7680, size=24, align="center")
    below = PageText(text="Seite 2", x=0, y=-9000, size=12, align="center")
    on = PageText(text="Once", x=0, y=161, size=24, align="center")
    assert _credits(_with_text(above, below, on)) == [("1", "Once")]


def test_blocks_for_every_page_odd_pages_and_a_page_range() -> None:
    every = PageText(text="E", x=0, y=0, size=10, align="left", first_page=0)
    odd = PageText(text="O", x=0, y=0, size=10, align="left", first_page=0, parity=1)
    ranged = PageText(text="R", x=0, y=0, size=10, align="left", first_page=2, last_page=2)
    assert _credits(_with_text(every, odd, ranged)) == [
        ("1", "E"),
        ("1", "O"),
        ("2", "E"),
        ("2", "R"),
    ]


def test_an_alternating_block_is_left_on_even_pages_and_right_on_odd_ones() -> None:
    number = PageText(
        text="{page}", x=0, y=48, size=12, align="alternate", first_page=2, bottom=True
    )
    score = _with_text(number)
    part = score.parts[0]
    third = replace(part.measures[-1], number=4, new_page=True)
    score = replace(score, parts=(replace(part, measures=(*part.measures, third)),))
    words = [c.find("credit-words") for c in _tree(score).findall("./credit")]
    assert [(w.get("justify"), w.text) for w in words if w is not None] == [
        ("left", "2"),
        ("right", "3"),
    ]


def test_a_title_read_off_the_page_is_not_repeated_as_the_work_title() -> None:
    score = _with_text(PageText(text="Title", x=0, y=0, size=10, align="left"))
    derived = replace(score, title="Title", title_derived=True)
    assert _tree(derived).find("work/work-title") is None
    stored = replace(score, title="Title")
    work_title = _tree(stored).find("work/work-title")
    assert work_title is not None and work_title.text == "Title"
    off = to_musicxml(derived, layout=False)
    assert b"<work-title>Title</work-title>" in off


def test_the_staff_scale_takes_the_last_placed_systems_reduction() -> None:
    score = _laid_out_score()
    assert score.layout is not None
    systems = (
        replace(score.layout.systems[0], percent=90),
        replace(score.layout.systems[1], percent=100),
    )
    scaled = replace(score, layout=replace(score.layout, systems=systems))
    full = replace(score, layout=replace(score.layout, systems=systems[::-1]))

    def mm(s: Score) -> float:
        return float(_tree(s).findtext("defaults/scaling/millimeters", ""))

    assert mm(scaled) > mm(full)


def _multi_rest_score() -> Score:
    def part(name: str, count: int | None) -> Part:
        bars = tuple(
            Measure(
                number=n,
                voices=(Voice(number=1, events=(_note(),)),),
                width=0 if n in (3, 4) else 300,
                multi_rest=count if n == 2 else None,
            )
            for n in range(1, 6)
        )
        return Part(id=name, name=name, measures=bars)

    return Score(parts=(part("P1", 3), part("P2", None)), layout=Layout())


def test_a_multi_measure_rest_is_written_on_its_first_bar_as_notepad_does() -> None:
    root = _tree(_multi_rest_score())
    found = [
        (m.get("number"), r.text)
        for m in root.iterfind("part[1]/measure")
        for r in m.iterfind("attributes/measure-style/multiple-rest")
    ]
    assert found == [("2", "3")]
    assert root.find("part[2]//multiple-rest") is None
    attributes = root.find("part[1]/measure[2]/attributes")
    assert attributes is not None and [c.tag for c in attributes] == ["measure-style"]


def test_the_multi_measure_rest_belongs_to_the_layout_option() -> None:
    root = DET.fromstring(to_musicxml(_multi_rest_score(), layout=False).decode())
    assert root.find(".//multiple-rest") is None


def test_a_metronome_expression_is_a_printed_metronome_with_its_tempo() -> None:
    from finale_file_parser.ir import MetronomeMark

    mark = Expression(
        text="q.=55", category="", metronome=MetronomeMark("quarter", 1, 55), tempo=83
    )
    root = _tree(_score(_note(), expressions=(mark,)))
    direction = root.find("./part/measure/direction")
    assert direction is not None
    metronome = direction.find("./direction-type/metronome")
    assert metronome is not None
    assert metronome.get("print-object") is None
    assert metronome.findtext("beat-unit") == "quarter"
    assert metronome.find("beat-unit-dot") is not None
    assert metronome.findtext("per-minute") == "55"
    assert direction.find("./direction-type/words") is None
    sound = direction.find("sound")
    assert sound is not None
    assert sound.get("tempo") == "83"
    assert prints_as_words(mark) is False


def test_a_mark_of_the_upper_staff_is_not_repeated_on_the_second_staff() -> None:
    grand = _grand()
    from finale_file_parser.ir import MetronomeMark

    note = MetronomeMark("quarter", 0, per_minute=112)
    mark = Expression(text="", category="", metronome=note)
    word = Expression(text="rit.", category="")
    marks = (mark, word)
    top = replace(
        grand.parts[0], measures=(replace(grand.parts[0].measures[0], expressions=marks),)
    )
    first = _tree(replace(grand, parts=(top, *grand.parts[1:]))).find("part/measure")
    assert first is not None
    staves = [
        d.findtext("staff")
        for d in first.findall("direction")
        if d.find("direction-type/words") is not None
    ]
    assert staves == ["1"]
    assert len(first.findall("direction/direction-type/metronome")) == 1


def test_a_printed_signature_carries_its_symbol_and_visibility() -> None:
    common = _tree(_score(_note(), time=TimeSignature(4, 4, symbol="common"))).find(".//time")
    assert common is not None and common.get("symbol") == "common"
    unseen = _tree(_score(_note(), time=TimeSignature(4, 4, hidden=True))).find(".//time")
    assert unseen is not None and unseen.get("print-object") == "no"


def test_an_uncounted_measure_is_implicit_and_a_counted_pickup_is_not() -> None:
    """The source's numbering decides; the length only where it says nothing."""
    four = TimeSignature(4, 4)
    uncounted = _tree(_score(_note(), time=four, label="0", counted=False)).find(".//measure")
    counted = _tree(_score(_note(), time=four, label="1")).find(".//measure")
    silent = _tree(_score(_note(), time=four)).find(".//measure")
    assert uncounted is not None and counted is not None and silent is not None
    assert (uncounted.get("number"), uncounted.get("implicit")) == ("0", "yes")
    assert (counted.get("number"), counted.get("implicit")) == ("1", None)
    assert (silent.get("number"), silent.get("implicit")) == ("0", "yes")


def test_a_tuplet_is_written_with_its_own_numbers_bracket_and_ends() -> None:
    """Six in the time of four sixteenths, not three in two."""
    sixteenth = Fraction(1, 16)
    note = _note(
        duration=Fraction(1, 24),
        written_duration=sixteenth,
        tuplet_ratio=Fraction(2, 3),
        tuplet_counts=(6, 4, sixteenth),
    )
    start = TupletMark("start", bracket=True, show_number=False)
    root = _tree(
        _score(
            replace(note, tuplets=(start,)),
            *[note] * 4,
            replace(note, tuplets=(TupletMark("stop"),)),
        )
    )
    assert root.findtext(".//time-modification/actual-notes") == "6"
    assert root.findtext(".//time-modification/normal-notes") == "4"
    assert root.find(".//normal-type") is None
    first, last = root.findall(".//tuplet")
    assert (first.get("bracket"), first.get("show-number")) == ("yes", "none")
    assert last.get("type") == "stop"


def test_a_tuplet_counted_in_another_value_states_it() -> None:
    """A quarter inside a triplet of eighths that lasts one quarter."""
    start = TupletMark("start", actual=(3, EIGHTH), normal=(1, QUARTER))
    root = _tree(
        _score(
            _note(
                duration=Fraction(1, 6),
                tuplet_ratio=Fraction(2, 3),
                tuplet_counts=(3, 2, EIGHTH),
                tuplets=(start,),
            )
        )
    )
    assert root.findtext(".//time-modification/normal-type") == "eighth"
    assert root.findtext(".//tuplet/tuplet-actual/tuplet-type") == "eighth"
    assert root.findtext(".//tuplet/tuplet-normal/tuplet-number") == "1"


def test_a_barline_inside_the_measure_stands_before_its_note() -> None:
    line = MidBarline(QUARTER, "light-light")
    measure = _tree(_score(_note(), _note(), mid_barlines=(line,))).find("./part/measure")
    tags = [child.tag for child in measure if child.tag in ("note", "barline")]
    assert tags == ["note", "barline", "note"]
    barline = measure.find("barline")
    assert barline.get("location") == "middle"
    assert barline.findtext("bar-style") == "light-light"


def test_a_register_is_a_symbol_from_a_staff_or_a_note() -> None:
    name = "accdnRH3RanksOboe"
    mark = Expression(text="", category="", register=name, offset=QUARTER)
    root = _tree(_score(_note(), _note(), expressions=(mark,)))
    assert [e.text for e in root.iter("symbol")] == [name]
    assert root.findtext(".//direction/offset") == "1"
    root = _tree(_score(_note(signs=(Sign("register", "register", text=name),))))
    assert [e.text for e in root.iter("symbol")] == [name]
    assert root.find(".//notations") is None


def test_a_framed_number_on_a_note_is_a_rehearsal_mark() -> None:
    def found(sign: Sign) -> list[tuple[str, str | None, str | None]]:
        kinds = _tree(_score(_note(signs=(sign,)))).iterfind(".//direction-type/*")
        return [(kind.tag, kind.text, kind.get("enclosure")) for kind in kinds]

    square, circle = (
        Sign("rehearsal", "rehearsal", type=t, text="4") for t in ("rectangle", "circle")
    )
    words = Sign("words", "words", type="rectangle", text="a2")
    assert found(square) == [("rehearsal", "4", None)]
    assert found(circle) == [("rehearsal", "4", "circle")]
    assert found(words) == [("words", "a2", "rectangle")]


def test_a_page_with_margins_of_its_own_has_them_in_its_print() -> None:
    page = PageGeometry(
        height=2880, width=2880, default_margins=(144, 144, 144, 144),
        own_margins=((1, (288, 144, -24, 144)), (2, (144, 144, 144, 144))),
    )  # fmt: skip
    layout = Layout(page=page, systems=(SystemGeometry(first_measure=1),))
    root = _tree(Score(parts=_laid_out_score().parts, layout=layout))
    own = root.findall("part/measure/print/page-layout/page-margins")
    assert [[edge.text for edge in margins] for margins in own] == [["60", "60", "120", "-10"]]
    assert root.find("part/measure")[0].tag == "print"
    assert root.findtext("defaults/page-layout/page-margins/top-margin") == "60"


def test_jump_words_are_written_where_they_are_drawn() -> None:
    sound = (("fine", "yes"),)
    jumps = (
        Jump("Fine", sound=sound, at_end=True, at=Fraction(1, 8)),
        Jump("D.C.", at_end=True, at=Fraction(1, 4)),  # at the barline
    )
    measure = Measure(
        number=1,
        voices=(Voice(number=1, events=(_note(duration=Fraction(1, 8)),) * 2),),
        directions=jumps,
    )
    bar = _tree(Score(parts=(Part(id="P1", name="Flute", measures=(measure,)),))).find(
        "./part/measure"
    )
    assert [child.tag for child in bar] == ["attributes", "direction", "note", "note", "direction"]
    fine, back = bar.findall("direction")
    per_quarter = int(bar.findtext("attributes/divisions"))
    assert int(fine.findtext("offset")) * 2 == per_quarter
    assert fine.find("sound").get("fine") == "yes"
    assert back.find("offset") is None
