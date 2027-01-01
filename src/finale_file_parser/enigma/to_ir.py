"""Build the format-neutral IR from a parsed EnigmaXML document.

The `.musx` side of the hub-and-spoke shape in `docs/DECISIONS.md`: this module
knows Enigma, the IR does not know this module, and no exporter knows either. A
`.mus` reader added later produces the same `Score` and every exporter keeps
working.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction
from types import MappingProxyType

from finale_file_parser.enigma.barlines import barline_styles
from finale_file_parser.enigma.beams import BeamedNote, beams_for
from finale_file_parser.enigma.chords import chord_symbols_by_entry, harmony_in_key
from finale_file_parser.enigma.clef import (
    Clef,
    ClefSign,
    clef_definitions,
    clefs_by_measure,
    default_clefs,
    mid_measure_clefs,
)
from finale_file_parser.enigma.cross_staff import cross_staff_by_entry
from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.drawn_endings import with_drawn_endings
from finale_file_parser.enigma.drawn_hairpins import with_drawn_hairpins
from finale_file_parser.enigma.drawn_signs import with_drawn_signs
from finale_file_parser.enigma.drum_staves import DrumStaff, drum_staves
from finale_file_parser.enigma.expressions import (
    EVERY_STAFF,
    SCORE_WIDE_STAFF,
    expressions_by_measure,
    staff_expressions_by_entry,
)
from finale_file_parser.enigma.groups import has_staff_list, staff_groups, staff_order
from finale_file_parser.enigma.hairpins import wedges_by_measure
from finale_file_parser.enigma.jumps import jumps_by_measure
from finale_file_parser.enigma.key import KeySignature, Mode, decode_key
from finale_file_parser.enigma.layout import (
    folded_bars,
    measure_spaces,
    measure_widths,
    multi_rests,
    read_layout,
    staff_gaps,
    staff_hidden,
    staff_sizes,
    system_numbers,
)
from finale_file_parser.enigma.lines import lines_by_measure
from finale_file_parser.enigma.location import effective_keys, locate_entries, unkeyed_staves
from finale_file_parser.enigma.lyrics import Lyric as EnigmaLyric
from finale_file_parser.enigma.lyrics import (
    LyricKind,
    lyric_heights,
    lyrics_by_entry,
    with_extension_ends,
)
from finale_file_parser.enigma.measure_text import measure_texts_by_staff
from finale_file_parser.enigma.music import read_entry
from finale_file_parser.enigma.note_signs import note_signs_by_entry, sign_names
from finale_file_parser.enigma.noteheads import MUSIC_FONT, notehead, noteheads_by_entry
from finale_file_parser.enigma.numbering import measure_labels
from finale_file_parser.enigma.octave_shifts import (
    ShiftSpan,
    octave_shift_marks,
    octave_shift_spans,
)
from finale_file_parser.enigma.pitch import (
    StaffTransposition,
    read_transposition,
    spell_note,
    transpose_key,
)
from finale_file_parser.enigma.playback import with_instruments
from finale_file_parser.enigma.repeats import Repeats, repeats_for
from finale_file_parser.enigma.sizes import NoteSizes, carried_sizes, rest_size, sized
from finale_file_parser.enigma.slurs import slides_by_entry, slurs_by_entry
from finale_file_parser.enigma.staff_measures import staff_keys, staff_times
from finale_file_parser.enigma.staff_styles import undrawn_layers
from finale_file_parser.enigma.stem_sides import (
    LAYER_FIXES_STEMS,
    LAYER_UP,
    StemNote,
    diatonic,
    middle_line,
    stems_up,
)
from finale_file_parser.enigma.tempo import base_tempo, tempos_by_measure
from finale_file_parser.enigma.text import StaffNames, file_info, staff_names
from finale_file_parser.enigma.timesig import (
    PrintedTime,
    printed_time_signatures,
    time_signatures,
)
from finale_file_parser.enigma.timesig import TimeSignature as EnigmaTimeSignature
from finale_file_parser.enigma.trills import TrillLine, trill_lines
from finale_file_parser.enigma.tuplet import (
    PlacedTuplets,
    entry_chain,
    place_tuplets,
    sounded_durations,
    tuplets_by_entry,
)
from finale_file_parser.ir import (
    Event,
    Expression,
    Harmony,
    Jump,
    Layout,
    LineEnd,
    Lyric,
    Measure,
    MidClef,
    OctaveShift,
    Part,
    PartGroup,
    Pitch,
    Score,
    Sign,
    SlideEnd,
    SlurEnd,
    Tempo,
    TimeSignature,
    TupletMark,
    Voice,
    Wedge,
)

__all__ = ["build_score"]

_WHOLE_EDU = 4096
_NO_TRANSPOSITION = StaffTransposition(interval=0, adjust=0)

_CLEF_ANCHORS = {
    ClefSign.G: (-10, 2),
    ClefSign.F: (2, 4),
    ClefSign.C: (-4, 3),
}
"""(adjust, staff line) for each sign's standard clef.

Two `adjust` units move the clef one staff line. Applying that to the corpus clef
table reproduces exactly the nine historically used clefs -- treble, alto, tenor,
bass, both baritones, French violin, mezzo-soprano and soprano. That is why the
rule is trusted rather than merely fitted to the three clefs the corpus selects:
a wrong step would not land on the complete set.
"""

_ADJUST_PER_LINE = 2

_MUSICXML_SIGNS = {
    ClefSign.G: "G",
    ClefSign.F: "F",
    ClefSign.C: "C",
    ClefSign.SHAPE: "percussion",
}


def _clef_line(clef: Clef) -> int | None:
    anchor = _CLEF_ANCHORS.get(clef.sign)
    if anchor is None:
        return None
    if clef.octave_change:
        # An octave clef's adjust is measured from its own glyph; it sits on the standard line.
        return anchor[1]
    anchor_adjust, anchor_line = anchor
    return anchor_line + (clef.adjust - anchor_adjust) // _ADJUST_PER_LINE


@dataclass
class _Cell:
    """What one (staff, measure) holds, gathered in a single pass."""

    events_by_layer: dict[int, list[Event]]
    key_raw: int
    pieces: dict[int, tuple[int, Fraction, bool]] = field(default_factory=dict)
    """The parts of a layer that a second voice interrupts. A second voice (`voice2` entries after
    a `v2Launch` one) and the first-voice entries that follow it are each kept in
    `events_by_layer` under a key of their own (`_V2_KEY_BASE` and up); this maps that key to
    (the layer, the onset in the measure, whether it is the second voice)."""
    starts_beam: dict[int, list[bool]] = field(default_factory=lambda: defaultdict(list))
    """Enigma's beam bit per event, parallel to `events_by_layer`. Kept beside
    the events rather than on them: it is an Enigma detail the IR has no need
    of once the beams themselves are worked out."""
    entry_sizes: dict[int, list[str | None]] = field(default_factory=lambda: defaultdict(list))
    """The size stored for each event's entry, parallel to `events_by_layer`; see `sizes`."""
    entnums: dict[int, list[int]] = field(default_factory=lambda: defaultdict(list))
    """The entry of each event, parallel to `events_by_layer`."""


_V2_KEY_BASE = 100
"""Keys of `_Cell.events_by_layer` from here up are second-voice runs, not layers."""


HIDDEN_SUFFIX = " (hidden in Finale)"
"""Appended to the name of a part made from a staff the score's staff list leaves out."""


