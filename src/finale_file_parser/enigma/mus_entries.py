"""Read the entry pool out of a legacy `.mus` file.

Produces the same `Entry`/`Note`/`Duration` types the `.musx` pipeline builds, so
downstream code (`spell_note`, `decode_key`, …) attaches unchanged. That parity is
the whole point: the container differs, the music does not.

The record layout is Coda's, documented in `docs/eeppd.txt`, and confirmed
field-by-field against the paired `.musx` for 12 documents / 3,198 entries — entry
numbers, note counts and durations all agree exactly. Layout, little-endian:

The pool is a flat array of fixed 38-byte **slots**, each tagged with the entry it
belongs to:

    0-3   entnum        the entry this slot belongs to (the `(n)` in ETF `^eE(n)`)
    4-5   slot index    0 for an entry's first slot, then 1, 2, ...
    6-37  payload       32 bytes, laid out per slot index

First slot (index 0):

    6-9    prev          previous entry number, 0 if none
    10-13  next          next entry number, 0 if none
    14-15  dura          written duration in EDU (1024 = quarter note)
    16-17  pos           manual positioning in EVPU, signed
    18-21  entry flag    SETBIT 0x80000000 always set; NOTEBIT 0x40000000
    22-23  extended flag
    24-25  note count
    26-37  notes 0-1     two note records

Continuation slots (index > 0) carry only notes, five per slot, from offset 6.

A note record is 6 bytes: TCD (2) then note flag (4). The TCD's upper twelve bits
are the pitch (signed) and its low nibble the alteration -- stored **sign and
magnitude**, bit 3 being the sign, not two's complement. `eeppd.txt` describes the
alteration as "a signed quantity ... -8 to +7", which reads as two's complement;
the corpus disagrees, and the corpus wins. Observed: 0x0 -> 0, 0x1 -> +1,
0x9 -> -1.

Both eras, one decode. The 2001-2005 era lays the same 38-byte slots out in the
same order; what differs is that it writes its integers the platform's way round
(big-endian on Mac, little-endian on Windows) and that its container names the
entry pool outright rather than leaving it to be recognised. `enigma.mus_payload`
supplies both facts, so the only thing that changes here is which way `_u16` and
`_u32` read.

That the layout really is shared is the corpus's verdict, not an assumption:
across 136 DCL-era documents the slots tile the pool exactly, every entry has
SETBIT, and the 71,801 durations take 16 distinct values, every one of them a
note value with 0-2 dots.
"""

from __future__ import annotations

import os

from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.models import CorruptScoreError
from finale_file_parser.enigma.mus_payload import (
    POOL_ENTRIES,
    ByteOrder,
    MusPool,
    read_mus_pools,
)
from finale_file_parser.enigma.music import Duration, Entry, read_entry

__all__ = ["harm_lev_octave_shift", "read_mus_entries", "read_mus_entry_records"]

_SLOT = 38
_SLOT_HEADER = 6
"""entnum (4) + slot index (2) precede every slot's payload."""
_FIRST_SLOT_NOTES = 2
"""Notes carried by an entry's first slot, after its fixed fields."""
_CONT_SLOT_NOTES = (_SLOT - _SLOT_HEADER) // 6
"""Notes carried by each continuation slot (five)."""
_FIRST_NOTE_OFFSET = 26
_NOTE = 6
_MAX_NOTES = 12
"""eeppd.txt: an entry can carry at most twelve notes."""

_SETBIT = 0x80000000
"""Set on every legal entry and every legal note record."""
_NOTEBIT = 0x40000000
"""Set for a note, clear for a rest -- but see `_entry_record`: NOTEBIT alone
does not decide whether an entry has pitch content."""
_FLOATREST = 0x01000000
"""A "floating" rest: it sits at the staff midline and has no pitch content."""
_BEATBIT = 0x00000800
"""eeppd.txt: "used to determine beaming". The entry starts a beam group;
EnigmaXML surfaces the same bit as a `beam` field. Matches the paired `.musx`
on 30,819 of 30,820 corpus entries."""
_V2_LAUNCH = 0x20000000
"""eeppd.txt `CNTLRBIT`: the entry is a "V2 launch" controller."""
_VOICE2 = 0x10000000
"""eeppd.txt `CNTLBIT`: the entry is a voice 2 note."""
_IGNOREBIT = 0x00008000
"""eeppd.txt: "set to hide the entry"."""

