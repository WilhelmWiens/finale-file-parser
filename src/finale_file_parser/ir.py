"""The format-neutral intermediate representation.

Every input converges here before any exporter sees it (`docs/DECISIONS.md`,
2026-07-20). This module therefore imports **nothing** from `enigma` or
`container`: readers build an IR, exporters consume one, and neither knows about
the other. A `.mus` reader added later produces the same types and every exporter
works unchanged.

Consequence recorded in that decision, and worth restating because it shapes the
types: **MusicXML's limits must not constrain the IR.** Where Finale represents
something MusicXML cannot, the IR keeps it and the exporter drops it at the edge.
So durations here are exact `Fraction`s of a whole note rather than MusicXML
integer divisions, and a `Voice` carries its source layer number rather than a
MusicXML voice index.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import NamedTuple

__all__ = [
    "DrawnBracket",
    "DrawnHairpin",
    "MetronomeMark",
    "Beam",
    "Ending",
    "Event",
    "Expression",
    "Harmony",
    "Instrument",
    "LineEnd",
    "Lyric",
    "Measure",
    "OctaveShift",
    "Part",
    "PartGroup",
    "Pitch",
    "Score",
    "Sign",
    "SlideEnd",
    "SlurEnd",
    "TimeSignature",
    "Voice",
    "Tempo",
    "Wedge",
]


@dataclass(frozen=True)
class Pitch:
    """A spelled pitch: letter, chromatic alteration, and octave."""

    step: str
    """Letter name, ``A``-``G``."""

    octave: int
    """Scientific pitch notation: middle C is octave 4."""

    alteration: int
    """Semitones from the natural: -1 flat, 0 natural, +1 sharp."""

    accidental_shown: bool = False
    """An accidental is printed before the note; which one follows from `alteration`."""

    accidental_parentheses: bool = False

    tie_start: bool = False
    tie_end: bool = False
    """Which notes of a chord are tied. Where no pitch of an event says, the event's own
    `tie_start` / `tie_end` hold for all."""

    unpitched: bool = False
    """A percussion note: `step` and `octave` say only where it is drawn, in treble clef."""

    instrument: str = ""
    """`Instrument.id` of what plays this note, where it is not the voice's."""

    notehead: str = ""
    """MusicXML's name of the notehead; empty for the usual one."""

    notehead_filled: bool | None = None
    """Whether that head is filled, where the source fixes it, else as the length has it."""

    size: str = ""
    """``cue`` for a note drawn small, ``large``, or ``full`` for a grace note as large as the
    others; empty for the usual size."""

    silent: bool = False
    """The note is written but not played."""

    velocity_change: int = 0
    """How much louder or softer (MIDI velocity) it was played than the marking in force says."""

    stem: str = ""
    """`up` or `down` where this note of a chord has a stem of its own (a split stem)."""

    on_part: str = ""
    """`Part.id` of the staff the note is drawn on, where that is not its own (cross staff)."""


@dataclass(frozen=True)
class TimeSignature:
    """A conventional time signature."""

    beats: int
    beat_type: int
    groups: tuple[tuple[int, int], ...] = ()
    """The printed groups of a composite signature as (beats, beat type), 3/4 + 4/4 as
    ((3, 4), (4, 4)); `beats`/`beat_type` then hold the measure's whole length (7/4).
    Empty for an ordinary signature."""

    symbol: str | None = None
    """`common` or `cut` where the signature is printed as `C` or cut `C`."""

    hidden: bool = False
    """In force but not printed on this staff."""


@dataclass(frozen=True)
class Beam:
    """One beam level on one note, and what it does there."""

    number: int
    """1 is the primary beam, 2 the sixteenth's second, and so on."""

    type: str
    """MusicXML's vocabulary: begin, continue, end, forward hook, backward hook."""


@dataclass(frozen=True)
class Lyric:
    """One syllable sung by one event, in one verse.

    `syllabic` says where the syllable sits in its word -- "single", "begin",
    "middle" or "end". Enigma stores only the hyphens, so this is derived; see
    `enigma.lyrics`.
    """

    number: int
    """Verse number. Several lyrics on one event are several verses."""

    text: str
    syllabic: str = "single"
    extend: bool = False
    """A word extension: the line drawn under a syllable held across notes."""

    extend_length: int = 0
    """The extension line's length in EVPUs where the source gives one, else 0 (unknown)."""

    extend_events: int = 0
    """How many of the voice's following events the line covers, where the source names the last
    one, else 0 (unknown)."""

    offset_x: int = 0
    """Horizontal shift in tenths of a staff space (negative = left), written as `relative-x`."""

    font: str = ""
    """The font the text is set in, '' where the file does not say."""

    size: int = 0
    """Points, 0 where the file does not say."""

    fixed: bool = False
    """`size` is that on the paper: no reduction applies to it."""

    bold: bool = False
    italic: bool = False

    track: tuple[str, int] = ("", 0)
    """Which of the source's text lines it is from: `verse`, `chorus` or `section`, and its number
    there (`number` can be another one)."""

    lift: int = 0
    """How much higher than its line the syllable stands, in the source's unit (negative = lower);
    `y` includes it."""

    y: float | None = None
    """Tenths of its baseline above the staff's top line (negative = below)."""

    hidden: bool = False
    """Not printed: a placeholder that ends an extension line in a reader which ignores
    `<extend type="stop">` (MuseScore ends a line only where the verse's next lyric begins)."""

    extend_role: str = ""
    """Where this note sits in an extension line -- "start", "continue" or "stop" -- or "" for
    none. Set by the exporter, which can see the notes that follow; the source only says that a
    syllable is extended, not for how long."""


