# ruff: noqa: E501
"""What a `.mus` file contains, as feature ids: the catalogue of features and twists.

Each `Feature` says what it is, which bytes cause it and how to see it in a file. The same tests
run over real files (how many have it, which few files hold them all) and over the generated ones
(which feature each case covers). The records come from the converter's own reader; the tests look
at raw words, so they need no knowledge of what the converter does with them.
"""

from __future__ import annotations

import re
import struct
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from finale_file_parser.enigma.mus_payload import read_mus_pools
from finale_file_parser.enigma.mus_rows import _walk

__all__ = ["FEATURES", "Feature", "View", "features_of", "release_of"]

Words = tuple[int, ...]
OPTIONS = 65534


def release_of(header: bytes) -> str:
    """`3.5` or `2004b` out of the banner of the header."""
    words = header[0x20:0x60].split(b"\0")[0].decode("latin-1").split()
    joined = words[0].split(")")[-1] if words else ""
    return joined or (words[1] if len(words) > 1 else "?")


ORDER = ("3.5", "3.7", "97", "98", "2000", "2001", "2002", "2003", "2004", "2004b", "2005", "2006")


class View:
    """One file, read once; everything the tests ask for more than once is kept."""

    def __init__(self, path: Path) -> None:
        with open(path, "rb") as file:
            self.header = file.read(0x200)
        self.release = release_of(self.header)
        self.number = ORDER.index(self.release) + 1 if self.release in ORDER else 0
        pools = {pool.kind: pool for pool in read_mus_pools(path)}
        self.order = pools[15].byte_order
        self.mark = "<" if self.order == "little" else ">"
        self.others: dict[str, list[tuple[int, bytes]]] = {}
        self.details: dict[str, list[tuple[tuple[int, int], bytes]]] = {}
        for row in _walk(pools[15].data, self.order, 4, "o"):
            self.others.setdefault(row.tag, []).append((row.cmper, row.payload))
        for row in _walk(pools[16].data, self.order, 6, "d"):
            self.details.setdefault(row.tag, []).append(((row.cmper, row.cmper2), row.payload))
        self.slots = pools[17].data if 17 in pools else b""
        self.text = pools[18].data if 18 in pools else b""
        self._words: dict[str, list[tuple[int, Words]]] = {}

    def words(self, payload: bytes) -> Words:
        count = len(payload) // 2
        return struct.unpack(f"{self.mark}{count}H", payload[: 2 * count])

    def o(self, tag: str) -> list[tuple[int, Words]]:
        if tag not in self._words:
            self._words[tag] = [(c, self.words(p)) for c, p in self.others.get(tag, [])]
        return self._words[tag]

    def d(self, tag: str) -> list[tuple[tuple[int, int], Words]]:
        return [(key, self.words(p)) for key, p in self.details.get(tag, [])]

    def cells(self, tag: str, at: int, step: int = 6) -> Iterable[int]:
        """The word at `at` of every slot of `step` words of an others record."""
        return (w for _, words in self.o(tag) for w in words[at::step])

    def bits(self, tag: str, at: int, step: int = 6) -> int:
        """All the bits set in that word anywhere."""
        out = 0
        for word in self.cells(tag, at, step):
            out |= word
        return out

    def dcells(self, tag: str, at: int, step: int = 5) -> list[int]:
        return [w for _, words in self.d(tag) for w in words[at::step]]

    def option(self, tag: str) -> Words:
        return next((w for c, w in self.o(tag) if c == OPTIONS), ())

    # ---- music

    @cached_property
    def staves(self) -> list[int]:
        """The staves of the score list."""
        tag, step = ("Iu", 12) if "Iu" in self.others else ("IU", 6)
        return [s for c, words in self.o(tag) if c == 0 for s in words[::step] if s]

    @cached_property
    def specs(self) -> list[Words]:
        used = set(self.staves)
        return [words for c, words in self.o("IS") if c in used]

    def spec(self, at: int) -> set[int]:
        return {words[at] for words in self.specs if len(words) > at}

    @cached_property
    def entries(self) -> list[tuple[int, int, int, int]]:
        """(duration, flags, extended flags, number of notes) of every used slot."""
        size = len(self.slots) // 38 * 38
        rows = struct.iter_unpack(self.mark + "IHIIHhIHH12x", self.slots[:size])
        return [(r[4], r[6], r[7], r[8]) for r in rows if r[1] == 0 and r[6] & 0x80000000]

    @cached_property
    def eflags(self) -> int:
        out = 0
        for _, flags, _, _ in self.entries:
            out |= flags
        return out

    @cached_property
    def ext(self) -> int:
        out = 0
        for _, _, flags, _ in self.entries:
            out |= flags
        return out

    @cached_property
    def lengths(self) -> set[int]:
        return {e[0] for e in self.entries}

    @cached_property
    def notes(self) -> tuple[int, set[int]]:
        """The bits of the note flags together, and the raised and lowered steps."""
        size = len(self.slots) // 38 * 38
        out, alters = 0, set()
        rows = struct.iter_unpack(self.mark + "IH20xHIHI", self.slots[:size])
        for _, slot, tcd, flags, tcd2, flags2 in rows:
            if slot == 0 and flags & 0x80000000:
                out |= flags
                alters.add(tcd & 15)
                if flags2 & 0x80000000:
                    out |= flags2
                    alters.add(tcd2 & 15)
        return out, alters

    @cached_property
    def layer_use(self) -> set[int]:
        """The layers that have music, 1 to 4."""
        used = set()
        if 0 < self.number < 4:
            if any(self.dcells("GF", 0)):
                used.add(1)
            return used | {k + 1 for (_, k), w in self.d("LL") if w[0]}
        base = 3 if self.number > 8 else 2
        for _, words in self.d("GF"):
            used |= {n + 1 for n in range(4) if len(words) > base + n and words[base + n]}
        return used

    # ---- marks

    @cached_property
    def signs(self) -> dict[int, Words]:
        """The articulation definitions that notes use."""
        used = set(self.dcells("IM", 0))
        return {c: w for c, w in self.o("IX") if c in used and len(w) >= 24}

    def sign(self, *chars: int) -> bool:
        return any(w[0] in chars and not w[11] & 2 for w in self.signs.values())

    @cached_property
    def placed(self) -> list[tuple[int, bool]]:
        """(number, is a shape) of every expression that stands in the score."""
        out = []
        for _, words in self.o("DY"):
            for at in range(0, len(words) - 5, 6):
                flags = words[at + 5] >> 8 if self.order == "little" else words[at + 5] & 255
                if words[at]:
                    out.append((words[at], bool(flags & 0x20)))
        for _, words in self.d("ED"):
            out += [(words[i], not words[i + 4] & 0x8000) for i in range(0, len(words) - 4, 5)]
        return out

    @cached_property
    def marks(self) -> list[tuple[int, int, bytes]]:
        """(playback type, flags, words) of the text expressions in use."""
        used = {n for n, shape in self.placed if not shape}
        blocks = {c: w for c, w in self.o("TX")} if self.number > 8 else {}
        out = []
        for number, payload in self.others.get("DT", []):
            if number not in used or len(payload) < 12:
                continue
            first = 10 if self.order == "little" else 11
            kind, flags = payload[first], payload[21 - first]
            if self.number > 8:
                head = self.words(payload[:2])[0]
                block = blocks.get(head, (0,))[0]
                raw = self.section(b"expression", block)
            else:
                raw = payload[12:].split(b"\0")[0]
            out.append((kind, flags, raw))
        return out

    def section(self, name: bytes, number: int) -> bytes:
        opening = b"^%s(%d)" % (name, number)
        at = self.text.find(opening)
        if at < 0:
            return b""
        end = self.text.find(b"^end", at)
        return self.text[at + len(opening) : end if end >= 0 else None]

    @cached_property
    def shapes(self) -> set[int]:
        """The types of the smart shapes that measures name."""
        used = set(self.cells("Mx", 0))
        return {w[0] for c, w in self.o("Sx") if c in used}

    @cached_property
    def sung(self) -> list[Words]:
        return [
            w[i : i + 5]
            for tag in ("ve", "ch", "se")
            for _, w in self.d(tag)
            for i in range(0, len(w) - 4, 5)
        ]

    @cached_property
    def lyrics(self) -> bytes:
        at = min((i for n in (b"^verse", b"^chorus", b"^section") if (i := self.text.find(n)) >= 0),
                 default=len(self.text))  # fmt: skip
        return self.text[at:]


