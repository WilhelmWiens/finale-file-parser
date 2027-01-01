"""Write a small piece as the records of one Finale release.

A case says what the music is (`notes(1, 1, "C4:4 r:4 F#4:2")`); this module turns it into rows,
slots and text in the layout the release uses. The layouts are those of `docs/formats/mus-spec.md`,
written out here again on purpose: nothing is imported from the reader, so a mistake in the reader
cannot hide in the writer. NotePad 2012 opening the files is the check on both.
"""

from __future__ import annotations

import re
import struct
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from .container import Order, mus_file

__all__ = ["RELEASES", "Entry", "Piece", "Release"]

OPTIONS = 65534
_PLAYBACK_LIST = 65400
"""The staves of the playback in 2006; NotePad writes no instruments without this list."""

_PLACED = (3, 0, 0, 1, 0, 0, 2, 0, 3, 0, 0, 0)
"""Words 6 to 17 of `DT` from 2004 on, the same in most files: where the marking is put. With
zeros NotePad puts it at the start of the measure."""

SETBIT = 0x80000000
NOTEBIT = 0x40000000
V2_LAUNCH = 0x20000000
VOICE2 = 0x10000000
CHORDBIT = 0x04000000
FLOATREST = 0x01000000
GRACENOTE = 0x00800000
NOTEDTAIL = 0x00400000
IMRKDTAIL = 0x00200000
TEXTDTAIL = 0x00100000
TUPLSTART = 0x00080000
PRFMDATA = 0x00020000
HIDDEN = 0x00008000
BMEXTDTAIL = 0x00004000
FLIPTIE = 0x00002000
SPECIALALTS = 0x00001000
BEATBIT = 0x00000800
SECBEAMBIT = 0x00000400
FREEZSTEM = 0x00000100
STEMDTAIL = 0x00000080
CROSUPBIT = 0x00000040
DOUBLESTEM = 0x00000004
UPSTEM = 0x00000001

TIE_START = 0x40000000
TIE_END = 0x20000000
CROSSBIT = 0x10000000
ACCIDENTAL = 0x01000000
PARENTHESES = 0x00800000

X_EXPRESSION = 0x0001
X_SHAPE = 0x0020
X_SORTED = 0x0080

_DETAIL_FLAGS = {
    "IM": (IMRKDTAIL, 0),
    "ve": (TEXTDTAIL, 0),
    "ch": (TEXTDTAIL, 0),
    "se": (TEXTDTAIL, 0),
    "TP": (TUPLSTART, 0),
    "CH": (CHORDBIT, 0),
    "Ch": (CHORDBIT, 0),
    "ac": (PRFMDATA, 0),
    "CD": (CROSUPBIT, 0),
    "AS": (NOTEDTAIL, 0),
    "CN": (NOTEDTAIL, 0),
    "cn": (NOTEDTAIL, 0),
    "Ah": (NOTEDTAIL, 0),
    "UE": (BMEXTDTAIL, 0),
    "DE": (BMEXTDTAIL, 0),
    "Ts": (SPECIALALTS, 0),
    "do": (SPECIALALTS, 0),
    "sB": (SECBEAMBIT, 0),
    "ST": (STEMDTAIL, 0),
    "BH": (STEMDTAIL, 0),
    "BL": (STEMDTAIL, 0),
    "ED": (0, X_EXPRESSION),
    "Ex": (0, X_SHAPE),
    "Lx": (TEXTDTAIL, 0),
}


@dataclass(frozen=True)
class Release:
    """What a file of one Finale release looks like (record sizes: survey of 7,397 files)."""

    name: str
    number: int
    """Order of appearance, to compare releases: 1 for 3.5 to 12 for 2006."""

    banner: str
    compressed: bool
    year: int
    stamps: tuple[str, str]
    """Version of the program and of its file format, four bytes each, lowest part first."""

    @property
    def is_3x(self) -> bool:
        """One-row frame holds, later layers in `LL`: 3.5, 3.7 and 97."""
        return self.number <= 3

    @property
    def staff_words(self) -> int:
        return 18 if self.number < 8 else 36

    @property
    def measure_words(self) -> int:
        return 6 if self.number < 5 else 12 if self.number < 11 else 18

    @property
    def inline_expressions(self) -> bool:
        return self.number < 9

    @property
    def slots24(self) -> bool:
        """`Iu`, two rows per slot, instead of `IU`."""
        return self.number >= 5