class HarmonyDegree(NamedTuple):
    """One note a chord has besides, or instead of, those of its kind."""

    value: int
    """Degree above the root: 9 is the ninth."""

    alter: int
    """Semitones from the degree's natural size in a dominant chord."""

    role: str
    """`add` or `alter`."""


@dataclass(frozen=True)
class Harmony:
    """A chord symbol printed above one event: root, quality, and an optional bass."""

    root_step: str
    """Letter name of the root, ``A``-``G``."""

    root_alter: int
    """Semitones from the natural: -1 flat, +1 sharp."""

    kind: str
    """A MusicXML `kind-value` -- ``major``, ``minor``, ``dominant``, ``other`` ..."""

    text: str | None = None
    """The suffix as printed (``7``, ``min``), where the source gives it as plain characters.
    None when the suffix is drawn from symbols this project cannot read; `kind` still stands."""

    bass_step: str | None = None
    """Letter of a slash-chord bass, or None."""

    bass_alter: int = 0

    degrees: tuple[HarmonyDegree, ...] = ()

    root_shown: bool = True
    """False when the root's letter is not drawn (the chord still stands there and sounds)."""

    suffix_shown: bool = True
    """False when the suffix is not drawn: a minor chord that reads ``D``."""

    root_small: bool = False
    """The root is drawn as a small letter: ``d``."""

    bass_small: bool = False

    bass_placed: str | None = None
    """``vertical`` (under a line below the root) or ``diagonal``; None beside it, as usual."""


@dataclass(frozen=True)
class TupletMark:
    """One end of a tuplet, as drawn: bracket and number."""

    role: str
    """`start` or `stop`."""

    level: int = 1
    """1 for a tuplet by itself; nested ones have their own."""

    bracket: bool | None = None
    """Drawn, not drawn, or None: left to the reader."""

    unless_beamed: bool = False
    """The bracket is drawn only where none of the notes is under a beam. A reader of the source
    resolves this into `bracket` once the beams are known."""

    show_number: bool = True
    actual: tuple[int, Fraction] | None = None
    normal: tuple[int, Fraction] | None = None
    """The tuplet's two sides as (count, note value), set where they need stating: three eighths
    in the time of one quarter, or a tuplet inside another."""


@dataclass(frozen=True)
class Sign:
    """One sign drawn on a note or rest."""

    kind: str
    """`articulation`, `technical`, `ornament`, `fermata`, `arpeggiate` or `dynamic`: the
    MusicXML `<notations>` group; `words` for a sign that is only text (`(`, `)`, a small `3`),
    `rehearsal` for a number in a frame, `register` for an accordion register."""

    name: str
    """The MusicXML element (`staccato`, `up-bow`, `tremolo`, `mf`, ...)."""

    placement: str = ""
    """`above`, `below`, or "" to leave the side to the reader."""

    type: str = ""
    """`upright`/`inverted` of a fermata, `up`/`down` of a strong accent, `start`/`stop` of a
    tremolo between two notes, the frame of framed words (`rectangle`, `circle`)."""

    text: str = ""
    """A fingering's digit, a tremolo's number of strokes, the words, a register's SMuFL name."""


class SlurEnd(NamedTuple):
    """One end of a slur on an event."""

    role: str
    """`start` or `stop`."""

    number: int
    """Pairs a start with its stop, so two slurs open together stay distinct."""

    dashed: bool = False
    placement: str = ""
    """`above` or `below` on a start whose side the file fixes, "" where the program chooses."""


class SlideEnd(NamedTuple):
    """One end of a line drawn from note to note."""

    role: str
    """`start` or `stop`."""

    number: int
    """The source's id of the line; the exporter turns it into a MusicXML number."""

    note: int
    """Index of the note in the event's `pitches`."""

    wavy: bool = False
    """A wavy glissando; else a straight slide."""


