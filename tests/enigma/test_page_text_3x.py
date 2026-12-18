"""A 3.x file's page text (`HS` places it, `HT` holds the words) and the credits it exports."""

from __future__ import annotations

import struct

from finale_file_parser.enigma.mus_document import (
    _header_file_info,
    _page_blocks_3x,
    _texts_with_credits,
)
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows


def _slot(x: int, y: int, size: int, flags: int, extra: int = 0) -> bytes:
    return struct.pack("<hhBB4xBB", x, y, 2, size, flags, extra)


def _words(text: str) -> bytes:
    return text.encode("cp1252").ljust(48, b"\0")


def _rows(spec: dict[int, list[tuple[bytes, str]]]) -> MusRows:
    others: dict[tuple[str, int], MusRowRecord] = {}
    for cmper, blocks in spec.items():
        others[("HS", cmper)] = MusRowRecord(
            tag="HS", cmper=cmper, payload=b"".join(s for s, _ in blocks), incidences=len(blocks)
        )
        others[("HT", cmper)] = MusRowRecord(
            tag="HT",
            cmper=cmper,
            payload=b"".join(_words(t) for _, t in blocks),
            incidences=4 * len(blocks),
        )
    return MusRows(others=others, details={})


def test_page_one_blocks_are_hs_1_with_words_from_ht_1() -> None:
    rows = _rows({1: [(_slot(72, 75, 20, 0x80), "Nr. 4 Brüder"), (_slot(3, 122, 8, 0x81), "Arr")]})
    first, second = _page_blocks_3x(rows, "cp1252", later=False)
    assert (first.body, first.size, first.x, first.y, first.align) == (
        "Nr. 4 Brüder",
        20,
        72,
        -75,
        0,
    )
    assert (second.align, second.first, second.baseline, second.bottom) == (0x14, 1, True, False)


def test_a_block_with_the_later_flag_is_for_pages_after_the_first_and_marks_the_page() -> None:
    rows = _rows(
        {
            0: [
                (_slot(0, 0, 12, 0x82, 0x40), "- Tag -#-"),
                (_slot(0, 38, 12, 0x02, 0x00), "Seite #"),
            ]
        }
    )
    (later,) = _page_blocks_3x(rows, "cp1252", later=True)
    (every,) = _page_blocks_3x(rows, "cp1252", later=False)
    assert (later.body, later.first, later.align, later.bottom) == (
        "- Tag -{page}-",
        2,
        0x28,
        False,
    )
    assert (every.body, every.first, every.bottom) == ("Seite {page}", 0, True)


def test_the_header_holds_file_infos_title_and_composer(tmp_path) -> None:  # type: ignore[no-untyped-def]
    head = bytearray(0x200)
    head[0xD8 : 0xD8 + 6] = b"NR. 83"
    head[0x118 : 0x118 + 13] = b"Arr.: J.Wiebe"
    path = tmp_path / "x.mus"
    path.write_bytes(bytes(head))
    assert _header_file_info(path, "cp1252") == {"title": "NR. 83", "composer": "Arr.: J.Wiebe"}


def test_a_header_composer_replaces_creators_read_off_labelled_lines() -> None:
    rows = _rows({1: [(_slot(0, 0, 12, 0x80), "Satz: Benjamin Schulz")]})
    records = _texts_with_credits(rows, [], set(), "cp1252", {"composer": "Satz: B. Schulz"})
    kinds = {r.attrs["type"]: r.text for r in records if r.tag == "fileInfo"}
    assert kinds["composer"] == "Satz: B. Schulz"
    assert "arranger" not in kinds
    derived = _texts_with_credits(rows, [], set(), "cp1252", {})
    assert {r.attrs["type"] for r in derived if r.tag == "fileInfo"} >= {"title", "arranger"}
    assert all(r.fields.get("derived") for r in derived if r.tag == "fileInfo")
