"""Round 11: music-font tempo marks in the text pool."""

from __future__ import annotations

from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.mus_document import _with_expression_texts
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows


def _row(tag: str, cmper: int, payload: bytes) -> MusRowRecord:
    return MusRowRecord(tag=tag, cmper=cmper, payload=payload, incidences=1)


def test_a_pool_tempo_mark_with_a_size_change_inside_is_a_metronome() -> None:
    font = bytearray(40)
    font[12:19] = b"Maestro"
    definition, block = bytearray(24), bytearray(36)
    definition[0] = 9
    block[0], block[24:26] = 44, b"px"
    rows = MusRows(
        others={
            ("FN", 0): _row("FN", 0, bytes(font)),
            ("DT", 3): _row("DT", 3, bytes(definition)),
            ("TX", 9): _row("TX", 9, bytes(block)),
        }
    )
    # `q`, a size command, then `= 100` in Maestro's codes.
    body = "^\x85\x01\x01\x01\x01q^\x86\x01\x01\x02\t\xc8\xc1\xbc\xbc"
    pool = Record(tag="expression", attrs={"number": "44"}, text=body, fields={})
    (found,) = [r for r in _with_expression_texts(rows, [pool], "cp1252") if r.tag == "expression"]
    assert found.fields["metronome"] == "quarter;0;100;;0;0"
