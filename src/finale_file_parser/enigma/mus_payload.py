"""Decode a legacy `.mus` file's compressed payload into its pools.

Three eras, two codecs and one plain container, but the same idea: the payload
is a handful of **pools**, not one blob.

    3.5 (1995) a chain of *uncompressed* pool records, first at 0x200, kinds 1-4
    2001-2005  a chain of PKWARE DCL ("implode") records, first at 0x200
    2011-2012  a chain of zlib streams, first found by scanning for 78 9c

The 3.5 container is the DCL one with the compression and the checksum taken
out: `kind` (2), `length` (4, the whole record, header included), then the pool
bytes themselves -- a six-byte header, so `0x206` is where the first pool starts.
Its kinds are 1 others, 2 details, 3 entries, 4 text; they are reported here under
the DCL era's ids (15-18) so every reader downstream sees one labelling. See
`docs/formats/mus-3x-container.md`.

The DCL era labels its pools; the zlib era does not. A DCL chain is a run of
records, each

    0-1   kind      pool id: 15 others, 16 details, 17 entries, 18 text
    2-5   length    the whole record, this ten-byte header included
    6-9   checksum  (absent when the pool is empty -- see below)
    10-   a PKWARE DCL stream of `length - 10` bytes

laid end to end from 0x200 to the last byte of the file, with no gaps. A
`length` of exactly 6 means the pool is **empty**: the record is the kind and
the length and nothing else, no checksum and no stream. Three corpus documents
carry an empty entry pool that way.

`length` counts the header, so the chain is walked by adding it to the current
position -- which is also why the old fixed `0x20A` worked as "where the first
stream starts": it is 0x200 plus the ten-byte header.

**Byte order is the writing platform's**, big-endian on Mac and little-endian on
Windows, and it governs the pool records here and every field inside them. It is
read off the first record rather than assumed: that record's kind is always 15,
which is only 15 one way round. Over the corpus: 102 little-endian, 37
big-endian, all 139 walking to the last byte exactly.

Verified across the whole curated corpus: 139/139 DCL-era files tile exactly
with pool kinds (15, 16, 17, 18) and every non-empty pool decodes; 99/99
zlib-era files decode. See `docs/formats/mus-dcl-container.md` for how the
container was established and `docs/formats/mus-binary-notes.md` for the
offsets' stability.

This returns the decoded pool bytes. Parsing those into records is a separate,
later step, and the two eras do not share it: a 2011 pool is a run of
self-identifying variable-length records (`enigma.mus_others`), while a DCL pool
is a table of fixed 16-byte rows carrying ETF's two-character tags.
"""

from __future__ import annotations

import os
import zlib
from dataclasses import dataclass
from typing import Literal

from finale_file_parser.enigma.blast import CorruptDclStreamError, blast_decompress
from finale_file_parser.enigma.models import CorruptScoreError
from finale_file_parser.version import mus as mus_header

__all__ = [
    "MAX_MUS_PAYLOAD",
    "RAW_POOL_KINDS",
    "POOL_DETAILS",
    "POOL_ENTRIES",
    "POOL_OTHERS",
    "POOL_TEXT",
    "ByteOrder",
    "MusPool",
    "read_mus_payload",
    "read_mus_pools",
    "read_mus_streams",
    "u16_le",
    "u32_le",
]


def u16_le(data: bytes, offset: int) -> int:
    """A little-endian `uint16` at `offset`.

    **Named for the byte order it assumes, because it does assume one.** The
    `others` and `details` pool readers both read their record headers this
    way regardless of the container's own byte order, so the assumption is
    worth seeing at the call site rather than buried in a two-line helper each
    module kept its own copy of.

    **Measured, and correct -- but for a reason outside these readers.** The
    corpus splits cleanly:

        era          container byte order   documents   others pool
        2011+        little                        99   read
        2001-2005    big                           37   rejected
        2001-2005    little                       102   rejected

    Every big-endian document is DCL-era, and these readers reject all 139
    DCL documents by design -- that era is a table of fixed 16-byte rows and
    belongs to `mus_rows`. The cohort this walk actually accepts is 99
    documents, and all 99 are little-endian. So fixed little-endian is not a
    latent bug; it is right for everything that reaches it.

    What makes it *safe* rather than merely lucky is the failure mode. Nothing
    in the format guarantees a 2011-era file is little-endian; the corpus
    merely holds no counter-example. If one appeared, a big-endian length read
    little-endian is astronomically large, the record walk fails its own tiling
    check, and the reader raises `CorruptScoreError` instead of returning
    records assembled from transposed bytes. Verified twice: on a real 2011
    pool, byte-swapping its 1,464 record headers turns 2,578 records into a
    rejection, and
    `tests/enigma/test_mus_others.py::test_rejects_a_big_endian_pool_rather_than_misreading_it`
    pins it with a little-endian control beside it.

    `mus_document` and `mus_entries` keep their own order-aware readers, and
    that is not the same question: they read *payload* fields, in both eras,
    where the document's byte order does apply.
    """
    return int.from_bytes(data[offset : offset + 2], "little")


