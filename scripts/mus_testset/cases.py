"""The generated cases: one theme each, for every release that has the feature.

A case is a function that fills a `Sheet`. What it says in musical words is what a reader has to
find; anything else a reader finds is a difference too. `KNOWN` lists where NotePad 2012 or our
converter differ from the words of a case, with the reason.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .container import Order
from .piece import RELEASES, Entry
from .sheet import Builder, Sheet

__all__ = ["CASES", "Case", "make"]


@dataclass(frozen=True)
class Case:
    name: str
    build: Builder
    since: int
    until: int
    settings: dict[str, Any] = field(default_factory=dict)

    @property
    def releases(self) -> list[str]:
        return [r.name for r in RELEASES.values() if self.since <= r.number <= self.until]


CASES: dict[str, Case] = {}


def case(since: int = 1, until: int = 12, **settings: Any) -> Callable[[Builder], Builder]:
    """Register a case for the releases `since` to `until` (numbers of `Release`)."""

    def keep(build: Builder) -> Builder:
        name = build.__name__.replace("_", "-")
        CASES[name] = Case(name, build, since, until, settings)
        return build

    return keep


def make(name: str, release: str, *, order: Order = "little") -> Sheet:
    """The filled sheet of one case in one release."""
    found = CASES[name]
    sheet = Sheet(RELEASES[release], order=order, **found.settings)
    found.build(sheet)
    return sheet


# ---- notes


@case(measures=4)
def values(s: Sheet) -> None:
    """Every note value from the breve to the 64th, dots, rests, a chord of seven notes."""
    s.play(1, 1, "C4:2. D4:8. E4:16")
    s.play(1, 2, "F4:4.. G4:16 r:8 A4:16 B4:32 C5:32 r:4")
    s.play(1, 3, "C4+E4+G4+C5+E5+G5+C6:2 r:2")
    s.play(1, 4, "D5:1")


@case(measures=3)
def short_values(s: Sheet) -> None:
    """64ths, a double-dotted eighth and a breve."""
    s.play(1, 1, "C4:64 D4:64 E4:64 F4:64 G4:64 A4:64 B4:64 C5:64 D5:8 r:4 r:2")
    s.play(1, 2, "C5:8.. D5:32 E5:2.")
    s.meter(3, 8, 1024, "8/4")
    s.play(1, 3, "G4:b")


@case(measures=2, first_entry=70000)
def large_entry_numbers(s: Sheet) -> None:
    """Entry numbers above 65535: the high word of the detail keys counts."""
    one, two, *_ = s.play(1, 1, "C4:4 D4:4 E4:2")
    s.sign(two, 1, ord("."))
    s.expect("sign", "m1.s1@1 staccato")
    s.play(1, 2, "F4:1")


@case(measures=2)
def stale_entries(s: Sheet) -> None:
    """Notes no frame names are left-overs of deleted music and are not in the score."""
    s.play(1, 1, "C4:1")
    s.play(1, 2, "D4:1")
    s.piece.stale_entries = [Entry(4096, ["B5"], 0xC0000800, note_flags=[0x80010000])]


@case(measures=8)
def keys(s: Sheet) -> None:
    """Major and minor keys to seven signs; each pitch is stored as a degree of the key."""
    s.key(1, 2)
    s.play(1, 1, "D4:4 F#4:4 C#5:4 C5!:4")
    s.key(2, -7)
    s.play(1, 2, "Cb5:4 Fb4:4 Bb4:4 B4!:4")
    s.key(3, 7)
    s.play(1, 3, "C#4:4 E#4:4 B#4:4 F##4!:4")
    s.key(4, -1, minor=True)
    s.play(1, 4, "D4:4 Bb4:4 C#5!:4 D5:4")
    s.key(5, 3, minor=True)
    s.play(1, 5, "F#4:4 E#4!:4 G#4:4 A4:4")
    s.key(6, -3)
    s.play(1, 6, "Eb4:4 Bbb4!:4 Ab4:4 A4!:4")
    s.key(7, 0)
    s.play(1, 7, "C3:4 C4:4 C5:4 C6:4")
    s.play(1, 8, "B3:1")


@case(measures=6)
def meters(s: Sheet) -> None:
    """Simple and compound time, cut time, and a change back to common time."""
    s.meter(1, 3, 1024, "3/4")
    s.play(1, 1, "C4:2.")
    s.meter(2, 2, 1536, "6/8")
    s.play(1, 2, "D4:4. E4:4.")
    s.meter(3, 2, 2048, "2/2 cut")
    s.play(1, 3, "F4:2 G4:2")
    s.meter(4, 5, 512, "5/8")
    s.play(1, 4, "A4:4 B4:4.")
    s.meter(5, 4, 1024, "4/4 common")
    s.play(1, 5, "C5:1")
    s.play(1, 6, "D5:1")


@case()
def meter_numbers(s: Sheet) -> None:
    """Option 19 off: 4/4 is printed in figures."""
    s.piece.patch("19", 65534, 4, 0)
    s.piece.patch("19", 65534, 6, 0)
    s.signature("time", 1, "4/4")
    s.play(1, 1, "C4:1")
    s.meter(2, 2, 2048, "2/2")
    s.play(1, 2, "D4:1")


@case(measures=3)
def meter_hidden(s: Sheet) -> None:
    """`MS` auxflag 0x10: the change of time is not printed, the bars still have it."""
    s.play(1, 1, "C4:1")
    s.meter(2, 3, 1024, "3/4")
    for measure in (2, 3):
        s.piece.turn_on("MS", measure, 8, 0x10)
        s.play(1, measure, "D4:2.")
    s.facts["time"] = ["m1.s1 4/4 common"]


@case(measures=2)
def meter_composite(s: Sheet) -> None:
    """Composite time: the groups 2 and 3 of `TU` in the lengths of `TL`."""
    s.meter(1, 1, 1, "2/8+3/8")
    s.piece.other("TU", 1, 2, 0, 1, 3, 0, 1)
    s.piece.other("TL", 1, 512, 1, 512, 1, 0, 0)
    for measure in (1, 2):
        s.piece.turn_on("MS", measure, 8, 0x40)
        s.play(1, measure, "C4:4 D4:4.")


@case(measures=2)
def meter_display(s: Sheet) -> None:
    """Another signature is printed than the one that counts: `ms`, from 2000 on in `MS`."""
    s.meter(1, 4, 1024, "2/2 cut")
    for measure in (1, 2):
        if s.release.measure_words > 6:
            s.piece.patch("MS", measure, 12, 2)
            s.piece.patch("MS", measure, 14, 2048)
            s.piece.turn_on("MS", measure, 16, 0x06)
        else:
            s.piece.other("ms", measure, 0, 0, 2, 2048, 2, 0)
        s.play(1, measure, "C4:2 D4:2")


@case(staves=8, measures=1)
def clefs(s: Sheet) -> None:
    """The clef a staff starts with (`IS`) and the one its first frame hold names."""
    names = ("G2", "C3", "C4", "F4", "percussion", "G2-8", "F4-8", "F3")
    for staff, name in enumerate(names, start=1):
        s.piece.patch("IS", staff, 12, s.piece.pair(staff - 1, staff - 1))
        s.clef(staff, name)
        s.play(staff, 1, "C4:1")


@case(measures=4)
def clef_changes(s: Sheet) -> None:
    """A clef from a barline on, and one in the middle of a measure (`CE`)."""
    s.play(1, 1, "C5:1")
    s.piece.clef(1, 2, 3)
    s.play(1, 2, "C3:1")
    s.piece.other("CE", 1, 3, 0, 0, 75, 0, 0, 0, 2048, 0, 75, 0, 0)
    s.piece.clef(1, 3, 1, listed=True)
    s.play(1, 3, "D3:2 D5:2")
    s.piece.clef(1, 4, 0)
    s.play(1, 4, "E5:1")
    s.expect("clef", "m2.s1 F4", "m3.s1@2 G2")


@case(measures=3)
def layers(s: Sheet) -> None:
    """Four layers, an empty one between, and a layer that starts late."""
    s.play(1, 1, "C5:2 D5:2")
    s.play(1, 1, "C4:4 D4:4 E4:4 F4:4", layer=2)
    s.play(1, 2, "G5:1")
    s.play(1, 2, "G4:2 A4:2", layer=2)
    s.play(1, 2, "G3:1", layer=3)
    s.play(1, 2, "C3:2. D3:4", layer=4)
    s.play(1, 3, "E5:1")
    s.play(1, 3, "E4:2 F4:2", layer=3)


@case(measures=2)
def second_voice(s: Sheet) -> None:
    """Voice 2 inside a layer: launched by a note, it sounds with it."""
    first, second, third = s.piece.notes(1, 1, "C5:2 E4:4 F4:4")
    first.flag(0x20000000)
    second.flag(0x10000000)
    third.flag(0x10000000)
    s.piece.frames[1, 1, 1] += s.piece.notes(1, 2, "D5:2")
    s.piece.notes(1, 2, "G4:1")
    s.expect("notes", "m1.s1 C5:2 D5:2", "m1.s1 E4:4 F4:4", "m2.s1 G4:1")


@case(measures=3)
def ties(s: Sheet) -> None:
    """Ties in a measure, over the barline, and of one note of a chord."""
    s.play(1, 1, "C4:2~ C4:4 E4+G4:4~")
    s.play(1, 2, "E4+G4:2 A4:2~")
    s.play(1, 3, "A4:1")


@case(measures=2)
def grace_notes(s: Sheet) -> None:
    """A single grace note and a beamed pair."""
    s.play(1, 1, "gD5:8 C5:2 B4:2")
    first, second = s.play(1, 2, "gC5:16 gD5:16 E5:1")[:2]
    second.flags &= ~0x0800
    s.expect("beam", "m2.s1@0 begin", "m2.s1@0 end")


@case(measures=3)
def grace_slashes(s: Sheet) -> None:
    """Option 44 puts a slash through single flagged grace notes, a beamed pair has none."""
    s.piece.patch("44", 65534, 8, 1)
    s.play(1, 1, "gD5:8 C5:1")
    second = s.play(1, 2, "gC5:16 gD5:16 E5:1")[1]
    second.flags &= ~0x0800
    s.expect("beam", "m2.s1@0 begin", "m2.s1@0 end")
    s.play(1, 3, "F5:1")
    s.facts["notes"][0] = "m1.s1 g/D5:8 C5:1"


@case(measures=4)
def tuplets(s: Sheet) -> None:
    """Triplet, quintuplet, a triplet of quarters and one in the other."""
    s.play(1, 1, "[3:2 C4:8 D4:8 E4:8 ] F4:4 G4:2")
    s.play(1, 2, "[5:4 C5:16 B4:16 A4:16 G4:16 F4:16 ] E4:4 r:2")
    s.play(1, 3, "[3:2 C4:4 E4:4 G4:4 ] C5:2")
    s.play(1, 4, "[3:2 C4:4 r:8 D4:8 E4:8 F4:8 ] G4:2")


@case(measures=2)
def tuplet_look(s: Sheet) -> None:
    """A tuplet without a bracket and one without bracket and number."""
    for measure, flags, look in ((1, 0x0691, " no bracket"), (2, 0x0690, " no bracket no number")):
        entries = s.play(1, measure, "[3:2 C4:8 D4:8 E4:8 ] F4:4 G4:2")
        entries[0].details["TP"][9] = flags
        s.facts["tuplet"] = [
            f + look if f == f"m{measure}.s1@0 start 3/2" else f for f in s.facts["tuplet"]
        ]


@case()
def hidden_notes(s: Sheet) -> None:
    """Hidden notes and rests keep their time."""
    s.play(1, 1, "C4:4 (D4:4) (r:4) E4:4")
    s.play(1, 2, "F4:1")
    s.expect("cue", *([] if s.release.number > 5 else ["m1.s1@1 D4"]))


@case()
def performance(s: Sheet) -> None:
    """Recorded playing (`ac`): a note moved in time and louder, one turned off, one softer."""
    a, b, c, _ = s.play(1, 1, "C4:4 D4:4 E4:4 F4:4")
    a.detail("ac", 1, 10, 65500, 0, 12)
    b.detail("ac", 1, 0, 0, 65410, 65408)
    c.detail("ac", 1, 0, 0, 0, -19 & 0xFFFF)
    s.play(1, 2, "F4:1")
    s.expect("cue", "m1.s1@1 D4")
    s.expect("loudness", "m1.s1@0 C4 84.44", "m1.s1@2 E4 50.00")


@case()
def beams(s: Sheet) -> None:
    """The stored beam bits decide: over the beat, and broken inside it."""
    s.beamed = False
    entries = s.play(1, 1, "C4:8 D4:8 E4:8 F4:8 G4:8 A4:8 B4:8 C5:8")
    entries[2].flags &= ~0x0800
    entries[5].flag(0x0800)
    s.play(1, 2, "C4:1")
    s.expect("beam", *(f"m1.s1@{at} {word}" for at, word in (
        ("0", "begin"), ("0.5", "continue"), ("1", "continue"), ("1.5", "end"),
        ("3", "begin"), ("3.5", "end"))))  # fmt: skip


# ---- signs at notes


@case(measures=6)
def articulations(s: Sheet) -> None:
    """The signs of the music font, by number of files that use them."""
    signs = (
        (46, "staccato"), (62, "accent"), (45, "tenuto"), (94, "strong-accent up"),
        (85, "fermata"), (178, "up-bow"), (179, "down-bow"), (217, "trill-mark"),
        (109, "inverted-mordent"), (84, "turn"), (44, "breath-mark"), (34, "caesura"),
        (103, "arpeggiate"), (117, "fermata inverted"), (33, "tremolo single 1"),
        (64, "tremolo single 2"), (190, "tremolo single 3"), (118, "strong-accent down"),
        (249, "accent"), (111, "harmonic"), (43, "stopped"),
    )  # fmt: skip
    for measure in range(1, 7):
        entries = s.play(1, measure, "C5:4 C5:4 C5:4 C5:4")
        for at, entry in enumerate(entries):
            index = 4 * (measure - 1) + at
            if index < len(signs):
                char, name = signs[index]
                s.sign(entry, index + 1, char)
                s.expect("sign", f"m{measure}.s1@{at} {name}")
    s.expect("sign", "m5.s1@2 staccato")


@case()
def two_signs(s: Sheet) -> None:
    """Two signs at one note, and the same sign at both notes of a beam."""
    one, two, _ = s.play(1, 1, "C5:8 D5:8 E5:2.")
    s.sign(one, 1, 46)
    s.sign(one, 2, 62)
    s.sign(two, 1, 46)
    s.play(1, 2, "F5:1")
    s.expect("sign", "m1.s1@0 staccato", "m1.s1@0 accent", "m1.s1@0.5 staccato")


@case()
def noteheads(s: Sheet) -> None:
    """Changed noteheads: `CN` up to 2000, `cn` from 2001; an x and a diamond."""
    tag = "CN" if s.release.number < 6 else "cn"
    size = 0 if tag == "CN" else 100
    one, two, *_ = s.play(1, 1, "C5:4 D5:4 E5:2")
    for entry, char in ((one, 192), (two, 226)):
        look = [0, char - 256] if tag == "CN" else [char - 256, 0, 0, 0, 0, 0, 0]
        entry.detail(tag, 1, size, 0, *look)
    s.play(1, 2, "F5:1")
    s.expect("notehead", "m1.s1@0 C5 x", "m1.s1@1 D5 diamond")


@case()
def small_notes(s: Sheet) -> None:
    """Notes drawn small (`AS`)."""
    one, *_ = s.play(1, 1, "C5:4 D5:4 E5:2")
    one.detail("AS", 0, 60, 0, 0, 0)
    s.play(1, 2, "F5:1")
    s.expect("size", "m1.s1@0 C5 cue")


@case()
def cautionary(s: Sheet) -> None:
    """An accidental in parentheses."""
    entries = s.play(1, 1, "C5:4 F#4!:4 E5:2")
    entries[1].note(0x00800000)
    s.play(1, 2, "F5:1")
    s.facts["accidental"] = ["m1.s1@1 F#4 sharp ()"]


@case(staves=2)
def cross_staff(s: Sheet) -> None:
    """A note drawn on the other staff (`CD`)."""
    one, two, _ = s.piece.notes(1, 1, "C5:4 C3:4 E5:2")
    two.note(0x10000000)
    two.detail("CD", 1, 2, 0, 0, 0)
    s.play(1, 2, "F5:1")
    s.play(2, 1, "C4:1")
    s.play(2, 2, "C4:1")
    s.expect("notes", "m1.s1 C5:4 C3:4 E5:2")


# ---- lines


@case(measures=4)
def slurs(s: Sheet) -> None:
    """Slurs in a measure and over the barline, one dashed, one left over from moved music."""
    a, b, c, d = s.play(1, 1, "C5:4 D5:4 E5:4 F5:4")
    e, f = s.play(1, 2, "G5:2 F5:2")
    g, h = s.play(1, 3, "E5:2 D5:2")
    s.play(1, 4, "C5:1")
    s.joined(15, ((1, 1, 0), a), ((1, 1, 1024), b))
    s.joined(15, ((1, 1, 2048), c), ((1, 2, 0), e))
    s.joined(16, ((1, 3, 0), g), ((1, 3, 2048), h))
    s.joined(15, ((1, 4, 0), f), ((1, 4, 0), d))
    s.expect("slur", "m1.s1@0 start", "m1.s1@1 stop", "m1.s1@2 start", "m2.s1@0 stop",
             "m3.s1@0 start dashed", "m3.s1@2 stop")  # fmt: skip


@case(measures=4)
def hairpins(s: Sheet) -> None:
    """Crescendo and diminuendo, one of them ending in the next measure."""
    for measure in range(1, 5):
        s.play(1, measure, "C5:4 D5:4 E5:4 F5:4")
    s.line(3, (1, 1, 0), (1, 1, 3072))
    s.line(2, (1, 2, 1024), (1, 3, 2048))
    s.expect("wedge", "m1.s1@0 crescendo", "m1.s1@3 stop", "m2.s1@1 diminuendo", "m3.s1@2 stop")


@case(measures=4)
def drawn_hairpins(s: Sheet) -> None:
    """Hairpins that are drawings: one bent line with the tip left and right."""
    for measure in range(1, 5):
        s.play(1, measure, "C5:4 D5:4 E5:4 F5:4")
    s.drawn_hairpin(41, 200, crescendo=True)
    s.drawn_hairpin(42, 200, crescendo=False)
    s.drawn_mark((1, 1, 0), 41)
    s.drawn_mark((1, 2, 3072), 42)
    s.expect("wedge", "m1.s1@0 crescendo", "m1.s1@2 stop", "m2.s1@1 diminuendo", "m2.s1@3 stop")


@case(measures=3)
def drawn_texts(s: Sheet) -> None:
    """Characters that are drawings: a number in a frame is a rehearsal mark, a word is words."""
    s.drawn_text(41, "7", framed=True)
    s.drawn_text(42, "cresc.", framed=False)
    s.drawn_text(43, "x", framed=False)
    s.drawn_mark((1, 1, 0), 41)
    s.drawn_mark((1, 2, 2048), 42)
    s.drawn_mark((1, 3, 0), 43)
    for measure in (1, 2, 3):
        s.play(1, measure, "C5:2 D5:2")
    s.expect("rehearsal", "m1.s1@0 7")
    s.expect("words", "m2.s1@2 cresc.")


@case(measures=3)
def drawn_signs(s: Sheet) -> None:
    """Signs that are drawings: breath marks, both strokes of the pick, an accent."""
    s.drawn_lines(41, (14, 28))
    s.drawn_lines(42, (10, -28), (10, 28))
    s.drawn_lines(43, (10, 28), (10, -28))
    s.drawn_lines(44, (32, -8), (-32, -8))
    s.drawn_lines(45, (77, 36))
    s.play(1, 1, "C5:2 D5:4 r:4")
    s.play(1, 2, "C5:8 D5:8 E5:2 F5:4")
    s.play(1, 3, "C5:2 D5:2")
    s.drawn_mark((1, 1, 1536), 41)
    s.drawn_mark((1, 1, 3072), 41)
    s.drawn_mark((1, 2, 0), 42)
    s.drawn_mark((1, 2, 512), 43)
    s.drawn_mark((1, 3, 2048), 44)
    s.drawn_mark((1, 3, 0), 45)
    s.expect("sign", "m1.s1@0 breath-mark tick", "m1.s1@2 breath-mark tick", "m2.s1@0 down-bow",
             "m2.s1@0.5 up-bow", "m3.s1@2 accent")  # fmt: skip


@case(measures=4)
def drawn_barline_and_registers(s: Sheet) -> None:
    """Drawings: a double barline before the last quarter, registers of an accordion, and the
    number of a rehearsal mark as an articulation."""
    s.drawn_barline(41)
    s.drawn_register(42, (0, 34))
    s.drawn_register(43, (-20, 0), (20, 0), (0, -34))
    first, *_ = s.play(1, 1, "C5:2. D5:4")
    for measure in (2, 3, 4):
        s.play(1, measure, "C5:2 D5:2")
    s.framed_sign(first, 21, "12")
    s.drawn_mark((1, 1, 2600), 41)
    s.drawn_mark((1, 2, 0), 42)
    s.drawn_mark((1, 3, 2048), 43)
    s.drawn_mark((1, 4, 3900), 41)
    s.expect("bar", "m1 middle light-light")
    s.expect("rehearsal", "m1.s1@0 12")
    s.expect("symbol", "m2.s1@0 accdnRH3RanksPiccolo", "m3.s1@2 accdnRH3RanksTremoloLower8ve")


@case(measures=5)
def drawn_endings(s: Sheet) -> None:
    """A first and a second ending drawn by hand: a line, and the number as a text."""
    for measure in range(1, 6):
        s.play(1, measure, "C5:1")
    s.piece.turn_on("MS", 1, 10, 0x08)
    _backward(s, 3)
    s.piece.expression(31, b"1.")
    s.piece.expression(32, b"2.")
    s.drawn_bracket(41, 400, closed=True)
    s.drawn_bracket(42, 400)
    for measure, text, drawing in ((3, 31, 41), (4, 32, 42)):
        s.text_mark((1, measure, 0), text)
        s.drawn_mark((1, measure, 0), drawing)
    s.expect("bar", "m1 repeat forward", "m3 repeat backward")
    s.expect("ending", "m3 start 1 '1.'", "m3 stop 1", "m4 start 2 '2.'", "m4 discontinue 2")


@case(measures=4)
def lines(s: Sheet) -> None:
    """Octave line, trill line, dashed and solid lines, a line with a hook."""
    for measure in range(1, 5):
        s.play(1, measure, "C5:4 D5:4 E5:4 F5:4")
    s.facts["notes"][0] = "m1.s1 C6:4 D6:4 E6:4 F6:4"
    s.line(5, (1, 1, 0), (1, 1, 3072), flags=0x8601)
    s.line(10, (1, 2, 0), (1, 2, 2048))
    s.line(12, (1, 3, 0), (1, 3, 2048), flags=0x8601)
    s.line(14, (1, 4, 0), (1, 4, 2048), flags=0x8601)
    s.expect("octave-shift", "m1.s1@0 down 8", "m1.s1@3 stop 8")
    s.expect("dashes", "m2.s1@0 start", "m2.s1@2 stop")
    s.expect("bracket", "m3.s1@0 start solid none", "m3.s1@2 stop down")
    s.expect("sign", "m4.s1@0 trill-mark", "m4.s1@0 wavy-line start", "m4.s1@2 wavy-line stop")


@case()
def glissandos(s: Sheet) -> None:
    """A wavy and a straight line from note to note."""
    a, b = s.play(1, 1, "C4:2 C5:2")
    c, d = s.play(1, 2, "C5:2 C4:2")
    s.joined(25, ((1, 1, 0), a), ((1, 1, 2048), b), attach=0x4000)
    s.joined(26, ((1, 2, 0), c), ((1, 2, 2048), d), attach=0x4000)
    s.expect("glissando", "m1.s1@0 start", "m1.s1@2 stop")
    s.expect("slide", "m2.s1@0 start", "m2.s1@2 stop")


# ---- expressions


@case(measures=4)
def dynamics(s: Sheet) -> None:
    """Marks of the music font on a measure and on a note."""
    marks = ((102, "f"), (112, "p"), (70, "mf"), (80, "mp"), (196, "ff"), (185, "pp"),
             (90, "fz"), (167, "sfz"))  # fmt: skip
    for number, (char, _) in enumerate(marks, start=1):
        s.piece.expression(number, bytes([char]), font=0, size=24)
    for measure in range(1, 5):
        entries = s.play(1, measure, "C5:2 D5:2")
        first, second = 2 * measure - 1, 2 * measure
        s.text_mark((1, measure, 0), first)
        s.note_mark(entries[1], second)
        s.expect("dynamics", f"m{measure}.s1@0 {marks[first - 1][1]}")
        s.expect("dynamics", f"m{measure}.s1@2 {marks[second - 1][1]}")


@case(staves=3)
def words(s: Sheet) -> None:
    """Words with umlauts on one staff, on every staff and on those of a staff list."""
    s.piece.expression(1, "sch\u00f6n fließend".encode("cp1252"))
    s.piece.expression(2, b"dolce")
    s.piece.expression(3, b"p")
    s.text_mark((2, 1, 0), 1)
    s.text_mark((0, 1, 2048), 2, staves=0)
    s.piece.other("DC", 5, 1, 3, 0, 0, 0, 0)
    s.piece.other("dc", 5, 1, 2, 3, 0, 0, 0)
    s.text_mark((0, 2, 0), 3, staves=5)
    for staff in (1, 2, 3):
        s.play(staff, 1, "C5:2 D5:2")
        s.play(staff, 2, "E5:1")
        s.expect("words", f"m1.s{staff}@2 dolce")
    s.expect("words", "m1.s2@0 sch\u00f6n fließend", "m2.s1@0 p", "m2.s3@0 p")


@case(measures=4)
def text_styles(s: Sheet) -> None:
    """Bold and italic of expressions, a text repeat and words on the page."""
    words = ("einfach", "fett", "schr\u00e4g", "beides")
    for number, text in enumerate(words):
        s.piece.expression(number + 1, text.encode("cp1252"), style=number)
        s.text_mark((1, number + 1, 0), number + 1)
        s.play(1, number + 1, "C5:2 D5:2")
    s.piece.other("RT", 1, text=b"Fine".ljust(12, b"\0"))
    s.piece.other("RS", 1, 0, 0, 1, 12, 2, 0)
    s.piece.other("RU", 2, 0, 0, 0, 1, 0, 0)
    if s.release.number == 1:
        s.piece.other("HS", 1, 0, 0, 0x0C01, 3, 0, s.piece.pair(0x82, 0))
        s.piece.other("HT", 1, text=b"Seitentext".ljust(48, b"\0"))
    else:
        s.piece.block(1, "Seitentext", style=3)
        s.piece.other("pT", 1, 1, 0, 0, 1, 1, 0x28, 0, 0, 0, 0, 0, 0)
    s.expect("words", *(f"m{n}.s1@0 {t}" for n, t in enumerate(words, 1)), "m2.s1@0 Fine")
    s.expect("credit", "page 1 Seitentext")
    s.expect("style", "Fine: italic", "Seitentext: bold italic", "beides: bold italic",
             "fett: bold", "schr\u00e4g: italic")  # fmt: skip


@case(since=2, measures=2)
def styles_inside_a_text(s: Sheet) -> None:
    """Underlined words, and a text on the page whose style changes on the way."""
    s.piece.expression(1, b"betont", style=4)
    s.text_mark((1, 1, 0), 1)
    plain, bold = s.piece.markup(1, 12), s.piece.markup(1, 12, style=1)
    s.piece.block(1, b"Worte: " + bold + b"Erika " + plain + b"Muster")
    s.piece.other("pT", 1, 1, 0, 0, 1, 1, 0x28, 0, 0, 0, 0, 0, 0)
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")
    s.expect("words", "m1.s1@0 betont")
    s.expect("credit", "page 1 Worte: Erika Muster")
    s.expect("style", "betont: underline", "Erika: bold")


@case(measures=3)
def rehearsal_marks(s: Sheet) -> None:
    """Letters and numbers in a frame (`De`), and framed words."""
    for number, words in enumerate((b"A", b"12", b"sempre"), start=1):
        s.piece.expression(number, words, flags=0x08)
        s.piece.other("De", number, 0, 0, 18, 18, 147, 0x1001)
        s.text_mark((1, number, 0), number)
        s.play(1, number, "C5:1")
    s.expect("rehearsal", "m1.s1@0 A", "m2.s1@0 12")
    s.expect("words", "m3.s1@0 sempre")


@case(measures=3)
def tempos(s: Sheet) -> None:
    """Tempo words that play: quarters, and dotted quarters."""
    s.piece.expression(1, b"Allegro", value=132, aux=1024, plays=1)
    s.piece.expression(2, b"Andante", value=60, aux=1536, plays=1)
    s.text_mark((1, 1, 0), 1)
    s.text_mark((1, 2, 0), 2)
    for measure in (1, 2, 3):
        s.play(1, measure, "C5:1")
    s.expect("words", "m1.s1@0 Allegro", "m2.s1@0 Andante")
    s.facts["tempo"] = ["m1 132", "m2 90"]


@case()
def starting_tempo(s: Sheet) -> None:
    """The tempo of the document options, in dotted quarters."""
    s.piece.patch("39", 65534, 6, 80)
    s.piece.patch("13", 65534, 2, 1536)
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")
    s.facts["tempo"] = ["m1 120"]


@case()
def sound_changes(s: Sheet) -> None:
    """Words that change the sound, one of them hidden (flag 0x80), and a loudness."""
    s.piece.expression(1, b"pizz.", value=45, plays=0xC0)
    s.piece.expression(2, b"arco", value=48, plays=0xC0)
    s.piece.expression(3, b"f", font=0, size=24, value=88, plays=2)
    s.text_mark((1, 1, 0), 1)
    s.piece.add("DY", 2, 2, 0, 48, 0, 0, s.piece.pair(1, 0x90))
    s.text_mark((1, 2, 2048), 3)
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:2 E5:2")
    s.expect("words", "m1.s1@0 pizz.")
    s.expect("program", "m1.s1@0 46", "m2.s1@0 49")
    s.expect("dynamics", "m2.s1@2 f")
    s.expect("velocity", "m2.s1@2 98")


@case(measures=3)
def sound_changes_of_the_midi_tool(s: Sheet) -> None:
    """Program events in the MIDI data (`ME`): the part's own, a change, a repeat."""
    s.piece.detail("ME", 1, 1, 0, 0, 0xC0, 0, 0)
    s.piece.detail("ME", 1, 2, 0, 0, 0xB0, 7, 90, 2048, 0, 0xC0, 48, 0)
    s.piece.detail("ME", 1, 3, 0, 0, 0xC0, 48, 0)
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:2 E5:2")
    s.play(1, 3, "F5:1")
    s.expect("program", "m2.s1@2 49")