def build_score(document: EnigmaDocument, *, hidden_staves: bool = False) -> Score:
    """Convert a parsed EnigmaXML document into the IR.

    One part per staff, measures in order, one IR voice per Finale layer. With `hidden_staves`
    the staves that hold music but that the score's staff list leaves out (and Finale therefore
    does not show) become parts too, after the listed ones, named with `HIDDEN_SUFFIX`.
    """
    location = locate_entries(document)
    chain = entry_chain(document)
    frames = {
        entnum: (places[0].staff, places[0].measure, places[0].layer)
        for entnum, places in location.items()
        if places
    }
    tuplets = tuplets_by_entry(document)
    sounded = sounded_durations(chain, tuplets, frames)
    placed_tuplets = place_tuplets(chain, tuplets, frames)
    records = {int(r.attrs["entnum"]): r for r in document.entries.of_tag("entry")}
    transpositions = _transpositions(document)
    order = {entnum: index for index, entnum in enumerate(chain.order)}
    lyrics = _second_lines(
        _distinct_lyric_numbers(with_extension_ends(lyrics_by_entry(document), document, order))
    )
    slash_flagged = any("slashFlagged" in r.fields for r in document.options.of_tag("graceOptions"))
    chords = chord_symbols_by_entry(document)
    staff_expressions = staff_expressions_by_entry(document)
    slurs = slurs_by_entry(document, location, order)
    slides = slides_by_entry(document, location, order)
    sizes = NoteSizes(document)
    loose_beams = {
        (int(r.attrs["cmper1"]) << 16) | int(r.attrs["cmper2"]): int(str(r.fields["mask"]))
        for r in document.details.of_tag("looseBeams")
    }

    undrawn = undrawn_layers(document)
    held = {
        (int(r.attrs["cmper1"]), int(r.attrs["cmper2"])) for r in document.details.of_tag("gfhold")
    }

    # One pass, in chain order, so a measure's notes come out in playing order
    # rather than document order.
    drums = drum_staves(document)
    heads = noteheads_by_entry(document)
    beam_breaks = {
        (int(r.attrs["cmper1"]) << 16) | int(r.attrs["cmper2"])
        for r in document.details.of_tag("beamBreak")
    }
    crosses = cross_staff_by_entry(document)
    cells: dict[tuple[int, int], _Cell] = {}
    # Per (staff, measure, layer): the second-voice state in this frame, the onset a V2 launch
    # set (waiting for its run) or the key of the run being filled.
    launched: dict[tuple[int, int, int], tuple[str, Fraction | int]] = {}
    current: dict[tuple[int, int, int], int] = {}
    for entnum in chain.order:
        record = records.get(entnum)
        if record is None:
            continue
        # An entry can sound in more than one place -- a mirror. Each placement
        # builds its own event, because the staff decides the transposition and
        # so the spelling: a mirror onto a transposing staff is not the same
        # written note.
        for here in location.get(entnum, ()):
            cell = cells.setdefault(
                (here.staff, here.measure),
                _Cell(events_by_layer=defaultdict(list), key_raw=here.key_signature),
            )
            slot = (here.staff, here.measure, here.layer)
            # Where this layer's entries go: its own list, or a piece started by a second voice.
            target = current.get(slot, here.layer)
            state = launched.get(slot)
            if "voice2" in record.fields and state is not None:
                if state[0] == "launch":
                    target = _V2_KEY_BASE + len(cell.pieces)
                    cell.pieces[target] = (here.layer, Fraction(state[1]), True)
                    launched[slot] = ("run", target)
                else:
                    target = int(state[1])
            else:
                if state is not None and state[0] == "run":
                    # The first voice resumes after the second: its own piece, from where it is.
                    target = _V2_KEY_BASE + len(cell.pieces)
                    onset = _layer_end(cell, here.layer, current.get(slot))
                    cell.pieces[target] = (here.layer, onset, False)
                    current[slot] = target
                    launched.pop(slot)
                elif "v2Launch" not in record.fields:
                    launched.pop(slot, None)
                if "v2Launch" in record.fields:
                    onset = _layer_end(cell, here.layer, target)
                    launched[slot] = ("launch", onset)
            transposition = transpositions.get(here.staff, _NO_TRANSPOSITION)
            cell.starts_beam[target].append("beam" in record.fields)
            cell.entry_sizes[target].append(sizes.of_entry(entnum))
            cell.entnums[target].append(entnum)
            cell.events_by_layer[target].append(
                _event(
                    record=record,
                    key_raw=here.key_signature,
                    transposition=transposition,
                    written_edu=chain.written_edu[entnum],
                    sounded_edu=sounded[entnum],
                    lyrics=lyrics.get(entnum, ()),
                    slash_flagged=slash_flagged,
                    slurs=slurs.get(entnum, ()),
                    slides=_on_notes(slides.get(entnum, ()), record),
                    sizes=sizes,
                    loose_beams=loose_beams.get(entnum, 0),
                    layer=here.layer,
                    expressions=staff_expressions.get(entnum, ()),
                    tuplet_counts=_tuplet_counts(placed_tuplets, entnum),
                    tuplets=_tuplet_marks(placed_tuplets, entnum),
                    drums=drums.get(here.staff),
                    heads=heads.get(entnum, {}),
                    crosses={
                        note: staff
                        for note, staff in crosses.get(entnum, {}).items()
                        if staff != here.staff
                    },
                    harmonies=tuple(
                        harmony_in_key(chord, _written_key(here.key_signature, transposition))
                        for chord in chords.get(entnum, ())
                    ),
                )
            )
            if slot in undrawn:
                events = cell.events_by_layer[target]
                events[-1] = replace(events[-1], hidden=True)

    for cell in cells.values():
        _apply_beams(cell, beam_breaks)
        _apply_tuplet_brackets(cell)
    _apply_note_signs(document, cells)
    repeats = repeats_for(document)
    after_repeat = {
        measure + 1
        for _, measure in cells
        if (bars := repeats.get(measure)) is not None and bars.backward
    }
    _join_ties(cells, after_repeat)
    for cell in cells.values():
        _apply_tremolos(cell)
    _apply_trills(cells, trill_lines(document))

    for (staff, measure), spans in octave_shift_spans(document).items():
        found = cells.get((staff, measure))
        if found is not None:
            _apply_octave_shifts(found, spans)

    signatures = time_signatures(document)
    printed_times = printed_time_signatures(document)
    clef_table = clef_definitions(document)
    clef_at = clefs_by_measure(document)
    names = staff_names(document, literal=True)
    info = file_info(document)
    directions = jumps_by_measure(document)
    barlines = barline_styles(document)
    wedges = wedges_by_measure(document)
    lines = lines_by_measure(document)
    shift_marks = octave_shift_marks(document)
    tempos = tempos_by_measure(document)

    staves = _ordered_staves(document, {staff for staff, _ in cells}, hidden_staves=hidden_staves)
    shown = set(_ordered_staves(document, {staff for staff, _ in cells}))
    expressions = expressions_by_measure(document, set(staves))
    keys = effective_keys(document)
    unkeyed = unkeyed_staves(document)
    own_keys = staff_keys(document)
    own_times = staff_times(document, printed_times)
    numbers = _measure_numbers(keys, cells)
    labels = measure_labels(document, numbers)
    mid_clefs = mid_measure_clefs(document)
    clef_at = _carried_clefs(document, staves, numbers, clef_at, mid_clefs)
    clef_ends = {**clef_at, **{key: mid_clefs[key][-1][1] for key in mid_clefs if key in clef_at}}
    no_repeat_text = {
        int(r.attrs["cmper"])
        for r in document.others.of_tag("staffSpec")
        if "part" not in r.attrs and r.fields.get("noRepeatText") == "1"
    }
    no_time = {
        int(r.attrs["cmper"])
        for r in document.others.of_tag("staffSpec")
        if "part" not in r.attrs and r.fields.get("hideTime") == "1"
    }
    no_key_print = {
        int(r.attrs["cmper"])
        for r in document.others.of_tag("staffSpec")
        if "part" not in r.attrs and r.fields.get("hideKey") == "1"
    }
    quiet = {
        int(r.attrs["cmper"])
        for r in document.others.of_tag("staffSpec")
        if "part" not in r.attrs and r.fields.get("noScoreMarks") == "1"
    }
    expressions = _place_score_wide(expressions, staves, quiet, _shown_staves(document))
    expressions = _move_fermatas(expressions, cells)
    start = base_tempo(document)
    if start is not None and numbers and staves:
        first = numbers[0]
        spoken = any(
            e.tempo and e.offset < _AT_START
            for staff in staves
            for e in expressions.get((staff, first), ())
        ) or any(not tempo.offset for tempo in tempos.get(first, ()))
        spoken = spoken or any(
            e.tempo
            for staff in staves
            if (staff, first) in cells
            for events in cells[staff, first].events_by_layer.values()
            for e in events[0].expressions
        )
        if not spoken:
            tempos[first] = (start, *tempos.get(first, ()))
    for key, texts in measure_texts_by_staff(document).items():
        expressions[key] = texts + expressions.get(key, ())
    octaves = _clef_octaves(staves, numbers, clef_table, clef_at)
    parts = [
        Part(
            id=f"P{staff}",
            # Fall back to a positional label only where the document names no
            # staff, which is most of them: 24 of 84 in the sampled corpus.
            name=(
                names[staff].full or names[staff].abbreviated
                if staff in names
                else f"Staff {staff}"
            )
            + ("" if staff in shown else HIDDEN_SUFFIX),
            abbreviation=names[staff].abbreviated if staff in names else "",
            name_display=names[staff].full_display if staff in names else "",
            abbreviation_display=names[staff].abbreviated_display if staff in names else "",
            name_printed=not (staff in names and names[staff].hidden),
            transpose=_musicxml_transpose(transpositions.get(staff, _NO_TRANSPOSITION)),
            measures=tuple(
                _measure(
                    staff=staff,
                    number=number,
                    previous=numbers[index - 1] if index else None,
                    cells=cells,
                    keys=dict.fromkeys(keys, 0)
                    if staff in unkeyed
                    else _of_staff(keys, own_keys, staff),
                    signatures=_of_staff(
                        signatures,
                        {place: time.signature for place, time in own_times.items()},
                        staff,
                    ),
                    printed_times=_of_staff(printed_times, own_times, staff),
                    time_hidden=staff in no_time,
                    key_hidden=staff in no_key_print,
                    label=labels.get(number, (None, True)),
                    clef_table=clef_table,
                    clef_at=clef_at,
                    clef_ends=clef_ends,
                    mid_clefs=mid_clefs.get((staff, number), ()),
                    repeats=repeats,
                    directions=_shown_jumps(directions, staff, staves, no_repeat_text),
                    hides_repeats=staff in no_repeat_text,
                    barlines=barlines,
                    expressions=expressions,
                    wedges=wedges,
                    lines=lines,
                    octave_shifts=shift_marks,
                    tempos=tempos if staff == staves[0] else None,
                    transposition=transpositions.get(staff, _NO_TRANSPOSITION),
                    clef_octave=octaves.get((staff, number), 0),
                    v2_numbers=_second_voice_numbers(cells, staff),
                    # NotePad 2012 hides the rest of an empty bar under a blank style where the
                    # bar has no frame hold (34 of 34), and shows it where it has one (14 of 14).
                    rest_hidden=(staff, number, 1) in undrawn and (staff, number) not in held,
                )
                for index, number in enumerate(numbers)
            ),
        )
        for staff in staves
    ]
    parts = with_instruments(parts, staves, document, drums)
    looks = {
        int(r.attrs["cmper"]): r.fields
        for r in document.others.of_tag("staffSpec")
        if "part" not in r.attrs
    }
    parts = [
        replace(
            part,
            staff_lines=_line_count(looks.get(staff, {}), part.staff_lines),
            clefs_hidden="hideClefs" in looks.get(staff, {}),
            barlines_hidden="hideBarlines" in looks.get(staff, {}),
        )
        for staff, part in zip(staves, parts, strict=True)
    ]
    layout = read_layout(document)
    drawn = staff_sizes(document, layout, staves)
    gaps = staff_gaps(document, layout, staves)
    hidden = staff_hidden(document, layout, staves)
    parts = [
        replace(
            part,
            staff_sizes=drawn.get(staff, ()),
            staff_gaps=gaps.get(staff, ()),
            staff_hidden=hidden.get(staff, ()),
        )
        for staff, part in zip(staves, parts, strict=True)
    ]
    heights = lyric_heights(document)
    if heights and layout is not None:
        systems = system_numbers(document, layout)
        parts = [
            _with_lyric_heights(part, staff, heights, systems)
            for staff, part in zip(staves, parts, strict=True)
        ]
    parts = [_with_layout(part, layout, measure_widths(document, layout)) for part in parts]
    spaces = measure_spaces(document)
    parts = [with_drawn_signs(with_drawn_hairpins(part, spaces)) for part in parts]
    parts = with_drawn_endings(parts, spaces)
    if layout is not None:
        parts = _fold_rest_runs(parts, document)
    return Score(
        parts=tuple(parts),
        groups=_groups(document, [part.id for part in parts]),
        title=info.get("title", ""),
        title_derived=any(
            r.attrs.get("type") == "title" and "derived" in r.fields
            for r in document.texts.of_tag("fileInfo")
        ),
        work_number=info.get("workNumber", ""),
        composer=info.get("composer", ""),
        lyricist=info.get("lyricist", ""),
        arranger=info.get("arranger", ""),
        layout=layout,
        text_font=_default_font(document, "text"),
        lyric_font=_default_font(document, "lyric"),
        metadata={k: v for k, v in info.items() if k not in _SCORE_INFO},
    )