@dataclass(frozen=True)
class Event:
    """One note, chord, or rest.

    A chord is one event with several pitches; a rest is one with none. Keeping
    them a single type means duration handling is written once, and a chord
    cannot accidentally be emitted as separate notes with separate durations.
    """

    duration: Fraction
    """Sounded length as a fraction of a whole note, tuplet scaling already
    applied. Exact rather than rounded: a triplet eighth is 1/12, which no
    integer division count represents without a common denominator chosen later
    by the exporter."""

    written_duration: Fraction
    """Length as written, before tuplet scaling -- what determines the notehead.
    A triplet eighth is written 1/8 but sounds 1/12."""

    pitches: tuple[Pitch, ...] = ()
    """Empty for a rest."""

    dots: int = 0
    tie_start: bool = False
    tie_end: bool = False
    loose_beams: int = 0
    """Which beams of the group this event starts are drawn shorter or longer than from stem to
    stem: the sum of the note values, in 1024ths of a quarter, that add them."""

    size: str = ""
    """The size of a rest, as `Pitch.size` says it for a note."""

    hidden: bool = False
    """Finale does not show the entry (a written-out trill kept for playback, a spacer).
    Its written duration need not be a note value."""
    is_grace: bool = False
    """A grace note: it is written and played, but occupies no metric time.

    Kept as a flag rather than as a zero duration because the two are not the
    same thing -- a grace note still has a notehead and a written value, and
    MusicXML represents it by omitting duration entirely rather than by writing
    zero, which its schema rejects.
    """
    grace_slash: bool = False
    """A grace note drawn with a slash, where it stands alone with its flag (not beamed)."""

    tuplet_ratio: Fraction | None = None
    """Sounded over written, when this event is inside a tuplet. 2/3 for a
    triplet. None outside one."""

    tuplet_counts: tuple[int, int, Fraction | None] | None = None
    """(actual, normal, note value they count): 6 in the time of 4 sixteenths, which the ratio
    alone gives as 3 in 2. None outside a tuplet or where only the ratio is known."""

    fermatas: tuple[str, ...] = ()
    """Fermatas written as a text expression, `upright` or `inverted`; one written as an
    articulation is in `articulations`."""

    tuplets: tuple[TupletMark, ...] = ()
    """Tuplets starting or stopping at this event."""

    lyrics: tuple[Lyric, ...] = ()
    """Syllables sung on this event, one per verse, in verse order."""

    beams: tuple[Beam, ...] = ()
    """One entry per beam level: 1 is the primary beam. Empty on a note that
    carries a flag rather than a beam."""

    is_measure_rest: bool = False
    """A rest filling the whole measure, however long the measure is.

    Distinct from a rest that happens to last a whole note: it is written as one
    symbol centred in the bar, and its length follows the time signature rather
    than any note value -- so a 3/4 measure rest is 3/4 long and has no note
    value at all.
    """

    fingerings: tuple[str, ...] = ()
    """Which finger plays this note, one entry per fingered pitch, in document
    order. Digits rather than numbers: MusicXML prints the text as given."""

    slurs: tuple[SlurEnd, ...] = ()
    """Slur ends on this event."""

    slides: tuple[SlideEnd, ...] = ()
    """Ends of glissando and slide lines on notes of this event."""

    articulations: tuple[str, ...] = ()
    """MusicXML articulation names -- "staccato", "accent", "tenuto",
    "strong-accent", "breath-mark" -- in document order."""

    harmonies: tuple[Harmony, ...] = ()
    """Chord symbols attached to this event, in document order."""

    ornaments: tuple[str, ...] = ()
    """MusicXML ornament names on this event -- ``trill-mark``."""

    wavy_lines: tuple[tuple[str, int], ...] = ()
    """Ends of trill lines on this event, as ("start" | "stop", number), in writing order: a stop
    after a start of its own number ends a line drawn over this one note."""

    stem: str = ""
    """`up`, `down` or `double` where the file fixes it; "" where the program chooses."""

    tie_side: str = ""
    """`over` or `under` where the file fixes the side of the ties that start here; "" where the
    program chooses."""

    signs: tuple[Sign, ...] = ()
    """Signs with their side and form. Where there are any, they say everything `articulations`
    and `fingerings` do, and an exporter writes these instead."""

    expressions: tuple[Expression, ...] = ()
    """Staff expressions (Finale `ED`) attached to this entry: dynamics and words printed at
    this note, as against `Measure.expressions`, which belong to the measure."""

    @property
    def is_rest(self) -> bool:
        return not self.pitches

    @property
    def is_chord(self) -> bool:
        return len(self.pitches) > 1


@dataclass(frozen=True)
class Voice:
    """A single line of music within a measure."""

    number: int
    """The source layer, 1-based. Preserved rather than renumbered so a reader's
    layout stays inspectable; an exporter maps it to its own voice numbering."""

    events: tuple[Event, ...] = ()

    offset: Fraction = Fraction(0)
    """Where the first event starts in the measure, as a fraction of a whole note. 0 for a
    voice that fills the measure from its start; a second voice (Finale's "V2 launch") starts
    where the entry that launched it does, and a measure can hold several voices of one number,
    each with its own offset."""

    layer: int | None = None
    """The source layer where `number` is not it (a second voice), else None."""

    instrument: str = ""
    """`Instrument.id` of what plays the voice, where the source says."""


@dataclass(frozen=True)
class Ending:
    """One end of an ending bracket -- a "first time" / "second time" volta."""

    numbers: tuple[int, ...]
    """The passes this bracket is taken on. `1.` is (1,), `1., 2.` is (1, 2)."""

    type: str
    """`start` where the bracket opens; at its close, `stop` if it ends in a
    downward hook and `discontinue` if it just stops being drawn."""

    text: str | None = None
    """What the bracket reads as; None where the source does not say (then it is made of the
    numbers), empty for a bracket without a text."""

    hidden: bool = False
    """Not printed on this staff; the repeat structure is the same on every staff."""


