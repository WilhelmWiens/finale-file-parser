"""Resolve a document's repeat structure: forward and backward repeats, and endings.

Repeats live in two places at once, and both are needed.

The **barlines** are flags on `measSpec`: `forRepBar` means a forward repeat at
this measure's left barline, `bacRepBar` a backward repeat at its right. Nothing
else is stored about them there -- a forward repeat is only ever a barline.

The **endings** need three records to reconstruct one bracket:

    repeatEndingStart(measure)  -- the bracket opens here
    repeatPassList(measure)     -- which passes it is taken on ("1.", "1., 2.")
    measSpec.barEnding          -- flagged on the bracket's first and last measure

That last one is the part worth stating plainly, because the obvious reading of
it is wrong. `barEnding` is **not** set on every measure a bracket covers: in a
four-measure first ending the corpus flags the first measure and the fourth, and
leaves the two in between clear. So a bracket's extent is *the last flagged
measure at or after its start, and before the next bracket starts* -- not a run
of consecutive flags. Reading it as a run stretches a bracket over the ending
that follows it.

That rule was checked against the two independent things that ought to agree
with it: the measure carrying the backward repeat (71 brackets, no
disagreement), and `nextEnd` where a `repeatEndingStart` supplies one. The
remaining 67 brackets are single measures with no backward repeat -- a final
"2." ending, which closes with no hook.

Not read, and deliberately: `repeatBack.target`, `trigger`, `action`, and the
`textRepeatAssign` family (D.C., D.S., Fine, To Coda). Those describe *jumps*
rather than repeat barlines, and MusicXML expresses them differently; they are
the next slice, not this one. See `docs/ARCHITECTURE.md`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.ir import Ending

__all__ = ["MeasureRepeats", "Repeats", "repeats_for"]

_ENDING_START = "repeatEndingStart"
_PASS_LIST = "repeatPassList"
_BACK = "repeatBack"
_MEASURE = "measSpec"

DEFAULT_PASSES = 2
"""How many times a repeated section is played when `actuate` says nothing.

Finale calls it "Total Passes" and writes nothing for the default, which is also
MusicXML's default for a backward repeat -- so a `times` attribute is emitted
only where the document disagrees with it.
"""


@dataclass(frozen=True)
class MeasureRepeats:
    """Everything attached to one measure's barlines."""

    forward: bool = False
    """A forward repeat at the left barline."""

    backward: bool = False
    """A backward repeat at the right barline."""

    passes: int = DEFAULT_PASSES
    """Total times the repeated section is played. Only meaningful with
    `backward`."""

    endings: tuple[Ending, ...] = ()
    """Ending brackets opening or closing here. A single-measure ending both
    opens and closes on its own measure, so this can hold two."""

    ending_staves: frozenset[int] | None = None
    """The staves an ending opening here is printed on; None for every staff."""

    def endings_on(self, staff: int, *, hidden: bool = False) -> tuple[Ending, ...]:
        """`endings` as `staff` shows them; `hidden` where the staff itself hides repeats."""
        if hidden or (self.ending_staves is not None and staff not in self.ending_staves):
            return tuple(
                replace(ending, hidden=True) if ending.type == "start" else ending
                for ending in self.endings
            )
        return self.endings


@dataclass(frozen=True)
class Repeats:
    """A document's repeat structure, by measure number."""

    by_measure: dict[int, MeasureRepeats]

    def get(self, measure: int) -> MeasureRepeats:
        return self.by_measure.get(measure, _NOTHING)


_NOTHING = MeasureRepeats()


def repeats_for(document: EnigmaDocument) -> Repeats:
    """Resolve every repeat barline and ending bracket in `document`."""
    flags = _measure_flags(document)
    passes = _backward_passes(document)
    out: dict[int, list[Ending]] = {}
    details = {
        measure: record
        for record in document.others.of_tag(_ENDING_START)
        if "part" not in record.attrs
        and (measure := field_int(record.attrs.get("cmper"))) is not None
    }
    shown: dict[int, frozenset[int]] = {}
    endings = _numbered(_endings(document, flags), details, flags, passes)
    for start, stop, numbers in endings:
        fields = details[start].fields
        text = _text(details[start])
        out.setdefault(start, []).append(Ending(numbers=numbers, type="start", text=text))
        if "staves" in fields:
            shown[start] = frozenset(int(staff) for staff in str(fields["staves"]).split())
        # A bracket closes with a downward hook only where the music actually
        # repeats there; the last ending of a set just stops being drawn, which
        # MusicXML spells "discontinue".
        hooked = flags.get(stop, _NO_FLAGS).backward or fields.get("closed") == "1"
        closing = "stop" if hooked else "discontinue"
        out.setdefault(stop, []).append(Ending(numbers=numbers, type=closing))

    measures = set(out) | {m for m, f in flags.items() if f.forward or f.backward}
    return Repeats(
        by_measure={
            measure: MeasureRepeats(
                forward=flags.get(measure, _NO_FLAGS).forward,
                backward=flags.get(measure, _NO_FLAGS).backward,
                passes=_total_passes(measure, endings, flags, passes),
                endings=tuple(out.get(measure, ())),
                ending_staves=shown.get(measure),
            )
            for measure in sorted(measures)
        }
    )