@case(staves=2)
def staff_without_the_key(s: Sheet) -> None:
    """A staff that ignores the key signature (`IS` +22 bit 0): its notes count from C."""
    s.piece.turn_on("IS", 2, 22, 0x01)
    s.key(1, -3)
    s.play(1, 1, "Eb5:1")
    s.piece.notes(2, 1, "Eb5:2 Bb4:2")
    s.expect("notes", "m1.s2 C5:2 G4:2")
    s.facts["key"] = ["m1.s1 -3 major", "m1.s2 0 major"]


@case()
def separate_places(s: Sheet) -> None:
    """A mark with its own place on this staff (`DI`)."""
    s.piece.expression(1, b"dolce")
    s.piece.add("DY", 1, 1, 0, 48, 1, 0, s.piece.pair(1, 0x18))
    s.piece.other("DI", 1, 1, 1, 0, 30, 0, 0)
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")
    s.expect("words", "m1.s1@0 dolce")


# ---- lyrics and chords


@case(measures=3)
def lyrics(s: Sheet) -> None:
    """Two verses, chorus and section; hyphens, umlauts, an elision."""
    s.lyrics("verse", 1, "Wol-ken \u00fcber W\u00e4l-der zie\u00a0hen")
    s.lyrics("verse", 2, "zwei-te Stro-phe")
    s.lyrics("chorus", 1, "Ei-ne")
    s.lyrics("section", 1, "la la")
    a, b, c, d = s.play(1, 1, "C5:4 D5:4 E5:4 F5:4")
    e, f, g = s.play(1, 2, "G5:4 F5:4 E5:2")
    h, i = s.play(1, 3, "D5:2 C5:2")
    for entry, index in ((a, 1), (b, 2), (c, 3), (d, 4), (e, 5), (f, 6)):
        s.syllable(entry, 1, index)
    for entry, index in ((a, 1), (b, 2)):
        s.syllable(entry, 2, index)
    s.syllable(g, 1, 1, "ch")
    s.syllable(h, 1, 2, "ch")
    s.syllable(i, 1, 1, "se")
    s.expect("lyric", "m1.s1@0 verse1 begin Wol", "m1.s1@1 verse1 end ken",
             "m1.s1@2 verse1 single \u00fcber", "m1.s1@3 verse1 begin W\u00e4l",
             "m2.s1@0 verse1 end der", "m2.s1@1 verse1 single zie|_|hen",
             "m1.s1@0 verse2 begin zwei", "m1.s1@1 verse2 end te",
             "m2.s1@2 verse1 begin Ei", "m3.s1@0 verse1 end ne",
             "m3.s1@2 verse1 single la")  # fmt: skip