@dataclass(frozen=True)
class TextRun:
    """A piece of a text in one style."""

    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False
    font: str = ""
    size: int = 0
    fixed: bool = False
    """Points; 0 where nothing is said."""


@dataclass(frozen=True)
class Jump:
    """One text repeat of a measure: "Fine", "D.C. al Coda", the segno or coda sign."""

    words: str = ""
    """What is printed; empty for a sign, or for a jump that prints nothing."""

    sign: str = ""
    """`segno`, `coda` or empty."""

    sound: tuple[tuple[str, str], ...] = ()
    """What playback does, as attributes of MusicXML's `<sound>`; see `enigma.jumps`."""

    at_end: bool = False
    """It stands at the end of the measure rather than at its start."""

    at: Fraction | None = None
    """Where in the measure the words are drawn, in whole notes from its start; None if not known
    (then `at_end` says)."""

    bold: bool = False
    italic: bool = False
    underline: bool = False
    font: str = ""
    size: int = 0
    fixed: bool = False


_BEAT_QUARTERS = {"whole": 4.0, "half": 2.0, "quarter": 1.0, "eighth": 0.5, "16th": 0.25}


@dataclass(frozen=True)
class MetronomeMark:
    """One metronome mark: `beat_unit` (with `dots`) per minute, or equal to a second unit."""

    beat_unit: str
    dots: int
    per_minute: int | None = None
    beat_unit2: str | None = None
    dots2: int = 0
    parentheses: bool = False

    @property
    def quarters(self) -> float:
        """The first beat unit in quarter notes (a dotted quarter is 1.5)."""
        value = _BEAT_QUARTERS[self.beat_unit]
        return value * (2 - 0.5**self.dots)


@dataclass(frozen=True)
class DrawnHairpin:
    """A hairpin that is a drawing. Its ends are lengths on the page from where it is attached."""

    kind: str
    """``crescendo`` or ``diminuendo``; ``vibrato`` for a level line whose right end bends down."""

    left: int
    right: int
    """How far it reaches from its place, in EVPU (288 to an inch); `left` is mostly negative."""


@dataclass(frozen=True)
class DrawnBracket:
    """A level line that is a drawing, perhaps an ending bracket."""

    left: int
    right: int
    """How far it reaches from its place, in EVPU; `left` is mostly negative."""

    opens: bool = False
    closes: bool = False
    """An upright line goes down from its left or right end."""