_Bracket = tuple[int, int, tuple[int, ...]]
"""First measure, last measure and pass numbers of an ending."""


def _text(record: Record) -> str | None:
    return str(record.fields["text"]) if "text" in record.fields else None


def _numbered(
    brackets: list[_Bracket],
    details: dict[int, Record],
    flags: dict[int, _Flags],
    counts: dict[int, int],
) -> list[_Bracket]:
    """The brackets with the passes they stand for.

    The printed text says it before the pass list, which was often not filled in, or wrongly:
    `1.+2.` with the list 3, and `3.` with the list 1 behind it. A list that has the printed
    numbers and more stays. Where the text has no number and the list is unset, a bracket that
    goes on right behind another continues it, and the first one behind a repeat that is taken on
    pass 1 is the pass after: the last, where the repeat has no bracket. MuseScore 4.7.5 would
    never play that ending with the 1 it has in the file.
    """
    out: list[_Bracket] = []
    for start, stop, stored in brackets:
        text = _text(details[start]) or ""
        printed = _printed_passes(text)
        numbers = stored if set(printed) < set(stored) else printed or stored
        if numbers == (1,) and not printed:
            _, end, before = out[-1] if out else (0, 0, ())
            begin = _section(flags, start - 1)
            if end < begin and _repeats(flags, begin, start - 1) == [start - 1]:
                numbers = (counts.get(start - 1, DEFAULT_PASSES),)
            elif 1 in before and _repeats(flags, end, start - 1) == [start - 1]:
                numbers = (max(before) + 1,)
            elif before and end == start - 1 and not text.strip() and not _repeats(flags, end, end):
                numbers = before
            elif (
                before
                and begin <= end
                and _repeats(flags, begin, end)
                and not _repeats(flags, start - 1, stop)
            ):  # Reached by playing on, a coda for instance: with the pass the repeat ended on.
                numbers = (max(before),)
        out.append((start, stop, numbers))
    return out


def _section(flags: dict[int, _Flags], measure: int) -> int:
    """The measure a backward repeat of `measure` jumps to."""
    return next((m for m in range(measure, 0, -1) if flags.get(m, _NO_FLAGS).forward), 1)


def _repeats(flags: dict[int, _Flags], first: int, last: int) -> list[int]:
    """The measures from `first` to `last` with a backward repeat."""
    return [m for m in range(first, last + 1) if flags.get(m, _NO_FLAGS).backward]


def _total_passes(
    measure: int, brackets: list[_Bracket], flags: dict[int, _Flags], stored: dict[int, int]
) -> int:
    """How often the music before the backward repeat of `measure` is played.

    The next ending says which pass it is for, so the repeats before it jump back one time less;
    other repeats of the same section did some of that already. Without an ending behind it, one
    for several passes jumps back after each of them, and there is one pass more. Finale's own
    number agrees where it was filled in (`1,2` has 3, `1,2,3` has 4), and is 2 where nobody did.
    It is needed: MuseScore 4.7.5 counts by this number alone, and without it stops before the
    third ending.
    """
    if not flags.get(measure, _NO_FLAGS).backward:
        return DEFAULT_PASSES
    count = stored.get(measure, DEFAULT_PASSES)
    behind = next((b for b in brackets if b[0] > measure), None)
    if behind is not None and behind[2] and min(behind[2]) > 1:
        between = range(measure + 1, behind[0])
        if not any(
            flags.get(m, _NO_FLAGS).backward or flags.get(m, _NO_FLAGS).forward for m in between
        ):
            earlier = len(_repeats(flags, _section(flags, measure), measure - 1))
            return max(DEFAULT_PASSES, min(behind[2]) - earlier)
    inside = next((b for b in brackets if b[0] <= measure <= b[1]), None)
    if inside is None or count > DEFAULT_PASSES:
        return count
    start, stop, numbers = inside
    if len(_repeats(flags, start, stop)) > 1 or len(set(numbers)) < 2:  # noqa: PLR2004
        return DEFAULT_PASSES
    return len(set(numbers)) + 1


@dataclass(frozen=True)
class _Flags:
    forward: bool = False
    backward: bool = False
    ending: bool = False


_NO_FLAGS = _Flags()