@case(measures=2)
def lyrics_cyrillic(s: Sheet) -> None:
    """A Cyrillic font (character set 204): the bytes are Windows-1251."""
    s.piece.font(2, "Times New Roman Cyr", 204)
    raw = "\u043d\u0435-\u0431\u043e \u043f\u043e\u0451\u0442".encode("cp1251")
    s.piece.text("verse", 1, s.piece.markup(2, 12) + raw)
    a, b = s.play(1, 1, "C5:2 D5:2")
    (c,) = s.play(1, 2, "E5:1")
    for index, entry in enumerate((a, b, c), start=1):
        s.syllable(entry, 1, index)
    s.expect("lyric", "m1.s1@0 verse1 begin \u043d\u0435", "m1.s1@2 verse1 end \u0431\u043e",
             "m2.s1@0 verse1 single \u043f\u043e\u0451\u0442")  # fmt: skip


@case(measures=3)
def melisma(s: Sheet) -> None:
    """A syllable held over several notes, with its line."""
    s.lyrics("verse", 1, "Ah nun")
    a, *_ = s.play(1, 1, "C5:4 D5:4 E5:4 F5:4")
    b, _ = s.play(1, 2, "G5:2 F5:2")
    s.play(1, 3, "E5:1")
    s.syllable(a, 1, 1, wext=300)
    s.syllable(b, 1, 2)
    s.expect("lyric", "m1.s1@0 verse1 single Ah extend", "m2.s1@0 verse1 single nun")