def u32_le(data: bytes, offset: int) -> int:
    """A little-endian `uint32` at `offset`. See `u16_le`."""
    return int.from_bytes(data[offset : offset + 4], "little")


MAX_MUS_PAYLOAD = 64 * 1024 * 1024
"""Refuse output past 64 MiB, counted across the whole chain.

Measured over all 238 corpus files: a DCL chain inflates 3.25x-4.51x (median
3.56x) and the zlib chain 5.87x-8.63x (median 6.07x), with decoded payloads
running 32,816 to 699,585 bytes. The cap leaves ~90x headroom over the largest
real payload while still bounding a decompression bomb.
"""

ByteOrder = Literal["little", "big"]

POOL_OTHERS = 15
POOL_DETAILS = 16
POOL_ENTRIES = 17
POOL_TEXT = 18
"""The kinds a DCL-era container gives its four pools, in the order it writes them.

They line up with the roles the zlib era's four streams were found to play by
structure alone, which is what makes them believable as pool ids rather than as
some other counter: 15 walks as the `others` pool, 16 as `details`, 17 tiles as
38-byte entry slots, and 18 opens with `^block(1)`.
"""


RAW_POOL_KINDS = {1: POOL_OTHERS, 2: POOL_DETAILS, 3: POOL_ENTRIES, 4: POOL_TEXT}
"""The kinds a Finale 3.x container gives its pools, and the DCL-era id each maps to.

Found on one Finale 3.5 Windows file; every 3.x and 97 file of the 7,397-file survey opens
with it. See `docs/formats/mus-3x-container.md`.
"""


@dataclass(frozen=True)
class MusPool:
    """One decompressed pool, with whatever the container says about it."""

    data: bytes

    byte_order: ByteOrder = "little"
    """The document's byte order, which every field inside `data` follows."""

    kind: int | None = None
    """The container's own pool id, or None where the container does not label
    its pools -- which is every zlib-era file. `None` means "ask the bytes",
    not "no pool"."""


_CONTAINER_START = 0x200
"""Where the first pool record sits. Constant across all 139 DCL-era files."""

_RECORD_HEADER = 10
"""kind (2) + length (4) + checksum (4)."""

_RAW_RECORD_HEADER = 6
"""kind (2) + length (4). A 3.x pool record has no checksum and no stream: the
pool bytes follow the header directly."""

_EMPTY_RECORD = 6
"""An empty pool's record: kind and length, with no checksum and no stream."""

_MAX_POOLS = 64
"""Bound the walk. Real files carry four; the cap only has to stop a runaway."""

_ZLIB_DEFLATE_METHOD = 8
_MIN_FIRST_STREAM_OUTPUT = 4096
"""How much the **first** stream must inflate to.

Nothing frames the first one -- it is found by scanning -- so a chance byte pair
that both looks like a zlib header and inflates could start the chain in the
wrong place and drag every later offset with it. The floor rejects those.

It applies to the first stream only. Applied to all of them it discarded the
entry pool of two corpus documents, short carols whose pools inflate to 3,268 and
2,394 bytes; each then read as three pools instead of four, with no entry pool
among them. See `_zlib_streams`."""


def _is_zlib_header(data: bytes, index: int) -> bool:
    """Is there a well-formed zlib header at `index`?

    Every corpus file uses `78 9c`, but matching that pair alone would miss any
    file written at a different compression level (`78 01`, `78 da`, ...). This
    applies zlib's actual rule instead: low nibble 8 for deflate, and the
    two-byte header a multiple of 31.
    """
    if index + 2 > len(data):
        return False
    cmf, flg = data[index], data[index + 1]
    return (cmf & 0x0F) == _ZLIB_DEFLATE_METHOD and ((cmf << 8) | flg) % 31 == 0


