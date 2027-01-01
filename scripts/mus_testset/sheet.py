"""One case: the piece that is written and what a reader has to find in it.

Every method puts something into the piece and says in musical words what was put in. The
expectation comes from the arguments, never from a converter. The words are those of `observe`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from fractions import Fraction

from .container import Order
from .piece import GRACENOTE, TIE_END, TIE_START, Entry, Piece, Release, padded

__all__ = ["Sheet", "Spot"]

Spot = tuple[int, int, int]
"""Staff, measure and place in the measure in EDU."""

_LINE_STYLES = {25: 1, 26: 3}
"""Word 40 of a glissando and of a slide: without it NotePad leaves the line out."""

_SIGNS = {"##": "double-sharp", "#": "sharp", "bb": "flat-flat", "b": "flat", "": "natural"}


def _quarters(at: Fraction | int) -> str:
    amount = Fraction(at) / 1024
    if amount.denominator in (1, 2, 4, 8):
        return str(int(amount)) if amount.denominator == 1 else str(float(amount))
    return str(amount)


class Sheet:
    """A piece together with its expected facts."""

    def __init__(
        self,
        release: Release,
        *,
        staves: int = 1,
        measures: int = 2,
        order: Order = "little",
        first_entry: int = 1,
    ) -> None:
        self.release = release
        self.piece = Piece(
            release, staves=staves, measures=measures, order=order, first_entry=first_entry
        )
        self.facts: defaultdict[str, list[str]] = defaultdict(list)
        self.final = release.number > 5
        """The last measure is drawn with a final barline (option 09, spec 7.5)."""
        self.beamed = True
        self.parts = [[staff] for staff in range(1, staves + 1)]
        self.sounds = {staff: self._sound(staff) for staff in range(1, staves + 1)}
        self._ties: set[tuple[int, int, str]] = set()
        for staff in range(1, staves + 1):
            self.clef(staff, "G2")
        self.facts["tempo"] = ["m1 96"]
        self.signature("time", 1, "4/4 common")
        self.signature("key", 1, "0 major")
        self._shapes = 0

    @staticmethod
    def _sound(staff: int) -> str:
        return f"Sound {staff}: channel {(staff - 1) % 16 + 1}, program {73 + staff % 16}"

    @property
    def staves(self) -> range:
        return range(1, self.piece.staves + 1)

    def expect(self, kind: str, *lines: str) -> None:
        self.facts[kind] += lines

    def clef(self, staff: int, name: str) -> None:
        """The clef a staff starts with."""
        self.facts["clef"] = [f for f in self.facts["clef"] if not f.startswith(f"m1.s{staff} ")]
        self.facts["clef"].append(f"m1.s{staff} {name}")

    def signature(self, kind: str, measure: int, value: str) -> None:
        """Key or time of every staff from `measure` on."""
        lines = self.facts[kind]
        self.facts[kind] = [f for f in lines if not f.startswith(f"m{measure}.")]
        self.facts[kind] += [f"m{measure}.s{staff} {value}" for staff in self.staves]

    # ---- music

    def play(
        self, staff: int, measure: int, music: str, *, layer: int = 1, start: int = 0
    ) -> list[Entry]:
        """Notes of one layer, see `Piece.notes`; they are also the expected notes."""
        entries = self.piece.notes(staff, measure, music, layer=layer, start=start)
        plain = [t for t in music.split() if t[0] != "[" and t != "]"]
        where = f"m{measure}.s{staff}" + (f"@{_quarters(start)}" if start else "")
        self.expect("notes", f"{where} {' '.join(plain)}".replace("!", ""))
        for entry in entries:
            self._look(entry, f"m{measure}.s{staff}", (staff, layer))
        if self.beamed:
            self._beams(entries, f"m{measure}.s{staff}")
        self._tuplets(music, entries, f"m{measure}.s{staff}")
        return entries

    def _look(self, entry: Entry, where: str, voice: tuple[int, int]) -> None:
        for which, pitch in enumerate(entry.pitches):
            place = f"{where}@{_quarters(entry.at)} {pitch}"
            tie = (*voice, pitch)
            if tie in self._ties:
                self._ties.discard(tie)
                entry.note(TIE_END, which)
                self.expect("tie stop", place)
            if entry.note_flags[which] & TIE_START:
                self._ties.add(tie)
            if entry.note_flags[which] & 0x01000000:
                sign = pitch.strip("ABCDEFG-0123456789")
                self.expect("accidental", f"{place} {_SIGNS[sign]}")

    def _beams(self, entries: list[Entry], where: str) -> None:
        group: list[Entry] = []
        for entry in [*entries, None]:
            short = entry and entry.pitches and entry.dura < 1024 and not entry.flags & GRACENOTE
            if entry is None or not short or entry.flags & 0x0800:
                if len(group) > 1:
                    words = ["begin", *["continue"] * (len(group) - 2), "end"]
                    for one, word in zip(group, words, strict=True):
                        self.expect("beam", f"{where}@{_quarters(one.at)} {word}")
                group = []
            if entry is not None and short:
                group.append(entry)

    def _tuplets(self, music: str, entries: list[Entry], where: str) -> None:
        index = 0
        opened: list[str] = []
        for token in music.split():
            if token == "]":
                self.expect("tuplet", f"{where}@{_quarters(entries[index - 1].at)} stop")
                opened.pop()
            elif token[0] == "[":
                played, normal = token[1:].split(":")
                opened.append(token)
                self.expect("tuplet", f"{where}@{_quarters(entries[index].at)} start "
                            f"{played}/{normal}")  # fmt: skip
            else:
                index += 1

    def spot(self, spot: Spot) -> str:
        staff, measure, at = spot
        return f"m{measure}.s{staff}@{_quarters(at)}"

    # ---- signatures

    def meter(self, measure: int, beats: int, beat: int, name: str) -> None:
        """A time signature from `measure` on; the key stays."""
        for number in range(measure, self.piece.measures + 1):
            self.piece.patch("MS", number, 4, beats)
            self.piece.patch("MS", number, 6, beat)
            if self.release.measure_words > 6:
                self.piece.patch("MS", number, 12, beats)
                self.piece.patch("MS", number, 14, beat)
        self.signature("time", measure, name)

    def key(self, measure: int, fifths: int, minor: bool = False) -> None:
        """A key signature from `measure` on. Put it before the notes: they are stored in it."""
        for number in range(measure, self.piece.measures + 1):
            self.piece.patch("MS", number, 2, fifths & 0xFF | (0x100 if minor else 0))
        self.signature("key", measure, f"{fifths} {'minor' if minor else 'major'}")

    # ---- marks

    def text_mark(self, spot: Spot, number: int, *, y: int = 48, staves: int | None = None) -> None:
        """Expression `number` at a place in a measure (`DY`)."""
        staff, measure, at = spot
        word = self.piece.pair(staff, 0x10) if staves is None else self.piece.pair(staves, 0)
        self.piece.add("DY", measure, number, at, y, 0, 0, word)

    def note_mark(self, entry: Entry, number: int, *, x: int = 0, y: int = 48) -> None:
        """Expression `number` on a note (`ED`)."""
        entry.detail("ED", number, x, y, 0, 0x8000)

    def drawn_hairpin(self, number: int, width: int, *, crescendo: bool) -> None:
        """Shape expression `number`: a line from the open end to the tip at the origin and back.

        The line is stored 360 wide and scaled, as Finale's own hairpins are."""
        across = -360 if crescendo else 360
        begin = width if crescendo else -width
        frame = (min(begin, 0), 18, max(begin, 0), -18)
        steps = [
            ("so", (begin, 18, *frame, width * 1000 // 360, 500, 0, 0, 0)),
            ("lw", (128,)),
            ("sd", (18, 0)),
            ("rl", (across, -36)),
            ("rl", (-across, -36)),
            ("st", ()),
        ]
        self._drawing(number, steps)

    def drawn_text(self, number: int, words: str, *, framed: bool) -> None:
        """Shape expression `number`: characters, with a rectangle around them if `framed`."""
        origin = (0, 0, 0, 0, 0, 0, 1000, 1000, 0, 0, 0)
        steps: list[tuple[str, tuple[int, ...]]] = []
        if framed:
            steps += [("so", origin), *_PEN, ("re", (96, 96)), ("st", ())]
        steps += [("so", origin), ("sf", (1, 18, 0)), *(("dc", (ord(c),)) for c in words)]
        self._drawing(number, [*steps, ("st", ())])

    def drawn_lines(self, number: int, *lines: tuple[int, int]) -> None:
        """Shape expression `number`: straight lines, one after the other."""
        origin = (0, 0, 0, 0, 0, 0, 1000, 1000, 0, 0, 0)
        self._drawing(number, [("so", origin), *(("rl", line) for line in lines), ("st", ())])

    def drawn_bracket(self, number: int, width: int, *, closed: bool = False) -> None:
        """Shape expression `number`: a line with an upright end down at the left, or at both."""
        self._drawing(number, _bracket(width, closed=closed))

    def drawn_barline(self, number: int) -> None:
        """Shape expression `number`: two upright lines through the staff."""
        steps = [step for x in (-4, 15) for step in (_origin(x, 46), ("rl", (0, -91)), ("st", ()))]
        self._drawing(number, steps)

    def drawn_register(self, number: int, *dots: tuple[int, int]) -> None:
        """Shape expression `number`: a circle with two level lines, and dots at these places."""
        steps = [_origin(-50, 50), *_PEN, ("el", (100, -100)), ("st", ())]
        for y in (17, -17):
            steps += [_origin(-45, y), ("rl", (90, 0)), ("st", ())]
        for x, y in dots:
            steps += [_origin(x - 12, y + 12), ("el", (24, -24)), ("fs", ())]
        self._drawing(number, steps)

    def _drawing(self, number: int, steps: Sequence[tuple[str, tuple[int, ...]]]) -> None:
        """`DO` with its shape."""
        self.piece.other("DO", number, 600 + number, 0, 0, 0, 0, 0x0800)
        self._drawn_shape(600 + number, steps)

    def _drawn_shape(self, shape: int, steps: Sequence[tuple[str, tuple[int, ...]]]) -> None:
        """`SD` names the list of instructions `sL` and their data `sb`."""
        piece = self.piece
        piece.other("SD", shape, shape, shape, 0, 0, 0, 0)
        codes = [(ord(code[0]) << 8 | ord(code[1]), len(data)) for code, data in steps]
        piece.other("sL", shape, *(w for code, n in codes for w in (code, piece.pair(n, 0))))
        numbers = [value & 0xFFFFFFFF for _, data in steps for value in data]
        piece.other("sb", shape, *(w for value in numbers for w in piece.long(value)))

    def drawn_mark(self, spot: Spot, number: int) -> None:
        """Shape expression `number` at a place in a measure (`DY` with the shape flag)."""
        staff, measure, at = spot
        self.piece.add("DY", measure, number, at, -60, 0, 0, self.piece.pair(staff, 0x30))

    def sign(
        self,
        entry: Entry,
        number: int,
        char: int,
        *,
        y: int = 48,
        play: int = 0,
        font: int = 0,
        shape: int = 0,
    ) -> None:
        """Articulation `number`, drawn as a font character or (`play` 6) as the `shape`."""
        if ("IX", number) not in self.piece.others:
            size = font | 24 << 8
            self.piece.other("IX", number, char, size, 0, 0, 0, 0x5018, char, size, 0, 0, 16, play,
                             0, 0, 0, 0, shape, shape, *[0] * 6)  # fmt: skip
        entry.detail("IM", number, 0, 0, y, 0)

    def framed_sign(self, entry: Entry, number: int, text: str) -> None:
        """Articulation `number`: a shape, characters in a rectangle."""
        steps = [_origin(-36, 36), *_PEN, ("re", (72, -72)), ("st", ())]
        steps += [_origin(-9, -15), ("sf", (1, 12, 0))]
        shape = 800 + number
        self._drawn_shape(shape, [*steps, *(("dc", (ord(c),)) for c in text), ("st", ())])
        size = 24 << 8
        self.piece.other("IX", number, 62, size, 0, 0, 0, 0x101A, 62, size, 0, 0, 16, 7,
                         0, 0, 0, 0, shape, shape, *[0] * 6)  # fmt: skip
        entry.detail("IM", number, 0, 0, 48, 0)

    def line(self, kind: int, start: Spot, end: Spot, *, flags: int = 0x8200) -> int:
        """A smart shape between two places in measures."""
        size = 48 if self.release.number > 8 else 42
        words = [0] * size
        words[:3] = [kind, flags, 0]
        words[3:7] = [start[0], start[1], *self.piece.long(start[2])]
        words[8:10] = [-60, 0x4000]
        words[11] = 36
        words[18:22] = [end[0], end[1], *self.piece.long(end[2])]
        words[23:25] = [-60, 0x4000]
        words[26] = 36
        return self._shape(words, start[1], end[1])

    def _shape(self, words: Sequence[int], first: int, last: int) -> int:
        self._shapes += 1
        self.piece.other("Sx", self._shapes, *words)
        for measure in range(first, last + 1):
            self.piece.add("Mx", measure, self._shapes, 0, 0, 0, 0, 0)
        return self._shapes

    def joined(
        self, kind: int, start: tuple[Spot, Entry], end: tuple[Spot, Entry], attach: int = 0x6000
    ) -> None:
        """A smart shape from note to note: slur, glissando."""
        size = 48 if self.release.number > 8 else 42
        words = [0] * size
        words[:5] = [kind, 0x8200 if attach == 0x6000 else 0x8201, attach, start[0][0], start[0][1]]
        words[7:10] = [0, 12, 0x4201]
        words[10:14] = [250, 0, 0, 36]
        words[18:20] = [end[0][0], end[0][1]]
        words[22:25] = [0, 12, 0x4201]
        words[25:29] = [250, 0, 0, 36]
        if kind in _LINE_STYLES:
            words[9] = words[24] = 0
            words[38:41] = [1, 1, _LINE_STYLES[kind]]
        number = self._shape(words, start[0][1], end[0][1])
        for one in {id(start[1]): start[1], id(end[1]): end[1]}.values():
            one.detail("Ex", number, 0, 0, 0, 0)

        def link() -> None:
            """The entries get their numbers only when the file is written."""
            words[5:7] = self.piece.long(start[1].number)
            words[20:22] = self.piece.long(end[1].number)
            self.piece.other("Sx", number, *words)

        self.piece.late.append(link)

    def lyric_line(self, kind: int, start: tuple[Spot, Entry], end: tuple[Spot, Entry]) -> None:
        """A hyphen (38) or word extension (39) between two syllables, from 2004 on (`Lx`)."""
        size = 48
        words = [0] * size
        words[:5] = [kind, 0x8200, 0x6000, start[0][0], start[0][1]]
        words[18:20] = [end[0][0], end[0][1]]
        number = self._shape(words, start[0][1], end[0][1])
        start[1].detail("Lx", number, 0, 0, 0, 0)

        def link() -> None:
            words[5:7] = self.piece.long(start[1].number)
            words[20:22] = self.piece.long(end[1].number)
            self.piece.other("Sx", number, *words)

        self.piece.late.append(link)

    def syllable(
        self, entry: Entry, number: int, index: int, kind: str = "ve", *, y: int = 0, wext: int = 0
    ) -> None:
        """Hang syllable `index` of a verse (`ve`), chorus (`ch`) or section (`se`) on a note."""
        entry.detail(kind, number, index, 0, y, wext)

    def lyrics(self, section: str, number: int, words: str, *, font: int = 1) -> None:
        raw = words.encode(self.piece.codepage)
        self.piece.text(section, number, self.piece.markup(font, 12) + raw)

    def name(self, staff: int, full: str, short: str = "") -> None:
        """Staff names: text blocks, in 3.5 the records `IN` and `in`."""
        for offset, tag, words, kind in (
            (30, "IN", full, "part name"),
            (32, "in", short, "short name"),
        ):
            if not words:
                continue
            if self.release.number == 1:
                raw = words.encode(self.piece.codepage) + b"\0"
                self.piece.other(tag, staff, text=padded(raw, 12))
            else:
                block = self.piece.block(100 + 2 * staff + offset % 4 // 2, words)
                self.piece.patch("IS", staff, offset, block)
            self.expect(kind, f"p{staff} {words}")

    def chord(
        self, entry: Entry, root: int, suffix: int = 0, bass: int = 0, *, bare: bool = False
    ) -> None:
        """`bare`: the suffix is not printed (3.5 has no bit for it and prints it always)."""
        if suffix and not bare and self.release.number > 1:
            root |= 0x2000
        if self.release.number < 5:
            entry.detail("CH", root, bass, suffix, 0, 0)
        else:
            entry.detail("Ch", root, bass, suffix, 0, 0, 12, 102, 1, 0, 0)

    def suffix(self, number: int, letters: str, *notes: int) -> None:
        slots = [w for c in letters for w in (ord(c), 0, 0, 1 | 12 << 8, 0, 0)]
        self.piece.other("IV", number, *slots)
        self.piece.other("IK", number, *padded_words([*notes, 0]))

    # ---- the end

    def expected(self) -> dict[str, list[str]]:
        """Add what follows from the piece as a whole, and sort."""
        facts = defaultdict(list, {kind: list(lines) for kind, lines in self.facts.items()})
        filled = {(s, m) for s, m, _ in self.piece.frames}
        for staff in self.staves:
            for measure in range(1, self.piece.measures + 1):
                rest = f"m{measure}.s{staff} "
                if (staff, measure) not in filled and rest + "(r:1)" not in facts["notes"]:
                    facts["notes"].append(rest + "r:1")
        if self.final and not any(f.startswith(f"m{self.piece.measures} ") for f in facts["bar"]):
            facts["bar"].append(f"m{self.piece.measures} right light-heavy")
        for system, first in enumerate(self.piece.system_starts[1:], start=2):
            kind = "page" if system in self.piece.page_systems else "system"
            facts["break"].append(f"m{first} {kind}")
        facts["measures"] = [str(self.piece.measures)]
        facts["staves"] = [str(self.piece.staves)]
        facts["parts"] = [str(len(self.parts))]
        for number, staves in enumerate(self.parts, start=1):
            facts["instrument"] += [
                f"p{number} {self.sounds[s]}" for s in staves if s in self.sounds
            ]
        return {kind: sorted(lines) for kind, lines in facts.items() if lines}


def padded_words(words: Sequence[int]) -> list[int]:
    return [*words, *[0] * (-len(words) % 6)]


Builder = Callable[[Sheet], None]


_PEN: tuple[tuple[str, tuple[int, ...]], ...] = (("lw", (256,)), ("sd", (18, 0)))
"""Width and dash of a line; a rectangle or an ellipse without them is not seen."""


def _origin(x: int, y: int) -> tuple[str, tuple[int, ...]]:
    """The start of an object at a point, in its real size."""
    return "so", (x, y, 0, 0, 0, 0, 1000, 1000, 0, 0, 0)


def _bracket(width: int, *, closed: bool) -> list[tuple[str, tuple[int, ...]]]:
    steps = [_origin(width, 24), ("rl", (-width, 0)), ("rl", (0, -60)), ("st", ())]
    return [*steps, _origin(width, 24), ("rl", (0, -60)), ("st", ())] if closed else steps