def _measure_flags(document: EnigmaDocument) -> dict[int, _Flags]:
    """The three `measSpec` barline flags, per measure.

    Score records only. A part can override a barline, and honouring that here
    would give the score a repeat it does not have.
    """
    out: dict[int, _Flags] = {}
    for record in document.others.of_tag(_MEASURE):
        if "part" in record.attrs:
            continue
        measure = field_int(record.attrs.get("cmper"))
        if measure is None:
            continue
        out[measure] = _Flags(
            forward="forRepBar" in record.fields,
            backward="bacRepBar" in record.fields,
            ending="barEnding" in record.fields,
        )
    return out


def _backward_passes(document: EnigmaDocument) -> dict[int, int]:
    """`repeatBack.actuate` -- how many times through -- by measure."""
    out: dict[int, int] = {}
    for record in document.others.of_tag(_BACK):
        if "part" in record.attrs:
            continue
        measure = field_int(record.attrs.get("cmper"))
        actuate = field_int(record.fields.get("actuate"))
        if measure is None:
            continue
        # Finale counts the passes that jump back or up to which it does; one pass is "play twice".
        out[measure] = max(actuate or 0, DEFAULT_PASSES)
    return out


def _endings(
    document: EnigmaDocument, flags: dict[int, _Flags]
) -> list[tuple[int, int, tuple[int, ...]]]:
    """(first measure, last measure, pass numbers) for each ending bracket."""
    starts = sorted(_ending_starts(document))
    targets = {
        field_int(record.attrs.get("cmper")): field_int(record.fields.get("jumpTo"))
        for record in document.others.of_tag(_ENDING_START)
        if "part" not in record.attrs
    }
    passes = _pass_lists(document)
    flagged = sorted(m for m, f in flags.items() if f.ending)
    last = max(flags, default=0)

    out: list[tuple[int, int, tuple[int, ...]]] = []
    for index, start in enumerate(starts):
        limit = starts[index + 1] - 1 if index + 1 < len(starts) else last
        stop = max((m for m in flagged if start <= m <= limit), default=start)
        if not flags.get(stop, _NO_FLAGS).backward:
            stop = _repeat_closing(flags, targets.get(start), stop, limit) or stop
        out.append((start, stop, passes.get(start, ())))
    return out


def _repeat_closing(
    flags: dict[int, _Flags], target: int | None, stop: int, limit: int
) -> int | None:
    """The backward repeat that closes a bracket whose last measure is not flagged.

    Some brackets flag their first measure only and end where they jump from: the ending's
    `target` is the measure right behind the repeat (16 of the 17 brackets NotePad 2012 closes at
    such a repeat, and none of the 121 it closes at the last flagged measure).
    """
    if target is None or not stop < target - 1 <= limit:
        return None
    return target - 1 if flags.get(target - 1, _NO_FLAGS).backward else None


def _ending_starts(document: EnigmaDocument) -> set[int]:
    return {
        measure
        for record in document.others.of_tag(_ENDING_START)
        if "part" not in record.attrs
        and (measure := field_int(record.attrs.get("cmper"))) is not None
    }


def _pass_lists(document: EnigmaDocument) -> dict[int, tuple[int, ...]]:
    """Which passes each bracket is taken on: `1.` is (1,), `1., 2.` is (1, 2)."""
    out: dict[int, tuple[int, ...]] = {}
    for record in document.others.of_tag(_PASS_LIST):
        if "part" in record.attrs:
            continue
        measure = field_int(record.attrs.get("cmper"))
        if measure is None:
            continue
        numbers = tuple(
            number for raw in _acts(record) if (number := field_int(raw)) is not None and number > 0
        )
        if numbers:
            out[measure] = numbers
    return out


_UNSET_PASSES = ((), (1,))
"""A pass list nobody filled in: none, or the 1 that Finale puts into every new ending."""

_PASS_TEXT = re.compile(r"\d{1,2}\.?(\s*([,;.+&/]|-|\s)\s*\d{1,2}\.?)*[\s:)]*")


def _printed_passes(text: str) -> tuple[int, ...]:
    """The passes a bracket's text names: `2.` is (2,), `1.+2.` is (1, 2), `1.-3.` is (1, 2, 3).

    Only a text of nothing but numbers counts (`2. (3. verse)` does not), in rising order.
    """
    if not _PASS_TEXT.fullmatch(text.strip()):
        return ()
    numbers = [int(number) for number in re.findall(r"\d+", text)]
    if numbers != sorted(set(numbers)) or not numbers[0]:
        return ()
    if len(numbers) == 2 and "-" in text:  # noqa: PLR2004
        return tuple(range(numbers[0], numbers[1] + 1))
    return tuple(numbers)


def _acts(record: Record) -> tuple[str, ...]:
    """`act` repeats within one `repeatPassList` -- an ending taken on both the
    first and second pass writes it twice -- so the field can be a tuple."""
    value = record.fields.get("act")
    if isinstance(value, tuple):
        return tuple(str(item) for item in value)
    return () if value is None else (str(value),)