_CODA = "Copyright (c) 1987-{} Coda Music Technology"
_MM = "Copyright (c) 1987-{} MakeMusic{} Inc."
RELEASES = {
    r.name: r
    for r in (
        Release(
            "3.5",
            1,
            "Finale(R) 3.5 Copyright (c) 1995 Coda Music Technology",
            False,
            1998,
            ("03035003", "02045203"),
        ),
        Release(
            "3.7", 2, "Finale(R) 3.7 " + _CODA.format(1996), False, 1998, ("0c027003", "01047203")
        ),
        Release(
            "97", 3, "Finale(R) 97 " + _CODA.format(1997), False, 1999, ("07028003", "01048203")
        ),
        Release(
            "98", 4, "Finale(R) 98 " + _CODA.format(1998), False, 2000, ("02010304", "01040304")
        ),
        Release(
            "2000", 5, "Finale(R) 2000 " + _CODA.format(1999), False, 2002, ("09020105", "03040105")
        ),
        Release(
            "2001", 6, "Finale(R) 2001 " + _CODA.format(2001), True, 2003, ("10020007", "01040007")
        ),
        Release(
            "2002", 7, "Finale(R) 2002 " + _CODA.format(2002), True, 2003, ("02030107", "01040107")
        ),
        Release(
            "2003", 8, "Finale(R) 2003 " + _CODA.format(2002), True, 2003, ("05020008", "01040108")
        ),
        Release(
            "2004", 9, "Finale(R) 2004 " + _CODA.format(2003), True, 2005, ("16020009", "01040109")
        ),
        Release(
            "2004b",
            10,
            "Finale(R) 2004b " + _MM.format(2004, "!"),
            True,
            2005,
            ("3a020009", "01040209"),
        ),
        Release(
            "2005",
            11,
            "Finale(R) 2005 " + _MM.format(2004, "!"),
            True,
            2006,
            ("0a01000a", "0204010a"),
        ),
        Release(
            "2006",
            12,
            "Finale(R) 2006 " + _MM.format(2005, ""),
            True,
            2007,
            ("0402020b", "0104030b"),
        ),
    )
}

VALUES = {"b": 8192, "1": 4096, "2": 2048, "4": 1024, "8": 512, "16": 256, "32": 128, "64": 64}
_PITCH = re.compile(r"([A-G])(##|bb|#|b)?(-?\d)$")
_ALTER = {None: 0, "": 0, "#": 1, "##": 2, "b": -1, "bb": -2}
_CLEFS = (
    (-10, 38), (-4, 66), (-2, 66), (2, 63), (-10, 214), (-3, 86), (9, 116), (0, 63),
    (-12, 38), (0, 66), (-6, 66), (-8, 66), (-10, 139), (-17, 160), (-5, 230),
)  # fmt: skip


def duration(value: str) -> int:
    """EDU of a written value: `4`, `4.`, `8..`."""
    plain = VALUES[value.rstrip(".")]
    dots = len(value) - len(value.rstrip("."))
    return plain * 2 - (plain >> dots)


@dataclass
class Entry:
    """One entry slot chain: a note, a chord or a rest."""

    dura: int
    pitches: list[str] = field(default_factory=list)
    flags: int = SETBIT
    extended: int = X_SORTED
    note_flags: list[int] = field(default_factory=list)
    number: int = 0
    at: Fraction = Fraction(0)
    """Where it sounds, in EDU from the barline."""
    value: str = ""
    details: dict[str, list[int]] = field(default_factory=dict)

    def flag(self, *bits: int, ext: int = 0) -> Entry:
        for bit in bits:
            self.flags |= bit
        self.extended |= ext
        return self

    def note(self, bits: int, which: int = 0) -> Entry:
        self.note_flags[which] |= bits
        return self

    def detail(self, tag: str, *words: int) -> Entry:
        """Append words to the entry detail `tag` and set the flag that announces it."""
        self.details.setdefault(tag, []).extend(words)
        flag, extended = _DETAIL_FLAGS.get(tag, (0, 0))
        self.flags |= flag
        self.extended |= extended
        return self