@dataclass(frozen=True)
class Expression:
    """A marking the score attaches to one measure of one staff.

    A dynamic, a tempo word, a technique instruction -- whatever the document
    actually placed, as opposed to the library of definitions every Finale file
    ships whether it uses them or not.

    Distinct from `Measure.directions`, which is text repeats ("Fine", "D.C. al
    Coda"): those belong to the measure across every part, while an expression
    is placed on a particular staff and can differ between them.
    """

    text: str
    """What is printed. For most dynamics this is a single music-font character
    rather than letters -- `marking` is the readable form.

    **Empty where the file has no text for it but names it anyway.** 180 corpus
    dynamics are this shape: the definition's description says
    `'mezzo piano (velocity = 62)'` while the expression text record it points at
    is absent. `marking` carries the answer, and a consumer needs no character to
    render `<dynamics><mp/></dynamics>`. Empty text with no `marking` never
    reaches here -- an expression with neither is dropped at the reader.
    """

    category: str
    """The document's own `categoryType`: `dynamics`, `tempoMarks`,
    `techniqueText`, `expressiveText`, `rehearsalMarks`, `tempoAlts`, `misc`.
    Read from the file, not inferred from what the marking looks like."""

    marking: str | None = None
    """The conventional spelling of a dynamic -- `"ff"`, `"mp"`. None when the
    text is not one of the ten graded dynamics, including for a user-made
    expression that merely sits in the dynamics category."""

    velocity: int | None = None
    """The playback level the file gives this expression, where it gives one.
    Kept even though the MusicXML exporter does not emit it -- the IR holds what
    the reader found; see the module docstring."""

    layer: int | None = None
    """The layer this marking is attached to, 1-based, or None where the file
    attaches it to the staff rather than to one layer -- which is how 1,708 of
    the corpus's 6,672 assigned dynamics are placed."""

    tempo: int | None = None
    """Quarter notes per minute, where playback takes on a tempo here (a `.mus` definition of
    playback type 1: `Moderato`, 120). The exporter writes it as `<sound tempo>` inside the
    marking's direction, as Finale NotePad 2012 does (file 1082)."""

    metronome: MetronomeMark | None = None
    """A tempo mark set in a music font (`q = 112`), which Finale NotePad 2012 exports as a
    `<metronome>` and not as words (`enigma.metronome`)."""

    bold: bool = False
    italic: bool = False
    underline: bool = False
    font: str = ""
    size: int = 0
    fixed: bool = False
    """How `text` is set, by its first character (`enigma.text_style`); size in points, 0 where
    the file does not say."""

    runs: tuple[TextRun, ...] = ()
    """The pieces of `text` where its style changes on the way; empty where it does not."""

    is_rehearsal: bool = False
    """A rehearsal mark, whose `text` this project computed rather than read.

    The file stores no letter: the expression text is the bare insert command
    `^rehearsal()`, and Finale works the label out when it draws. What the file
    *does* say is the style -- `rehearsalMarkStyle` -- and for 99 of the corpus's
    113 marks that style is `measNum`, so the label is the measure number and no
    convention is involved. The 12 `letters` marks are numbered A, B, C in
    measure order, which is a convention and the only one here.

    Kept as a flag because `text` alone cannot distinguish the mark `A` from the
    word "A": MusicXML writes the first as `<rehearsal>` and the second as
    `<words>`.
    """

    plays_velocity: bool = False
    """`velocity` is a key velocity (0 to 127) that playback takes on here: a `.mus` definition of
    playback type 2. An exporter may write it as playback; without the flag the number is only
    what the definition holds."""

    program: int | None = None
    """General MIDI program (from 0) that the marking gives its instrument (`pizz.`, `arco`)."""

    instrument: str = ""
    """`Instrument.id` of what changes to `program`, where the part names any."""

    offset: Fraction = Fraction(0)
    """Distance from the start of the measure, as a fraction of a whole note, for a marking on a
    measure. The file's own position, which is where the mark was put by hand and not snapped to
    a note. Zero for a marking on an entry."""

    enclosure: str | None = None
    """The frame around the text: `rectangle`, `square`, `oval` or `circle`. None for no frame,
    and for a rehearsal mark in the usual rectangle or square."""

    fermata: str | None = None
    """`upright` or `inverted` where the text is a music font's fermata. `enigma.to_ir` moves it
    to the note it stands at (`Event.fermatas`)."""

    sign: str = ""
    """`segno` or `coda` where the text is that character of a music font; it only prints."""

    literal: bool = False
    """Punctuation in a text font (`#`, `.`, `(`): written as `<words>`, not dropped as a glyph."""

    hairpin: DrawnHairpin | None = None
    """A drawn hairpin. `enigma.drawn_hairpins` turns it into `Measure.wedges`, so a finished score
    has none."""

    drawn_sign: str = ""
    """A sign drawn with lines, by its name in `enigma.drawn_signs`, which puts it on its note; a
    finished score has none."""

    bracket: DrawnBracket | None = None
    """A drawn bracket. `enigma.drawn_endings` turns it into `Measure.endings` where it is one, so a
    finished score has none."""

    register: str = ""
    """A drawn accordion register by its SMuFL name (`enigma.drawn_registers`)."""

    score_wide: bool = False
    """The file attached this to a **staff list** rather than to one staff.

    596 corpus markings are placed this way. Kept because the reader found it and
    the placement is a convention rather than a reading: `enigma.to_ir` puts such
    a marking on the topmost part, which is where a score expression is engraved,
    and an exporter that can say "this applies to the whole score" should prefer
    that. What the staff list actually selects is not decoded -- see
    `to_ir._place_score_wide`.
    """


@dataclass(frozen=True)
class Wedge:
    """One end of a hairpin, placed within a measure."""

    kind: str
    """``crescendo`` or ``diminuendo`` where the hairpin starts, ``stop`` where it ends."""

    number: int
    """Pairs a start with its stop; hairpins open together on a staff have different numbers."""

    offset: Fraction
    """Distance from the start of the measure, as a fraction of a whole note. The source's
    position, not snapped to a note: an exporter that needs a note boundary chooses one."""


@dataclass(frozen=True)
class LineEnd:
    """One end of a drawn line over or under a staff, placed within a measure."""

    role: str
    """`start` or `stop`."""

    number: int
    """Pairs a start with its stop."""

    offset: Fraction
    """Distance from the start of the measure, as a fraction of a whole note."""

    dashed: bool = False
    hook: str = ""
    """`up` or `down` where this end has a hook."""

    plain: bool = False
    """A dashed line with no hook at either end."""

    above: bool = True
    """Whether the line stands over the staff's middle line."""

    text: str = ""
    """Words at the start of the line."""


@dataclass(frozen=True)
class OctaveShift:
    """One end of an 8va or 8vb line, placed within a measure."""

    kind: str
    """``down`` where an 8va starts (MusicXML's name: the notes are written an octave below where
    they sound), ``up`` where an 8vb starts, ``stop`` where the line ends."""

    number: int
    """Pairs a start with its stop."""

    offset: Fraction
    """Distance from the start of the measure, as a fraction of a whole note."""


@dataclass(frozen=True)
class Tempo:
    """A playback tempo change, placed within a measure."""

    offset: Fraction
    """Distance from the start of the measure, as a fraction of a whole note."""

    bpm: float
    """Quarter notes per minute."""


@dataclass(frozen=True)
class MidClef:
    """A clef change inside a measure."""

    offset: Fraction
    """Position in the measure, as a fraction of a whole note."""

    sign: str
    line: int | None = None
    octave: int = 0


