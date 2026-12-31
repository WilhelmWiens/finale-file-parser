"""Tempo changes (`AC`), on synthetic records; the figures are those of the exemplars."""

from __future__ import annotations

from fractions import Fraction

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
from finale_file_parser.enigma.tempo import bpm_from_ratio, tempos_by_measure

EMPTY: tuple[Record, ...] = ()


def document(rows: tuple[tuple[int, int, int, int, int], ...]) -> EnigmaDocument:
    """Rows are (measure, edu, ratio, unit, flags)."""
    others = tuple(
        Record(
            tag="tempoChange",
            attrs={"cmper": str(m), "inci": str(i)},
            text="",
            fields={"edu": str(e), "ratio": str(r), "unit": str(u), "flags": str(f)},
        )
        for i, (m, e, r, u, f) in enumerate(rows)
    )
    return EnigmaDocument(
        version="test",
        header=Pool(records=EMPTY),
        mappings=Pool(records=EMPTY),
        options=OptionsPool(records=EMPTY),
        others=OthersPool(records=others),
        details=DetailsPool(records=EMPTY),
        entries=EntriesPool(records=EMPTY),
        texts=TextsPool(records=EMPTY),
    )


def test_the_ratio_is_fixed_point_edu_per_millisecond() -> None:
    assert round(bpm_from_ratio(67108, 1000), 1) == 60.0
    assert round(bpm_from_ratio(89456, 1000), 1) == 80.0


def test_absolute_changes_are_read_and_repeats_dropped() -> None:
    doc = document(((1, 0, 67108, 1000, 0), (3, 0, 67108, 1000, 0), (4, 1024, 89456, 1000, 0)))
    tempos = tempos_by_measure(doc)
    assert sorted(tempos) == [1, 4]
    assert (tempos[4][0].offset, tempos[4][0].bpm) == (Fraction(1, 4), 80.0)


def test_a_relative_change_is_not_a_tempo() -> None:
    assert tempos_by_measure(document(((4, 0, 750, 1000, 1),))) == {}


def test_unknown_flag_bits_are_skipped() -> None:
    assert tempos_by_measure(document(((1, 0, 67108, 1000, 0x10),))) == {}