@dataclass(frozen=True)
class Feature:
    name: str
    meaning: str
    cause: str
    test: Callable[[View], bool]


FEATURES: dict[str, Feature] = {}


def _add(name: str, meaning: str, cause: str, test: Callable[[View], bool]) -> None:
    if name in FEATURES:
        raise ValueError(f"feature {name} is there twice")
    FEATURES[name] = Feature(name, meaning, cause, test)


def _signed(word: int, bits: int = 16) -> int:
    word &= (1 << bits) - 1
    return word - (1 << bits) if word >> (bits - 1) else word


# ---- container and text

_add("file.compressed", "pools compressed with PKWARE DCL", "container kinds 15 to 18",
     lambda f: f.number >= 6)  # fmt: skip
_add("file.plain", "pools not compressed", "container kinds 1 to 4", lambda f: 0 < f.number < 6)
_add("file.big-endian", "file of a Macintosh", "byte order", lambda f: f.order == "big")
_add("file.no-notes", "no entry at all", "empty entry pool", lambda f: not f.entries)
_add("file.many-entries", "entry numbers above 65535", "high word of the entry number",
     lambda f: len(f.slots) >= 38 and struct.unpack_from(f.mark + "I", f.slots, len(f.slots) // 38 * 38 - 38)[0] > 65535)  # fmt: skip
_add("file.clef-table", "own clef table", "option 95", lambda f: bool(f.option("95")))
_add("text.numeric", "text commands in numbers", "`^` and a byte above 0x7F",
     lambda f: b"^\x85" in f.text)  # fmt: skip
_add("text.cyrillic", "a font with the Cyrillic character set", "FN byte 0 = 204",
     lambda f: any(p[:1] == b"\xcc" for _, p in f.others.get("FN", [])))  # fmt: skip
_add("text.keyboard-font", "Cyrillic glyphs on Latin letters", "FN name Murmansk, Vremya, FLF",
     lambda f: any(p[12:20].startswith((b"Murmansk", b"Cyrillic", b"Vremya")) or b"FLF" in p
                   for _, p in f.others.get("FN", [])))  # fmt: skip
_add("text.high-letters", "letters above ASCII in a text", "bytes 0xC0 to 0xFF in the text pool",
     lambda f: any(b >= 0xC0 for b in f.text))  # fmt: skip
_add("text.inserts", "title, composer or copyright inserted", "^title() 0x99 0x8A 0x8B",
     lambda f: any(c in f.text for c in (b"^title", b"^composer", b"^copyright", b"^\x99", b"^\x8a", b"^\x8b")))  # fmt: skip
_add("text.page-number", "page number in a text", "^page(n), 0x95",
     lambda f: b"^page(" in f.text or b"^\x95" in f.text)  # fmt: skip
_add("text.music-signs", "flat or sharp sign in a text", "^flat() ^sharp() 0x92",
     lambda f: any(c in f.text for c in (b"^flat", b"^sharp", b"^\x92")))  # fmt: skip


def _styled(f: View) -> bool:
    """Bold or italic: a command of the text pool, or the style of an expression's own words."""
    if re.search(rb"\^efx\((?:bold|italic)\)|\^\x84\x01\x01\x01[\x02-\x08]", f.text):
        return True
    used = {n for n, shape in f.placed if not shape}
    return f.number < 9 and any(w[1] & 3 for c, w in f.o("DT") if c in used)


_add("text.styles", "bold or italic words", "^efx, ^\\x84; up to 2003 DT offset 2", _styled)

# ---- measures

for _bits, _name, _what in (
    (0, "none", "no barline"), (2, "double", "double barline"), (3, "dashed", "dashed barline"),
    (4, "heavy", "heavy barline"), (5, "final", "final barline"),
):  # fmt: skip
    _add(f"bar.{_name}", _what, f"MS offset 10 bits 4-7 = {_bits}",
         lambda f, b=_bits: any(w >> 4 & 15 == b for w in f.cells("MS", 5, 10**6)))  # type: ignore[misc]  # fmt: skip
_add("bar.last-plain", "last measure stores a plain barline, drawn final from 2001",
     "option 09 offset 10 = 1",
     lambda f: f.number > 5 and f.option("09")[5:6] == (1,) and _last_bar(f) == 1)  # fmt: skip
_add("bar.last-stays-plain", "last measure stores a plain barline and keeps it",
     "option 09 offset 10 = 0",
     lambda f: f.number > 5 and f.option("09")[5:6] == (0,) and _last_bar(f) == 1)  # fmt: skip


def _last_bar(f: View) -> int:
    number, words = max(f.o("MS"))
    return -1 if words[5] & 4 else words[5] >> 4 & 15


_add("repeat.forward", "forward repeat", "MS offset 10 bit 0x08",
     lambda f: bool(f.bits("MS", 5, 10**6) & 8))  # fmt: skip
_add("repeat.backward", "backward repeat", "MS bit 0x04, BR", lambda f: "BR" in f.others)
_add("repeat.passes", "backward repeat played more than twice", "BR offset 2 above 2",
     lambda f: any(w[1] > 2 for _, w in f.o("BR")))  # fmt: skip
_add("repeat.target", "backward repeat with its own target", "BR offset 4",
     lambda f: any(w[2] for _, w in f.o("BR")))  # fmt: skip
_add("ending.any", "ending brackets", "ES, MS bit 0x02", lambda f: "ES" in f.others)
_add("ending.text", "text of an ending", "ET", lambda f: "ET" in f.others)
_add(
    "ending.passes",
    "pass numbers other than 1",
    "EE",
    lambda f: any(w[0] > 1 for _, w in f.o("EE")),
)
_add("ending.long", "ending of several measures", "MS bit 0x02 without ES",
     lambda f: bool({c for c, w in f.o("MS") if w[5] & 2} - {c for c, _ in f.o("ES")}))  # fmt: skip
_add("jump.any", "text repeat", "RU, MS bit 0x01", lambda f: any(f.cells("RU", 3)))
_add("jump.target", "text repeat with a target measure", "RU offset 4",
     lambda f: any(f.cells("RU", 2)))  # fmt: skip
_add("jump.stop", "end of the piece at a text repeat", "RU flags 0x0C00, from 2005 0x40",
     lambda f: any(w & 0x70 == 0x40 if f.number > 10 else w & 0xC00 == 0xC00 for w in f.cells("RU", 5)))  # fmt: skip
_add("jump.distance", "jump by a number of measures", "RU flags 0x1000, from 2005 0x20",
     lambda f: any(w & 0x70 == 0x20 if f.number > 10 else w & 0x1000 for w in f.cells("RU", 5)))  # fmt: skip


def _keys(f: View) -> set[int]:
    return {w[1] for _, w in f.o("MS")}


_add("key.sharps", "major key with sharps", "MS offset 2",
     lambda f: any(0 < _signed(k, 8) and k >> 8 == 0 for k in _keys(f)))  # fmt: skip
_add("key.flats", "major key with flats", "MS offset 2",
     lambda f: any(_signed(k, 8) < 0 and k >> 8 == 0 for k in _keys(f)))  # fmt: skip
_add(
    "key.minor",
    "minor key",
    "MS offset 2, high byte 1",
    lambda f: any(k >> 8 == 1 for k in _keys(f)),
)
_add("key.change", "the key changes", "MS offset 2", lambda f: len(_keys(f)) > 1)
_add("key.other-mode", "key of another mode bank", "MS offset 2, high byte above 1",
     lambda f: any(k >> 8 > 1 for k in _keys(f)))  # fmt: skip


def _meters(f: View) -> set[tuple[int, int]]:
    return {(w[2], w[3]) for _, w in f.o("MS") if not w[4] & 0x40}


_add("time.common", "4/4", "MS 4 x 1024", lambda f: (4, 1024) in _meters(f))
_add("time.figures", "4/4 and 2/2 printed in figures", "option 19 offset 4 = 0",
     lambda f: f.option("19")[2:3] == (0,))  # fmt: skip
_add("time.cut", "2/2", "MS 2 x 2048", lambda f: (2, 2048) in _meters(f))
_add("time.three", "3/4", "MS 3 x 1024", lambda f: (3, 1024) in _meters(f))
_add("time.compound", "compound time", "MS beat length of three parts",
     lambda f: any(b % 3 == 0 and b for _, b in _meters(f)))  # fmt: skip
_add(
    "time.odd",
    "five or seven beats",
    "MS offset 4",
    lambda f: any(n in (5, 7) for n, _ in _meters(f)),
)
_add("time.change", "the time changes", "MS offset 4", lambda f: len(_meters(f)) > 1)
_add("time.hidden", "change of time not printed", "MS offset 8 bit 0x10",
     lambda f: bool(f.bits("MS", 4, 10**6) & 0x10))  # fmt: skip
_add("time.composite", "composite time", "MS offset 8 bit 0x40, TL, TU",
     lambda f: bool(f.bits("MS", 4, 10**6) & 0x40))  # fmt: skip
_add("time.display", "another signature is printed", "ms; from 2000 MS offset 16 bit 0x04",
     lambda f: "ms" in f.others or any(len(w) >= 12 and w[8] & 6 and w[2:4] != w[6:8] for _, w in f.o("MS")))  # fmt: skip
_add("time.per-staff", "a staff with its own time", "FL flag 0x0400, IS offset 22 bit 0x4000",
     lambda f: any(w & 0x400 for w in f.dcells("FL", 4)) and any(v & 0x4000 for v in f.spec(11)))  # fmt: skip
_add("key.per-staff", "a staff with its own key", "FL flag 0x0800, IS offset 22 bit 0x8000",
     lambda f: any(w & 0x800 for w in f.dcells("FL", 4)) and any(v & 0x8000 for v in f.spec(11)))  # fmt: skip
_add("rest.multi", "measures of rest drawn as one", "XI", lambda f: "XI" in f.others)

# ---- staves


def _clefs(f: View) -> set[int]:
    """The clef indexes in use: at the start, in frame holds and in clef lists."""
    at = 1 if f.number < 4 else 0
    flag = 4 if f.number < 4 else 1
    used = {w & 255 for w in f.spec(6)}
    used |= {w[at] for _, w in f.d("GF") if not w[flag] & 0x400}
    return used | set(f.cells("CE", 0))


for _index, _name in enumerate(
    ("treble", "alto", "tenor", "bass", "percussion", "treble-8vb", "bass-8vb", "baritone",
     "french", "mezzo", "soprano", "x11", "percussion-2", "treble-8va")
):  # fmt: skip
    _add(f"clef.{_name}", f"clef number {_index}", f"IS offset 12, GF, CE = {_index}",
         lambda f, i=_index: i in _clefs(f))  # type: ignore[misc]  # fmt: skip
_add("clef.change", "the clef changes at a barline", "GF clef word",
     lambda f: _clef_changes(f))  # fmt: skip


def _clef_changes(f: View) -> bool:
    at = 1 if f.number < 4 else 0
    seen: dict[int, int] = {}
    for (staff, _), words in f.d("GF"):
        if seen.setdefault(staff, words[at]) != words[at]:
            return True
    return False


_add("clef.inside", "clef change inside a measure", "GF flag 0x0400, CE",
     lambda f: any(p for p in f.cells("CE", 1)))  # fmt: skip
_add("staff.several", "more than one staff", "IU / Iu", lambda f: len(f.staves) > 1)
_add("staff.many", "more than ten staves", "IU / Iu", lambda f: len(f.staves) > 10)
_add("staff.transposed", "transposing staff", "IS offset 20",
     lambda f: any(v & 0x0FC0 and v & 0x3F for v in f.spec(10)))  # fmt: skip
_add("staff.octave", "staff that sounds an octave away", "IS offset 20, no key change",
     lambda f: any(_signed(v >> 6, 6) and not v & 0x3F for v in f.spec(10)))  # fmt: skip
_add("staff.transposed-clef", "transposition with another clef", "IS offset 20 bit 15",
     lambda f: any(v & 0x8000 for v in f.spec(10)))  # fmt: skip
_add("staff.lines", "a staff with other than five lines", "IS offsets 14 and 16",
     lambda f: any(w[7] or w[8] != 5 for w in f.specs))  # fmt: skip
_add("staff.percussion", "unpitched notes", "IS offset 10 bit 0x2000",
     lambda f: any(v & 0x2000 for v in f.spec(5)))  # fmt: skip
_add("staff.percussion-map", "percussion map with notes switched on", "DS",
     lambda f: any(any(w[1:9]) for c, w in f.o("DS") if c in f.staves) and any(v & 0x2000 for v in f.spec(5)))  # fmt: skip
_add("staff.head-font", "own notehead font", "IS offset 10 bit 0x20",
     lambda f: any(v & 0x20 for v in f.spec(5)))  # fmt: skip
for _bit, _name, _what in (
    (0x01, "no-key-3x", "staff ignores the key"), (0x10, "no-time", "time signature not printed"),
    (0x20, "no-key", "key signature not printed"), (0x100, "name-hidden", "name not printed"),
    (0x200, "no-jumps", "text repeats not shown"), (0x400, "no-numbers", "no measure numbers"),
    (0x800, "no-common-marks", "marks for every staff not shown"),
    (0x08, "no-clef", "clef not printed"), (0x80, "no-barlines", "barlines not printed"),
):  # fmt: skip
    _add(f"staff.{_name}", _what, f"IS offset 22 bit {_bit:#x}",
         lambda f, b=_bit: any(v & b for v in f.spec(11)))  # type: ignore[misc]  # fmt: skip
_add("staff.name", "staff names", "IS offset 30, in 3.5 IN",
     lambda f: any(f.spec(15)) if f.number > 1 else "IN" in f.others)  # fmt: skip
_add("staff.short-name", "short staff names", "IS offset 32, in 3.5 in",
     lambda f: any(f.spec(16)) if f.number > 1 else "in" in f.others)  # fmt: skip
_add("staff.small", "staff drawn smaller in a system", "LP", lambda f: "LP" in f.details)
_add("staff.own-list", "a system with its own staves", "SS flag 0x4000, IU / Iu by system",
     lambda f: any(0 < c < 0x7FFF for c, _ in f.o("Iu") + f.o("IU")))  # fmt: skip


def _groups(f: View) -> set[int]:
    if f.number == 1:
        used = set(f.cells("IU", 1))
        return {w[0] for c, w in f.o("GS") if c in used}
    return {w[5] for (c, _), w in f.d("NG") if c == 0 and w[0]}


for _kind, _name in ((1, "line"), (2, "bracket"), (3, "brace"), (6, "bracket-6")):
    _add(f"group.{_name}", f"staff group, bracket type {_kind}", "NG offset 10, in 3.5 GS",
         lambda f, k=_kind: k in _groups(f))  # type: ignore[misc]  # fmt: skip
_add("group.name", "group with a name", "NG offset 4",
     lambda f: any(w[2] for (c, _), w in f.d("NG") if c == 0 and w[0]))  # fmt: skip
_add("group.barlines", "barlines through a group", "NG offset 20 bit 0x0400",
     lambda f: any(len(w) > 10 and w[10] & 0x400 for (c, _), w in f.d("NG") if c == 0))  # fmt: skip

# ---- entries

for _length, _name in (
    (8192, "breve"),
    (4096, "whole"),
    (256, "16th"),
    (128, "32nd"),
    (64, "64th"),
):
    _add(f"note.{_name}", f"{_name} notes or rests", f"entry duration {_length}",
         lambda f, n=_length: n in f.lengths)  # type: ignore[misc]  # fmt: skip
_add("note.dotted", "dotted values", "entry duration 3 x a power of two",
     lambda f: any(n % 3 == 0 and n for n in f.lengths))  # fmt: skip
_add("note.double-dotted", "double-dotted values", "entry duration 7 x a power of two",
     lambda f: any(n % 7 == 0 and n for n in f.lengths))  # fmt: skip
_add("note.chord", "chords", "entry with several notes", lambda f: any(e[3] > 1 for e in f.entries))
_add("note.big-chord", "chords of more than two notes: more slots", "entry with 3 notes or more",
     lambda f: any(e[3] > 2 for e in f.entries))  # fmt: skip
_add("note.huge-chord", "chords of more than seven notes", "entry with a third slot",
     lambda f: any(e[3] > 7 for e in f.entries))  # fmt: skip
for _bit, _name, _what in (
    (0x00800000, "grace", "grace notes"), (0x10000000, "voice2", "second voice in a layer"),
    (0x00008000, "hidden", "hidden notes or rests"), (0x00000100, "frozen-stem", "frozen stems"),
    (0x00020000, "performance", "changed playback of single notes"),
    (0x00000004, "double-stem", "stems on both sides"),
):  # fmt: skip
    _add(f"note.{_name}", _what, f"entry flag {_bit:#010x}",
         lambda f, b=_bit: bool(f.eflags & b))  # type: ignore[misc]  # fmt: skip
_add("note.hidden-note", "a hidden note, not a rest", "entry flags 0x00008000 and 0x40000000",
     lambda f: any(e[1] & 0x40008000 == 0x40008000 for e in f.entries))  # fmt: skip
_add("rest.placed", "rests moved by hand", "rest without entry flag 0x01000000",
     lambda f: any(not e[1] & 0x41000000 for e in f.entries))  # fmt: skip
_add("rest.any", "rests", "entry without flag 0x40000000",
     lambda f: any(not e[1] & 0x40000000 for e in f.entries))  # fmt: skip
_add("beam.any", "beamed notes", "entry flag 0x0800 clear",
     lambda f: any(e[0] < 1024 and not e[1] & 0x0800 and e[1] & 0x40000000 for e in f.entries))  # fmt: skip
for _bit, _name, _what in (
    (0x40000000, "tie", "ties"), (0x10000000, "cross-staff", "notes on another staff"),
    (0x01000000, "accidental", "printed accidentals"), (0x00800000, "parentheses", "accidental in parentheses"),
):  # fmt: skip
    _add(f"note.{_name}", _what, f"note flag {_bit:#010x}",
         lambda f, b=_bit: bool(f.notes[0] & b))  # type: ignore[misc]  # fmt: skip
_add("note.double-altered", "double sharps or flats", "note word, low 4 bits 2 or 10",
     lambda f: bool(f.notes[1] & {2, 10}))  # fmt: skip
for _layer in (2, 3, 4):
    _add(f"layer.{_layer}", f"music in layer {_layer}", "GF, in 3.x LL",
         lambda f, n=_layer: n in f.layer_use)  # type: ignore[misc]  # fmt: skip
_add("layer.late", "a pickup: frames that start inside the measure", "FR with two rows",
     lambda f: any(len(w) > 6 and (w[0] or w[1]) for _, w in f.o("FR")))  # fmt: skip
_add("note.head", "changed noteheads", "CN offset 8, cn offset 6",
     lambda f: any(f.dcells("CN", 4)) or any(f.dcells("cn", 3)))  # fmt: skip
_add("note.head-size", "noteheads of another size", "CN, cn offset 2",
     lambda f: any(p not in (0, 100) for p in f.dcells("CN", 1) + f.dcells("cn", 1)))  # fmt: skip
_add("note.size", "notes of another size", "AS offset 2",
     lambda f: any(p not in (0, 100) for p in f.dcells("AS", 1)))  # fmt: skip


def _tuplets(f: View) -> list[Words]:
    return [w[i : i + 15] for _, w in f.d("TP") for i in range(0, len(w) - 14, 15)]


_add("tuplet.triplet", "3 in the time of 2", "TP 3 and 2",
     lambda f: any(w[0] == 3 and w[2] == 2 for w in _tuplets(f)))  # fmt: skip
_add(
    "tuplet.other",
    "other tuplets",
    "TP",
    lambda f: any(w[0] != 3 or w[2] != 2 for w in _tuplets(f)),
)
_add("tuplet.no-bracket", "tuplet without a bracket", "TP flags without 0x3000",
     lambda f: any(not w[9] & 0x3000 for w in _tuplets(f)))  # fmt: skip
_add("tuplet.no-number", "tuplet without a number", "TP flags without 0x0001",
     lambda f: any(not w[9] & 1 for w in _tuplets(f)))  # fmt: skip
_add("tuplet.bracket-unbeamed", "bracket only where no beam is", "TP flag 0x8000",
     lambda f: any(w[9] & 0x8000 for w in _tuplets(f)))  # fmt: skip
_add("tuplet.nested", "two tuplets on one note", "TP with 30 words",
     lambda f: any(len(w) >= 30 for _, w in f.d("TP")))  # fmt: skip
_add("tuplet.no-end", "the last entry of the tuplet is not stored", "TP offset 8 = 0",
     lambda f: any(not w[4] for w in _tuplets(f)))  # fmt: skip

# ---- signs, expressions, lines

for _chars, _name in (
    ((46,), "staccato"), ((62,), "accent"), ((45,), "tenuto"), ((94, 118), "strong-accent"),
    ((249,), "accent-staccato"), ((178,), "up-bow"), ((179,), "down-bow"), ((85, 117), "fermata"),
    ((40, 41), "parenthesis"), ((33, 64, 190), "tremolo"), ((103,), "arpeggio"), ((217,), "trill"),
    ((109,), "mordent"), ((84,), "turn"), ((44, 34), "breath"), ((126,), "trill-line"),
    ((102, 70, 112, 80, 196, 185), "dynamic"), ((111,), "circle"), ((43,), "plus"),
    (tuple(range(48, 58)), "digit"),
):  # fmt: skip
    _add(f"sign.{_name}", f"{_name} at a note", f"IM, IX character {', '.join(map(str, _chars[:6]))}",
         lambda f, c=_chars: f.sign(*c))  # type: ignore[misc]  # fmt: skip
_add("sign.shape", "a sign drawn as a shape", "IX offset 22 bit 0x02",
     lambda f: any(w[11] & 2 for w in f.signs.values()))  # fmt: skip
_add("sign.text-font", "a sign in a text font", "IX offset 2, low byte not 0",
     lambda f: any(w[1] & 255 for w in f.signs.values()))  # fmt: skip
_add("sign.moved", "a sign moved to the other side of the note", "IM offset 6 below 0",
     lambda f: any(_signed(y) < 0 for y in f.dcells("IM", 3)))  # fmt: skip

_add("mark.on-measure", "expression on a measure", "DY", lambda f: any(f.cells("DY", 0)))
_add("mark.on-note", "expression on a note", "ED", lambda f: "ED" in f.details)
_add("mark.shape", "a shape as expression", "DO; DY flag 0x20, ED without 0x8000",
     lambda f: any(shape for _, shape in f.placed))  # fmt: skip


def _scopes(f: View) -> set[str]:
    out = set()
    for word in (w for w, n in zip(f.cells("DY", 5), f.cells("DY", 0), strict=False) if n):
        staff, flags = (word & 255, word >> 8) if f.order == "little" else (word >> 8, word & 255)
        out.add("one" if flags & 0x10 else "list" if staff else "all")
        out |= {"hidden"} if flags & 0x80 else set()
        out |= {"separate"} if flags & 0x08 else set()
    return out


for _name, _what, _cause in (
    ("one", "mark for one staff", "DY flag 0x10"), ("all", "mark for every staff", "DY staff 0"),
    ("list", "mark for a list of staves", "DY staff byte, DC, dc"),
    ("hidden", "mark that only plays", "DY flag 0x80"),
    ("separate", "mark with a place per staff", "DY flag 0x08, DI"),
):  # fmt: skip
    _add(f"mark.{_name}", _what, _cause, lambda f, n=_name: n in _scopes(f))  # type: ignore[misc]
_add("mark.place", "mark at a place in the measure", "DY offset 2 above 0",
     lambda f: any(0 < _signed(p) for p in f.cells("DY", 1)))  # fmt: skip
_add(
    "mark.enclosure",
    "framed words",
    "DT flag 0x08, De",
    lambda f: any(k & 8 for _, k, _ in f.marks),
)
for _type, _name, _what in (
    (1, "tempo", "words that set the tempo"), (2, "velocity", "marks that set the loudness"),
    (3, "octave", "marks that transpose"), (0xB0, "controller", "marks with a MIDI controller"),
    (0xC0, "program", "marks that change the sound"),
):  # fmt: skip
    _add(f"mark.plays-{_name}", _what, f"DT playback type {_type:#x}",
         lambda f, t=_type: any(t == p for p, _, _ in f.marks))  # type: ignore[misc]  # fmt: skip
_add("mark.words", "words of several letters", "DT text",
     lambda f: any(len(raw.split(b")")[-1]) > 3 for _, _, raw in f.marks))  # fmt: skip

for _types, _name, _what in (
    ((0, 1, 15), "slur", "slurs"), ((8, 9, 16), "dashed-slur", "dashed slurs"),
    ((2,), "diminuendo", "diminuendo hairpin"), ((3,), "crescendo", "crescendo hairpin"),
    ((5,), "octave-up", "8va line"), ((4,), "octave-down", "8vb line"),
    ((14,), "trill", "trill with a wavy line"), ((17,), "wavy", "wavy line alone"),
    ((10,), "dashed", "dashed line"), ((11,), "solid", "solid line"),
    ((12, 13, 18, 19), "hook", "solid line with hooks"),
    ((6, 7, 20, 21, 22, 23), "dashed-hook", "dashed line with hooks"),
    ((25,), "glissando", "wavy glissando"), ((26,), "slide", "straight glissando"),
    ((38,), "hyphens", "hyphens between syllables"), ((39,), "extension", "word extension as a line"),
):  # fmt: skip
    _add(f"line.{_name}", _what, f"Sx type {', '.join(map(str, _types))}",
         lambda f, t=_types: bool(f.shapes & set(t)))  # type: ignore[misc]  # fmt: skip

# ---- words sung and chords

_add("lyric.verse", "verse", "ve", lambda f: "ve" in f.details)
_add("lyric.chorus", "chorus", "ch", lambda f: "ch" in f.details)
_add("lyric.section", "section", "se", lambda f: "se" in f.details)
_add("lyric.several", "more than one verse", "ve number above 1",
     lambda f: any(n > 1 for n in f.dcells("ve", 0)))  # fmt: skip
_add("lyric.extension", "word extension", "ve offset 8 above 0",
     lambda f: any(0 < _signed(w[4]) for w in f.sung))  # fmt: skip
_add("lyric.elision", "two syllables on one note", "0xA0 in the lyric text",
     lambda f: b"\xa0" in f.lyrics and bool(f.sung))  # fmt: skip
_add("lyric.high-letters", "syllables with letters above ASCII", "bytes 0xC0 to 0xFF",
     lambda f: bool(f.sung) and any(b >= 0xC0 for b in f.lyrics))  # fmt: skip


def _chords(f: View) -> list[Words]:
    return [w[i : i + 5] for tag, n in (("CH", 5), ("Ch", 10)) for _, w in f.d(tag)
            for i in range(0, len(w) - 4, n)]  # fmt: skip


_add("chord.any", "chord symbols", "CH, from 2000 Ch", lambda f: bool(_chords(f)))
_add("chord.suffix", "chord with a suffix", "CH offset 4", lambda f: any(w[2] for w in _chords(f)))
_add("chord.bass", "chord over another bass", "CH offset 2 bit 0x40",
     lambda f: any(w[1] & 0x40 for w in _chords(f)))  # fmt: skip
_add("chord.altered", "root outside the key", "CH offset 0 bits 8-11",
     lambda f: any(w[0] & 0x0F00 for w in _chords(f)))  # fmt: skip
_add("chord.not-shown", "chord whose letter is not drawn", "CH offset 0 without 0x40",
     lambda f: any(not w[0] & 0x40 for w in _chords(f)))  # fmt: skip

_add("chord.small", "chord with a small letter", "CH offset 0 or 2 bit 0x8000",
     lambda f: any((w[0] | w[1]) & 0x8000 for w in _chords(f)))  # fmt: skip
_add("chord.bare", "chord whose suffix is not printed", "CH offset 0 without 0x2000, from 3.7",
     lambda f: f.number > 1 and any(w[2] and not w[0] & 0x2000 for w in _chords(f)))  # fmt: skip
_add("chord.bass-stacked", "bass under a line or at a slant", "CH offset 2 bit 0x80 or 0x4000",
     lambda f: any(w[1] & 0x4080 and w[1] & 0x40 for w in _chords(f)))  # fmt: skip

_LINE_DRAWING = {"so", "rm", "rl", "st", "lw", "sd", "sr", "er", "gr", "go"}


def _drawn_lines(f: View) -> bool:
    """A shape expression in the score that is nothing but straight lines."""
    shapes = dict(f.o("SD"))
    lists = dict(f.o("sL"))
    frames = dict(f.o("DO"))
    for number in {n for n, shape in f.placed if shape}:
        definition = shapes.get(frames.get(number, (0,))[0], (0,))
        codes = {
            bytes((w >> 8, w & 255)).decode("latin-1")
            for w in lists.get(definition[0], ())[::2]
            if w
        }
        if "rl" in codes and codes <= _LINE_DRAWING:
            return True
    return False


_add("mark.drawn-lines", "a sign drawn with lines as expression", "DO, SD, sL of lines only",
     _drawn_lines)  # fmt: skip

# ---- page and playback

_add("page.text", "text on the page", "pT, in 3.5 HS and HT",
     lambda f: "pT" in f.details or "pT" in f.others or "HS" in f.others)  # fmt: skip
_add("page.every", "text on every page", "pT(0), HS(0)",
     lambda f: any(c == 0 for c, _ in f.o("pT") + f.o("HS")))  # fmt: skip
_add("page.measure-text", "text on a measure", "mt", lambda f: "mt" in f.details)
_add("page.several", "more than one page", "PS", lambda f: len(f.o("PS")) > 1)
_add("page.locked", "locked systems", "FM", lambda f: "FM" in f.others)
_add("page.recompute", "systems to be worked out again", "SS offset 8 or 12 = 0",
     lambda f: any(not w[4] for _, w in f.o("SS")))  # fmt: skip
_add("page.odd-margins", "odd pages with their own margins", "option 02 offset 8",
     lambda f: f.option("02")[4:5] == (1,))  # fmt: skip
_add("play.layers", "layers with different sounds", "PL",
     lambda f: any(len(set(w[:4] if f.number < 12 else w[8::4])) > 1 for c, w in f.o("PL") if c in f.staves))  # fmt: skip
_add("play.volume", "stored volume and pan", "CP", lambda f: "CP" in f.others)
_add("play.tempo", "starting tempo other than 96", "option 39 offset 6",
     lambda f: f.option("39")[3:4] not in ((), (96,)))  # fmt: skip
_add("play.tempo-tool", "tempo tool", "AC", lambda f: "AC" in f.others)
_add("play.midi", "continuous MIDI data", "ME", lambda f: "ME" in f.details)
_add("style.any", "staff styles", "SY", lambda f: "SY" in f.others)


def features_of(path: Path) -> tuple[str, set[str]]:
    """The release of a file and the features it has."""
    view = View(path)
    return view.release, {name for name, f in FEATURES.items() if f.test(view)}
