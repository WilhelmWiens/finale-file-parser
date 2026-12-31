"""Tests for time signatures."""

from __future__ import annotations

import pytest

from finale_file_parser.enigma.document import (
    DetailsPool,
    EnigmaDocument,
    EntriesPool,
    OptionsPool,
    OthersPool,
    Pool,
    Record,
    TextsPool,
)
from finale_file_parser.enigma.models import CorruptScoreError
from finale_file_parser.enigma.numbering import measure_labels
from finale_file_parser.enigma.timesig import (
    PrintedTime,
    TimeSignature,
    display_time_signature,
    printed_time_signatures,
    read_time_signature,
)
from finale_file_parser.enigma.to_ir import _printed_time

QUARTER, EIGHTH, HALF = 1024, 512, 2048
DOTTED_QUARTER = 1536


def _spec(**fields: str) -> Record:
    return Record(tag="measSpec", attrs={"cmper": "1"}, text="", fields=fields)


@pytest.mark.parametrize(
    ("beats", "division", "expected"),
    [
        (4, QUARTER, "4/4"),
        (3, QUARTER, "3/4"),
        (2, HALF, "2/2"),
        (1, EIGHTH, "1/8"),
        (2, DOTTED_QUARTER, "6/8"),
        (3, DOTTED_QUARTER, "9/8"),
        (1, DOTTED_QUARTER, "3/8"),
    ],
)
def test_conventional_notation(beats: int, division: int, expected: str) -> None:
    """Enigma stores divisions, not a numerator over a denominator.

    Compound meters are the reason: 6/8 is stored as two dotted-quarter divisions,
    so reporting `beats` as the numerator would call it 2/8.
    """
    assert str(TimeSignature(beats=beats, division_edu=division)) == expected


@pytest.mark.parametrize(
    ("division", "compound"),
    [(QUARTER, False), (HALF, False), (EIGHTH, False), (DOTTED_QUARTER, True), (3072, True)],
)
def test_compound_detection(division: int, compound: bool) -> None:
    assert TimeSignature(beats=2, division_edu=division).is_compound is compound


def test_total_edu() -> None:
    assert TimeSignature(beats=4, division_edu=QUARTER).total_edu == 4096
    assert TimeSignature(beats=2, division_edu=DOTTED_QUARTER).total_edu == 3072


def test_reads_a_measure_spec() -> None:
    signature = read_time_signature(_spec(beats="6", divbeat="512"))
    assert signature == TimeSignature(beats=6, division_edu=512)


@pytest.mark.parametrize(
    "fields",
    [
        {"divbeat": "1024"},
        {"beats": "4"},
        {"beats": "0", "divbeat": "1024"},
        {"beats": "4", "divbeat": "-1"},
        {"beats": "x", "divbeat": "1024"},
    ],
)
def test_malformed_measure_spec_raises(fields: dict[str, str]) -> None:
    with pytest.raises(CorruptScoreError):
        read_time_signature(_spec(**fields))


def test_undividable_division_raises() -> None:
    """A division that is not a notatable note value has no denominator."""
    with pytest.raises(CorruptScoreError, match="notatable"):
        _ = TimeSignature(beats=1, division_edu=1000).denominator


def test_display_signature_is_none_without_the_flag() -> None:
    """`dispBeats`/`dispDivbeat` are present on every measure but hold a default.

    Reading them unconditionally reports a display signature for 1,937 of 2,622
    corpus measures that do not have one -- usually claiming 4/4 over a 3/4 bar.
    """
    spec = _spec(beats="3", divbeat="1024", dispBeats="4", dispDivbeat="1024")
    assert display_time_signature(spec) is None


def test_display_signature_is_read_when_flagged() -> None:
    spec = _spec(beats="3", divbeat="1024", dispBeats="4", dispDivbeat="1024", useDisplayTimesig="")
    assert display_time_signature(spec) == TimeSignature(beats=4, division_edu=1024)


def test_a_composite_signature_keeps_its_groups() -> None:
    spec = Record(
        tag="measSpec",
        attrs={"cmper": "1"},
        text="",
        fields={"beats": "7", "divbeat": "1024", "compositeGroups": "3:1024+4:1024"},
    )
    assert read_time_signature(spec).groups == ((3, 1024), (4, 1024))