class Piece:
    """The records of one file. Staves and measures are numbered from 1."""

    def __init__(
        self,
        release: Release,
        *,
        staves: int = 1,
        measures: int = 1,
        order: Order = "little",
        first_entry: int = 1,
    ) -> None:
        self.release = release
        self.staves = staves
        self.measures = measures
        self.order: Order = order
        self.mark = "<" if order == "little" else ">"
        self.others: dict[tuple[str, int], bytes] = {}
        self.details: dict[tuple[str, int, int], bytes] = {}
        self.left_over_texts: set[int] = set()  # measures whose `mt` rows `MS` does not announce
        self.frames: dict[tuple[int, int, int], list[Entry]] = {}
        self.frame_start: dict[tuple[int, int, int], int] = {}
        self.clefs: dict[tuple[int, int], tuple[int, int]] = {}
        self.first_entry = first_entry
        self.sections: dict[tuple[str, int], bytes] = {}
        self.stale_entries: list[Entry] = []
        self.late: list[Callable[[], None]] = []
        """Run when the entries have their numbers (records that name an entry)."""
        self.file: dict[str, Any] = {}
        """Container settings passed on to `mus_file`: stray bytes, platform, File Info ..."""
        self._defaults()

    # ---- raw records

    def pack(self, words: Iterable[int]) -> bytes:
        data = [w & 0xFFFF for w in words]
        return struct.pack(f"{self.mark}{len(data)}H", *data)

    def long(self, value: int) -> list[int]:
        """A 32-bit number as two words in the file's own order."""
        low, high = value & 0xFFFF, value >> 16 & 0xFFFF
        return [low, high] if self.order == "little" else [high, low]

    def other(self, tag: str, cmper: int, *words: int, text: bytes = b"") -> None:
        self.others[tag, cmper] = self.pack(words) + text

    def add(self, tag: str, cmper: int, *words: int) -> None:
        """Append a slot to a list record."""
        self.others[tag, cmper] = self.others.get((tag, cmper), b"") + self.pack(words)

    def detail(self, tag: str, first: int, second: int, *words: int) -> None:
        self.details[tag, first, second] = self.pack(words)

    def patch(self, tag: str, cmper: int, offset: int, value: int) -> None:
        """Set the word at `offset` of an others record."""
        data = bytearray(self.others[tag, cmper])
        data[offset : offset + 2] = (value & 0xFFFF).to_bytes(2, self.order)
        self.others[tag, cmper] = bytes(data)

    def turn_on(self, tag: str, cmper: int, offset: int, bits: int) -> None:
        """Set bits in the word at `offset` of an others record."""
        word = int.from_bytes(self.others[tag, cmper][offset : offset + 2], self.order)
        self.patch(tag, cmper, offset, word | bits)

    def pair(self, first: int, second: int) -> int:
        """The word whose bytes at the lower and the higher offset are `first` and `second`."""
        a, b = first & 0xFF, second & 0xFF
        return a | b << 8 if self.order == "little" else a << 8 | b

    # ---- the document every piece starts from

    def _defaults(self) -> None:
        r = self.release
        for tag, words in self._options().items():
            self.other(tag, OPTIONS, *words)
        self.font(0, "Maestro", 2)
        self.font(1, "Times New Roman")
        plays = 0x3000 if r.number > 5 else 0
        self.other("LA", 0, 6, 0, 0, 0, 0, 0x7F80 if plays else 0x0F80)
        self.other("LA", 1, -6, 0, 0, 0, 0, 0x7B80 if plays else 0x0B80)
        self.other("LA", 2, 0, 0, 0, 0, 0, plays)
        self.other("LA", 3, 0, 0, 0, 0, 0, plays)
        for length, width in ((256, 60), (512, 84), (1024, 123), (2048, 168), (4096, 240)):
            self.other("DA", length, width)
        self.detail("CL", 0, 0, 144)
        for staff in range(1, self.staves + 1):
            self.staff(staff)
        for measure in range(1, self.measures + 1):
            self.measure(measure)
        self.stack(range(1, self.staves + 1))
        self._pages()

    def _options(self) -> dict[str, list[int]]:
        """The document options with a known meaning, with ordinary values."""
        number = self.release.number
        options = {
            "01": [0, 0, 3, 3, -80, 0],
            "02": [-144, 144, 144, -144, 0, 0],
            "03": [0, 0, 18, 18, 0, 0],
            "04": [-72, -22, 1, 12, 0, 1],
            # Word 1 to 3: the characters of the black, half and whole notehead. Without them
            # NotePad writes no changed notehead.
            "06": [1, 207, 250, 119, 87, 110],
            "09": [228, 197, 168, 244, 0 if number < 4 else 183, int(number > 5)],
            "13": [4, 1024, 75, -8, 0, 1],
            "14": [0, 3368, 85, 0, 12, 0],
            "15": [0, 144, 0, 2380, 32, 6],
            "16": [-144, 144, 144, -144, 0, 1],
            "17": [-80, 0, 0, -200, 6, 0],
            "19": [24, 0, 1, 1, 99, 67],
            "23": [50, 6, 46, 46, 0, 0],
            "27": [1, 0, 0, 147, 128, 24],
            "39": [24, 0, 100, 96, 0, 0],
            "44": [0, 0, 0, 7, 0, 2],
            "58": [0, 18, 0, 18, 147, 147],
            "59": [147, 6, 6, 8, 8, 0],
            "62": [-1, -2500, 0, 414, 0, 774],
            "64": [0, 147, 3, 0, 0, 147],
            "66": [-72, -22, 1, 12, 0, 1],
            "67": [0, 0, 774, 774, 774, 147],
            "69": [147, 0, 217, 126, 219, 96],
            "72": [72, 147, 0, 0, 24, 24],
        }
        fonts = [0, 24, 0] * 4 + [1, 12, 0, 0, 18, 0, 1, 10, 0, 1, 10, 0]
        slots = 32 if number == 1 else 40 if number < 8 else 44
        options["24"] = (fonts + [1, 12, 0] * slots)[: slots * 3]
        # The slots that hold signs of the music font, as real files have them; the noteheads
        # are among them, and NotePad writes no changed notehead in a text font.
        for slot in (*range(18, 28), 29, *range(34, 39)):
            if slot < slots:
                options["24"][3 * slot : 3 * slot + 3] = [0, 24, 0]
        if number > 1:
            options["79"] = [-72, 0, 1, 12, 0, 0]
            options["80"] = [-72, 0, 1, 12, 0, 0]
        if number >= 6:
            table: list[int] = []
            for index in range(16 if number < 8 else 18):
                adjust, char = _CLEFS[min(index, len(_CLEFS) - 1)]
                table += [adjust, char, -4, 0, 0, 0, 0, 0, 0]
            options["95"] = table
        return options

    def font(self, number: int, name: str, charset: int = 0) -> None:
        raw = name.encode("latin-1") + b"\0"
        self.other("FN", number, self.pair(charset, 0x20), 2, 0, 0, 0, 0, text=padded(raw, 12))

    def staff(self, number: int, *, clef: int = 0, transposition: int = 0) -> None:
        version = self.release.number
        words = [0] * self.release.staff_words
        words[2] = 0 if version < 5 else 0x0700 if version == 5 else 0x6700
        if self.release.staff_words > 18:
            words[17:23] = [-517, 0x0600, 0, 0, 0, 0x241F]
        words[6] = self.pair(clef, 0)
        words[4] = 0x1800
        words[8] = 5
        words[10] = transposition
        words[12] = self.pair(-4, -4)
        words[13] = self.pair(-4, -4)
        words[14] = -4
        self.other("IS", number, *words)
        if version < 12:
            self.other("PL", number, *[number - 1] * 6, 0x5055, 0, 0, 0, 0, 0)
        else:
            self.other("PL", number, *[number - 1, 101, 33, 1] * 6)
        self.instrument(number, f"Sound {number}", (number - 1) % 16, 72 + number % 16)

    def instrument(self, number: int, name: str, channel: int, program: int) -> None:
        """Instrument `number` (from 1); the program goes where the release keeps it."""
        self.other("oc", number, text=padded(name.encode("latin-1") + b"\0", 12))
        if self.release.number == 12:
            self.other("OC", number, channel, program, 0, 0, 0, 0)
            return
        self.other("OC", number, 0x8000 | channel, 0, 0, 0, 0, 0)
        words = 1 if self.release.number == 1 else 2
        if ("MP", 0) not in self.others:
            self.other("MP", 0, *[0] * 66 * words)
        self.patch("MP", 0, 2 * words * channel, program)

    def measure(
        self,
        number: int,
        *,
        beats: int = 4,
        beat: int = 1024,
        key: int = 0,
        minor: bool = False,
        bar: int = 1,
        width: int = 400,
        aux: int = 0,
        flags: int = 0,
    ) -> None:
        words = [width, key & 0xFF | (0x100 if minor else 0), beats, beat, aux, bar << 4 | flags]
        if self.release.measure_words > 6:
            words += [beats, beat, 0xF0] + [0] * (self.release.measure_words - 9)
        self.other("MS", number, *words)

    def stack(self, staves: Iterable[int], system: int = 0) -> None:
        """The instrument list: which staves a system shows, 240 EVPU apart."""
        tag = "Iu" if self.release.slots24 else "IU"
        self.others.pop((tag, system), None)
        for place, staff in enumerate(staves):
            slot = [staff, 0, 0, 0, *self.long(-240 * place)]
            self.add(tag, system, *slot, *([1, 0, 0, 32767, -1, 32767] if tag == "Iu" else []))
        if self.release.number == 12 and system == 0:
            whole = [32767, 0, 0, 0, 0, 0, 1, 0, 0, 32767, -1, 32767]
            self.others["Iu", _PLAYBACK_LIST] = self.pack(whole) + self.others[tag, system]

    def _pages(self) -> None:
        """One page; systems of four measures."""
        spans = range(1, self.measures + 1, 4)
        self.systems([(m, min(m + 4, self.measures + 1)) for m in spans])
        page = [*self.long(3368), *self.long(2380), 1, 2]
        if self.release.number > 1:
            self.other("PS", 1, *page, -144, 144, 144, -144, 100, 0)
        else:
            self.other("PS", 1, *page)

    def systems(self, spans: Sequence[tuple[int, int]]) -> None:
        """The stored systems as (first measure, first measure of the next one)."""
        r = self.release
        self.page_systems: list[int] = []
        self.system_starts = [first for first, _ in spans]
        for key in [k for k in self.others if k[0] in ("SS", "FS", "fS")]:
            del self.others[key]
        for number, (first, after) in enumerate(spans, start=1):
            if r.number > 2:
                words = [-80, 0, 0, -200, first, 0, after, 0, 10000, 100, -80, 1536]
                self.other("SS", number, *words, *[0] * (6 if r.number > 10 else 0))
                continue
            self.other("SS", number, -80, 0, 0, -200, first, 0x80)
            if r.number == 1:
                self.other("FS", number, after, first, 142, 100, 0, 0)
            else:
                self.other("fS", number, first, after, 142, 10000, 0, 0)

    def pages(self, *firsts: int) -> None:
        """Further pages: each begins with the system of that number; `page_systems` keeps them."""
        for page, system in enumerate(firsts, start=2):
            record = self.others["PS", 1]
            self.others["PS", page] = record[:8] + self.pack([system]) + record[10:]
            self.page_systems.append(system)

    # ---- music

    def notes(
        self, staff: int, measure: int, music: str, *, layer: int = 1, start: int = 0
    ) -> list[Entry]:
        """Put `music` into a layer.

        A token is `PITCH[+PITCH]:VALUE`, `r:VALUE` for a rest; `g` before it makes a grace note,
        `~` behind it starts a tie, `!` behind a pitch prints its accidental, `(..)` hides it.
        `[3:2` ... `]` puts the tokens between into a tuplet. Short notes are beamed by quarters.
        Pitches are concert pitches.
        """
        entries: list[Entry] = []
        place = Fraction(start)
        ratios: list[list[int]] = []
        """Open tuplets: played, normal, first entry and the written time inside it."""
        for token in music.split():
            if token.startswith("["):
                played, normal = map(int, token[1:].split(":"))
                ratios.append([played, normal, len(entries), 0])
                continue
            if token == "]":
                played, normal, first, written = ratios.pop()
                self._tuplet(entries, first, played, normal, written // played)
                continue
            entry = self._token(token)
            entry.at = place
            grace = entry.flags & GRACENOTE
            if grace or entry.dura >= 1024 or place % 1024 == 0 or not entry.pitches:
                entry.flag(BEATBIT)
            elif entries and not entries[-1].pitches:
                entry.flag(BEATBIT)
            step = Fraction(0 if grace else entry.dura)
            for level in reversed(ratios):
                level[3] += int(step)
                step = step * level[1] / level[0]
            place += step
            entries.append(entry)
        self.frames[staff, measure, layer] = entries
        self.frame_start[staff, measure, layer] = start
        return entries

    def _token(self, token: str) -> Entry:
        body = token.strip("()")
        head, value = body.rstrip("~").split(":")
        grace = head.startswith("g")
        head = head.removeprefix("g")
        length = duration(value)
        if head == "r":
            entry = Entry(length, flags=SETBIT | FLOATREST)
        else:
            heads = head.split("+")
            entry = Entry(length, [h.rstrip("!") for h in heads], SETBIT | NOTEBIT)
            entry.note_flags = [
                SETBIT | n << 16 | (ACCIDENTAL if h.endswith("!") else 0)
                for n, h in enumerate(heads, start=1)
            ]
        entry.value = value
        if body.endswith("~"):
            for which in range(len(entry.note_flags)):
                entry.note(TIE_START, which)
        if token.startswith("("):
            entry.flag(HIDDEN)
        if grace:
            entry.flag(GRACENOTE)
        return entry

    def _tuplet(
        self, entries: list[Entry], first: int, played: int, normal: int, unit: int
    ) -> None:
        """`TP` on the first note, the inner one first; 2005 and 2006 leave out the last entry's
        number."""
        last = 0 if self.release.number > 10 else len(entries) - 1
        depth = 24 if self.release.is_3x else 16
        hook = -30 if self.release.is_3x else -12
        look = [0, 36, 0, depth, 0x2691, hook, 0, hook, 0, 0]
        entries[first].detail("TP", played, unit, normal, unit, last, *look)

    def clef(self, staff: int, measure: int, index: int, *, listed: bool = False) -> None:
        """The clef word of a frame hold; `listed` makes it the number of a `CE` list."""
        self.clefs[staff, measure] = (index, 0x0400 if listed else 0)

    def key_at(self, measure: int) -> tuple[int, int]:
        """(fifths, mode) of a measure's key word."""
        word = int.from_bytes(self.others["MS", measure][2:4], self.order)
        fifths = word & 0xFF
        return fifths - 256 if fifths > 127 else fifths, word >> 8 & 0x3F

    def tcd(self, pitch: str, measure: int) -> int:
        """Spec 5.3 and 5.4 read backwards: diatonic steps from the tonic, and the alteration."""
        match = _PITCH.match(pitch)
        if match is None:
            raise ValueError(f"not a pitch: {pitch}")
        letter = "CDEFGAB".index(match[1])
        fifths, mode = self.key_at(measure)
        tonic = (4 * fifths + (5 if mode == 1 else 0)) % 7
        steps = 7 * int(match[3]) + letter - 28 - tonic
        order = [3, 0, 4, 1, 5, 2, 6]
        signed = order[:fifths] if fifths > 0 else order[7 + fifths :] if fifths < 0 else []
        in_key = (letter in signed) * (1 if fifths > 0 else -1)
        alter = _ALTER[match[2]] - in_key
        return steps << 4 & 0xFFF0 | abs(alter) | (8 if alter < 0 else 0)

    # ---- texts

    @property
    def codepage(self) -> str:
        return "mac_roman" if self.file.get("platform") == "MAC" else "cp1252"

    def text(self, section: str, number: int, raw: bytes) -> None:
        self.sections[section, number] = raw

    def markup(self, font: int, size: int, style: int = 0) -> bytes:
        """The commands for font, size and style that open a text, as the release writes them."""
        if self.release.number == 12:
            digits = bytes([(size >> 4) + 1, (size & 15) + 1])
            opening = b"^\x85\x01\x01\x01" + bytes([font + 1]) + b"^\x86\x01\x01" + digits
            return opening + b"^\x84\x01\x01\x01" + bytes([style + 1])
        name = self.others["FN", font][12:].split(b"\0")[0]
        charset = self.others["FN", font][0]
        opening = b"^font(%s,%d)^size(%d)" % (
            name,
            4096 + charset if font == 0 else charset,
            size,
        )
        known = ((1, b"bold"), (2, b"italic"), (4, b"underline"))
        names = [n for bit, n in known if style & bit] or [b"plain"]
        return opening + b"".join(b"^efx(%s)" % n for n in names)

    def block(
        self, number: int, words: str | bytes, kind: str = "block", font: int = 1, style: int = 0
    ) -> int:
        """Text block `number` with these words; also the number to name it by."""
        raw = words if isinstance(words, bytes) else words.encode(self.codepage)
        self.text(kind, number, self.markup(font, 12, style) + raw)
        spec = [number, 0, 0, 0, 100, 0, 0, 6664, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        if self.release.number in (9, 10, 11):
            spec[12] = 0x626C if kind == "block" else 0x7870
        elif self.release.number == 12:
            spec[12] = 2004 if kind == "block" else 2006
        elif self.release.number < 9:
            spec += [0] * 6
        if self.release.number > 1:
            self.other("TX", number, *spec)
        return number

    def expression(
        self,
        number: int,
        words: bytes,
        *,
        font: int = 1,
        size: int = 12,
        style: int = 0,
        value: int = 0,
        aux: int = 0,
        plays: int = 0,
        flags: int = 0,
    ) -> None:
        """A text expression `DT`: words inline up to 2003, through a text block after that."""
        tail = [value, aux, 0, plays | flags << 8]
        if self.release.inline_expressions:
            raw = padded(words + b"\0", 12)
            self.other("DT", number, font | size << 8, style, *tail, text=raw)
            return
        self.block(500 + number, words, "expression", font)
        self.text("expression", 500 + number, self.markup(font, size, style) + words)
        self.other("DT", number, 500 + number, 0, *tail, *_PLACED)

    # ---- writing

    def build(self) -> bytes:
        entries = self._entries()
        for action in self.late:
            action()
        self._announce()
        others = [((c,), tag, data) for (tag, c), data in self.others.items()]
        details = [((a, b), tag, data) for (tag, a, b), data in self.details.items()]
        program, layout = map(bytes.fromhex, self.release.stamps)
        stamps = (program, layout)
        return mus_file(
            [self._rows(others, 12), self._rows(details, 10), entries, self._text()],
            banner=self.release.banner,
            order=self.order,
            compressed=self.release.compressed,
            **{"year": self.release.year, "stamps": stamps, **self.file},
        )

    def _announce(self) -> None:
        """Set the flags of `MS` that say which other records a measure has."""
        bits = {"RU": (10, 0x01), "ES": (10, 0x02), "BR": (10, 0x04), "DY": (10, 0x4000)}
        bits["Mx"] = (8, 0x2000)
        for measure in {m for tag, _, m in self.details if tag == "mt"} - self.left_over_texts:
            self.turn_on("MS", measure, 10, 0x0100)
        for tag, cmper in list(self.others):
            if tag in bits and ("MS", cmper) in self.others:
                self.turn_on("MS", cmper, *bits[tag])

    def _rows(self, records: Sequence[tuple[tuple[int, ...], str, bytes]], width: int) -> bytes:
        out = b""
        for key, tag, data in sorted(records, key=lambda r: (r[1], r[0])):
            raw = tag.encode("latin-1")
            head = self.pack(key) + (raw[::-1] if self.order == "little" else raw)
            whole = padded(data or b"\0", width)
            for at in range(0, len(whole), width):
                out += head + whole[at : at + width]
        return out

    def _entries(self) -> bytes:
        number = self.first_entry
        chain: list[tuple[Entry, int]] = []
        links: dict[tuple[int, int], list[Entry]] = {}
        """Finale links the entries of each layer of a staff into a list of its own."""
        holds: dict[tuple[int, int], dict[int, int]] = {}
        for frame, (place, entries) in enumerate(sorted(self.frames.items()), start=1):
            staff, measure, layer = place
            for entry in entries:
                entry.number = number
                number += 1
                chain.append((entry, measure))
                for tag, words in entry.details.items():
                    self.detail(tag, entry.number >> 16, entry.number & 0xFFFF, *words)
            links.setdefault((staff, layer), []).extend(entries)
            span = [*self.long(entries[0].number), *self.long(entries[-1].number), 0, 0]
            if start := self.frame_start[place]:
                span = [*self.long(start), 0, 0, 0, 0x0800, *span]  # word 5 as in real files
            self.other("FR", frame, *span)
            holds.setdefault((staff, measure), {})[layer] = frame
        for entry in self.stale_entries:
            entry.number = number
            number += 1
            chain.append((entry, 1))
        self._holds(holds)
        links[0, 0] = self.stale_entries
        around: dict[int, tuple[int, int]] = {}
        for entries in links.values():
            numbers = [0, *(entry.number for entry in entries), 0]
            around.update((entry.number, (numbers[at], numbers[at + 2]))
                          for at, entry in enumerate(entries))  # fmt: skip
        return b"".join(
            self._slots(entry, *around[entry.number], measure) for entry, measure in chain
        )

    def _holds(self, holds: dict[tuple[int, int], dict[int, int]]) -> None:
        for made, (staff, measure) in enumerate(sorted({*holds, *self.clefs}), start=1):
            frames = holds.get((staff, measure), {})
            default = self.others["IS", staff][12]
            clef, flags = self.clefs.get((staff, measure), (default, 0))
            f = [frames.get(layer, 0) for layer in (1, 2, 3, 4)]
            if self.release.is_3x:
                self.detail("GF", staff, measure, f[0], clef, 0, made, flags | 0x0200)
                for index in (1, 2, 3) if any(f[1:]) else ():
                    if f[index]:
                        self.detail("LL", made, index, f[index], 0, 0, made, 0x0200)
            elif self.release.number < 9:
                self.detail("GF", staff, measure, clef, flags, *f, 0, 0, 0, 0)
            else:
                self.detail("GF", staff, measure, clef, flags, 75, *f, 0, 0, 0)

    def _slots(self, entry: Entry, before: int, after: int, measure: int) -> bytes:
        m = self.mark
        notes = [
            struct.pack(m + "HI", self.tcd(pitch, measure), flag)
            for pitch, flag in zip(entry.pitches, entry.note_flags, strict=True)
        ]
        head = struct.pack(m + "IHII", entry.number, 0, before, after)
        head += struct.pack(m + "HhIHH", entry.dura, 0, entry.flags, entry.extended, len(notes))
        out = head + b"".join(notes[:2]).ljust(12, b"\0")
        for slot, at in enumerate(range(2, len(notes), 5), start=1):
            more = b"".join(notes[at : at + 5]).ljust(32, b"\0")
            out += struct.pack(m + "IH", entry.number, slot) + more
        return out

    def _text(self) -> bytes:
        """Up to 3.7 two headings and sections without an end, later each section with `^end`."""
        old = self.release.number < 3
        out = b""
        for heading, kinds in (
            (b"^text", ("block", "expression")),
            (b"^lyrics", ("verse", "chorus", "section")),
        ):
            out += heading if old else b""
            for (kind, number), raw in sorted(self.sections.items()):
                if kind in kinds:
                    end = b"" if old else b"^end"
                    out += b"^%s(%d)%s%s" % (kind.encode(), number, raw, end)
        return out


def padded(data: bytes, unit: int) -> bytes:
    """`data` filled with zeros to a multiple of `unit`."""
    return data.ljust(-(-len(data) // unit) * unit, b"\0")