class MidBarline(NamedTuple):
    """A barline inside a measure."""

    offset: Fraction
    """Where in the measure, as a fraction of a whole note: a note or rest starts there."""

    style: str
    """MusicXML `bar-style`."""


@dataclass(frozen=True)
class Measure:
    """One measure of one part."""

    number: int
    voices: tuple[Voice, ...] = ()

    key_fifths: int | None = None
    """Position on the circle of fifths, negative for flats. Set only where it
    changes, so an exporter emits an attribute only when it must."""

    is_minor: bool = False
    key_hidden: bool = False
    """The staff keeps its key but prints no key signature."""

    time: TimeSignature | None = None
    """The signature as *printed*, where one is. The measure can be shorter: a pickup of one
    quarter is printed 4/4. Its real length is that of its voices."""

    label: str | None = None
    """The measure's number as counted by the source, "0" or "X1", "X2", ... where it is not
    `counted`; None where the source does not say and `number` stands."""

    counted: bool = True
    """False for a measure outside the numbering: a pickup, the second half of a split measure."""

    clef_sign: str | None = None
    """``G``, ``F``, ``C``, or ``percussion``."""

    clef_line: int | None = None
    clef_octave: int = 0
    """MusicXML `clef-octave-change`: -1 for a clef with an 8 below. The pitches are the sounding
    ones as stored, which is how NotePad exports them."""

    mid_clefs: tuple[MidClef, ...] = ()
    """Clef changes inside this measure, in order."""

    multi_rest: int | None = None
    """On the first bar of a multi-measure rest, the number of bars it covers (`XI` rows);
    exported as `<measure-style><multiple-rest>`. Set only with a layout."""

    directions: tuple[Jump, ...] = ()
    """Text repeats at this measure -- "Fine", "D.C. al Coda", the segno; see `enigma.jumps`."""

    expressions: tuple[Expression, ...] = ()
    """Markings placed on *this staff* at this measure -- dynamics, tempo words,
    technique text. Unlike `directions` these differ between parts, and unlike
    the expression library every document ships, these are the ones the score
    actually uses; see `enigma.expressions`."""

    tempos: tuple[Tempo, ...] = ()
    """Playback tempo changes in this measure. Score-wide, so only the top part carries them."""

    wedges: tuple[Wedge, ...] = ()
    """Crescendo and diminuendo hairpins starting or stopping in *this staff's* measure."""

    lines: tuple[LineEnd, ...] = ()
    """Drawn lines starting or stopping in *this staff's* measure."""

    octave_shifts: tuple[OctaveShift, ...] = ()
    """8va and 8vb lines starting or stopping in *this staff's* measure. The notes under a line
    already carry their sounding pitch."""

    barline_style: str | None = None
    """MusicXML `bar-style` for this measure's right barline -- `light-light`
    for a double bar, `light-heavy` for a final one. None for an ordinary
    barline, which needs no element at all."""

    mid_barlines: tuple[MidBarline, ...] = ()
    """Barlines inside the measure, in order."""

    repeat_forward: bool = False
    """A forward repeat barline on the left of this measure."""

    repeat_backward: bool = False
    """A backward repeat barline on the right of this measure."""

    repeat_passes: int = 2
    """How many times the repeated section is played. Only meaningful with
    `repeat_backward`; 2 is the ordinary "play it twice"."""

    endings: tuple[Ending, ...] = ()
    """Ending brackets opening or closing at this measure. A single-measure
    ending does both, so this can hold two."""

    new_system: bool = False
    """The source file starts a staff system at this measure."""

    new_page: bool = False
    """The source file starts a page at this measure."""

    width: int | None = None
    """The measure's engraved width in EVPU at the staff's own scale (the stored measure space
    times its system's horizontal stretch), or None where the file does not say."""


@dataclass(frozen=True)
class Instrument:
    """What plays a part or some of its notes. Numbers count from 0, as in MIDI messages."""

    id: str
    """Names the instrument within its part."""

    name: str = ""
    channel: int = 0
    """MIDI channel. 16 and more are the channels of a second port."""

    program: int = 0
    """General MIDI program."""

    bank: int | None = None
    """MIDI bank (CC0 * 128 + CC32), where the source sets one."""

    volume: int | None = None
    """0 to 127, where the source stores it."""

    pan: int | None = None
    """0 left, 64 centre, 127 right, where the source stores it."""

    key: int | None = None
    """MIDI note that plays, for one sound of a percussion part."""