_LAST_DCL_YEAR = 2005
"""Banner years at or below this use PKWARE DCL; later years use zlib."""

_CHUNK = 1 << 20


def read_mus_pools(path: str | os.PathLike[str]) -> tuple[MusPool, ...]:
    """Return every decompressed pool of the `.mus` file at `path`, in file order.

    Raises:
        FileNotFoundError: no such path.
        CorruptScoreError: the payload does not decode by either scheme.
    """
    with open(path, "rb") as handle:
        data = handle.read()
    detail = mus_header.parse(data[: mus_header.MUS_METADATA_SIZE])
    # An unknown banner year is not fatal: try every scheme rather than refusing
    # a variant we simply have not catalogued.
    if _starts_raw_container(data):
        readers = (_raw_pools, _dcl_pools, _zlib_pools)
    elif detail.year is not None and detail.year <= _LAST_DCL_YEAR:
        readers = (_dcl_pools, _zlib_pools, _raw_pools)
    else:
        readers = (_zlib_pools, _dcl_pools, _raw_pools)

    failures = []
    for reader in readers:
        try:
            return reader(data)
        except CorruptScoreError as exc:
            failures.append(str(exc))
    stray = _pools_after_stray_bytes(data)
    if stray is not None:
        return stray
    raise CorruptScoreError(f"{path} payload decoded by neither scheme: " + "; ".join(failures))


_MAX_STRAY = 1024
"""How far past 0x200 `_pools_after_stray_bytes` looks for the first pool record."""


def _pools_after_stray_bytes(data: bytes) -> tuple[MusPool, ...] | None:
    """The 3.x pools of a file with extra bytes between the header and its first record.

    One corpus file (Finale 3.7, `So sehr hat Gott die Welt geliebet.mus`, 155,660 bytes) has 87
    bytes of text at 0x200 -- the tail of a note, `...ttarre,Mandoline / Schwer. Grad. bis
    mittel / Arrangiert vom Ferdinahd Maier 26-30.01.99` -- and its four pool records (kinds
    1-4) start at 0x257 and tile the file to its last byte. Dropping those bytes reads it. A
    start is accepted only when the whole chain tiles, so a file that is not one stays
    refused. **Unverified:** a second such file, and what the text is the tail of.
    """
    for start in range(_CONTAINER_START + 1, min(len(data), _CONTAINER_START + _MAX_STRAY)):
        try:
            return _raw_pools(data[:_CONTAINER_START] + data[start:])
        except CorruptScoreError:
            continue
    return None


def read_mus_streams(path: str | os.PathLike[str]) -> list[bytes]:
    """Return the payload's pools individually, in file order.

    `read_mus_payload` concatenates these. Callers that need the pool boundaries
    -- the entries reader does -- need them apart, because each holds a
    different pool. Use `read_mus_pools` instead to get the container's own
    labelling and the document's byte order along with the bytes.
    """
    return [pool.data for pool in read_mus_pools(path)]


def read_mus_payload(path: str | os.PathLike[str]) -> bytes:
    """Return the whole decoded payload of the `.mus` file at `path`.

    Raises:
        FileNotFoundError: no such path.
        CorruptScoreError: the payload does not decode by either scheme.
    """
    return b"".join(read_mus_streams(path))


def _container_byte_order(data: bytes, first_kind: int = POOL_OTHERS) -> ByteOrder:
    """Which way round this file writes its integers.

    Decided by the first pool record's kind, which is `POOL_OTHERS` (15) in every
    DCL-era file and 1 in a 3.x one. Each reads as that value exactly one way
    round -- 15 the other way is 3840, 1 the other way is 256. So this is a check
    that a container is there at all as much as it is a byte-order test, which is
    why it raises rather than defaulting.
    """
    if len(data) < _CONTAINER_START + _EMPTY_RECORD:
        raise CorruptScoreError("file is too short to hold a pool container")
    head = data[_CONTAINER_START : _CONTAINER_START + 2]
    if int.from_bytes(head, "big") == first_kind:
        return "big"
    if int.from_bytes(head, "little") == first_kind:
        return "little"
    raise CorruptScoreError(
        f"no pool container at {_CONTAINER_START:#x}: "
        f"first record's kind is {head.hex()} either way round, not {first_kind}"
    )


