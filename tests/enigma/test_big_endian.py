"""Row records of a big-endian (Macintosh) file, on generated data: no such file was found."""

from __future__ import annotations

from finale_file_parser.enigma import mus_document as adapter
from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows


def test_a_big_endian_file_has_the_same_repeats_and_groups() -> None:
    """The records are 16-bit words in either order. No big-endian file is among the 7,397."""

    def records(order: str) -> list[Record]:
        def words(*values: int) -> bytes:
            return b"".join((value & 0xFFFF).to_bytes(2, order) for value in values)  # type: ignore[arg-type]

        rows = MusRows(
            others={
                (tag, cmper): MusRowRecord(tag=tag, cmper=cmper, payload=payload)
                for (tag, cmper), payload in {
                    ("BR", 3): words(0, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
                    ("ES", 3): words(*[0] * 12),
                    ("EE", 3): words(1, 2, 0, 0, 0, 0),
                }.items()
            },
            details={
                ("NG", 0, 1): MusRowRecord(
                    tag="NG",
                    cmper=0,
                    cmper2=1,
                    payload=words(1, 4, 7, 0, 0, 6, 0, 0, 0, 0, 0x0440, 0),
                )
            },
            byte_order=order,  # type: ignore[arg-type]
        )
        return [*adapter._rows_others(rows, {}), *adapter._rows_groups(rows)]

    little, big = records("little"), records("big")
    assert big == little
    assert {r.tag for r in big} >= {"repeatBack", "repeatPassList", "staffGroup"}