_FREEZSTEM = 0x00000100
"""The stem direction is frozen to UPSTEMBIT (spec 5.1)."""
_DBLSTEMBIT = 0x00000004
_SPLITBIT = 0x00000002
_UPSPBIT = 0x02000000
"""Note flag: the note is on the upper stem of a split stem."""
_FLIPTIE = 0x00002000
"""The side of the entry's ties is fixed to the stem bit: up is over, down is under."""
_X_GRACE_SLASH = 0x0100
"""Extended flag: this grace note has a slash (spec 5.2)."""
_X_SILENT = 0x0400
"""Extended flag: the entry is not played. NotePad writes `<cue/>` for 589 of the 591 notes that
have it, all of them hidden."""
_NOTE_SILENT = 0x00400000
"""TCD flag: this note of the chord is not played (`<cue/>` in NotePad's file, 49 of 49)."""
_UPSTEMBIT = 0x00000001
"""Stem up; Finale recomputes it unless the stem is frozen."""

_GRACENOTE = 0x00800000
"""eeppd.txt: set for grace notes. Surfaced as a `graceNote` field so the
duration model gives them zero sounded time, as it does for a `.musx`."""
_NOTE_ID_SHIFT = 16
_NOTE_ID_MASK = 0x1F
_TIE_START = 0x40000000
_TIE_END = 0x20000000
_SHOW_ACCIDENTAL = 0x01000000
"""ACCIBIT: an accidental is printed (spec 5.3)."""
_NOTE_ID_SHIFT = 16
_NOTE_ID = 0x1F
"""TCD id: the number by which a detail or a smart shape names one note of a chord."""
_PARENTHESIZED = 0x00800000
"""PARENACCI: the printed accidental stands in parentheses; nothing without ACCIBIT."""

_TCD_ALT_BITS = 4
"""The TCD's low nibble is the alteration; the upper twelve bits are the pitch."""


