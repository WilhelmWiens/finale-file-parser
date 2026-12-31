"""Time signatures.

Enigma does not store a numerator and denominator. It stores how many divisions a
measure has (`beats`) and how long each division is in EDU (`divbeat`), which is
how it represents compound meters naturally: 6/8 is two dotted-quarter divisions,
not six eighths. `TimeSignature` keeps that representation and derives the
conventional pair on request.

Every `measSpec` in the corpus carries both fields (2,622 of 2,622), so unlike the
key signature there is no inheritance to apply.

A measure may also carry a *display* time signature -- what is printed, as opposed
to what the measure actually holds. It is only meaningful when `useDisplayTimesig`
is set; see `display_time_signature`.
"""

from __future__ import annotations

from dataclasses import dataclass

from finale_file_parser.enigma.document import EnigmaDocument, Record
from finale_file_parser.enigma.models import CorruptScoreError

__all__ = [
    "PrintedTime",
    "TimeSignature",
    "display_time_signature",
    "printed_time_signatures",
    "read_time_signature",
    "time_signatures",
]

_WHOLE_EDU = 4096
_MEASURE_SPEC = "measSpec"
_DOTTED_FACTOR = 3
"""A dotted division is three of the next-smaller undotted unit."""


@dataclass(frozen=True)
class TimeSignature:
    """How a measure divides its time.

    `beats` divisions of `division_edu` each. 4/4 is 4 x 1024; 6/8 is 2 x 1536,
    because a dotted quarter is 1536 EDU.
    """

    beats: int
    division_edu: int
    groups: tuple[tuple[int, int], ...] = ()
    """A composite signature's groups as (count, unit EDU), 3/4 + 4/4 as ((3, 1024), (4, 1024)).

    `beats` and `division_edu` then hold their sum in the greatest common unit; empty for an
    ordinary signature.
    """

    @property
    def total_edu(self) -> int:
        """Written EDU the measure holds."""
        return self.beats * self.division_edu

    @property
    def is_compound(self) -> bool:
        """Does each division subdivide into three rather than two?"""
        return self.division_edu % _DOTTED_FACTOR == 0 and _is_power_of_two(
            self.division_edu // _DOTTED_FACTOR
        )

    @property
    def numerator(self) -> int:
        """Conventional numerator: 6 for 6/8, not 2."""
        return self.beats * _DOTTED_FACTOR if self.is_compound else self.beats

    @property
    def denominator(self) -> int:
        """Conventional denominator: 8 for 6/8."""
        unit = self.division_edu // _DOTTED_FACTOR if self.is_compound else self.division_edu
        if not self.is_notatable:
            raise CorruptScoreError(
                f"division of {self.division_edu} EDU is not a notatable note value"
            )
        return _WHOLE_EDU // unit

    @property
    def is_notatable(self) -> bool:
        """Does the division have a conventional denominator?"""
        unit = self.division_edu // _DOTTED_FACTOR if self.is_compound else self.division_edu
        return _is_power_of_two(unit) and unit <= _WHOLE_EDU

    def __str__(self) -> str:
        return f"{self.numerator}/{self.denominator}"


@dataclass(frozen=True)
class PrintedTime:
    """The time signature as printed at a measure."""

    signature: TimeSignature
    symbol: str | None = None
    """`common` or `cut` where 4/4 or 2/2 is abbreviated, else None."""

    hidden: bool = False
    """The measure does not print its signature even where it differs from the one before."""


def _is_power_of_two(value: int) -> bool:
    return value > 0 and value & (value - 1) == 0


def _positive_int(record: Record, name: str) -> int:
    raw = record.fields.get(name)
    if not isinstance(raw, str):
        raise CorruptScoreError(f"measSpec is missing {name!r}")
    try:
        value = int(raw)
    except ValueError as exc:
        raise CorruptScoreError(f"measSpec {name}={raw!r} is not an integer") from exc
    if value <= 0:
        raise CorruptScoreError(f"measSpec {name}={value} must be positive")
    return value


def read_time_signature(record: Record) -> TimeSignature:
    """The time signature a `measSpec` actually holds.

    Raises:
        CorruptScoreError: `beats` or `divbeat` is missing or not a positive
            integer.
    """
    return TimeSignature(
        beats=_positive_int(record, "beats"),
        division_edu=_positive_int(record, "divbeat"),
        groups=_composite_groups(record),
    )


def _composite_groups(record: Record, name: str = "compositeGroups") -> tuple[tuple[int, int], ...]:
    """`compositeGroups` (`3:1024+4:1024`) as pairs; empty when absent or not well formed."""
    raw = record.fields.get(name)
    if not isinstance(raw, str):
        return ()
    groups = []
    for group in raw.split("+"):
        count, _, unit = group.partition(":")
        if not (count.isdigit() and unit.isdigit()) or not int(count) or not int(unit):
            return ()
        groups.append((int(count), int(unit)))
    return tuple(groups)


def display_time_signature(record: Record) -> TimeSignature | None:
    """The time signature *printed* on this measure, if it differs.

    Returns None unless the measure sets `useDisplayTimesig`. The `dispBeats` and
    `dispDivbeat` fields are present on every measure but hold a default when the
    flag is clear -- reading them unconditionally reports a display signature for
    1,937 of 2,622 corpus measures that do not have one, usually claiming 4/4 over
    a measure that is really 3/4.

    Raises:
        CorruptScoreError: the flag is set but the display fields are unusable.
    """
    if "useDisplayTimesig" not in record.fields:
        return None
    return TimeSignature(
        beats=_positive_int(record, "dispBeats"),
        division_edu=_positive_int(record, "dispDivbeat"),
        groups=_composite_groups(record, "dispCompositeGroups"),
    )


_SYMBOLS = {(4, 1024): ("common", "abbrvCommonTime"), (2, 2048): ("cut", "abbrvCutTime")}
"""(beats, division) -> MusicXML symbol and the document option that asks for it."""


def printed_time_signatures(document: EnigmaDocument) -> dict[int, PrintedTime]:
    """What each measure prints as its time signature, keyed by measure number.

    A measure's own displayed signature says itself whether it is abbreviated (`abbrvTime`); for
    any other the document's options decide.
    """
    options = document.options.get("timeSignatureOptions")
    out: dict[int, PrintedTime] = {}
    for record in document.others.of_tag(_MEASURE_SPEC):
        if "part" in record.attrs or "cmper" not in record.attrs:
            continue
        shown = display_time_signature(record)
        signature = shown or read_time_signature(record)
        symbol, option = _SYMBOLS.get((signature.beats, signature.division_edu), (None, ""))
        if shown is not None:
            abbreviated = "abbrvTime" in record.fields
        else:
            abbreviated = options is not None and option in options.fields
        out[int(record.attrs["cmper"])] = PrintedTime(
            signature=signature,
            symbol=symbol if abbreviated and not signature.groups else None,
            hidden="hideTime" in record.fields,
        )
    return out


def time_signatures(document: EnigmaDocument) -> dict[int, TimeSignature]:
    """Every measure's time signature, keyed by measure number.

    Score records only; a linked-part `measSpec` would overwrite the score's.
    """
    out: dict[int, TimeSignature] = {}
    for record in document.others.of_tag(_MEASURE_SPEC):
        if "part" in record.attrs:
            continue
        raw = record.attrs.get("cmper")
        if raw is None:
            raise CorruptScoreError("measSpec has no cmper")
        out[int(raw)] = read_time_signature(record)
    return out