def _of_staff[T](shared: dict[int, T], own: dict[tuple[int, int], T], staff: int) -> dict[int, T]:
    """What holds in each measure on `staff`: its own value where it has one."""
    mine = {measure: value for (at, measure), value in own.items() if at == staff}
    return {**shared, **mine} if mine else shared


def _clef_octaves(
    staves: list[int],
    numbers: list[int],
    clef_table: dict[int, Clef],
    clef_at: dict[tuple[int, int], int],
) -> dict[tuple[int, int], int]:
    """Octave of the clef in force at each (staff, measure) that has one.

    The written pitch is left as stored: `harm_lev` places the sounding pitch whatever the clef,
    and NotePad 2012 writes it unchanged under an 8-below clef (piece 1501, piece 4841,
    17 staves, against one, file 5467, where it writes the octave lower with an
    octave `<transpose>`). The clef only gains its octave sign.
    """
    out: dict[tuple[int, int], int] = {}
    for staff in staves:
        for number in numbers:
            index = clef_at.get((staff, number))
            clef = clef_table.get(index) if index is not None else None
            octave = clef.octave_change if clef else 0
            if octave:
                out[(staff, number)] = octave
    return out


def _with_layout(part: Part, layout: Layout | None, widths: dict[int, int]) -> Part:
    """`part` with each measure marked where a system or page starts and how wide it is."""
    if layout is None:
        return part
    first = part.measures[0].number if part.measures else None
    return replace(
        part,
        measures=tuple(
            replace(
                measure,
                new_system=measure.number in layout.system_starts and measure.number != first,
                new_page=measure.number in layout.page_starts and measure.number != first,
                width=widths.get(measure.number),
            )
            for measure in part.measures
        ),
    )


_LYRIC_ORIGIN = 48
"""EVPU from a staff's top line to its middle one, where the heights of lyrics count from."""
_EVPU_PER_TENTH = 2.4


def _with_lyric_heights(
    part: Part,
    staff: int,
    heights: dict[tuple[tuple[str, int], int, int], int],
    systems: dict[int, int],
) -> Part:
    """`part` with the height of each line of lyrics: that of the document, of the staff and of
    the staff in one system added up, with the syllable's own shift, smaller on a smaller staff."""
    sizes = dict(part.staff_sizes)
    percent = 100
    measures = []
    for measure in part.measures:
        percent = sizes.get(measure.number, percent)
        system = systems.get(measure.number, 0)

        def placed(lyric: Lyric, system: int = system, percent: int = percent) -> Lyric:
            levels = {(0, 0), (0, staff), (system, staff)}
            found = [
                heights[lyric.track, *level] for level in levels if (lyric.track, *level) in heights
            ]
            if not found:
                return lyric
            height = sum(found) + lyric.lift - _LYRIC_ORIGIN
            return replace(lyric, y=height * percent / 100 / _EVPU_PER_TENTH)

        voices = tuple(
            replace(
                voice,
                events=tuple(
                    replace(event, lyrics=tuple(placed(lyric) for lyric in event.lyrics))
                    if event.lyrics
                    else event
                    for event in voice.events
                ),
            )
            for voice in measure.voices
        )
        measures.append(replace(measure, voices=voices))
    return replace(part, measures=tuple(measures))


def _default_font(document: EnigmaDocument, kind: str) -> tuple[str, int, bool]:
    """The `text` or `lyric` default: name, points, whether those are fixed."""
    for record in document.options.of_tag("defaultFonts"):
        points = field_int(record.fields.get(f"{kind}Size"))
        fixed = record.fields.get(f"{kind}Fixed") == "1"
        return str(record.fields.get(f"{kind}Font", "")), points or 0, fixed
    return "", 0, False


def _fold_rest_runs(parts: list[Part], document: EnigmaDocument) -> list[Part]:
    """Measures folded into a multi-measure rest get width 0, as NotePad exports them.

    The file stores each multi-measure rest (`XI` rows: first bar, and the first bar after it);
    its first bar keeps a width and the others have 0 (500 of 500 sampled NotePad exports list
    exactly the bars the `XI` records cover, Finale 97 to 2006). The first bar of the first part
    also carries the count (`multi_rest`): NotePad writes `<multiple-rest>` in the first part only
    (157 of 157 files with two or more parts).
    """
    zero = folded_bars(document)
    if not zero:
        return parts
    firsts = multi_rests(document)
    return [
        replace(
            part,
            measures=tuple(
                replace(measure, width=0)
                if measure.number in zero
                else replace(measure, multi_rest=firsts.get(measure.number) if index == 0 else None)
                for measure in part.measures
            ),
        )
        for index, part in enumerate(parts)
    ]


_SCORE_INFO = frozenset({"title", "workNumber", "composer", "lyricist", "arranger"})
"""File Info kinds that have a `Score` field of their own; the rest go to `Score.metadata`."""

RESERVED_STAFF = 0x7FFF
"""A staff id Finale reserves rather than lays out: 32767, the same sentinel the
format uses for "to the end" in `staffGroup.endMeas`.

Every one of the 401 corpus documents declares it, and no document treats it as
part of the score:

* it is **never** in the score's instrument list (0 of 401), which is what
  `instUsed` is -- the layout of the staves the score shows;
* it is **never** named by a staff group (0 of 401);
* its `staffSpec` is a template rather than a description of a part -- 401
  documents hold just two distinct bodies, all with the same fixed `instUuid`,
  a one-line `customStaff`, and clefs, key signatures, measure numbers, repeats
  and repeat barlines all hidden;
* in the 398 buildable documents measured when this rule was established, 376
  gave it a single repeated pitch, always in layer 1, and none carried a lyric;
  the final three documents became buildable later and were not part of that
  content count.

It is also the **only** staff in the corpus absent from the instrument list, so
excluding it excludes nothing else. What Finale actually uses it for is not
known and this does not guess; what is established is that it is not a part of
the score, and exporting it put a spurious "Staff 32767" into every file this
project produced. Its entries are still placed by `locate_entries`, so nothing
below the IR is lost.
"""


def _measure_numbers(keys: dict[int, int], cells: dict[tuple[int, int], _Cell]) -> list[int]:
    """Every measure of the score, in order.

    The list comes from `measSpec` -- which `effective_keys` already walks, one
    entry per measure -- and **not** from where the music happens to be. It runs
    1..N with no gaps in all 401 buildable corpus documents and nothing sounds
    outside it, whereas the measures that hold entries omit every bar in which
    the whole ensemble rests: 1,375 of them across 162 documents.

    A document with no `measSpec` at all falls back to the measures that hold
    entries, so a malformed file still exports what it has.
    """
    return sorted(keys) or sorted({measure for _, measure in cells})


