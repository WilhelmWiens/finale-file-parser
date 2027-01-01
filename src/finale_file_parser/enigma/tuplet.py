"""Tuplets, and the sounded duration they produce.

`Entry.duration` is the *written* duration. Inside a tuplet the note sounds for a
different length, so anything that cares about time -- playback, MusicXML export,
checking that a measure adds up -- needs the ratio applied.

A tuplet is defined on the entry that *starts* it and covers a span of written
time from there, so scaling one entry means knowing which tuplets are in force at
it, which means walking the entry chain.

**Container-agnostic by construction.** The chain walk and the arithmetic work on
a plain `EntryChain`, which either container can build: `.musx` from its entries
pool, `.mus` from `read_mus_entries` plus the prev/next links in its slot headers.
Only `tuplets_by_entry` is `.musx`-specific, because the tuplet definitions live in
the `details` pool, which is not yet readable from `.mus`. When it is, `.mus` gets
tuplet scaling by supplying that one mapping -- nothing here changes.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterator, Mapping, Sequence, Set
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import groupby

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.models import CorruptScoreError

__all__ = [
    "EntryChain",
    "PlacedTuplets",
    "entry_chain",
    "place_tuplets",
    "Tuplet",
    "read_tuplet",
    "sounded_durations",
    "tuplets_by_entry",
]

_TUPLET_TAG = "tupletDef"

_BRACKET = 0x2000
_BRACKET_UNBEAMED = 0x8000
_BRACKET_CURVE = 0x1000
_SHOW_NUMBER = 0x0001
"""Bits of the `TP` flag word (spec section 8, `TP`): NotePad's `bracket` follows the first three in
10,267 of 10,341 tuplets, `show-number="none"` the last in 589 of 589."""


def _scalar(record: Record, name: str) -> str | None:
    """A field's scalar text, or None if absent.

    `Record.fields` values may be nested records or repeated tuples; a field that
    should be a number but is not gets treated as missing so the caller raises a
    clear error rather than a TypeError from deep inside int().
    """
    value = record.fields.get(name)
    return value if isinstance(value, str) else None


@dataclass(frozen=True)
class Tuplet:
    """A tuplet: `symbolic` notes played in the time of `reference` notes.

    A triplet of eighths is symbolic 3x512 in the time of reference 2x512.
    """

    symbolic_number: int
    symbolic_duration: int
    reference_number: int
    reference_duration: int

    last_entry: int = 0
    """Index in the frame, from 0, of the tuplet's last entry; 0 where the file does not say
    (2005, most of 2006): the end then follows from the written durations."""

    flags: int | None = None
    """The record's flag word; None where the source has none. See `bracket` and `shows_number`."""

    @property
    def bracket(self) -> str:
        """How the bracket is drawn: `yes`, `no`, `unbeamed` (only where no beam joins the notes)
        or `curve` (another shape, probably a slur). `unbeamed` too where the file does not say."""
        if self.flags is None:
            return "unbeamed"
        if self.flags & _BRACKET:
            return "unbeamed" if self.flags & _BRACKET_UNBEAMED else "yes"
        return "curve" if self.flags & _BRACKET_CURVE else "no"

    @property
    def shows_number(self) -> bool:
        return self.flags is None or bool(self.flags & _SHOW_NUMBER)

    @property
    def normal_number(self) -> Fraction:
        """How many notes of the symbolic duration the tuplet lasts: 2 for a triplet."""
        return self.ratio * self.symbolic_number

    @property
    def ratio(self) -> Fraction:
        """Multiply a written duration by this to get the sounded duration."""
        return Fraction(
            self.reference_number * self.reference_duration,
            self.symbolic_number * self.symbolic_duration,
        )

    @property
    def span(self) -> int:
        """Written EDU the tuplet covers, starting at the entry it is defined on."""
        return self.symbolic_number * self.symbolic_duration


@dataclass(frozen=True)
class EntryChain:
    """Entries in playing order, with their written durations.

    The seam that keeps this container-agnostic: both `.musx` and `.mus` can
    produce one, and everything below works on it alone.
    """

    order: Sequence[int]
    """Entry numbers, in the order they are played."""

    written_edu: Mapping[int, int]
    """Entry number -> written duration in EDU."""

    grace_notes: Set[int] = frozenset()
    """Entries that are grace notes.

    A grace note carries a written duration but sounds for no time, so it neither
    contributes to a measure's total nor consumes any of a tuplet's span. Treating
    one as ordinary makes its measure overflow -- the effect is not subtle: four
    grace notes push a 4/4 measure to 6144 EDU against a capacity of 4096.
    """


def _reference_duration(symbolic: int, count: int, reference: int) -> int:
    """`refDur`, but the tuplet's own value where the file has that value's dotted half.

    Files 5272 and 5280 store 3 eighths in the time of 2 *dotted sixteenths*: the bar is then too
    short, and MuseScore does not open it. NotePad 2012 writes a plain triplet there.
    """
    return symbolic if count > 1 and reference * 4 == symbolic * 3 else reference