def harm_lev_octave_shift(interval: int) -> int:
    """Octave correction to align a `.mus` `harm_lev` with the `.musx` convention.

    On a **transposing staff** the two containers place `harm_lev` in different
    octaves. Add this to a `.mus` note's `harm_lev` to get the value the `.musx`
    pipeline reports for the same note. `interval` is the staff transposition's
    diatonic interval (`StaffTransposition.interval`, 7 = one octave); pass 0 for
    a non-transposing staff, where the shift is 0.

    `read_mus_entries` does **not** apply this, because the entry pool carries no
    staff information. `read_mus_document` does not either, because the `.mus`
    cannot supply the `interval` this needs -- see below. Apply it at the point
    where the staff transposition is known, which in practice means a `.musx`.

    **This is the octave count of the normalised transposition, not an empirical
    fudge.** Finale folds the sounding interval into a residue in -4..+2 and keeps
    the octaves separately; `.mus` stores only the residue. Writing the sounding
    direction as `d = -interval`, the residue is `d - 7 * octaves` and this
    function returns `7 * octaves`:

        interval  sounding  residue  octaves  shift
               0         0        0        0      0
               1        -1       -1        0      0
               4        -4       -4        0      0
               5        -5        2       -1     -7
               7        -7        0       -1     -7
               8        -8       -1       -1     -7
              12       -12        2       -2    -14

    So a major 6th down is stored as a minor 3rd up less an octave, and a major
    9th down as a major 2nd down less an octave. That is why the octave moves at
    interval 5 rather than 7 -- the `+ 2` below is the normalisation boundary, not
    a fitted constant. Earlier revisions of this docstring called the rule
    empirical and the boundary unexplained; it is neither.

    The consequence for `.mus` is structural: staves whose transpositions share a
    residue store **byte-identical** `staffSpec` payloads -- intervals 0 and 7
    both store 0x0000, 1 and 8 both 0x0042, 5 and 12 both 0x0F83. The octave is
    not hidden in the file, it is absent from it, so a `.mus` determines a
    transposing staff's written pitch only up to an octave. Finale pinned it down
    when it wrote the `.musx`, using its instrument definition.

    Verified across every confirmed `.mus`/`.musx` pair: applying this makes
    30,888 of 30,891 notes agree exactly. See `docs/formats/mus-binary-notes.md`.
    """
    return -7 * ((interval + 2) // 7)


def read_mus_entry_records(path: str | os.PathLike[str]) -> tuple[Record, ...]:
    """Return the entry pool as generic `entry` Records, in stream order.

    The same shape `parse_enigma` produces for a `.musx`, so everything built
    over that model -- `read_entry`, `entry_chain`, `locate_entries` -- reads a
    `.mus` unchanged. `read_mus_entries` is this composed with `read_entry`,
    which is what keeps the two containers' entry semantics from drifting: there
    is one decode, not one per container.

    Records carry what the pool actually holds -- `entnum`/`prev`/`next`,
    `dura`, `numNotes`, `graceNote` where the flag is set, and a nested `note`
    per note record. Fields Enigma would write but this pool does not reach
    (positioning, articulations, lyrics) are simply absent, exactly as they are
    on a `.musx` record that omits them.

    Raises:
        FileNotFoundError: no such path.
        CorruptScoreError: the payload does not decode, holds no recognisable
            entry pool, or the pool is malformed.
    """
    pools = read_mus_pools(path)
    labelled = [pool for pool in pools if pool.kind == POOL_ENTRIES]
    # A labelled pool is taken at its word even when empty, because empty is a
    # real answer: three corpus documents carry no entries at all, and sniffing
    # on would either find nothing and raise, or find some other pool and lie.
    if labelled:
        return _read_labelled(labelled[0], path)
    for pool in pools:
        if _looks_like_entry_pool(pool.data, pool.byte_order):
            return tuple(_read_pool(pool.data, pool.byte_order))
    raise CorruptScoreError(f"{path} has no recognisable entry pool")


def _read_labelled(pool: MusPool, path: str | os.PathLike[str]) -> tuple[Record, ...]:
    """Read the pool the container itself calls the entry pool."""
    if not pool.data:
        return ()
    if _looks_like_entry_pool(pool.data, pool.byte_order):
        return tuple(_read_pool(pool.data, pool.byte_order))
    if _looks_like_entry_pool(pool.data, pool.byte_order, lenient=True):
        return tuple(_read_pool(pool.data, pool.byte_order, lenient=True))
    raise CorruptScoreError(
        f"{path}: the pool the container labels as entries does not tile as entry slots"
    )


def read_mus_entries(path: str | os.PathLike[str]) -> tuple[Entry, ...]:
    """Return every entry in the `.mus` file at `path`, in stream order.

    Raises:
        FileNotFoundError: no such path.
        CorruptScoreError: the payload does not decode, holds no recognisable
            entry pool, or the pool is malformed.
        MalformedEntryError: a record decodes but is not a well-formed entry.
    """
    return tuple(read_entry(record) for record in read_mus_entry_records(path))


def _u16(data: bytes, offset: int, order: ByteOrder) -> int:
    return int.from_bytes(data[offset : offset + 2], order)


def _u32(data: bytes, offset: int, order: ByteOrder) -> int:
    return int.from_bytes(data[offset : offset + 4], order)


def _signed(value: int, bits: int) -> int:
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def _slot_span(note_count: int) -> int:
    """How many 38-byte slots one entry occupies.

    Always at least one, even for a rest, otherwise the walk would not advance.
    """
    overflow = max(note_count - _FIRST_SLOT_NOTES, 0)
    return 1 + -(-overflow // _CONT_SLOT_NOTES)  # ceiling division


def _is_free_slot(stream: bytes, position: int, order: ByteOrder) -> bool:
    """Is this slot a deleted entry? SETBIT clear and the whole body zeroed.

    **A `.mus` is written in place, so a deleted entry leaves its slot behind**: the entry
    number stays in the first six bytes and everything else is zero -- no links, no
    duration, no flag. Of 82 corpus entry pools that did not tile, 77 broke at exactly
    such a slot (Finale 3.5 through 2006); skipping it is what lets the walk go on. The
    other five (an orphaned continuation slot) need the lenient walk of `_entry_offsets`.
    """
    flag = _u32(stream, position + 18, order)
    return not flag & _SETBIT and not any(stream[position + _SLOT_HEADER : position + _SLOT])


def _is_orphan_slot(
    stream: bytes, position: int, entnum: int, index: int, order: ByteOrder
) -> bool:
    """Is this slot a leftover continuation slot of the entry before it?

    **Removing notes from an entry does not give back its continuation slots.** The slot keeps
    the entry number and the next slot index, its five note records are cleared, and only the
    two trailing bytes (repeated in each slot of the entry in the files examined) remain. Of
    the 14 corpus entry pools that did not tile under the strict walk, 5 broke on such a slot
    (index 2 after an entry of 6 or 7 notes; 15 such slots in all, every one with the same
    entry number as the entry before it and all five note records zero).
    """
    if position + _SLOT > len(stream):
        return False
    return (
        _u32(stream, position, order) == entnum
        and _u16(stream, position + 4, order) == index
        and not any(stream[position + _SLOT_HEADER : position + _SLOT - 2])
    )


def _is_stale_slot(stream: bytes, position: int, order: ByteOrder) -> bool:
    """Is this first slot a deleted entry that kept some of its fields?

    The strict test (`_is_free_slot`) wants the whole body zeroed. Deletion also leaves slots
    that keep a link, a duration or an extended flag, with SETBIT and the note count cleared:
    102 such slots across 9 of the 14 non-tiling corpus pools (flag 0 in 101, 0x08000000 in
    one, note count 0 in all). A cleared SETBIT with no notes is not a live entry.
    """
    flag = _u32(stream, position + 18, order)
    return not flag & _SETBIT and _u16(stream, position + 24, order) == 0


def _entry_offsets(stream: bytes, order: ByteOrder, lenient: bool) -> list[int] | None:
    """Byte offsets of the live entries, or None when the slots do not tile the stream.

    `lenient` also skips stale deleted slots and orphaned continuation slots. It is meant
    for a pool the container itself labels as the entry pool: the strict walk's job of
    telling the pools apart is already done there, and a looser one is only tried after
    the strict walk has failed, so no pool that tiles strictly is read any differently.
    """
    if not stream or len(stream) % _SLOT:
        return None
    position = 0
    offsets: list[int] = []
    while position + _SLOT <= len(stream):
        if _u16(stream, position + 4, order) != 0:
            return None  # a first slot must carry slot index 0
        if _is_free_slot(stream, position, order) or (
            lenient and _is_stale_slot(stream, position, order)
        ):
            position += _SLOT
            continue
        if not _u32(stream, position + 18, order) & _SETBIT:
            return None
        count = _u16(stream, position + 24, order)
        if count > _MAX_NOTES:
            return None
        offsets.append(position)
        entnum = _u32(stream, position, order)
        span = _slot_span(count)
        position += _SLOT * span
        while lenient and _is_orphan_slot(stream, position, entnum, span, order):
            position += _SLOT
            span += 1
    if position != len(stream) or not offsets:
        return None
    return offsets


def _looks_like_entry_pool(
    stream: bytes, order: ByteOrder = "little", lenient: bool = False
) -> bool:
    """Is this stream the entry pool, read `order`-endian?

    Identified by structure rather than by position, so a file whose streams are
    ordered differently still works. Every legal entry has SETBIT set and a
    plausible note count, and the slots must tile the stream exactly -- a
    combination the other pools do not satisfy (verified across the corpus).

    The test is also strict enough to tell the byte orders apart: over the 139
    DCL-era documents it accepts a pool read the file's own way round and no
    pool read the other way, which is what makes it safe as a fallback for files
    whose container does not label its pools. `lenient` relaxes it for a labelled pool;
    see `_entry_offsets`.
    """
    return _entry_offsets(stream, order, lenient) is not None


def _read_pool(stream: bytes, order: ByteOrder, lenient: bool = False) -> list[Record]:
    offsets = _entry_offsets(stream, order, lenient)
    if offsets is None:
        raise CorruptScoreError("the entry pool does not tile as entry slots")
    return [
        _entry_record(stream, offset, _u16(stream, offset + 24, order), order) for offset in offsets
    ]


def _note_offsets(base: int, count: int) -> list[int]:
    """Absolute offsets of an entry's note records, across its slots."""
    offsets = [base + _FIRST_NOTE_OFFSET + _NOTE * i for i in range(min(count, _FIRST_SLOT_NOTES))]
    remaining = count - _FIRST_SLOT_NOTES
    slot = 1
    while remaining > 0:
        start = base + _SLOT * slot + _SLOT_HEADER
        for i in range(min(remaining, _CONT_SLOT_NOTES)):
            offsets.append(start + _NOTE * i)
        remaining -= _CONT_SLOT_NOTES
        slot += 1
    return offsets


def _entry_record(stream: bytes, offset: int, stored_count: int, order: ByteOrder) -> Record:
    flag = _u32(stream, offset + 18, order)
    # FLOATREST decides, not NOTEBIT. Three cases, all observed in the corpus:
    #   * ordinary note      NOTEBIT set                  -> notes = stored count
    #   * floating rest      FLOATREST set, NOTEBIT clear -> a placeholder note
    #     record is stored with a count of 1, but there is no pitch content and
    #     .musx reports zero notes
    #   * positioned rest    both clear                   -> eeppd.txt: moving a
    #     rest off the midline clears FLOATREST and adds a real note record for
    #     the vertical position, which .musx surfaces as one note
    # Using NOTEBIT instead mis-classifies the third case (74 corpus entries).
    note_count = 0 if flag & _FLOATREST else stored_count
    edu = _u16(stream, offset + 14, order)
    # A `dura` that decodes to no note value is not checked here: the pool also holds
    # stale entries no frame reaches (see `mus_document._live_entries`), and one bad
    # value among those must not cost the whole file. `read_entry` rejects it for the
    # entries a frame does reach. Of 89 corpus files with such a value, the 3.5 example
    # examined had it only on an unreachable entry.
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "dura": str(edu),
        "numNotes": str(note_count),
    }
    if flag & _BEATBIT:
        fields["beam"] = ""
    if not flag & (_NOTEBIT | _FLOATREST) and note_count:
        # NOTEBIT is clear: a rest, moved off the midline (see above). The typed reader keeps
        # counting its note record, as the paired `.musx` does; `positionedRest` lets a reader
        # that writes MusicXML make it a rest, as Finale NotePad does.
        fields["positionedRest"] = ""
    if flag & _V2_LAUNCH:
        fields["v2Launch"] = ""
    if flag & _VOICE2:
        fields["voice2"] = ""
    if flag & _UPSTEMBIT:
        # EnigmaXML's `<upStem/>`, `<freezeStem/>` and `<dblStem/>`.
        fields["upStem"] = ""
    if flag & _FREEZSTEM:
        fields["freezeStem"] = ""
    if flag & _DBLSTEMBIT:
        fields["dblStem"] = ""
    if flag & _SPLITBIT:
        fields["splitStem"] = ""
    if flag & _FLIPTIE:
        fields["flipTie"] = ""
    if flag & _IGNOREBIT:
        # EnigmaXML's `<isHidden/>`.
        fields["isHidden"] = ""
    if _u16(stream, offset + 22, order) & _X_SILENT:
        fields["silent"] = ""
    if flag & _GRACENOTE:
        # Presence is the signal, as it is in EnigmaXML's `<graceNote/>`.
        fields["graceNote"] = ""
        if _u16(stream, offset + 22, order) & _X_GRACE_SLASH:
            fields["slashFlag"] = ""
    notes = tuple(_note_record(stream, o, order) for o in _note_offsets(offset, note_count))
    if notes:
        fields["note"] = notes if len(notes) > 1 else notes[0]
    return Record(
        tag="entry",
        attrs={
            "entnum": str(_u32(stream, offset, order)),
            "prev": str(_u32(stream, offset + 6, order)),
            "next": str(_u32(stream, offset + 10, order)),
        },
        text="",
        fields=fields,
    )


def _note_record(stream: bytes, offset: int, order: ByteOrder) -> Record:
    if offset + _NOTE > len(stream):
        raise CorruptScoreError("entry note record runs past the end of the pool")
    tcd = _u16(stream, offset, order)
    flag = _u32(stream, offset + 2, order)
    magnitude = tcd & 0x07
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "harmLev": str(_signed(tcd >> _TCD_ALT_BITS, 16 - _TCD_ALT_BITS)),
        "harmAlt": str(-magnitude if tcd & 0x08 else magnitude),
        "noteID": str((flag >> _NOTE_ID_SHIFT) & _NOTE_ID),
    }
    if flag & _TIE_START:
        fields["tieStart"] = ""
    if flag & _TIE_END:
        fields["tieEnd"] = ""
    if flag & _SHOW_ACCIDENTAL:
        # EnigmaXML's `<showAcci/>` and `<parenAcci/>`.
        fields["showAcci"] = ""
        if flag & _PARENTHESIZED:
            fields["parenAcci"] = ""
    if flag & _NOTE_SILENT:
        fields["silent"] = ""
    if flag & _UPSPBIT:
        fields["upSplit"] = ""
    number = flag >> _NOTE_ID_SHIFT & _NOTE_ID_MASK
    # EnigmaXML's `<note id>`, by which note details name a note.
    return Record(tag="note", attrs={"id": str(number)} if number else {}, text="", fields=fields)


_ = Duration  # re-exported type used in the public signature