def _printed_groups(signature: EnigmaTimeSignature) -> tuple[tuple[int, int], ...]:
    """A composite signature's groups as (beats, beat type), or () if one cannot be printed.

    Each group is a count of one undotted note value; a dotted or odd unit has no single beat
    type, so such a signature keeps only its summed form.
    """
    out = []
    for count, unit in signature.groups:
        if unit & (unit - 1) or unit > _WHOLE_EDU:
            return ()
        out.append((count, _WHOLE_EDU // unit))
    return tuple(out)


def _printed_time(
    here: PrintedTime | None, before: PrintedTime | None, *, hidden: bool
) -> TimeSignature | None:
    """The signature a measure prints: only where it differs from the measure before, printed
    there or not (a 4/4 after an unprinted 3/4 is printed again), and not where it is hidden."""
    if here is None or here.hidden:
        return None
    if before is not None and (before.signature, before.symbol) == (here.signature, here.symbol):
        return None
    return TimeSignature(
        beats=here.signature.numerator,
        beat_type=here.signature.denominator,
        groups=_printed_groups(here.signature),
        symbol=here.symbol,
        hidden=hidden,
    )


def _measure_rest(signature: EnigmaTimeSignature | None) -> Event:
    """One rest filling the bar.

    A part silent through a measure still has that measure -- MusicXML gives
    every part every measure, and a reader that meets a gap in the numbering has
    no way to tell a silent bar from a missing one. Its length is the time
    signature's, which is why this is not just a whole-note rest: a 3/4 measure
    rest lasts 3/4 and has no note value.
    """
    length = (
        Fraction(signature.numerator, signature.denominator)
        if signature is not None
        else Fraction(1)
    )
    return Event(
        duration=length,
        written_duration=length,
        pitches=(),
        is_measure_rest=True,
    )


def _carried_clefs(
    document: EnigmaDocument,
    staves: list[int],
    numbers: list[int],
    clef_at: dict[tuple[int, int], int],
    mid_clefs: dict[tuple[int, int], tuple[tuple[int, int], ...]] | None = None,
) -> dict[tuple[int, int], int]:
    """The clef in force at every (staff, measure), not only where notes are.

    `clefs_by_measure` reads `gfhold`, and a measure a staff rests through has
    no `gfhold` at all -- so without carrying the last one forward a part would
    lose its clef the moment it fell silent, and re-announce it on returning.
    Before the first `gfhold` the staff's own `defaultClef` applies.

    Returns the clef each measure opens with; a clef changed inside a measure carries on.
    """
    defaults = default_clefs(document)
    out = dict(clef_at)
    for staff in staves:
        current = defaults.get(staff, 0)
        for number in numbers:
            current = clef_at.get((staff, number), current)
            out[(staff, number)] = current
            if mid_clefs and (staff, number) in mid_clefs:
                current = mid_clefs[(staff, number)][-1][1]
    return out


def _mid_clefs(
    clef_table: dict[int, Clef], first: int | None, changes: tuple[tuple[int, int], ...]
) -> tuple[MidClef, ...]:
    """The clef changes inside a measure that opens with clef `first`."""
    out: list[MidClef] = []
    for position, index in changes:
        clef = clef_table.get(index)
        sign = _MUSICXML_SIGNS.get(clef.sign) if clef else None
        if clef is not None and sign is not None and index != first:
            out.append(
                MidClef(Fraction(position, 4096), sign, _clef_line(clef), clef.octave_change)
            )
        first = index
    return tuple(out)


def _ordered_staves(
    document: EnigmaDocument, present: set[int], *, hidden_staves: bool = False
) -> list[int]:
    """The staves the score shows, in the order the document lays them out.

    Where the document has the score's instrument list (`instUsed`: every 2011-era file, and
    a 2001-2005 `Iu` list 0) the list decides, and NotePad 2012 agrees with it both ways: a
    listed staff is exported even when it holds no music (file 2691, "Viol II"), and a
    staff with music that the list leaves out is not (file 6954: staves 5-10 hold a part
    extraction's music, the score lists 1, 11 and 12; 10 corpus files, part counts 8 -> 3,
    9 -> 8, ...). The order is not always ascending: 10 corpus documents list their staves in
    an order the staff numbers do not follow.

    Without a list -- a file whose list is not read -- the staves holding music come in
    numeric order. `RESERVED_STAFF`, which every document declares and none lays out, is
    never one. `hidden_staves` adds the staves with music the list leaves out, after the list,
    in numeric order (the user's choice in the plugin; off by default, as Finale shows them).
    """
    listed = [staff for staff in staff_order(document) if staff != RESERVED_STAFF]
    if has_staff_list(document):
        if hidden_staves:
            return listed + sorted(present - set(listed) - {RESERVED_STAFF})
        return listed
    return sorted(present - {RESERVED_STAFF})


def _groups(document: EnigmaDocument, part_ids: list[str]) -> tuple[PartGroup, ...]:
    """Staff groups whose staves form a contiguous run of the score's parts.

    A group is **dropped** where its staves are not contiguous here, which
    happens when the document lays its staves out in an order their numbers do
    not follow: 14 of 230 corpus groups. `build_score` orders parts by staff
    number, so for those documents a `<part-group>` would brace a run of parts
    the score does not group -- worse than no bracket at all. Fixing it properly
    means ordering parts by `staff_order`, which is a change to every part's
    position and belongs in its own slice.
    """
    at = {part_id: index for index, part_id in enumerate(part_ids)}
    named, literal = staff_names(document), staff_names(document, literal=True)
    out: list[PartGroup] = []
    for group in staff_groups(document):
        ids = [f"P{staff}" for staff in group.staves]
        positions = [at[part_id] for part_id in ids if part_id in at]
        if not positions or sorted(positions) != list(range(min(positions), max(positions) + 1)):
            continue
        out.append(
            PartGroup(
                part_ids=tuple(part_ids[index] for index in sorted(positions)),
                symbol=group.symbol,
                barline=group.barline,
                name=group.name,
                abbreviation=group.abbreviation,
                name_shown=not group.name_hidden,
                # NotePad 2012 writes a brace pair as two parts when both staves print a name (162
                # of 163 pairs in 7,395 files) and as one two-staff part otherwise (662 of 672).
                one_part=(
                    group.symbol == "brace"
                    and len(group.staves) == 2
                    and not (
                        _prints_name(literal, group.staves[0])
                        and (_prints_name(named, group.staves[1]) or group.last_staff_named)
                    )
                ),
            )
        )
    return tuple(out)


def _prints_name(names: dict[int, StaffNames], staff: int) -> bool:
    return staff in names and not names[staff].hidden


_AT_START = Fraction(1, 16)
"""A tempo mark nearer to the start of the first measure than this stands at the start: positions
are where a mark was put by hand."""


def _move_fermatas(
    expressions: dict[tuple[int, int], tuple[Expression, ...]], cells: dict[tuple[int, int], _Cell]
) -> dict[tuple[int, int], tuple[Expression, ...]]:
    """`expressions` without the fermatas, which go to the note or rest nearest their position.

    One on a measure without entries stays where it is: there is no event to carry it.
    """
    out = dict(expressions)
    for key, items in expressions.items():
        cell = cells.get(key)
        if cell is None or not any(item.fermata for item in items):
            continue
        for item in items:
            if item.fermata:
                _put_fermata(cell, item.fermata, item.offset)
        # What the fermata plays (a slower tempo) stays, as a mark that prints nothing.
        out[key] = tuple(
            replace(item, fermata=None)
            for item in items
            if not item.fermata or item.tempo or item.plays_velocity or item.program is not None
        )
    return out


def _put_fermata(cell: _Cell, kind: str, target: Fraction) -> None:
    """On the event whose onset is nearest `target`; the lowest layer and the earlier event win."""
    places: list[tuple[Fraction, int, int]] = []
    for layer, events in sorted(cell.events_by_layer.items()):
        onset = cell.pieces[layer][1] if layer in cell.pieces else Fraction(0)
        for index, event in enumerate(events):
            if event.duration:
                places.append((abs(onset - target), layer, index))
            onset += event.duration
    if places:
        _, layer, index = min(places)
        event = cell.events_by_layer[layer][index]
        if kind not in event.fermatas:
            cell.events_by_layer[layer][index] = replace(event, fermatas=(*event.fermatas, kind))


def _onsets(
    cells: dict[tuple[int, int], _Cell], staff: int, measure: int
) -> list[tuple[Fraction, int, int, Event]]:
    """`(onset, key of events_by_layer, index, event)` of what sounds or rests in a measure,
    without grace notes and hidden entries, lowest layer first."""
    cell = cells.get((staff, measure))
    out: list[tuple[Fraction, int, int, Event]] = []
    for key in sorted(cell.events_by_layer) if cell is not None else ():
        assert cell is not None
        onset = cell.pieces[key][1] if key in cell.pieces else Fraction(0)
        for index, event in enumerate(cell.events_by_layer[key]):
            if not event.is_grace and not event.hidden:
                out.append((onset, key, index, event))
            onset += event.duration
    return out


def _layer_of(cell: _Cell, key: int) -> int:
    return cell.pieces[key][0] if key in cell.pieces else key


_MAX_TRILL_LINES = 6
"""Wavy lines on one staff that can be open together: MusicXML numbers them 1 to 6."""


def _apply_trills(cells: dict[tuple[int, int], _Cell], lines: tuple[TrillLine, ...]) -> None:
    """Put each trill sign and wavy line on the notes nearest the two stored positions.

    The start is a note, never a rest, in the lowest layer where two are equally near. The stop is
    in the same layer, on a note or a rest; it is on the start's own note where nothing later is
    nearer. Hidden entries (a trill written out for playback) take neither.
    """
    open_until: dict[tuple[int, int], tuple[int, Fraction]] = {}
    for line in lines:
        starts = [o for o in _onsets(cells, line.staff, line.start_measure) if o[3].pitches]
        if not starts:
            continue
        first = min(starts, key=lambda o: abs(o[0] - line.start))
        cell = cells[line.staff, line.start_measure]
        layer = _layer_of(cell, first[1])
        if line.sign and "trill-mark" not in first[3].ornaments:
            _mark(cell, first, ornaments=(*first[3].ornaments, "trill-mark"))
        where = line.end_measure
        ends: list[tuple[Fraction, int, int, Event]] = []
        while where >= line.start_measure and not ends:
            ends = [
                o
                for o in _onsets(cells, line.staff, where)
                if _layer_of(cells[line.staff, where], o[1]) == layer
                and (where, o[0]) >= (line.start_measure, first[0])
            ]
            where -= 1
        where += 1
        # A measure without entries has no note to stop on: the last one before it does.
        last = (
            min(ends, key=lambda o: abs(o[0] - line.end))
            if where == line.end_measure
            else max(ends, key=lambda o: o[0])
        )
        number = next(
            (
                n
                for n in range(1, _MAX_TRILL_LINES + 1)
                if open_until.get((line.staff, n), (0, Fraction(0)))
                <= (line.start_measure, first[0])
            ),
            None,
        )
        if number is None:
            continue
        open_until[line.staff, number] = (where, last[0])
        _mark_wavy(cell, first, "start", number)
        _mark_wavy(cells[line.staff, where], last, "stop", number)


def _mark(cell: _Cell, place: tuple[Fraction, int, int, Event], **changes: object) -> None:
    _, key, index, _ = place
    events = cell.events_by_layer[key]
    events[index] = replace(events[index], **changes)  # type: ignore[arg-type]


def _mark_wavy(
    cell: _Cell, place: tuple[Fraction, int, int, Event], role: str, number: int
) -> None:
    event = cell.events_by_layer[place[1]][place[2]]
    marks = (*event.wavy_lines, (role, number))
    _mark(cell, place, wavy_lines=marks)


def _apply_octave_shifts(cell: _Cell, spans: tuple[ShiftSpan, ...]) -> None:
    """Move the notes under an 8va or 8vb line to the pitch they sound.

    The file stores the written pitch and the line; NotePad writes the sounding pitch and the line
    (see `octave_shifts`). A note is under a line when its onset is from the line's start to its
    end in this measure, both ends included.
    """
    for events in cell.events_by_layer.values():
        onset = Fraction(0)
        for index, event in enumerate(events):
            moved = sum(
                span.octaves
                for span in spans
                if (span.start is None or onset >= span.start)
                and (span.end is None or onset <= span.end)
            )
            if moved and event.pitches and not event.is_measure_rest:
                events[index] = replace(
                    event,
                    pitches=tuple(replace(p, octave=p.octave + moved) for p in event.pitches),
                )
            onset += event.duration


def _apply_note_signs(document: EnigmaDocument, cells: dict[tuple[int, int], _Cell]) -> None:
    """Put each entry's signs on its events. Their side needs the stems, so the beams and clefs."""
    records = {int(r.attrs["entnum"]): r for r in document.entries.of_tag("entry")}
    up: dict[int, bool] = {}
    sides = _StemSides(document)
    for (staff, measure), cell in cells.items():
        for key, stems in sides.of(cell, staff, measure, records).items():
            for entnum, stem in zip(cell.entnums[key], stems, strict=True):
                up.setdefault(entnum, stem)
    signs = note_signs_by_entry(document, up)
    for cell in cells.values():
        for key, events in cell.events_by_layer.items():
            for index, entnum in enumerate(cell.entnums[key]):
                own = signs.get(entnum)
                if own:
                    marks, fingerings = sign_names(own)
                    events[index] = replace(
                        events[index], articulations=marks, fingerings=fingerings, signs=own
                    )


class _StemSides:
    """The stem directions of a cell's events (`stem_sides`)."""

    def __init__(self, document: EnigmaDocument) -> None:
        self._table = clef_definitions(document)
        self._at = clefs_by_measure(document)
        self._mid = mid_measure_clefs(document)
        self._defaults = default_clefs(document)
        self._layers = {
            int(r.attrs["cmper"]) + 1: int(str(r.fields.get("flags", "0")))
            for r in document.others.of_tag("layerAtts")
        }

    def of(
        self, cell: _Cell, staff: int, measure: int, records: Mapping[int, Record]
    ) -> dict[int, list[bool]]:
        """Per key of `events_by_layer`: whether each event's stem points up."""
        layer_of = {key: cell.pieces[key][0] if key in cell.pieces else key for key in cell.entnums}
        shown = {
            layer_of[key]
            for key, events in cell.events_by_layer.items()
            if any(not event.hidden for event in events)
        }
        out: dict[int, list[bool]] = {}
        for key, events in cell.events_by_layer.items():
            layer, onset, second = cell.pieces.get(key, (key, Fraction(0), False))
            notes: list[StemNote] = []
            for entnum, event in zip(cell.entnums[key], events, strict=True):
                fields = records[entnum].fields
                notes.append(
                    StemNote(
                        steps=tuple(diatonic(p.step, p.octave) for p in event.pitches),
                        middle=self._middle(staff, measure, onset),
                        frozen="upStem" in fields if "freezeStem" in fields else None,
                        beam=event.beams[0].type if event.beams else "",
                        grace=event.is_grace,
                    )
                )
                onset += event.duration
            fixed = False if second else None
            if shown - {layer}:
                flags = self._layers.get(layer, 0)
                fixed = bool(flags & LAYER_UP) if flags & LAYER_FIXES_STEMS else fixed
            out[key] = stems_up(notes, fixed)
        return out

    def _middle(self, staff: int, measure: int, onset: Fraction) -> int:
        index = self._at.get((staff, measure), self._defaults.get(staff))
        for position, changed in self._mid.get((staff, measure), ()):
            if Fraction(position, 4096) <= onset:
                index = changed
        clef = self._table.get(index) if index is not None else None
        if clef is None:
            return middle_line(None, None)
        return middle_line(_MUSICXML_SIGNS.get(clef.sign), _clef_line(clef), clef.octave_change)


def _apply_beams(cell: _Cell, breaks: set[int]) -> None:
    """Replace each layer's events with the same events carrying their beams, and the sizes that
    go with them.

    Beaming is a property of a run of notes, not of one note, so it can only be
    worked out once a layer's events are all in playing order -- which is why
    this is a second pass rather than part of `_event`.
    """
    for layer, events in cell.events_by_layer.items():
        flags = cell.starts_beam[layer]
        notes = [
            BeamedNote(
                written_duration=event.written_duration,
                dots=event.dots,
                is_rest=event.is_rest,
                starts_group=starts,
                is_grace=event.is_grace,
                breaks_secondary=entnum in breaks,
            )
            for event, starts, entnum in zip(events, flags, cell.entnums[layer], strict=True)
        ]
        beamed = [
            replace(event, beams=tuple(beams)) if beams else event
            for event, beams in zip(events, beams_for(notes), strict=True)
        ]
        cell.events_by_layer[layer] = carried_sizes(beamed, cell.entry_sizes[layer])


def _apply_tuplet_brackets(cell: _Cell) -> None:
    """Draw the bracket of a tuplet that has one "unless beamed" where none of its notes is under a
    beam; else it is left open, as NotePad leaves it (two beamed notes after a rest are enough)."""
    for events in cell.events_by_layer.values():
        opened: dict[int, int] = {}
        for index, event in enumerate(events):
            for mark in event.tuplets:
                if mark.role == "start":
                    opened[mark.level] = index
                    continue
                first = opened.pop(mark.level, None)
                if first is None or any(event.beams for event in events[first : index + 1]):
                    continue
                events[first] = replace(
                    events[first],
                    tuplets=tuple(
                        replace(m, bracket=True)
                        if m.role == "start" and m.level == mark.level and m.unless_beamed
                        else m
                        for m in events[first].tuplets
                    ),
                )


_MAX_FIFTHS = 7
_FIFTHS_PER_CYCLE = 12
_STEPS_PER_OCTAVE = 7
_SEMITONES_PER_OCTAVE = 12
_SEMITONES_PER_FIFTH = 7


_BEAM_VALUES = (512, 256, 128, 64, 32, 16)
"""The value in EDU that adds each beam: an eighth the first, a sixteenth the second, ..."""


def _apply_tremolos(cell: _Cell) -> None:
    """Write a tremolo between two notes as one.

    Finale has no such object. A tremolo of two half notes is stored as two 32nds in a tuplet that
    stretches them to a half in all, with the notehead changed and the beams (or all but the first)
    shortened so that they float between the stems. NotePad 2012 writes each note with
    the length of both, `2 in the time of 1`, and the shortened beams as the strokes.
    """
    for events in cell.events_by_layer.values():
        for index in range(len(events) - 1):
            first, second = events[index], events[index + 1]
            pair = _tremolo_pair(first, second)
            if pair is not None:
                events[index], events[index + 1] = pair


def _tremolo_pair(first: Event, second: Event) -> tuple[Event, Event] | None:
    written, ratio = first.written_duration, first.tuplet_ratio
    if (
        ratio is None
        or ratio < 2
        or ratio.denominator != 1
        or ratio.numerator & (ratio.numerator - 1)
    ):
        return None
    opened = [m for m in first.tuplets if m.role == "start"]
    closed = [m for m in second.tuplets if m.role == "stop"]
    if len(first.tuplets) != 1 or len(second.tuplets) != 1 or not opened or not closed:
        return None
    if (second.written_duration, second.tuplet_ratio, second.dots) != (written, ratio, first.dots):
        return None
    if first.is_rest or second.is_rest or len(first.beams) < 1:
        return None
    levels = [
        n for n, edu in enumerate(_BEAM_VALUES[: len(first.beams)], 1) if first.loose_beams & edu
    ]
    if not levels:
        return None
    strokes = str(len(levels))
    pair = []
    for event, role in ((first, "start"), (second, "stop")):
        shown = 2 * event.duration
        pair.append(
            replace(
                event,
                written_duration=shown,
                tuplet_ratio=Fraction(1, 2),
                tuplet_counts=(2, 1, None),
                tuplets=(),
                beams=tuple(beam for beam in event.beams if beam.number not in levels),
                stem=event.stem if shown < 1 else "",
                signs=(*event.signs, Sign("ornament", "tremolo", type=role, text=strokes)),
            )
        )
    return pair[0], pair[1]


def _line_count(look: Mapping[str, object], known: int | None) -> int | None:
    """The lines a `staffSpec` states where they are not five, else `known`."""
    count = field_int(look.get("lineCount"))
    return known if count is None else count


def _join_ties(cells: dict[tuple[int, int], _Cell], after_repeat: set[int] | None = None) -> None:
    """End a tie where the note before, in the same line, starts one on the same pitch.

    TSBIT says a tie starts and is followed as stored. TEBIT also stands on notes that no tie
    reaches (NotePad writes no stop on 185 of 190 whose note before has another pitch), so it does
    not decide: a stop is where the previous entry of the layer (and voice) has the same pitch with
    TSBIT. Grace notes are passed over; an empty measure ends the line.

    Where TEBIT stands and a tie on that pitch, started in this or the measure before in either
    voice of the layer, still has no end, the tie ends there although other notes come between.

    After a backward repeat (a second ending) the start of a tie is further back than the note
    before, so there TEBIT decides for the first entry of the measure.
    """
    last: dict[tuple[int, int, bool], tuple[int, set[tuple[str, int, int]]]] = {}
    unended: dict[tuple[int, int], dict[tuple[str, int, int], int]] = {}
    for staff, measure in sorted(cells):
        cell = cells[staff, measure]
        keys = sorted(
            cell.events_by_layer, key=lambda k: cell.pieces[k][1] if k in cell.pieces else 0
        )
        for key in keys:
            layer, _, second = cell.pieces.get(key, (key, Fraction(0), False))
            line = (staff, layer, second)
            where, open_ties = last.get(line, (measure, set()))
            if where < measure - 1:
                open_ties = set()
            events = cell.events_by_layer[key]
            for index, event in enumerate(events):
                first_after = (
                    index == 0 and measure in (after_repeat or ()) and key not in cell.pieces
                )
                waiting = unended.setdefault((staff, layer), {})
                pitches = tuple(
                    replace(
                        p,
                        tie_end=(p.step, p.octave, p.alteration) in open_ties
                        or (
                            p.tie_end
                            and (
                                first_after
                                or waiting.get((p.step, p.octave, p.alteration), -1) >= measure - 1
                            )
                        ),
                    )
                    for p in event.pitches
                )
                for p in pitches:
                    if p.tie_end:
                        waiting.pop((p.step, p.octave, p.alteration), None)
                    if p.tie_start:
                        waiting[p.step, p.octave, p.alteration] = measure
                if pitches:
                    events[index] = replace(
                        event, pitches=pitches, tie_end=any(p.tie_end for p in pitches)
                    )
                started = {(p.step, p.octave, p.alteration) for p in pitches if p.tie_start}
                open_ties = open_ties | started if event.is_grace else started
            last[line] = (measure, open_ties)


def _musicxml_transpose(transposition: StaffTransposition) -> tuple[int, int, int] | None:
    """`<transpose>` as (diatonic, chromatic, octave-change), or None where the interval is unknown.

    The sounding offset is the negation of the written one, with the whole octaves moved to
    `octave-change`. Interval 1 with alteration +2 (B-flat) gives (-1, -2, 0); interval 8 with
    +2 (a ninth: tenor horn) gives (-1, -2, -1); interval -2 with +3 (E-flat clarinet) gives
    (+2, +3, 0): the three shapes in a Finale-made MusicXML of piece 799.
    A staff whose source does not state an interval (the 2011-era `.mus`) gets None.
    """
    interval = transposition.interval
    if not interval:
        return None
    octaves = int(interval / _STEPS_PER_OCTAVE)
    below = (_SEMITONES_PER_FIFTH * transposition.adjust) % _SEMITONES_PER_OCTAVE
    below += _SEMITONES_PER_OCTAVE * (interval // _STEPS_PER_OCTAVE)
    return (
        octaves * _STEPS_PER_OCTAVE - interval,
        octaves * _SEMITONES_PER_OCTAVE - below,
        -octaves,
    )


def _written_fifths(concert: int, transposition: StaffTransposition) -> int:
    """The key signature a transposing staff prints: the concert key moved `adjust` fifths.

    The shift `spell_note` already applies to the note letters, so signature and accidentals
    agree -- before, notes were spelled in the written key under a concert-key signature. Past
    seven accidentals the staff reads the enharmonic key, twelve fifths away. Checked against
    a Finale-made MusicXML (piece 799): concert -3 with alterations
    2, 2, 3, 2, 2, 0 gives -1, -1, 0, -1, -1, -3, the six keys that file carries.
    """
    fifths = concert + transposition.adjust
    if fifths > _MAX_FIFTHS:
        return fifths - _FIFTHS_PER_CYCLE
    if fifths < -_MAX_FIFTHS:
        return fifths + _FIFTHS_PER_CYCLE
    return fifths


def _transpositions(document: EnigmaDocument) -> dict[int, StaffTransposition]:
    out: dict[int, StaffTransposition] = {}
    for record in document.others.of_tag("staffSpec"):
        if "part" in record.attrs:
            continue
        transposition = read_transposition(record)
        if transposition is not None:
            out[int(record.attrs["cmper"])] = transposition
    return out


def _second_lines(
    lyrics: dict[int, tuple[EnigmaLyric, ...]],
) -> dict[int, tuple[EnigmaLyric, ...]]:
    """The further lines of a verse under one note, numbered below all other lyrics.

    NotePad 2012 writes both halves of such a strophe with the verse's number, and a reader merges
    them.
    """
    top = max((item.number for items in lyrics.values() for item in items), default=0)
    return {
        entnum: tuple(replace(item, number=item.number + item.line * top) for item in items)
        for entnum, items in lyrics.items()
    }


def _distinct_lyric_numbers(
    lyrics: dict[int, tuple[EnigmaLyric, ...]],
) -> dict[int, tuple[EnigmaLyric, ...]]:
    """Chorus and section lines moved above the verses when a note would carry two lyrics
    with one number.

    Enigma numbers its verse, chorus and section tracks separately; MusicXML's `number` has one
    space, and a reader merges two lyrics of one number on a note (piece 6746:
    verse 1 and chorus 1 on 27 notes). Only a document with such a note changes.
    """
    if not any(
        len({item.number for item in items}) < len({(item.kind, item.number) for item in items})
        for items in lyrics.values()
    ):
        return lyrics
    top = max((item.number for items in lyrics.values() for item in items), default=0)
    base = {LyricKind.CHORUS: top, LyricKind.SECTION: top * 2}
    return {
        entnum: tuple(
            replace(item, number=item.number + base[item.kind]) if item.kind in base else item
            for item in items
        )
        for entnum, items in lyrics.items()
    }


def _tuplet_counts(placed: PlacedTuplets, entnum: int) -> tuple[int, int, Fraction | None] | None:
    """MusicXML's actual and normal notes, over all nested tuplets, and the note value counted.

    No value where the notes do not fill the tuplet: two eighths under "3 sixteenths in the
    time of 2" sound 2/3 of their length, but are no three sixteenths. MuseScore refuses the
    file when told otherwise.
    """
    tuplets = placed.covering.get(entnum, ())
    if not tuplets:
        return None
    actual, normal = 1, Fraction(1)
    for tuplet in tuplets:
        actual *= tuplet.symbolic_number
        normal *= tuplet.normal_number
    if normal.denominator != 1:
        return None
    counted = Fraction(tuplets[-1].symbolic_duration, _WHOLE_EDU)
    return actual, normal.numerator, None if entnum in placed.unfilled else counted


_BRACKET_DRAWN = {"yes": True, "no": False}


def _tuplet_marks(placed: PlacedTuplets, entnum: int) -> tuple[TupletMark, ...]:
    marks = []
    for level, tuplet in placed.starts.get(entnum, ()):
        stated = level > 1 or tuplet.symbolic_duration != tuplet.reference_duration
        actual = (tuplet.symbolic_number, Fraction(tuplet.symbolic_duration, _WHOLE_EDU))
        normal = (tuplet.reference_number, Fraction(tuplet.reference_duration, _WHOLE_EDU))
        marks.append(
            TupletMark(
                role="start",
                level=level,
                bracket=_BRACKET_DRAWN.get(tuplet.bracket),
                unless_beamed=tuplet.bracket == "unbeamed",
                show_number=tuplet.shows_number,
                actual=actual if stated else None,
                normal=normal if stated else None,
            )
        )
    marks += [TupletMark(role="stop", level=level) for level in placed.stops.get(entnum, ())]
    return tuple(marks)


def _event(
    *,
    record: Record,
    key_raw: int,
    transposition: StaffTransposition,
    written_edu: int,
    sounded_edu: Fraction,
    lyrics: tuple[EnigmaLyric, ...] = (),
    signs: tuple[Sign, ...] = (),
    slash_flagged: bool = False,
    slurs: tuple[SlurEnd, ...] = (),
    slides: tuple[SlideEnd, ...] = (),
    sizes: NoteSizes | None = None,
    loose_beams: int = 0,
    layer: int = 1,
    harmonies: tuple[Harmony, ...] = (),
    expressions: tuple[Expression, ...] = (),
    tuplet_counts: tuple[int, int, Fraction | None] | None = None,
    tuplets: tuple[TupletMark, ...] = (),
    drums: DrumStaff | None = None,
    heads: Mapping[int, int] = MappingProxyType({}),
    crosses: Mapping[int, int] = MappingProxyType({}),
) -> Event:
    entry = read_entry(record)
    key = decode_key(key_raw)
    pitches = tuple(
        Pitch(
            step=spelled.written.letter,
            octave=spelled.written.octave,
            alteration=spelled.written.alteration,
            accidental_shown=note.show_accidental,
            accidental_parentheses=note.parentheses,
            tie_start=note.tie_start,
            tie_end=note.tie_end,
        )
        for note, spelled in ((n, spell_note(n, key, transposition)) for n in entry.notes)
    )
    written = Fraction(written_edu, _WHOLE_EDU)
    if drums is not None:
        pitches = tuple(drums.pitch(note, hollow=written >= _OPEN_HEAD) for note in entry.notes)
    if heads:
        font = drums.font if drums is not None else MUSIC_FONT
        pitches = tuple(
            _with_head(pitch, heads.get(note.note_id), font, hollow=written >= _OPEN_HEAD)
            for note, pitch in zip(entry.notes, pitches, strict=True)
        )
    stem = _stem(record) if pitches and written < 1 else ""
    if "splitStem" in record.fields and pitches and written < 1:
        stem, pitches = _split_stems(record, pitches)
    if crosses:
        pitches = tuple(
            replace(pitch, on_part=f"P{crosses[note.note_id]}")
            if note.note_id in crosses
            else pitch
            for note, pitch in zip(entry.notes, pitches, strict=True)
        )
    if sizes is not None:
        pitches = tuple(sized(pitches, record, layer, sizes))
    duration = Fraction(sounded_edu) / _WHOLE_EDU
    # A ratio of 1 means no tuplet; recording it anyway would make every note
    # carry a pointless <time-modification>.
    # A grace note takes no time, which is no tuplet either.
    ratio = duration / written if written and duration and duration != written else None
    return Event(
        duration=duration,
        written_duration=written,
        pitches=pitches,
        dots=entry.duration.dots,
        tie_start=any(note.tie_start for note in entry.notes),
        tie_end=any(note.tie_end for note in entry.notes),
        tuplet_ratio=ratio,
        tuplet_counts=tuplet_counts if ratio is not None else None,
        tuplets=tuplets,
        is_grace="graceNote" in record.fields,
        grace_slash="graceNote" in record.fields
        and written <= _FLAGGED
        and (slash_flagged or "slashFlag" in record.fields),
        hidden="isHidden" in record.fields,
        # Verse order, so a multi-verse note emits its lyrics top to bottom.
        lyrics=tuple(
            Lyric(
                number=lyric.number,
                text=lyric.text,
                syllabic=lyric.syllabic.value,
                extend=lyric.extend,
                extend_length=lyric.extend_length,
                extend_events=lyric.extend_events,
                track=lyric.track,
                lift=lyric.offset[1],
                font=lyric.style.font,
                size=lyric.style.size,
                fixed=lyric.style.fixed,
                bold=lyric.style.bold,
                italic=lyric.style.italic,
            )
            for lyric in sorted(lyrics, key=lambda item: item.number)
        ),
        articulations=sign_names(signs)[0],
        slurs=slurs,
        slides=slides if pitches else (),
        loose_beams=loose_beams,
        size=rest_size(record, sizes) if sizes is not None and not pitches else "",
        fingerings=sign_names(signs)[1],
        signs=signs,
        stem=stem,
        tie_side=_tie_side(record),
        harmonies=harmonies,
        expressions=tuple(item for item in expressions if not item.fermata),
        fermatas=tuple(item.fermata for item in expressions if item.fermata),
    )


def _with_head(pitch: Pitch, character: int | None, font: str, *, hollow: bool) -> Pitch:
    """`pitch` with the notehead of a note that has one of its own."""
    if character is None:
        return pitch
    name, filled = notehead(character, font, hollow=hollow)
    return replace(pitch, notehead=name, notehead_filled=filled)


def _written_key(key_raw: int, transposition: StaffTransposition) -> KeySignature:
    """The key a staff is written in: chord symbols name the written notes, as NotePad has them."""
    return transpose_key(decode_key(key_raw), transposition.interval, transposition.adjust)


def _on_notes(ends: tuple[tuple[int, SlideEnd], ...], record: Record) -> tuple[SlideEnd, ...]:
    """Slide ends with the note each names by its id as an index; the first note where the entry
    has no such id."""
    notes = record.fields.get("note", ())
    ids = [
        str(note.fields.get("noteID")) if isinstance(note, Record) else ""
        for note in (notes if isinstance(notes, tuple) else (notes,))
    ]
    return tuple(
        end._replace(note=ids.index(str(note)) if str(note) in ids else 0) for note, end in ends
    )


def _stem(record: Record) -> str:
    """The stem the file fixes: double, or the direction of a frozen stem.

    An unfrozen stem's stored bit is what Finale last computed (right for 91 % of the notes with
    one layer, 75 % with more), and a reader chooses its own better than that. A frozen one is
    right for 99.8 % with one layer (93 % with more, where layers can be paired wrongly). Split
    stems are told per note, by `_split_stems`."""
    if "dblStem" in record.fields:
        return "double"
    if "freezeStem" not in record.fields:
        return ""
    return "up" if "upStem" in record.fields else "down"


def _split_stems(record: Record, pitches: tuple[Pitch, ...]) -> tuple[str, tuple[Pitch, ...]]:
    """The stems of a split stem (flag SPLITBIT): the event's stem and the notes with theirs.

    A single note is drawn with both stems. In a chord the notes with the note flag UPSPBIT
    stand on the upper stem and the others on the lower one. NotePad 2012 writes exactly this
    (4,743 of 4,743 notes)."""
    if len(pitches) == 1:
        return "double", pitches
    notes = record.fields["note"]
    assert isinstance(notes, tuple)
    return "", tuple(
        replace(
            pitch, stem="up" if isinstance(note, Record) and "upSplit" in note.fields else "down"
        )
        for note, pitch in zip(notes, pitches, strict=True)
    )


def _tie_side(record: Record) -> str:
    """Where the file fixes the ties of an entry (flag FLIPTIE): the side its stem bit names."""
    if "flipTie" not in record.fields:
        return ""
    return "over" if "upStem" in record.fields else "under"


_OPEN_HEAD = Fraction(1, 2)
"""The shortest written value with an open notehead."""

_FLAGGED = Fraction(1, 8)
"""The longest written length that carries a flag."""

_OPEN_SYSTEM = 10_000
"""Measures an unended last system is taken to run for."""


def _shown_staves(document: EnigmaDocument) -> dict[int, frozenset[int]]:
    """Measure -> the staves its system shows, where the file lists them (`Iu(n)` of a `.mus`).

    Systems that have no list are absent, so every staff counts as shown there."""
    lists = {
        int(r.attrs["cmper"]): frozenset(
            int(n) for n in str(r.fields.get("staves", "")).split(",") if n.isdigit() and int(n)
        )
        for r in document.others.of_tag("systemStaves")
        if "part" not in r.attrs and r.fields.get("staves")
    }
    out: dict[int, frozenset[int]] = {}
    for r in document.others.of_tag("staffSystemSpec"):
        number = int(r.attrs["cmper"])
        first = int(str(r.fields.get("firstMeasure") or 0))
        last = int(str(r.fields.get("nextMeasure") or 0)) or first + _OPEN_SYSTEM
        if number in lists and first and last > first:
            out.update(dict.fromkeys(range(first, last), lists[number]))
    return out


def _place_score_wide(
    expressions: dict[tuple[int, int], tuple[Expression, ...]],
    staves: list[int],
    quiet: frozenset[int] | set[int] = frozenset(),
    shown: dict[int, frozenset[int]] | None = None,
) -> dict[tuple[int, int], tuple[Expression, ...]]:
    """Move a score expression onto the topmost staff.

    `staffAssign = -1` means the marking belongs to a **staff list** rather than
    to a staff -- 596 markings across 267 corpus documents, which were dropped
    entirely until this existed, because no `Part` is built for staff -1.

    Where it goes is a **convention, not a decode.** What the list selects is
    still unknown: the record is a six-slot `uint16` array (`others` 306 for the
    score, 304 for the parts), zero fills an unused slot, and the first slot is
    `-1` in 1,486 of 1,584 corpus records -- so `-1` is a value and not an
    end-of-list marker, but which staves it stands for is not established. The
    key is `staffList` on the assignment and **not** `categoryID`: those differ
    in all 746 cases, and `categoryID` reaches values (25, 26, 29) for which no
    list record exists at all.

    So rather than guess the list, this places the marking where a score
    expression is *engraved* -- once, above the top staff. MusicXML has no
    score-wide direction, so it has to be attached to some part, and attaching it
    to every part would turn 596 markings into 2,481 and print a dynamic on
    staves the list may exclude. One part is recoverable information; eighteen
    copies would be an invention.

    The redundant ones are already gone: `expressions_by_measure` drops a
    score-wide copy of an expression the same measure assigns to a real staff.
    """
    score_wide = {key: items for key, items in expressions.items() if key[0] == SCORE_WIDE_STAFF}
    every = {key: items for key, items in expressions.items() if key[0] == EVERY_STAFF}
    if (not score_wide and not every) or not staves:
        return expressions
    top = staves[0]
    out = {
        key: items
        for key, items in expressions.items()
        if key[0] not in (SCORE_WIDE_STAFF, EVERY_STAFF)
    }
    for (_staff, measure), items in score_wide.items():
        # The top staff the measure's system shows: file 118 hides the melody staff on
        # every system, and NotePad prints `Vorspiel`, `Fine`, `D.C. al Fine` on the next part.
        visible = (shown or {}).get(measure)
        where = next((s for s in staves if visible is None or s in visible), top)
        out[(where, measure)] = out.get((where, measure), ()) + items
    # A row-era score expression goes on every staff: what the Finale export does with it.
    for (_staff, measure), items in every.items():
        for staff in staves:
            if staff not in quiet:
                out[(staff, measure)] = out.get((staff, measure), ()) + items
    return out


def _layer_end(cell: _Cell, layer: int, key: int | None = None) -> Fraction:
    """Where a layer's first voice stands: the end of what it has played so far."""
    key = layer if key is None else key
    start = cell.pieces[key][1] if key in cell.pieces else Fraction(0)
    return start + sum((e.duration for e in cell.events_by_layer[key]), Fraction(0))


def _second_voice_numbers(cells: dict[tuple[int, int], _Cell], staff: int) -> dict[int, int]:
    """Voice number of the second voice launched in each layer of `staff`.

    After every layer the staff uses: layers 1 and 2 (the second used) give voice 3 to the
    second voice of layer 1, as Finale NotePad does (file 5506: voice 3 where voice 2 is
    layer 2, voice 2 on the staff with one layer). The second voices of two layers follow each
    other.
    """
    layers: set[int] = set()
    launching: set[int] = set()
    for (here, _measure_number), cell in cells.items():
        if here != staff:
            continue
        layers.update(key for key in cell.events_by_layer if key < _V2_KEY_BASE)
        launching.update(layer for layer, _onset, second in cell.pieces.values() if second)
    base = max(len(layers), max(layers, default=0))
    return {layer: base + 1 + index for index, layer in enumerate(sorted(launching))}


def _voice(cell: _Cell, key: int, events: list[Event], v2_numbers: dict[int, int]) -> Voice:
    if key not in cell.pieces:
        return Voice(number=key, events=tuple(events))
    layer, onset, second = cell.pieces[key]
    return Voice(
        number=v2_numbers[layer] if second else layer,
        events=tuple(events),
        offset=onset,
        layer=layer if second else None,
    )


def _shown_jumps(
    jumps: dict[int, tuple[Jump, ...]], staff: int, staves: list[int], hidden_on: set[int]
) -> dict[int, tuple[Jump, ...]] | None:
    """The text repeats of `staff`: none where it hides them, but what they play is kept on the
    top staff if every staff does."""
    if staff not in hidden_on:
        return jumps
    if staff != staves[0] or not hidden_on.issuperset(staves):
        return None
    return {
        measure: tuple(Jump(sound=jump.sound, at_end=jump.at_end) for jump in items if jump.sound)
        for measure, items in jumps.items()
    }


def _measure(
    *,
    staff: int,
    number: int,
    previous: int | None,
    cells: dict[tuple[int, int], _Cell],
    keys: dict[int, int],
    signatures: dict[int, EnigmaTimeSignature],
    printed_times: dict[int, PrintedTime] | None = None,
    time_hidden: bool = False,
    key_hidden: bool = False,
    label: tuple[str | None, bool] = (None, True),
    clef_table: dict[int, Clef],
    clef_at: dict[tuple[int, int], int],
    clef_ends: dict[tuple[int, int], int] | None = None,
    mid_clefs: tuple[tuple[int, int], ...] = (),
    repeats: Repeats,
    directions: dict[int, tuple[Jump, ...]] | None = None,
    hides_repeats: bool = False,
    barlines: dict[int, str] | None = None,
    expressions: dict[tuple[int, int], tuple[Expression, ...]] | None = None,
    wedges: dict[tuple[int, int], tuple[Wedge, ...]] | None = None,
    lines: dict[tuple[int, int], tuple[LineEnd, ...]] | None = None,
    octave_shifts: dict[tuple[int, int], tuple[OctaveShift, ...]] | None = None,
    tempos: dict[int, tuple[Tempo, ...]] | None = None,
    transposition: StaffTransposition = _NO_TRANSPOSITION,
    clef_octave: int = 0,
    v2_numbers: dict[int, int] | None = None,
    rest_hidden: bool = False,
) -> Measure:
    cell = cells.get((staff, number))

    signature = signatures.get(number)
    clef_index = clef_at.get((staff, number))
    previous_clef_index = (
        (clef_ends or clef_at).get((staff, previous)) if previous is not None else None
    )
    clef = clef_table.get(clef_index) if clef_index is not None else None
    clef_changed = clef is not None and clef_index != previous_clef_index

    # The key comes from the measure, not from the staff's notes, so a measure
    # in which this part is silent still knows what key it is in.
    key_raw = keys.get(number, cell.key_raw if cell is not None else 0)
    key = decode_key(key_raw)
    key_changed = previous is None or keys.get(previous) != key_raw
    here = repeats.get(number)
    marks = (expressions or {}).get((staff, number), ())
    # Left here by `_move_fermatas` where the staff has no entries: the measure's rest has them.
    fermatas = tuple(e.fermata for e in marks if e.fermata)
    bar_rest = replace(_measure_rest(signature), fermatas=fermatas, hidden=rest_hidden)

    return Measure(
        number=number,
        voices=(
            tuple(
                _voice(cell, key, events, v2_numbers or {})
                for key, events in sorted(
                    cell.events_by_layer.items(),
                    key=lambda item: (
                        cell.pieces[item[0]][0] if item[0] in cell.pieces else item[0],
                        item[0],
                    ),
                )
            )
            if cell is not None
            else (Voice(number=1, events=(bar_rest,)),)
        ),
        # Emit an attribute only where it changes: that is what MusicXML expects,
        # and it keeps the output readable.
        # A transposing staff prints its written key, not the concert key.
        key_fifths=_written_fifths(key.fifths, transposition) if key_changed else None,
        is_minor=key.mode is Mode.MINOR,
        key_hidden=key_hidden,
        time=_printed_time(
            (printed_times or {}).get(number),
            (printed_times or {}).get(previous) if previous is not None else None,
            hidden=time_hidden,
        ),
        label=label[0],
        counted=label[1],
        clef_sign=_MUSICXML_SIGNS.get(clef.sign) if clef_changed and clef else None,
        clef_line=_clef_line(clef) if clef_changed and clef else None,
        clef_octave=clef_octave if clef_changed else 0,
        mid_clefs=_mid_clefs(clef_table, clef_index, mid_clefs),
        # Repeats belong to the measure, not the staff: every part carries the
        # same barline, which is what a reader of one part expects to see.
        # A marking belongs to the measure, so every part shows it -- which is
        # what a player reading one part needs.
        directions=(directions or {}).get(number, ()),
        # An expression, unlike a text repeat, belongs to one staff -- so it is
        # keyed by (staff, measure) and the parts can legitimately differ.
        expressions=tuple(e for e in marks if not e.fermata),
        wedges=(wedges or {}).get((staff, number), ()),
        lines=(lines or {}).get((staff, number), ()),
        octave_shifts=(octave_shifts or {}).get((staff, number), ()),
        tempos=(tempos or {}).get(number, ()),
        barline_style=(barlines or {}).get(number),
        repeat_forward=here.forward,
        repeat_backward=here.backward,
        repeat_passes=here.passes,
        endings=here.endings_on(staff, hidden=hides_repeats),
    )