def read_tuplet(record: Record) -> Tuplet:
    """Read a `tupletDef` record.

    Raises:
        CorruptScoreError: a required field is missing or not a positive integer.
    """

    def field(name: str) -> int:
        raw = _scalar(record, name)
        if raw is None:
            raise CorruptScoreError(f"tupletDef is missing {name!r}")
        try:
            value = int(raw)
        except ValueError as exc:
            raise CorruptScoreError(f"tupletDef {name}={raw!r} is not an integer") from exc
        if value <= 0:
            raise CorruptScoreError(f"tupletDef {name}={value} must be positive")
        return value

    return Tuplet(
        symbolic_number=field("symbolicNum"),
        symbolic_duration=field("symbolicDur"),
        reference_number=field("refNum"),
        reference_duration=_reference_duration(
            field("symbolicDur"), field("refNum"), field("refDur")
        ),
        last_entry=field_int(record.fields.get("lastEntry")) or 0,
        flags=field_int(record.fields.get("flags")),
    )


def tuplets_by_entry(document: EnigmaDocument) -> dict[int, tuple[Tuplet, ...]]:
    """Every tuplet, grouped by the entry that starts it.

    An entry can start more than one (nested tuplets), which is why the value is a
    tuple rather than a single tuplet.

    **Score records only.** A linked part can override a tuplet, and what it
    stores is only what it overrides: all 12 in the corpus are `shared="true"`
    and carry bracket-hook geometry and nothing else -- no ratio at all, because
    the score record already has it. Reading one as a definition raised on the
    missing `symbolicNum` and cost three documents. Reading one that *did* carry
    a ratio would be the worse failure: an entry's tuplets are a tuple, so the
    override would arrive as a second, nested tuplet and silently rescale the
    music. Every other pool reader in this package filters part variants the same
    way, and this one simply did not.
    """
    out: dict[int, list[Tuplet]] = {}
    for record in document.details.records:
        if record.tag != _TUPLET_TAG or "part" in record.attrs:
            continue
        raw = record.attrs.get("entnum")
        if raw is None:
            raise CorruptScoreError("tupletDef has no entnum")
        out.setdefault(int(raw), []).append(read_tuplet(record))
    return {entnum: tuple(items) for entnum, items in out.items()}


@dataclass
class PlacedTuplets:
    """Where every tuplet of a chain starts and stops, and which ones each entry is under."""

    covering: dict[int, tuple[Tuplet, ...]]
    """Entry -> the tuplets in force at it, outermost first. Entries under none are absent."""

    starts: dict[int, list[tuple[int, Tuplet]]]
    """Entry -> (level, tuplet) of the tuplets starting there; nested ones have their own levels."""

    stops: dict[int, list[int]]
    """Entry -> the levels that stop there."""

    unfilled: set[int] = field(default_factory=set)
    """Entries under a tuplet whose notes add up to more or less than the tuplet's own count."""


def _runs(chain: EntryChain, frames: Mapping[int, Hashable] | None) -> Iterator[list[int]]:
    """The chain's entries, one list per frame."""
    if frames is None:
        yield list(chain.order)
        return
    for _, run in groupby(chain.order, key=frames.get):
        yield list(run)


def _tuplet_end(run: list[int], start: int, tuplet: Tuplet, chain: EntryChain) -> int:
    """Position in the frame `run` of the last entry of a tuplet that starts at `start`."""
    if start < tuplet.last_entry < len(run):
        return tuplet.last_entry
    left = tuplet.span
    for at in range(start, len(run)):
        if run[at] not in chain.grace_notes:
            left -= chain.written_edu.get(run[at], 0)
            if left <= 0:
                return at
    return len(run) - 1


def place_tuplets(
    chain: EntryChain,
    tuplets: Mapping[int, Sequence[Tuplet]],
    frames: Mapping[int, Hashable] | None = None,
) -> PlacedTuplets:
    """Resolve each tuplet's extent within its frame; see `sounded_durations`."""
    placed = PlacedTuplets({}, {}, {})
    for run in _runs(chain, frames):
        active: list[tuple[Tuplet, int, int]] = []  # (tuplet, position of its last entry, level)
        for at, entnum in enumerate(run):
            if entnum not in chain.grace_notes:
                # Of two that start here the longer one is the outer, however they are stored.
                for tuplet in sorted(
                    tuplets.get(entnum, ()), key=lambda t: -_tuplet_end(run, at, t, chain)
                ):
                    level = min(set(range(1, len(active) + 2)) - {each[2] for each in active})
                    active.append((tuplet, _tuplet_end(run, at, tuplet, chain), level))
                    placed.starts.setdefault(entnum, []).append((level, tuplet))
                if active:
                    placed.covering[entnum] = tuple(each[0] for each in active)
            for _, end, level in reversed(active):
                if end <= at:
                    placed.stops.setdefault(entnum, []).append(level)
            active = [each for each in active if each[1] > at]
        _mark_unfilled(run, chain, placed)
    return placed