@pytest.mark.parametrize("raw", ["3:1024+x", "3:0", "", "3"])
def test_a_malformed_composite_group_list_is_ignored(raw: str) -> None:
    spec = Record(
        tag="measSpec",
        attrs={"cmper": "1"},
        text="",
        fields={"beats": "7", "divbeat": "1024", "compositeGroups": raw},
    )
    assert read_time_signature(spec).groups == ()


def test_printed_groups_need_an_undotted_unit() -> None:
    from finale_file_parser.enigma.to_ir import _printed_groups

    assert _printed_groups(TimeSignature(5, 512, groups=((2, 1024), (1, 512)))) == ((2, 4), (1, 8))
    assert _printed_groups(TimeSignature(4, 512, groups=((1, 1536), (1, 512)))) == ()
    assert _printed_groups(TimeSignature(4, 1024)) == ()


def _document(*specs: Record, options: tuple[Record, ...] = ()) -> EnigmaDocument:
    empty: tuple[Record, ...] = ()
    return EnigmaDocument(
        version="test",
        header=Pool(records=empty),
        mappings=Pool(records=empty),
        options=OptionsPool(records=options),
        others=OthersPool(records=specs),
        details=DetailsPool(records=empty),
        entries=EntriesPool(records=empty),
        texts=TextsPool(records=empty),
    )


def test_a_pickup_prints_its_displayed_signature() -> None:
    spec = _spec(beats="1", divbeat="1024", dispBeats="4", dispDivbeat="1024", useDisplayTimesig="")
    printed = printed_time_signatures(_document(spec))[1]
    assert (printed.signature.beats, printed.symbol, printed.hidden) == (4, None, False)


def test_the_options_decide_the_abbreviated_sign_of_a_stored_signature() -> None:
    common = Record(tag="timeSignatureOptions", attrs={}, text="", fields={"abbrvCommonTime": ""})
    four = _spec(beats="4", divbeat="1024")
    cut = Record("measSpec", {"cmper": "2"}, "", {"beats": "2", "divbeat": "2048"})
    printed = printed_time_signatures(_document(four, cut, options=(common,)))
    assert (printed[1].symbol, printed[2].symbol) == ("common", None)


def test_a_displayed_signature_says_itself_whether_it_is_abbreviated() -> None:
    common = Record(tag="timeSignatureOptions", attrs={}, text="", fields={"abbrvCommonTime": ""})
    shown = {"beats": "1", "divbeat": "1024", "dispBeats": "4", "dispDivbeat": "1024"}
    plain = _spec(**shown, useDisplayTimesig="")
    abbreviated = _spec(**shown, useDisplayTimesig="", abbrvTime="")
    assert printed_time_signatures(_document(plain, options=(common,)))[1].symbol is None
    assert printed_time_signatures(_document(abbreviated))[1].symbol == "common"


def test_a_signature_prints_where_the_one_before_differs_even_unprinted() -> None:
    """4/4, a hidden 3/4, 4/4 again: the last is printed, the 3/4 is not."""
    four = PrintedTime(TimeSignature(4, 1024), "common")
    three = PrintedTime(TimeSignature(3, 1024), hidden=True)
    assert _printed_time(three, four, hidden=False) is None
    again = _printed_time(four, three, hidden=False)
    assert again is not None and (again.beats, again.symbol) == (4, "common")
    assert _printed_time(four, four, hidden=False) is None
    kept = _printed_time(four, None, hidden=True)
    assert kept is not None and kept.hidden


def _region(first: int, end: int, number: int) -> Record:
    fields = {"first": str(first), "end": str(end), "number": str(number)}
    return Record(tag="measureNumbers", attrs={"cmper": str(first)}, text="", fields=fields)


def test_measures_outside_the_numbering_regions_are_not_counted() -> None:
    document = _document(_region(2, 4, 1), _region(5, 999, 3))
    assert measure_labels(document, [1, 2, 3, 4, 5]) == {
        1: ("0", False),
        2: ("1", True),
        3: ("2", True),
        4: ("X1", False),
        5: ("3", True),
    }


def test_a_repeated_measure_number_is_not_written_twice() -> None:
    document = _document(_region(1, 3, 1), _region(3, 999, 2))
    labels = measure_labels(document, [1, 2, 3, 4])
    assert [labels[m][0] for m in (1, 2, 3, 4)] == ["1", "2", "X1", "3"]


def test_no_region_leaves_the_numbers_to_the_exporter() -> None:
    assert measure_labels(_document(), [1, 2]) == {}