def _starts_raw_container(data: bytes) -> bool:
    """Does the file open with a 3.x pool record -- kind 1, and a length that fits?

    Only a hint for which reader to try first. The reader itself still verifies
    the whole chain, and a file that fails it falls through to the others.
    """
    try:
        order = _container_byte_order(data, first_kind=1)
    except CorruptScoreError:
        return False
    length = int.from_bytes(data[_CONTAINER_START + 2 : _CONTAINER_START + 6], order)
    return _RAW_RECORD_HEADER <= length <= len(data) - _CONTAINER_START


def _dcl_pools(data: bytes) -> tuple[MusPool, ...]:
    """Walk the chain of DCL pool records of a 2001-2005 file.

    The records tile the file from `_CONTAINER_START` to its last byte. A walk
    that would step past the end, or that declares a record too short to hold
    its own header, is refused rather than truncated: a chain that stops halfway
    is a file we do not understand, and half a document read as a whole one is
    worse than an error.
    """
    byte_order = _container_byte_order(data)
    pools: list[MusPool] = []
    position = _CONTAINER_START
    decoded = 0
    while position < len(data):
        if len(pools) >= _MAX_POOLS:
            raise CorruptScoreError(f"pool chain exceeds {_MAX_POOLS} records; refusing")
        if position + _EMPTY_RECORD > len(data):
            raise CorruptScoreError(f"pool record at {position} is truncated")
        kind = int.from_bytes(data[position : position + 2], byte_order)
        length = int.from_bytes(data[position + 2 : position + 6], byte_order)
        if length < _EMPTY_RECORD or position + length > len(data):
            raise CorruptScoreError(
                f"pool record at {position} declares length {length}, "
                f"which does not fit the remaining {len(data) - position} bytes"
            )
        if length == _EMPTY_RECORD:
            pools.append(MusPool(data=b"", byte_order=byte_order, kind=kind))
        else:
            if length < _RECORD_HEADER:
                raise CorruptScoreError(
                    f"pool record at {position} declares length {length}, "
                    f"too short for its {_RECORD_HEADER}-byte header"
                )
            # Sliced to the record, so a malformed stream cannot read on into
            # the next one and come back with a plausible-looking pool.
            stream = data[position + _RECORD_HEADER : position + length]
            try:
                payload = blast_decompress(stream, 0, MAX_MUS_PAYLOAD - decoded)
            except CorruptDclStreamError as exc:
                raise CorruptScoreError(
                    f"pool record at {position} (kind {kind}) did not decode: {exc}"
                ) from exc
            decoded += len(payload)
            pools.append(MusPool(data=payload, byte_order=byte_order, kind=kind))
        position += length
    if not pools:
        raise CorruptScoreError("pool container holds no records")
    return tuple(pools)


def _raw_pools(data: bytes) -> tuple[MusPool, ...]:
    """Walk the chain of uncompressed pool records of a Finale 3.x file.

    Same framing discipline as `_dcl_pools`: the records must tile the file from
    `_CONTAINER_START` to its last byte, and a walk that would step past the end,
    or declares a record shorter than its own header, is refused rather than
    truncated. Pool kinds are checked against `RAW_POOL_KINDS` so that a stream
    of some other shape that happens to start with kind 1 is not accepted.
    """
    byte_order = _container_byte_order(data, first_kind=1)
    pools: list[MusPool] = []
    position = _CONTAINER_START
    total = 0
    while position < len(data):
        if len(pools) >= _MAX_POOLS:
            raise CorruptScoreError(f"pool chain exceeds {_MAX_POOLS} records; refusing")
        if position + _RAW_RECORD_HEADER > len(data):
            raise CorruptScoreError(f"pool record at {position} is truncated")
        kind = int.from_bytes(data[position : position + 2], byte_order)
        length = int.from_bytes(data[position + 2 : position + 6], byte_order)
        if length < _RAW_RECORD_HEADER or position + length > len(data):
            raise CorruptScoreError(
                f"pool record at {position} declares length {length}, "
                f"which does not fit the remaining {len(data) - position} bytes"
            )
        if kind not in RAW_POOL_KINDS:
            raise CorruptScoreError(f"pool record at {position} has unknown kind {kind}")
        payload = data[position + _RAW_RECORD_HEADER : position + length]
        total += len(payload)
        if total > MAX_MUS_PAYLOAD:
            raise CorruptScoreError(f"payload exceeds the {MAX_MUS_PAYLOAD}-byte cap; refusing")
        pools.append(MusPool(data=payload, byte_order=byte_order, kind=RAW_POOL_KINDS[kind]))
        position += length
    if not pools:
        raise CorruptScoreError("pool container holds no records")
    return tuple(pools)


