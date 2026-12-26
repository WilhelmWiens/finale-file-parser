"""Build the format-neutral IR from a parsed EnigmaXML document.

The `.musx` side of the hub-and-spoke shape in `docs/DECISIONS.md`: this module
knows Enigma, the IR does not know this module, and no exporter knows either. A
`.mus` reader added later produces the same `Score` and every exporter keeps
working.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from fractions import Fraction

from finale_file_parser.enigma.articulations import articulations_by_entry
from finale_file_parser.enigma.barlines import barline_styles
from finale_file_parser.enigma.beams import BeamedNote, beams_for
from finale_file_parser.enigma.chords import chord_symbols_by_entry, harmony_in_key
from finale_file_parser.enigma.clef import (
    Clef,
    ClefSign,
    clef_definitions,
    clefs_by_measure,
    default_clefs,
)
from finale_file_parser.enigma.document import EnigmaDocument, Record
from finale_file_parser.enigma.expressions import (
    EVERY_STAFF,
    SCORE_WIDE_STAFF,
    expressions_by_measure,
    staff_expressions_by_entry,
)
from finale_file_parser.enigma.fingerings import fingerings_by_entry
from finale_file_parser.enigma.groups import has_staff_list, staff_groups, staff_order
from finale_file_parser.enigma.hairpins import wedges_by_measure
from finale_file_parser.enigma.jumps import jumps_by_measure
from finale_file_parser.enigma.key import Mode, decode_key
from finale_file_parser.enigma.layout import folded_bars, measure_widths, multi_rests, read_layout
from finale_file_parser.enigma.location import effective_keys, locate_entries, unkeyed_staves
from finale_file_parser.enigma.lyrics import Lyric as EnigmaLyric
from finale_file_parser.enigma.lyrics import LyricKind, lyrics_by_entry
from finale_file_parser.enigma.measure_text import measure_texts_by_staff
from finale_file_parser.enigma.music import read_entry
from finale_file_parser.enigma.pitch import StaffTransposition, read_transposition, spell_note
from finale_file_parser.enigma.repeats import Repeats, repeats_for
from finale_file_parser.enigma.slurs import slurs_by_entry
from finale_file_parser.enigma.tempo import tempos_by_measure
from finale_file_parser.enigma.text import file_info, staff_names
from finale_file_parser.enigma.timesig import TimeSignature as EnigmaTimeSignature
from finale_file_parser.enigma.timesig import time_signatures
from finale_file_parser.enigma.trills import trills_by_measure
from finale_file_parser.enigma.tuplet import entry_chain, sounded_durations, tuplets_by_entry
from finale_file_parser.ir import (
    Event,
    Expression,
    Harmony,
    Layout,
    Lyric,
    Measure,
    Part,
    PartGroup,
    Pitch,
    Score,
    Tempo,
    TimeSignature,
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
    starts_beam: dict[int, list[bool]] = field(default_factory=lambda: defaultdict(list))
    """Enigma's beam bit per event, parallel to `events_by_layer`. Kept beside
    the events rather than on them: it is an Enigma detail the IR has no need
    of once the beams themselves are worked out."""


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
    sounded = sounded_durations(chain, tuplets_by_entry(document), frames)
    records = {int(r.attrs["entnum"]): r for r in document.entries.of_tag("entry")}
    transpositions = _transpositions(document)
    lyrics = _distinct_lyric_numbers(lyrics_by_entry(document))
    articulations = articulations_by_entry(document)
    chords = chord_symbols_by_entry(document)
    staff_expressions = staff_expressions_by_entry(document)
    fingerings = fingerings_by_entry(document)
    slurs = slurs_by_entry(document, location, {n: i for i, n in enumerate(chain.order)})

    # One pass, in chain order, so a measure's notes come out in playing order
    # rather than document order.
    cells: dict[tuple[int, int], _Cell] = {}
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
            cell.starts_beam[here.layer].append("beam" in record.fields)
            cell.events_by_layer[here.layer].append(
                _event(
                    record=record,
                    key_raw=here.key_signature,
                    transposition=transpositions.get(here.staff, _NO_TRANSPOSITION),
                    written_edu=chain.written_edu[entnum],
                    sounded_edu=sounded[entnum],
                    lyrics=lyrics.get(entnum, ()),
                    articulations=articulations.get(entnum, ()),
                    fingerings=fingerings.get(entnum, ()),
                    slurs=slurs.get(entnum, ()),
                    expressions=staff_expressions.get(entnum, ()),
                    harmonies=tuple(
                        harmony_in_key(chord, decode_key(here.key_signature))
                        for chord in chords.get(entnum, ())
                    ),
                )
            )

    for cell in cells.values():
        _apply_beams(cell)
    for (staff, measure), offsets in trills_by_measure(document).items():
        found = cells.get((staff, measure))
        if found is not None:
            _apply_trills(found, offsets)

    signatures = time_signatures(document)
    clef_table = clef_definitions(document)
    clef_at = clefs_by_measure(document)
    names = staff_names(document, literal=True)
    info = file_info(document)
    repeats = repeats_for(document)
    directions = jumps_by_measure(document)
    directions_below = jumps_by_measure(document, top_staff=False)
    barlines = barline_styles(document)
    wedges = wedges_by_measure(document)
    tempos = tempos_by_measure(document)

    staves = _ordered_staves(document, {staff for staff, _ in cells}, hidden_staves=hidden_staves)
    shown = set(_ordered_staves(document, {staff for staff, _ in cells}))
    expressions = expressions_by_measure(document, set(staves))
    keys = effective_keys(document)
    unkeyed = unkeyed_staves(document)
    numbers = _measure_numbers(keys, cells)
    clef_at = _carried_clefs(document, staves, numbers, clef_at)
    quiet = {
        int(r.attrs["cmper"])
        for r in document.others.of_tag("staffSpec")
        if "part" not in r.attrs and r.fields.get("noScoreMarks") == "1"
    }
    expressions = _place_score_wide(expressions, staves, quiet, _shown_staves(document))
    for key, texts in measure_texts_by_staff(document).items():
        expressions[key] = texts + expressions.get(key, ())
    # Staves whose written pitch is left as stored under an 8-below clef: transposing ones, and
    # ones without the second clef byte (`mus_document._STAFF_CLEF_ALT`).
    marked = {
        int(r.attrs["cmper"])
        for r in document.others.of_tag("staffSpec")
        if "part" not in r.attrs and "clefAlt" in r.fields
    }
    transposing = {staff for staff, t in transpositions.items() if t.interval or t.adjust} | {
        staff for staff in staves if staff not in marked
    }
    octaves = _clef_octaves(cells, staves, numbers, clef_table, clef_at, transposing)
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
            transpose=_with_octave(
                _musicxml_transpose(transpositions.get(staff, _NO_TRANSPOSITION)),
                octaves.get((staff, numbers[0]), 0) if numbers and staff not in transposing else 0,
            ),
            measures=tuple(
                _measure(
                    staff=staff,
                    number=number,
                    previous=numbers[index - 1] if index else None,
                    cells=cells,
                    keys=dict.fromkeys(keys, 0) if staff in unkeyed else keys,
                    signatures=signatures,
                    clef_table=clef_table,
                    clef_at=clef_at,
                    repeats=repeats,
                    directions=directions if staff == staves[0] else directions_below,
                    barlines=barlines,
                    expressions=expressions,
                    wedges=wedges,
                    tempos=tempos if staff == staves[0] else None,
                    transposition=transpositions.get(staff, _NO_TRANSPOSITION),
                    clef_octave=octaves.get((staff, number), 0),
                )
                for index, number in enumerate(numbers)
            ),
        )
        for staff in staves
    ]
    layout = read_layout(document)
    parts = [_with_layout(part, layout, measure_widths(document, layout)) for part in parts]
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
        metadata={k: v for k, v in info.items() if k not in _SCORE_INFO},
    )


def _clef_octaves(
    cells: dict[tuple[int, int], _Cell],
    staves: list[int],
    numbers: list[int],
    clef_table: dict[int, Clef],
    clef_at: dict[tuple[int, int], int],
    transposing: set[int],
) -> dict[tuple[int, int], int]:
    """Octave of the clef in force at each (staff, measure) that has one.

    On a staff with no transposition the notes of such measures are also written that octave
    lower: NotePad 2012 writes the pitch under an 8-below clef an octave down and adds an
    octave `<transpose>` to the part so the sound is unchanged (`E644~1.MUS`: E3, +1 octave).
    A transposing staff keeps its written pitch -- `written_octave_correction` already lands it
    where NotePad writes it, under the same clef (`0321~1.MUS`, three staves) -- and only
    gains the clef's octave sign."""
    out: dict[tuple[int, int], int] = {}
    for staff in staves:
        for number in numbers:
            index = clef_at.get((staff, number))
            clef = clef_table.get(index) if index is not None else None
            octave = clef.octave_change if clef else 0
            if not octave:
                continue
            out[(staff, number)] = octave
            cell = cells.get((staff, number))
            if cell is None or staff in transposing:
                continue
            for events in cell.events_by_layer.values():
                events[:] = [
                    replace(
                        event,
                        pitches=tuple(replace(p, octave=p.octave + octave) for p in event.pitches),
                    )
                    if event.pitches and not event.is_measure_rest
                    else event
                    for event in events
                ]
    return out