@case(measures=4)
def chords(s: Sheet) -> None:
    """Chord symbols: major, minor, sevenths, another bass, in a flat key."""
    s.suffix(1, "m", 0, 3, 7)
    s.suffix(2, "7", 0, 4, 7, 10)
    a, b, c, d = s.play(1, 1, "C5:4 D5:4 E5:4 F5:4")
    s.chord(a, 0x60)
    s.chord(b, 0x61, 1)
    s.chord(c, 0x64, 2)
    s.chord(d, 0x60, 0, 0x62)
    s.key(2, -2)
    (e,) = s.play(1, 2, "Bb4:1")
    s.chord(e, 0x60)
    (f,) = s.play(1, 3, "Eb5:1")
    s.chord(f, 0x163)
    s.play(1, 4, "F5:1")
    s.expect("harmony", "m1.s1@0 C major", "m1.s1@1 D minor", "m1.s1@2 G dominant",
             "m1.s1@3 C major /E", "m2.s1@0 Bb major", "m3.s1@0 E major")  # fmt: skip


@case(since=2)
def chord_looks(s: Sheet) -> None:
    """A chord without its suffix, small letters, a bass under a line and at a slant."""
    s.suffix(1, "m", 0, 3, 7)
    a, b, c, d = s.play(1, 1, "D5:4 E5:4 F5:4 G5:4")
    s.chord(a, 0x61, 1, bare=True)
    s.chord(b, 0x8062, 1)
    s.chord(c, 0x8063)
    s.chord(d, 0x60, 0, 0x80E2)
    (e,) = s.play(1, 2, "C5:1")
    s.chord(e, 0x60, 0, 0x4064)
    s.expect("harmony", "m1.s1@0 D minor bare", "m1.s1@1 E minor small",
             "m1.s1@2 F minor bare small", "m1.s1@3 C major /E small vertical",
             "m2.s1@0 C major /G diagonal")  # fmt: skip


