"""The outer shell of a `.mus` file: header, pools and PKWARE DCL compression (spec 2 and 3)."""

from __future__ import annotations

import struct
from collections.abc import Sequence
from typing import Literal

__all__ = ["Order", "implode", "mus_file"]

Order = Literal["little", "big"]

# The code lengths of spec 3.3: each number b stands for (b >> 4) + 1 symbols of length b & 15.
_LITERALS = (
    "11 124 8 7 28 7 188 13 76 4 10 8 12 10 12 10 8 23 8 9 7 6 7 8 7 6 55 8 23 24 "
    "12 11 7 9 11 12 6 7 22 5 7 24 6 11 9 6 7 22 7 11 38 7 9 8 25 11 8 11 9 12 8 "
    "12 5 38 5 38 5 11 7 5 6 21 6 10 53 8 7 24 10 27 44 253 253 253 252 252 252 "
    "13 12 45 12 45 12 61 12 45 44 173"
)
_LENGTHS = "2 35 36 53 38 23"
_DISTANCES = "2 20 53 230 247 151 248"
_BASE = (3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264)
_EXTRA = (0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8)
_END = 519
_LONGEST = 518


def _codes(packed: str) -> list[tuple[int, int]]:
    """(code, length) per symbol: canonical Huffman codes from the run-length coded lengths."""
    lengths = [b & 15 for b in map(int, packed.split()) for _ in range((b >> 4) + 1)]
    codes = [(0, 0)] * len(lengths)
    code = 0
    for size in range(1, max(lengths) + 1):
        for symbol, length in enumerate(lengths):
            if length == size:
                codes[symbol] = (code, size)
                code += 1
        code <<= 1
    return codes


_LITERAL_CODES = _codes(_LITERALS)
_LENGTH_CODES = _codes(_LENGTHS)
_DISTANCE_CODES = _codes(_DISTANCES)


class _Bits:
    def __init__(self) -> None:
        self.out = bytearray()
        self.held = 0
        self.count = 0

    def number(self, value: int, bits: int) -> None:
        self.held |= value << self.count
        self.count += bits
        while self.count >= 8:
            self.out.append(self.held & 0xFF)
            self.held >>= 8
            self.count -= 8

    def code(self, code: tuple[int, int]) -> None:
        """Highest bit first, every bit inverted."""
        value, size = code
        for bit in range(size - 1, -1, -1):
            self.number(1 - (value >> bit & 1), 1)

    def done(self) -> bytes:
        if self.count:
            self.number(0, 8 - self.count)
        return bytes(self.out)


def _copy(bits: _Bits, length: int, distance: int, dictbits: int) -> None:
    bits.number(1, 1)
    symbol = max(
        (s for s in range(16) if _BASE[s] <= length < _BASE[s] + (1 << _EXTRA[s])),
        key=lambda s: _BASE[s],
    )
    bits.code(_LENGTH_CODES[symbol])
    bits.number(length - _BASE[symbol], _EXTRA[symbol])
    if length == _END:
        return
    low = 2 if length == 2 else dictbits
    bits.code(_DISTANCE_CODES[distance - 1 >> low])
    bits.number(distance - 1 & (1 << low) - 1, low)


def implode(data: bytes, *, coded: bool = False, dictbits: int = 6) -> bytes:
    """`data` as one DCL stream: greedy matches, so the result is the same on every run."""
    bits = _Bits()
    window = 64 << dictbits
    seen: dict[bytes, int] = {}
    at = 0
    while at < len(data):
        key = data[at : at + 3]
        before = seen.get(key, -1) if len(key) == 3 else -1
        length = 0
        if before >= 0 and at - before <= window:
            while (
                length < _LONGEST
                and at + length < len(data)
                and data[before + length] == data[at + length]
            ):
                length += 1
        if length >= 3:
            _copy(bits, length, at - before, dictbits)
        else:
            length = 1
            bits.number(0, 1)
            if coded:
                bits.code(_LITERAL_CODES[data[at]])
            else:
                bits.number(data[at], 8)
        for place in range(at, at + length):
            seen[data[place : place + 3]] = place
        at += length
    _copy(bits, _END, 0, dictbits)
    return bytes([int(coded), dictbits]) + bits.done()


def _field(header: bytearray, at: int, size: int, value: bytes) -> None:
    header[at : at + size] = value[: size - 1].ljust(size, b"\0")


def mus_file(
    pools: Sequence[bytes],
    *,
    banner: str,
    order: Order = "little",
    compressed: bool,
    coded: bool = False,
    dictbits: int = 6,
    stray: bytes = b"",
    platform: str = "WIN",
    info: Sequence[bytes] = (b"", b"", b""),
    residue: bytes = b"",
    year: int = 2001,
    stamps: tuple[bytes, bytes] = (b"\x10\2\0\7", b"\1\4\0\7"),
) -> bytes:
    """A whole file from its others, details, entries and text pool.

    `stamps` are the program's version number and the file format's, as the header repeats them.
    """
    header = bytearray(0x200)
    header[0:18] = b"ENIGMA BINARY FILE"
    name = banner.encode("latin-1")
    header[0x20:0x60] = (name + b"\0" + residue)[:64].ljust(64, b"\0")
    struct.pack_into("<HH" if order == "little" else ">HH", header, 0x60, 0x200, 6)
    program, layout = stamps
    for date in (0x66, 0x8C):
        header[date : date + 3] = bytes([year - 1900, 3, 14])
        header[date + 6 : date + 10] = program
        header[date + 10 : date + 18] = b"FIN\0" + platform.encode() + b"\0"
        header[date + 18 : date + 27] = layout + program + b"\3"
    _field(header, 0xD8, 64, info[0])
    _field(header, 0x118, 32, info[1])
    _field(header, 0x138, 64, info[2])
    out = bytes(header) + stray
    mark = "<" if order == "little" else ">"
    for number, pool in enumerate(pools):
        if not compressed:
            out += struct.pack(mark + "HI", 1 + number, 6 + len(pool)) + pool
        elif not pool:
            out += struct.pack(mark + "HI", 15 + number, 6)
        else:
            stream = implode(pool, coded=coded, dictbits=dictbits)
            out += struct.pack(mark + "HII", 15 + number, 10 + len(stream), 0) + stream
    return out