def _mark_unfilled(run: list[int], chain: EntryChain, placed: PlacedTuplets) -> None:
    """Note the entries of `run` under a tuplet that its notes do not fill exactly."""
    open_tuplets: dict[int, tuple[Tuplet, list[int], list[Fraction]]] = {}
    for entnum in run:
        for level, tuplet in placed.starts.get(entnum, ()):
            open_tuplets[level] = (tuplet, [], [])
        # Written time as each tuplet counts it: scaled by the tuplets nested inside it.
        length = Fraction(chain.written_edu.get(entnum, 0))
        for level in sorted(open_tuplets, reverse=True):
            tuplet, entries, lengths = open_tuplets[level]
            if entnum not in chain.grace_notes:
                entries.append(entnum)
                lengths.append(length)
                length *= tuplet.ratio
        for level in placed.stops.get(entnum, ()):
            tuplet, entries, lengths = open_tuplets.pop(level)
            if sum(lengths) != tuplet.span:
                placed.unfilled.update(entries)


def sounded_durations(
    chain: EntryChain,
    tuplets: Mapping[int, Sequence[Tuplet]],
    frames: Mapping[int, Hashable] | None = None,
) -> dict[int, Fraction]:
    """Sounded duration in EDU for every entry in `chain`.

    Zero for a grace note. Otherwise the written duration outside any tuplet, or
    inside one, the written duration times the tuplet's ratio; nested tuplets
    multiply, which is why the ratio is accumulated over all tuplets in force
    rather than only the innermost.

    A tuplet covers written time, not a number of entries, so its extent is found
    by accumulating written durations from its starting entry until its span is
    consumed. Counting entries instead would break on any tuplet whose notes are
    not all the same length.

    **A tuplet ends where its frame ends.** With `frames` (entry number -> the frame's key,
    such as (staff, measure, layer)) a tuplet whose span is not used up when the next entry
    belongs to another frame is dropped. A `.mus` file's entry links run from one frame's
    last entry into the next frame's first, and a measure's last tuplet can be shorter than
    its span (two eighths of a 3:2 triplet before the barline): without this the leftover
    scaled the first rest of the next measure, which NotePad leaves unscaled (DECISIONS
    2026-12-26, "tuplets stop at the frame").
    """
    covering = place_tuplets(chain, tuplets, frames).covering
    out: dict[int, Fraction] = {}
    for entnum in chain.order:
        written = chain.written_edu.get(entnum)
        if written is None:
            raise CorruptScoreError(f"entry {entnum} has no written duration")
        if entnum in chain.grace_notes:
            out[entnum] = Fraction(0)
            continue
        ratio = Fraction(1)
        for tuplet in covering.get(entnum, ()):
            ratio *= tuplet.ratio
        out[entnum] = written * ratio
    return out


def entry_chain(document: EnigmaDocument) -> EntryChain:
    """Build an `EntryChain` from a `.musx` document.

    The `.musx` adapter for the seam above. Entries form doubly-linked chains via
    their `prev`/`next` attributes -- one chain per frame -- so order is recovered
    by starting at each head (`prev == 0`, and no other entry's `next`) and following `next`.
    A `.mus` entry can have lost its `prev` while its neighbour still leads to it; taken as a
    head it would come before the entries in front of it.
    Only links inside a frame count for that: the `next` of a frame's last entry can be a
    left-over that points at the head of an unrelated chain.

    Chain order is used rather than document order because a tuplet's extent is
    measured in played time; reading records in file order would silently
    mis-assign spans wherever the two differ.
    """
    following: dict[int, int] = {}
    written: dict[int, int] = {}
    grace: set[int] = set()
    heads: list[int] = []
    for record in document.entries.records:
        entnum = int(record.attrs["entnum"])
        if "graceNote" in record.fields:
            grace.add(entnum)
        raw_duration = _scalar(record, "dura")
        if raw_duration is None:
            raise CorruptScoreError(f"entry {entnum} has no dura")
        written[entnum] = int(raw_duration)
        following[entnum] = int(record.attrs.get("next", 0) or 0)
        if not int(record.attrs.get("prev", 0) or 0):
            heads.append(entnum)
    ends = {field_int(r.fields.get("endEntry")) for r in document.others.of_tag("frameSpec")}
    led_to = {after for entnum, after in following.items() if entnum not in ends}
    heads = [head for head in heads if head not in led_to]

    order: list[int] = []
    seen: set[int] = set()
    for head in heads:
        entnum = head
        while entnum and entnum in written and entnum not in seen:
            seen.add(entnum)
            order.append(entnum)
            entnum = following.get(entnum, 0)
    # Any entry not reachable from a head still needs a duration reported; a
    # broken link must not silently drop notes.
    order.extend(entnum for entnum in written if entnum not in seen)
    return EntryChain(order=order, written_edu=written, grace_notes=frozenset(grace))