# ---- barlines and repeats


@case(measures=6)
def barlines(s: Sheet) -> None:
    """The stored barlines; the last measure keeps a stored double barline."""
    names = {2: "light-light", 3: "dashed", 4: "heavy", 5: "light-heavy", 1: "", 0: "none"}
    for measure, bar in enumerate((2, 3, 4, 5, 1, 2), start=1):
        s.piece.measure(measure, bar=bar)
        s.play(1, measure, "C5:1")
        if names[bar]:
            s.expect("bar", f"m{measure} right {names[bar]}")


@case(since=6)
def no_final_barline(s: Sheet) -> None:
    """Option 09 word 5 at 0: the last measure keeps its plain barline."""
    s.piece.patch("09", 65534, 10, 0)
    s.final = False
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")


def _backward(s: Sheet, measure: int, passes: int = 2) -> None:
    number = s.release.number
    flags = 0x0400 if number < 5 else 0x0840 if number < 9 else 0x0800 if number < 11 else 0
    s.piece.other("BR", measure, 0, passes, 0, 0, 0, flags, 0, 0, 0, 0, 0, 0)


@case(measures=4)
def repeats(s: Sheet) -> None:
    """A repeated part from a forward to a backward repeat."""
    for measure in range(1, 5):
        s.play(1, measure, "C5:1")
    s.piece.turn_on("MS", 2, 10, 0x08)
    _backward(s, 3)
    s.expect("bar", "m2 repeat forward", "m3 repeat backward")