def _zlib_pools(data: bytes) -> tuple[MusPool, ...]:
    """The 2011/2012 chain of zlib streams, as pools.

    That container does not label its streams, so `kind` stays None and
    the readers identify a pool by walking it. Byte order is little-endian
    throughout that era -- no corpus file says otherwise.
    """
    return tuple(MusPool(data=stream, byte_order="little") for stream in _zlib_streams(data))


def _zlib_streams(data: bytes) -> list[bytes]:
    """Every zlib stream in `data`, in order. Raises if there are none.

    **The chain is framed, so only the first stream is searched for.** Each
    stream is followed by the same ten-byte record header the DCL container
    uses -- kind, length, checksum -- and then the next stream: the gap between
    one stream's end and the next one's start is exactly 10 bytes in 297 of the
    307 gaps across the 2011 corpus, and the ten exceptions are chance headers
    that a size floor was previously needed to reject.

    Following the framing instead of scanning finds four pools in **99 of 99**
    corpus documents. Scanning with a 4,096-byte floor found three in two of
    them, having discarded a small entry pool; scanning without one found
    spurious streams.

    The first stream is still located by scanning, because the preamble ahead of
    it is variable-length -- two corpus files start at 0x20A rather than the
    usual 0x216 -- and it alone must clear `_MIN_FIRST_STREAM_OUTPUT`.
    """
    out: list[bytes] = []
    total = 0
    start = _first_stream(data)
    position = 0 if start is None else start
    while start is not None and position < len(data) - 1:
        if not _is_zlib_header(data, position):
            break
        try:
            chunk, consumed = _inflate_bounded(data[position:], MAX_MUS_PAYLOAD - total)
        except (zlib.error, CorruptScoreError):
            break
        out.append(chunk)
        total += len(chunk)
        # Guard against a zero-width advance, which would loop forever.
        end = position + max(consumed, 1)
        # The framed position first, then the abutting one. Both are exact, so
        # neither can drift; and a real record header cannot be mistaken for a
        # zlib one, because its `kind` byte fails the deflate low-nibble test.
        position = next(
            (at for at in (end + _RECORD_HEADER, end) if _is_zlib_header(data, at)),
            len(data),
        )
    if not out:
        raise CorruptScoreError("no zlib stream found in payload")
    return out


def _first_stream(data: bytes) -> int | None:
    """Where the chain starts: the first header that inflates substantially.

    See `_MIN_FIRST_STREAM_OUTPUT` for why this one is held to a size and the
    rest are not.
    """
    position = 0
    while position < len(data) - 1:
        if _is_zlib_header(data, position):
            try:
                chunk, _ = _inflate_bounded(data[position:], MAX_MUS_PAYLOAD)
            except (zlib.error, CorruptScoreError):
                position += 1
                continue
            if len(chunk) >= _MIN_FIRST_STREAM_OUTPUT:
                return position
        position += 1
    return None


def _inflate_bounded(data: bytes, budget: int) -> tuple[bytes, int]:
    """Inflate one zlib stream from the front of `data`.

    Returns the output and how many input bytes the stream consumed, so the
    caller can advance to the next stream in the chain. The decompressor is
    created here rather than passed in: `zlib.decompressobj` is a factory
    function, not a type, so accepting one as a parameter would drag the private
    `zlib._Decompress` name into the signature.

    Incremental rather than one-shot: a single `decompress` call on untrusted
    input allocates the whole output before anything can object.
    """
    engine = zlib.decompressobj()
    out = bytearray()
    chunk = engine.decompress(data, _CHUNK)
    while chunk:
        out += chunk
        if len(out) > budget:
            raise CorruptScoreError(
                f"payload exceeds the {MAX_MUS_PAYLOAD}-byte inflation cap; refusing"
            )
        # Feed back `unconsumed_tail`, not b"": with a max_length set, the
        # remaining input is parked there, and passing b"" silently truncates
        # the output to a single chunk.
        chunk = engine.decompress(engine.unconsumed_tail, _CHUNK)
    return bytes(out), len(data) - len(engine.unused_data)