@dataclass(frozen=True)
class Part:
    """One instrumental part."""

    id: str
    name: str
    measures: tuple[Measure, ...] = ()

    abbreviation: str = ""
    """The abbreviated name, where the source gives one."""

    name_display: str = ""
    abbreviation_display: str = ""
    """`name` / `abbreviation` with their line breaks (`\\n`), where they have any; the plain
    fields join the lines with a space."""

    name_printed: bool = True
    """False where the source switches the staff name off."""

    transpose: tuple[int, int, int] | None = None
    """MusicXML's `<transpose>` as (diatonic, chromatic, octave-change), where the source
    states the staff's interval, else None. Either way the measures' `key_fifths` are the
    *written* key."""

    instruments: tuple[Instrument, ...] = ()
    """What plays the part, the first voice's first. Empty where the source does not say."""

    staff_lines: int | None = None
    """Lines of the staff, where they are not five."""

    staff_sizes: tuple[tuple[int, int], ...] = ()
    """`(measure, percent)` wherever a system starts that has the staff in another size than the
    one before; the first is 100 unless it is listed."""

    staff_gaps: tuple[tuple[int, int], ...] = ()
    """`(measure, EVPU)` for every system that shows the staff below another one: the room from the
    bottom line of that staff at its own size to this one, before any reduction of the system."""

    staff_hidden: tuple[tuple[int, bool], ...] = ()
    """`(measure, hidden)` wherever a system starts that shows the staff while the one before did
    not, or the other way round; the first shows it unless it is listed."""

    clefs_hidden: bool = False
    barlines_hidden: bool = False
    """The staff prints no clefs, or no barlines but those of repeats."""


@dataclass(frozen=True)
class PartGroup:
    """A brace or bracket joining a run of consecutive parts."""

    part_ids: tuple[str, ...]
    """The parts it joins, in score order. Always contiguous in `Score.parts`."""

    symbol: str | None = None
    """MusicXML `<group-symbol>` -- "brace", "bracket", "line", "square" -- or
    None where the source names a shape this project cannot identify."""

    barline: bool = False
    """Barlines run through the group rather than stopping at each staff."""

    name: str = ""
    abbreviation: str = ""

    name_shown: bool = True
    """False where the source switches the group's name off: `name` then only names a merged
    piano part and is not written beside the bracket."""

    one_part: bool = False
    """A two-staff piano brace whose second staff carries no name of its own: one instrument
    on two staves (a grand staff). An exporter whose format has a multi-staff part writes the
    two parts of `part_ids` as one; one without may keep them apart and draw the brace."""


@dataclass(frozen=True)
class PageGeometry:
    """Paper size, margins and staff scale, all in EVPU (288 to the inch)."""

    height: int
    width: int
    top: int = 0
    left: int = 0
    bottom: int = 0
    right: int = 0
    """Margins as positive distances in from each edge of the paper."""

    percent: int = 100
    """Page reduction: the staff is drawn at this percent of its nominal size."""

    later_margins: tuple[int, int, int, int] | None = None
    """Top, left, bottom, right margins of the second page, where the file has one. NotePad
    exports these, not the first page's, as the score's page margins."""

    shown_top: int | None = None
    """The top margin NotePad exports, where it is not the stored one."""

    default_margins: tuple[int, int, int, int] | None = None
    """Top, left, bottom, right margins of the document's default page (as positive distances),
    which NotePad exports as the score's page margins whatever the page specs say. The even
    pages' when `mirrored`."""

    default_bottom_sign: int = 1
    """-1 where the file stores the default page's bottom margin negative (below the paper's
    edge), which NotePad writes out negative as well; the exporter keeps it positive."""

    mirrored: bool = False
    """The file has separate margins for even and odd pages; the odd ones are the first page's."""

    below_bottom: int = 0
    """The distance the bottom margin lies *below* the paper's edge: the stored bottom margin when
    it is negative (0 otherwise). Page text set from the bottom counts from there."""

    line: tuple[int, int] | None = None
    """Left and right margin the staves are laid out between, where that is not the margins
    the page exports (a 3.x file's `PO`)."""

    text_margins: tuple[int, int, int, int] | None = None
    """Top, left, bottom, right margins page text is set from, where they are not the margins
    the page exports (a 3.x file's `PO`)."""

    fit_margins: tuple[int, int, int, int] | None = None
    """Top, left, bottom, right margins the pages after the first are filled between (a 3.x
    file's `PO` of page 2)."""

    own_margins: tuple[tuple[int, tuple[int, int, int, int]], ...] = ()
    """Page number and top, left, bottom, right margins of every page with a page spec, in from
    each edge of the paper; negative where the margin lies outside it. Other pages have the
    default ones."""


@dataclass(frozen=True)
class SystemGeometry:
    """Margins of one staff system, in EVPU of the staff's own scale."""

    first_measure: int
    """The first measure Finale fixes on this system; 0 where Finale lays it out itself."""

    next_measure: int = 0
    """The first measure of the next system, when Finale fixes it; otherwise 0."""

    stretch: int = 10000
    """How far the system's measures are stretched to fill the line, in hundredths of a percent."""

    top: int = 0
    left: int = 0
    right: int = 0
    bottom: int = 0
    """Distances from the system's staves to the edges of its area, positive."""

    above: int = 0
    """A further distance above the system (`top` and `above` together place its first staff),
    in EVPU of the page rather than of the staff."""

    percent: int = 100
    """This system's own reduction, applied on top of the page's."""

    stack: int | None = None
    """EVPU from this system's first shown staff's top line to the last one's bottom line, when
    the file lists the staves the system shows (Finale hides the empty ones per system)."""

    staff_tops: tuple[tuple[int, int], ...] = ()
    """The staves this system shows, `(staff, EVPU of its top line below the system's origin)`,
    where the file lists them for this system; else `Layout.staff_tops` holds."""

    last_percent: int = 100
    """The size of the last staff this system shows, before the system's own reduction."""

    staff_height: int = 96
    """EVPU from the top line of a staff to its bottom line before any reduction (96 is the
    nominal staff; a file can set a smaller one, which shrinks everything drawn on it)."""

    above_stored: int = 0
    top_stored: int = 0
    bottom_stored: int = 0
    """`above`, `top` and `bottom` with the sign the file stores. Room is stored negative; a
    positive value takes room away, so that the next system starts higher (piece 6866: 91
    and 113)."""