@case(measures=5)
def endings(s: Sheet) -> None:
    """First and second ending."""
    for measure in range(1, 6):
        s.play(1, measure, "C5:1")
    s.piece.turn_on("MS", 1, 10, 0x08)
    _backward(s, 3)
    trigger = 0 if s.release.number < 5 else 0x0400
    for measure, text in ((3, b"1."), (4, b"2.")):
        s.piece.other("ES", measure, 0, 0, 24, 0, 0, trigger, 0, 0, 24, 0, 0, 0)
        s.piece.other("EE", measure, int(text[:1]), 0, 0, 0, 0, 0)
        s.piece.other("ET", measure, text=text.ljust(12, b"\0"))
    s.expect("bar", "m1 repeat forward", "m3 repeat backward")
    s.expect("ending", "m3 start 1 '1.'", "m3 stop 1", "m4 start 2 '2.'")
    s.expect("ending", "m4 stop 2" if s.release.number < 5 else "m4 discontinue 2")


@case(measures=4)
def jumps(s: Sheet) -> None:
    """Text repeats: a jump back to the start and the end of the piece."""
    s.piece.other("RT", 1, text=b"D.C. al Fine".ljust(24, b"\0"))
    s.piece.other("RT", 2, text=b"Fine".ljust(12, b"\0"))
    for number in (1, 2):
        s.piece.other("RS", number, 0, 0, 1, 12, 0, 0)
    old = s.release.number < 11
    stops = s.release.number > 4
    """Up to 98 the flag word is another list and no value of it is known to stop."""
    s.piece.other("RU", 4, 0, 1, 1, 1, 0, 0x0400 if old else 0x0410)
    s.piece.other("RU", 2, 0, 2, 0, 2, 0, 0x0C00 if old else 0x0440)
    for measure in range(1, 5):
        s.play(1, measure, "C5:1")
    s.expect("words", "m4.s1@4 D.C. al Fine", f"m2.s1@{4 if stops else 0} Fine")
    s.expect("jump", "m4 dacapo yes", *(["m2 fine yes"] if stops else []))


# ---- staves


@case(staves=4, measures=1)
def transposition(s: Sheet) -> None:
    """B flat, E flat, F and octave instruments: C4 sounds, and is written higher in its key."""
    kinds = (
        (1, 2, "-1 -2 0", "D4", "2 major"),
        (5, 3, "-5 -9 0", "A4", "3 major"),
        (4, 1, "-4 -7 0", "G4", "1 major"),
        (7, 0, "0 0 -1", "C5", "0 major"),
    )
    s.facts["key"] = []
    for staff, (steps, fifths, value, written, key) in enumerate(kinds, start=1):
        s.piece.patch("IS", staff, 20, (steps & 63) << 6 | (fifths & 63))
        s.piece.notes(staff, 1, "C4:1")
        s.expect("notes", f"m1.s{staff} {written}:1")
        s.expect("key", f"m1.s{staff} {key}")
        s.expect("transpose", f"m1.s{staff} {value}")


def _style(s: Sheet, number: int, name: str, mask: int, **words: int) -> None:
    """A staff style (`SY`): `words` are settings (`w10=0x42`), `mask` says which of them count."""
    long = s.release.staff_words > 18  # 2003 on
    data = [0] * (42 if long else 24)
    data[2], data[8], data[14] = 0x6700, 5, -4
    data[12] = data[13] = s.piece.pair(-4, -4)
    if long:
        data[17:23] = [-517, 0x0600, 0, 0, 0, 0x241F]
    at = 36 if long else 18
    data[at], data[at + 1] = mask & 0xFFFF, mask >> 16
    data[-1] = 7
    for word, value in words.items():
        data[int(word[1:])] = value
    s.piece.other("SY", number, *data, text=name.encode("latin-1").ljust(48, b"\0"))