def _with_octave(
    transpose: tuple[int, int, int] | None, clef_octave: int
) -> tuple[int, int, int] | None:
    """`transpose` with the octaves an 8-below clef took off the written notes put back."""
    if not clef_octave:
        return transpose
    diatonic, chromatic, octave_change = transpose or (0, 0, 0)
    return (diatonic, chromatic, octave_change - clef_octave)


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
) -> dict[tuple[int, int], int]:
    """The clef in force at every (staff, measure), not only where notes are.

    `clefs_by_measure` reads `gfhold`, and a measure a staff rests through has
    no `gfhold` at all -- so without carrying the last one forward a part would
    lose its clef the moment it fell silent, and re-announce it on returning.
    Before the first `gfhold` the staff's own `defaultClef` applies.
    """
    defaults = default_clefs(document)
    out = dict(clef_at)
    for staff in staves:
        current = defaults.get(staff, 0)
        for number in numbers:
            current = clef_at.get((staff, number), current)
            out[(staff, number)] = current
    return out


def _ordered_staves(
    document: EnigmaDocument, present: set[int], *, hidden_staves: bool = False
) -> list[int]:
    """The staves the score shows, in the order the document lays them out.

    Where the document has the score's instrument list (`instUsed`: every 2011-era file, and
    a 2001-2005 `Iu` list 0) the list decides, and NotePad 2012 agrees with it both ways: a
    listed staff is exported even when it holds no music (`45KAKPRE.MUS`, "Viol II"), and a
    staff with music that the list leaves out is not (`Chor.MUS`: staves 5-10 hold a part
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
    named = staff_names(document)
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
                # NotePad 2012 writes a brace pair as one two-staff part when the second staff
                # has no name of its own, and as two parts when both are named (55 of 63 corpus
                # pairs against 8 of 63, the 8 all a choir SA / TB or Vokal / strings pair).
                one_part=(
                    group.symbol == "brace"
                    and len(group.staves) == 2
                    and group.staves[1] not in named
                    and not group.last_staff_named
                ),
            )
        )
    return tuple(out)


def _apply_trills(cell: _Cell, offsets: tuple[Fraction, ...]) -> None:
    """Put a trill mark on the note whose onset is nearest each position.

    A rest never takes one. The lowest layer wins a tie, and the earlier note within a layer.
    """
    candidates: list[tuple[Fraction, int, int]] = []
    for layer in sorted(cell.events_by_layer):
        onset = Fraction(0)
        for index, event in enumerate(cell.events_by_layer[layer]):
            if event.pitches:
                candidates.append((onset, layer, index))
            onset += event.duration
    for target in offsets:
        if not candidates:
            return
        _, layer, index = min(candidates, key=lambda c: (abs(c[0] - target), c[1], c[2]))
        event = cell.events_by_layer[layer][index]
        if "trill-mark" not in event.ornaments:
            cell.events_by_layer[layer][index] = replace(
                event, ornaments=(*event.ornaments, "trill-mark")
            )


def _apply_beams(cell: _Cell) -> None:
    """Replace each layer's events with the same events carrying their beams.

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
            )
            for event, starts in zip(events, flags, strict=True)
        ]
        cell.events_by_layer[layer] = [
            replace(event, beams=tuple(beams)) if beams else event
            for event, beams in zip(events, beams_for(notes), strict=True)
        ]


