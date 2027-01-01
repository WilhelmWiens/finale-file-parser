"""Staff styles (`SY`, `Sy`): blank notation and the transposition of a whole staff."""

from __future__ import annotations

import struct
from collections.abc import Sequence

import pytest

from finale_file_parser.enigma.mus_payload import ByteOrder
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows
from finale_file_parser.enigma.staff_styles import blank_layer_records, with_styled_staves

TO_THE_END = (0xFFFF, 0x7FFF)
NOTATION, TRANSPOSITION = (0, 0x1000), (0x0100, 3)


def _rows(
    uses: Sequence[tuple[int, ...]],
    *,
    look: int = 0x6706,
    mask: tuple[int, int] = NOTATION,
    words: int = 48,
    order: ByteOrder = "little",
) -> MusRows:
    """A staff 1 of four measures; `uses` are the words of `Sy` from the first measure on."""

    def pack(*values: int) -> bytes:
        return struct.pack(f"{'<' if order == 'little' else '>'}{len(values)}H", *values)

    style = [0] * words
    style[2], style[10] = look, 0x8042
    style[6] = 0x0300 if order == "little" else 0x0003
    at = 18 if words == 48 else 36
    style[at : at + 2] = mask
    others = {
        ("IS", 1): MusRowRecord("IS", 1, payload=pack(*[0] * 18)),
        ("SY", 7): MusRowRecord("SY", 7, payload=pack(*style)),
        ("Sy", 1): MusRowRecord("Sy", 1, payload=b"".join(pack(7, *[0] * 5, *u) for u in uses)),
    }
    others |= {("MS", n): MusRowRecord("MS", n, payload=pack(*[0] * 6)) for n in range(1, 5)}
    return MusRows(others, {}, order)


def _blank(rows: MusRows) -> dict[str, object]:
    return {r.attrs["cmper2"]: r.fields["layers"] for r in blank_layer_records(rows)}


@pytest.mark.parametrize("order", ["little", "big"])
@pytest.mark.parametrize("words", [48, 66])
def test_a_blank_style_names_its_layer_in_each_of_its_measures(
    order: ByteOrder, words: int
) -> None:
    rows = _rows([(2, 0, 0, 3, *TO_THE_END)], words=words, order=order)
    assert _blank(rows) == {"2": "1", "3": "1"}


@pytest.mark.parametrize(
    ("look", "layers"),
    [
        (0x6716, "2"),
        (0x6705, "1"),
        (0x6736, "4"),
        (0x6006, "1 2 3 4"),
        (0x6701, None),  # slashes
        (0x6704, None),  # repeat of two measures
    ],
)
def test_the_look_says_which_layers(look: int, layers: str | None) -> None:
    found = _blank(_rows([(2, 0, 0, 2, *TO_THE_END)], look=look))
    assert found == ({"2": layers} if layers else {})


def test_a_style_counts_only_for_what_its_mask_names() -> None:
    use = [(1, 0, 0, 4, *TO_THE_END)]
    assert _blank(_rows(use, mask=TRANSPOSITION)) == {}
    assert with_styled_staves(_rows(use)).others["IS", 1].payload == bytes(36)


def test_a_measure_covered_in_part_stays_as_it_is() -> None:
    assert _blank(_rows([(1, 1024, 0, 3, 1023, 0)])) == {"2": "1"}


@pytest.mark.parametrize("order", ["little", "big"])
def test_a_style_over_the_whole_staff_sets_its_transposition_and_clef(order: ByteOrder) -> None:
    rows = _rows([(1, 0, 0, 4, *TO_THE_END)], mask=TRANSPOSITION, order=order)
    staff = with_styled_staves(rows).others["IS", 1].payload
    assert int.from_bytes(staff[20:22], order) == 0x8042
    assert staff[13] == 3


def test_a_style_on_part_of_the_staff_leaves_the_transposition() -> None:
    rows = _rows([(2, 0, 0, 4, *TO_THE_END)], mask=TRANSPOSITION)
    assert with_styled_staves(rows).others == rows.others


def test_an_unknown_style_or_a_cut_record_is_passed_over() -> None:
    rows = _rows([(1, 0, 0, 4, *TO_THE_END)])
    del rows.others["SY", 7]
    assert _blank(rows) == {}
    rows.others["Sy", 1] = MusRowRecord("Sy", 1, payload=bytes(10))
    assert _blank(rows) == {}