def _styled(s: Sheet, staff: int, number: int, first: int, last: int) -> None:
    """Puts a style on whole measures of a staff (`Sy`)."""
    end = s.piece.long(0x7FFFFFFF)
    s.piece.add("Sy", staff, number, 0, 0, 0, 0, 0, first, 0, 0, last, *end)
    if s.release.name == "2006":  # "this staff has styles": NotePad passes them over without it
        s.piece.turn_on("IS", staff, 10, 0x1000)


@case(since=5, staves=5, measures=4)
def staff_styles(s: Sheet) -> None:
    """Notes a staff style leaves blank sound on; a style can give a whole staff another
    transposition, but in the middle of a piece the staff keeps its own."""
    notation, transposition = 0x1000_0000, 0x0003_0100
    _style(s, 1, "Blank: Layer 1", notation, w2=0x6706)
    _style(s, 2, "Blank: All Layers", notation, w2=0x6006)
    _style(s, 3, "Normal", notation)
    _style(s, 4, "Clarinet", transposition, w10=0x42)
    _style(s, 5, "Blank: Layer 2", notation, w2=0x6716)
    _style(s, 6, "Sets nothing", 0, w2=0x6706, w10=0x42)
    for staff in range(1, 6):
        for measure in (1, 2, 3):
            s.play(staff, measure, "C5:2 E5:2")
            if staff < 4:  # noqa: PLR2004
                s.play(staff, measure, "C4:1", layer=2)
    _styled(s, 1, 1, 2, 4)
    _styled(s, 1, 3, 3, 3)
    _styled(s, 2, 2, 2, 2)
    _styled(s, 3, 5, 2, 2)
    _styled(s, 3, 6, 3, 3)
    _styled(s, 4, 4, 1, 4)
    _styled(s, 5, 4, 2, 2)
    blank_high, blank_low = {(1, 2), (2, 2)}, {(2, 2), (3, 2)}
    s.facts["notes"] = ["m4.s1 (r:1)"]
    for measure in (1, 2, 3):
        for staff in (1, 2, 3, 5):
            blank = (staff, measure) in blank_high
            s.expect("notes", f"m{measure}.s{staff} {'(C5:2) (E5:2)' if blank else 'C5:2 E5:2'}")
        for staff in (1, 2, 3):
            blank = (staff, measure) in blank_low
            s.expect("notes", f"m{measure}.s{staff} {'(C4:1)' if blank else 'C4:1'}")
    s.expect("notes", *(f"m{m}.s4 D5:2 F#5:2" for m in (1, 2, 3)))
    s.expect("transpose", "m1.s4 -1 -2 0")
    s.facts["key"] = [f"m1.s{staff} {2 if staff == 4 else 0} major" for staff in range(1, 6)]  # noqa: PLR2004


@case(staves=2)
def names(s: Sheet) -> None:
    """Full and short staff names, with an umlaut."""
    s.name(1, "Fl\u00f6te", "Fl.")
    s.name(2, "Klarinette", "Kl.")
    for staff in (1, 2):
        s.play(staff, 1, "C5:1")
        s.play(staff, 2, "D5:1")


@case(staves=4)
def groups(s: Sheet) -> None:
    """A bracket over two staves and a brace that makes a piano part."""
    if s.release.number == 1:
        s.piece.others.pop(("IU", 0))
        for place, group in enumerate((1, 1, 2, 2)):
            s.piece.add("IU", 0, place + 1, group, 0, 0, *s.piece.long(-240 * place))
        s.piece.other("GS", 1, 2, -20, 0, 0, 0, 0)
        s.piece.other("GS", 2, 3, -20, 0, 0, 0, 0)
    else:
        size = 15 if s.release.number < 5 else 20
        for number, first, kind in ((1, 1, 2), (2, 3, 3)):
            look = [first, first + 1, 0, 0, 0, kind, -24, 0, 0, 1, 0x0440]
            s.piece.detail("NG", 0, number, *look, *[0] * (size - len(look)))
    for staff in range(1, 5):
        s.play(staff, 1, "C5:1")
        s.play(staff, 2, "D5:1")
    s.parts = [[1], [2], [3, 4]]
    s.expect("group", "1-2 bracket barline yes")


@case(staves=2)
def staff_lines(s: Sheet) -> None:
    """A staff with one line and one without signatures."""
    s.piece.patch("IS", 1, 14, 1)
    s.piece.patch("IS", 1, 16, 4)
    s.key(1, 2)
    s.piece.patch("IS", 2, 22, 0x0020)
    for staff in (1, 2):
        s.play(staff, 1, "D5:1")
        s.play(staff, 2, "E5:1")
    s.expect("staff-details", "m1.s1 1")
    s.facts["key"] = ["m1.s1 2 major", "m1.s2 2 major hidden"]


@case(staves=3)
def staves_of_two_and_three_lines(s: Sheet) -> None:
    """`topLines` 1: `botLines` is a mask of the lines; 0: their number."""
    s.piece.patch("IS", 1, 14, 1)
    s.piece.patch("IS", 1, 16, 0b01010)
    s.piece.patch("IS", 2, 16, 3)
    for staff in s.staves:
        s.play(staff, 1, "D5:1")
        s.play(staff, 2, "E5:1")
    s.expect("staff-details", "m1.s1 2", "m1.s2 3")


@case()
def bare_staff(s: Sheet) -> None:
    """A staff without clefs and barlines, as for chant."""
    s.piece.turn_on("IS", 1, 22, 0x0088)
    s.play(1, 1, "D5:1")
    s.play(1, 2, "E5:1")
    s.facts["clef"] = ["m1.s1 G2 hidden"]
    s.facts["bar"] = ["m1 right none", "m2 right none"]


@case(since=2, until=11)
def percussion(s: Sheet) -> None:
    """A percussion staff: the map gives the place, the head and the sound."""
    s.piece.other("DL", 1, text=b"Schlagwerk".ljust(12, b"\0"))
    for note, plays, line, head, name in (
        (36, 36, 1, 207, b"Kick"), (38, 38, 5, 207, b"Snare"), (42, 44, 9, 192, b"Hat"),
    ):  # fmt: skip
        s.piece.detail("DF", 1, note, plays, line, head, 250 if head == 207 else head, 0)
        s.piece.details["DN", 1, note] = name.ljust(10, b"\0")
    masks = [0, 0, 1 << 4 | 1 << 6 | 1 << 10, 0, 0, 0, 0, 0]
    s.piece.other("DS", 1, 1, *masks, 0, 0, 0)
    s.piece.patch("IS", 1, 10, 0x2000)
    s.piece.patch("IS", 1, 12, s.piece.pair(12, 12))
    s.piece.instrument(1, "Sound 1", 9, 0)
    s.clef(1, "percussion")
    s.piece.notes(1, 1, "C2:4 D2:4 F#2:4 D2:4")
    s.piece.notes(1, 2, "C2:1")
    s.expect("notes", "m1.s1 D4:4 A4:4 E5:4 A4:4", "m2.s1 D4:1")
    s.expect("unpitched", "m1.s1@0 D4", "m1.s1@1 A4", "m1.s1@2 E5", "m1.s1@3 A4", "m2.s1@0 D4")
    s.expect("notehead", "m1.s1@2 E5 x")
    s.sounds.clear()
    s.expect("instrument", *(f"p1 {n}: channel 10, program 1, unpitched {u}"
                             for n, u in (("Kick", 37), ("Snare", 39), ("Hat", 45))))  # fmt: skip