_MAX_FIFTHS = 7
_FIFTHS_PER_CYCLE = 12
_STEPS_PER_OCTAVE = 7
_SEMITONES_PER_OCTAVE = 12
_SEMITONES_PER_FIFTH = 7


def _musicxml_transpose(transposition: StaffTransposition) -> tuple[int, int, int] | None:
    """`<transpose>` as (diatonic, chromatic, octave-change), or None where the interval is unknown.

    The sounding offset is the negation of the written one, with the whole octaves moved to
    `octave-change`. Interval 1 with alteration +2 (B-flat) gives (-1, -2, 0); interval 8 with
    +2 (a ninth: tenor horn) gives (-1, -2, -1); interval -2 with +3 (E-flat clarinet) gives
    (+2, +3, 0): the three shapes in a Finale-made MusicXML of `Hast du schon empfangen`.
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
    a Finale-made MusicXML (`Hast du schon empfangen`): concert -3 with alterations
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


def _distinct_lyric_numbers(
    lyrics: dict[int, tuple[EnigmaLyric, ...]],
) -> dict[int, tuple[EnigmaLyric, ...]]:
    """Chorus and section lines moved above the verses when a note would carry two lyrics
    with one number.

    Enigma numbers its verse, chorus and section tracks separately; MusicXML's `number` has one
    space, and a reader merges two lyrics of one number on a note (`Wenn dich Lasten drücken
    (Ziffern)`: verse 1 and chorus 1 on 27 notes). Only a document with such a note changes.
    """
    if not any(len({item.number for item in items}) < len(items) for items in lyrics.values()):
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


def _event(
    *,
    record: Record,
    key_raw: int,
    transposition: StaffTransposition,
    written_edu: int,
    sounded_edu: Fraction,
    lyrics: tuple[EnigmaLyric, ...] = (),
    articulations: tuple[str, ...] = (),
    fingerings: tuple[str, ...] = (),
    slurs: tuple[tuple[str, int], ...] = (),
    harmonies: tuple[Harmony, ...] = (),
    expressions: tuple[Expression, ...] = (),
) -> Event:
    entry = read_entry(record)
    key = decode_key(key_raw)
    pitches = tuple(
        Pitch(
            step=spelled.written.letter,
            octave=spelled.written.octave,
            alteration=spelled.written.alteration,
        )
        for spelled in (spell_note(note, key, transposition) for note in entry.notes)
    )
    written = Fraction(written_edu, _WHOLE_EDU)
    duration = Fraction(sounded_edu) / _WHOLE_EDU
    # A ratio of 1 means no tuplet; recording it anyway would make every note
    # carry a pointless <time-modification>.
    ratio = duration / written if written and duration != written else None
    return Event(
        duration=duration,
        written_duration=written,
        pitches=pitches,
        dots=entry.duration.dots,
        tie_start=any(note.tie_start for note in entry.notes),
        tie_end=any(note.tie_end for note in entry.notes),
        tuplet_ratio=ratio,
        is_grace="graceNote" in record.fields,
        # Verse order, so a multi-verse note emits its lyrics top to bottom.
        lyrics=tuple(
            Lyric(
                number=lyric.number,
                text=lyric.text,
                syllabic=lyric.syllabic.value,
                extend=lyric.extend,
                extend_length=lyric.extend_length,
                font=lyric.font,
            )
            for lyric in sorted(lyrics, key=lambda item: item.number)
        ),
        articulations=articulations,
        slurs=slurs,
        fingerings=fingerings,
        harmonies=harmonies,
        expressions=expressions,
    )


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
        # The top staff the measure's system shows: `O molitwa.MUS` hides the melody staff on
        # every system, and NotePad prints `Vorspiel`, `Fine`, `D.C. al Fine` on the next part.
        visible = (shown or {}).get(measure)
        where = next((s for s in staves if visible is None or s in visible), top)
        items = tuple(replace(item, top_only=True) for item in items)
        out[(where, measure)] = out.get((where, measure), ()) + items
    # A row-era score expression goes on every staff: what the Finale export does with it.
    for (_staff, measure), items in every.items():
        for staff in staves:
            if staff not in quiet:
                out[(staff, measure)] = out.get((staff, measure), ()) + items
    return out


def _measure(
    *,
    staff: int,
    number: int,
    previous: int | None,
    cells: dict[tuple[int, int], _Cell],
    keys: dict[int, int],
    signatures: dict[int, EnigmaTimeSignature],
    clef_table: dict[int, Clef],
    clef_at: dict[tuple[int, int], int],
    repeats: Repeats,
    directions: dict[int, tuple[str, ...]] | None = None,
    barlines: dict[int, str] | None = None,
    expressions: dict[tuple[int, int], tuple[Expression, ...]] | None = None,
    wedges: dict[tuple[int, int], tuple[Wedge, ...]] | None = None,
    tempos: dict[int, tuple[Tempo, ...]] | None = None,
    transposition: StaffTransposition = _NO_TRANSPOSITION,
    clef_octave: int = 0,
) -> Measure:
    cell = cells.get((staff, number))

    signature = signatures.get(number)
    previous_signature = signatures.get(previous) if previous is not None else None
    clef_index = clef_at.get((staff, number))
    previous_clef_index = clef_at.get((staff, previous)) if previous is not None else None
    clef = clef_table.get(clef_index) if clef_index is not None else None
    clef_changed = clef is not None and clef_index != previous_clef_index

    # The key comes from the measure, not from the staff's notes, so a measure
    # in which this part is silent still knows what key it is in.
    key_raw = keys.get(number, cell.key_raw if cell is not None else 0)
    key = decode_key(key_raw)
    key_changed = previous is None or keys.get(previous) != key_raw
    here = repeats.get(number)

    return Measure(
        number=number,
        voices=(
            tuple(
                Voice(number=layer, events=tuple(events))
                for layer, events in sorted(cell.events_by_layer.items())
            )
            if cell is not None
            else (Voice(number=1, events=(_measure_rest(signature),)),)
        ),
        # Emit an attribute only where it changes: that is what MusicXML expects,
        # and it keeps the output readable.
        # A transposing staff prints its written key, not the concert key.
        key_fifths=_written_fifths(key.fifths, transposition) if key_changed else None,
        is_minor=key.mode is Mode.MINOR,
        time=(
            TimeSignature(
                beats=signature.numerator,
                beat_type=signature.denominator,
                groups=_printed_groups(signature),
            )
            if signature is not None and signature != previous_signature
            else None
        ),
        clef_sign=_MUSICXML_SIGNS.get(clef.sign) if clef_changed and clef else None,
        clef_line=_clef_line(clef) if clef_changed and clef else None,
        clef_octave=clef_octave if clef_changed else 0,
        # Repeats belong to the measure, not the staff: every part carries the
        # same barline, which is what a reader of one part expects to see.
        # A marking belongs to the measure, so every part shows it -- which is
        # what a player reading one part needs.
        directions=(directions or {}).get(number, ()),
        # An expression, unlike a text repeat, belongs to one staff -- so it is
        # keyed by (staff, measure) and the parts can legitimately differ.
        expressions=(expressions or {}).get((staff, number), ()),
        wedges=(wedges or {}).get((staff, number), ()),
        tempos=(tempos or {}).get(number, ()),
        barline_style=(barlines or {}).get(number),
        repeat_forward=here.forward,
        repeat_backward=here.backward,
        repeat_passes=here.passes,
        endings=here.endings,
    )