@dataclass(frozen=True)
class PageText:
    """A text block set on page 1, positioned as Finale positions it."""

    text: str
    x: int
    """EVPU from the left margin (`align` left), the centre of the text area (centre) or the
    right margin (right)."""

    y: int
    """EVPU above the top margin; negative is below it."""

    size: int
    """Point size, 0 where the block does not say."""

    align: str
    """`left`, `center` or `right`."""

    first_page: int = 1
    """The first page it is set on; 0 is every page. A block set on the pages after the first
    runs to the last page and writes `{page}` where the page number goes."""

    last_page: int = 0
    """The last page it is set on; 0 is the last page of the score."""

    parity: int = 0
    """1: odd pages only, 2: even pages only, 0: every page."""

    bottom: bool = False
    """`y` counts up from the bottom margin instead of down from the top margin."""

    baseline: bool = False
    """`y` places the text's baseline, not its top (a 3.x block)."""

    bold: bool = False
    italic: bool = False
    underline: bool = False
    font: str = ""
    fixed: bool = False
    """How the text is set, by its first character."""

    runs: tuple[TextRun, ...] = ()
    """The pieces of `text` where its style or size changes on the way."""


@dataclass(frozen=True)
class Layout:
    """The page layout a file records. Everything is optional: older files store less."""

    page: PageGeometry | None = None
    """The first page's geometry."""

    systems: tuple[SystemGeometry, ...] = ()
    """In system order."""

    system_starts: tuple[int, ...] = ()
    """The measure numbers where a system starts, as far as the file fixes them."""

    flow: tuple[tuple[int, int | None], ...] = ()
    """For a file that leaves its systems to Finale: each system's first measure and the first of
    the next (None for the last). Empty when the file stores them."""

    page_starts: tuple[int, ...] = ()
    """The measure numbers where a page after the first starts, when the file fixes them."""

    staff_gap: int | None = None
    """EVPU between one staff's bottom line and the next staff's top line in the score."""

    staff_stack: int | None = None
    """EVPU from the first staff's top line to the last staff's bottom line, in the score's
    instrument list (the height of one system's staves before its own spacing)."""

    staff_tops: tuple[tuple[int, int], ...] = ()
    """The same as `SystemGeometry.staff_tops` for every system without a list of its own."""

    view_tops: tuple[tuple[int, int], ...] = ()
    """The same for a score whose view shows a list of its own (Finale's special part extraction):
    its staves are the ones printed. Empty where systems have lists, which then decide."""

    def tops_of(self, system: SystemGeometry) -> tuple[tuple[int, int], ...]:
        """The staves `system` shows and where they stand."""
        return system.staff_tops or self.view_tops or self.staff_tops

    new_system: SystemGeometry | None = None
    """What the source gives a system it lays out anew."""

    page_text: tuple[PageText, ...] = ()

    @property
    def system_percent(self) -> int:
        """The system reduction the whole score is scaled by: that of the last system the file
        fixes the start of.

        As NotePad takes the last page's: file 4465 85 ... 100 exports at 100, file 7189
        85 ... 85 and a trailing unplaced record at 100 at 85. The first system's percent fits
        572 of 575 files, this one 573 (file 3367 fits neither).
        """
        placed = [system for system in self.systems if system.first_measure]
        return (placed or list(self.systems))[-1].percent if self.systems else 100


@dataclass(frozen=True)
class Score:
    """A whole score."""

    parts: tuple[Part, ...] = ()
    groups: tuple[PartGroup, ...] = ()
    """Braces and brackets down the left edge, outermost first."""

    title: str = ""
    title_derived: bool = False
    """The title was read off page 1's text, not from File Info: NotePad exports no title then,
    and the words are on the page already."""
    work_number: str = ""
    """The piece's number in its book (`Nr. 8`), shown as a subtitle."""
    composer: str = ""
    lyricist: str = ""
    arranger: str = ""
    layout: Layout | None = None
    text_font: tuple[str, int, bool] = ("", 0, False)
    """The font of a text that names none: name, points, whether those are fixed."""
    lyric_font: tuple[str, int, bool] = ("", 0, False)
    """The same for a verse."""
    metadata: dict[str, str] = field(default_factory=dict)
    """Anything a reader recovered that the IR does not model yet. Kept so
    information is not silently discarded on the way in -- the decision above
    puts the loss at the exporter, not the reader."""