@case()
def own_key(s: Sheet) -> None:
    """A staff with its own key in a measure (`FL`, floating key)."""
    s.piece.turn_on("IS", 1, 22, 0x8000)
    for measure in (1, 2):
        s.piece.detail("FL", 1, measure, 2, 0, 0, 0, 0x0800, 0, 0, 0, 0, 0)
    s.piece.key_at = lambda measure: (2, 0)  # type: ignore[method-assign]
    s.play(1, 1, "D4:2 F#4:2")
    s.play(1, 2, "C#5:1")
    s.signature("key", 1, "2 major")


# ---- page


@case(measures=6)
def multi_rests(s: Sheet) -> None:
    """Three measures of rest drawn as one."""
    s.play(1, 1, "C5:1")
    s.piece.other("XI", 2, 360, 5, -8, 1, 2, 9, 48, 0, 0, 0, 0, 0)
    s.play(1, 5, "D5:1")
    s.play(1, 6, "E5:1")
    s.expect("multirest", "m2 3")


@case(measures=9)
def systems(s: Sheet) -> None:
    """Stored systems of three, two and four measures."""
    s.piece.systems([(1, 4), (4, 6), (6, 10)])
    for measure in range(1, 10):
        s.play(1, measure, "C5:1")


@case(since=2)
def page_text(s: Sheet) -> None:
    """A title and a line at the foot of the page, with an umlaut."""
    s.piece.block(1, "\u00dcbung f\u00fcr zwei")
    s.piece.block(2, "unten")
    s.piece.other("pT", 1, 1, 0, 0, 1, 1, 0x28, 0, 0, 0, 0, 0, 0,
                  2, 0, 0, 1, 1, 0x128, 0, 0, 0, 0, 0, 0)  # fmt: skip
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")
    s.expect("credit", "page 1 \u00dcbung f\u00fcr zwei", "page 1 unten")


@case(until=1)
def page_text_35(s: Sheet) -> None:
    """The page texts of Finale 3.5: `HS` and `HT`."""
    s.piece.other("HS", 1, 0, 0, 0x0C01, 0, 0, s.piece.pair(0x82, 0))
    s.piece.other("HT", 1, text="\u00dcbung".encode("cp1252").ljust(48, b"\0"))
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")
    s.expect("credit", "page 1 \u00dcbung")


@case(since=2)
def measure_text(s: Sheet) -> None:
    """Words hung on a measure (`mt`)."""
    s.piece.block(1, "langsam")
    s.piece.detail("mt", 1, 2, 1, 0, 48, 0, 0)
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")
    s.expect("words", "m2.s1@0 langsam")


@case(since=2, measures=2)
def measure_text_left_over(s: Sheet) -> None:
    """An `mt` record of a measure whose `MS` does not announce one is not shown."""
    s.piece.block(1, "langsam")
    s.piece.block(2, "vergessen")
    s.piece.detail("mt", 1, 1, 2, 0, 48, 0, 0)
    s.piece.detail("mt", 1, 2, 1, 0, 48, 0, 0)
    s.piece.left_over_texts.add(1)
    s.play(1, 1, "C5:1")
    s.play(1, 2, "D5:1")
    s.expect("words", "m2.s1@0 langsam")


# ---- everything together


@case(staves=3, measures=8)
def combined(s: Sheet) -> None:
    """Where features meet: a transposing staff in two layers, a tuplet under a slur over the
    barline with words, a grace note with a sign, a repeat with endings, marks for every staff."""
    s.key(1, -2)
    s.meter(1, 3, 1024, "3/4")
    s.piece.patch("IS", 1, 20, 1 << 6 | 2)
    s.expect("transpose", "m1.s1 -1 -2 0")
    s.facts["key"][0] = "m1.s1 0 major"
    s.piece.patch("IS", 3, 12, s.piece.pair(3, 3))
    s.clef(3, "F4")
    s.name(1, "Klarinette", "Kl.")
    s.lyrics("verse", 1, "Gr\u00fc-ne Wie-se")
    s.piece.expression(1, b"f", font=0, size=24, value=88, plays=2)
    s.piece.expression(2, b"cresc.")
    s.text_mark((0, 1, 0), 1, staves=0)
    s.text_mark((2, 3, 1024), 2)
    for staff in (1, 2, 3):
        s.expect("dynamics", f"m1.s{staff}@0 f")
    s.expect("velocity", "m1.s1@0 98", "m1.s2@0 98", "m1.s3@0 98")
    s.expect("words", "m3.s2@1 cresc.")
    a, b, *_ = s.play(1, 1, "[3:2 Bb4:8 C5:8 D5:8 ] Eb5:4 F5:4~")
    s.play(1, 1, "D4:2.", layer=2)
    c, d, _ = s.play(1, 2, "F5:4 E5!:4 Eb5!:4")
    s.joined(15, ((1, 1, 0), a), ((1, 2, 0), c))
    s.expect("slur", "m1.s1@0 start", "m2.s1@0 stop")
    for index, entry in enumerate((a, c, d), start=1):
        s.syllable(entry, 1, index)
    s.expect("lyric", "m1.s1@0 verse1 begin Gr\u00fc", "m2.s1@0 verse1 end ne",
             "m2.s1@1 verse1 begin Wie")  # fmt: skip
    s.line(3, (2, 2, 0), (2, 3, 1024))
    s.expect("wedge", "m2.s2@0 crescendo", "m3.s2@1 stop")
    _, e, _ = s.play(2, 1, "gC5:16 Bb4:8 A4:8 G4:2")[1:]
    s.sign(e, 1, 46)
    s.expect("sign", "m1.s2@0.5 staccato")
    for measure in range(2, 9):
        s.play(2, measure, "Bb4:4 D5:4 F5:4")
        s.play(3, measure, "Bb2:2.")
    s.play(3, 1, "Bb2:2.")
    for measure in range(3, 9):
        s.play(1, measure, "D5:2.")
    s.piece.turn_on("MS", 3, 10, 0x08)
    _backward(s, 5)
    s.expect("bar", "m3 repeat forward", "m5 repeat backward")
    s.facts["notes"] = [f for f in s.facts["notes"] if ".s1 " not in f]
    s.expect("notes", "m1.s1 C5:8 D5:8 E5:8 F5:4 G5:4~", "m1.s1 E4:2.", "m2.s1 G5:4 F#5:4 F5:4",
             *(f"m{m}.s1 E5:2." for m in range(3, 9)))  # fmt: skip
    s.facts["tie stop"] = ["m2.s1@0 G5"]
    s.facts["accidental"] = ["m2.s1@1 F#5 sharp", "m2.s1@2 F5 natural"]
