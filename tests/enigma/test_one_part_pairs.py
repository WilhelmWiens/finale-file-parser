"""When a brace over two staves is one part: unless both staves print a name of their own."""

from __future__ import annotations

import pytest

from finale_file_parser import parse_enigma
from finale_file_parser.enigma.to_ir import _groups


def _one_part(first: str, second: str) -> bool:
    staves = "".join(
        f'<staffSpec cmper="{staff}">{fields}</staffSpec>'
        for staff, fields in ((1, first), (2, second))
    )
    slots = "".join(
        f'<instUsed cmper="0" inci="{staff - 1}"><inst>{staff}</inst></instUsed>'
        for staff in (1, 2)
    )
    blocks = "".join(
        f'<textBlock cmper="{number}"><textID>{number}</textID></textBlock>' for number in (1, 2)
    )
    document = parse_enigma(
        (
            '<?xml version="1.0"?><finale version="27.0"><header/><mappings/><options/>'
            f"<others>{staves}{slots}{blocks}</others><details>"
            '<staffGroup cmper1="0" cmper2="1"><startInst>1</startInst><endInst>2</endInst>'
            "<bracket><id>3</id></bracket></staffGroup></details><entries/><texts>"
            '<blockText number="1">High</blockText><blockText number="2">Low</blockText>'
            "</texts></finale>"
        ).encode()
    )
    (group,) = _groups(document, ["P1", "P2"])
    return group.one_part


HIGH = "<fullName>1</fullName>"
LOW = "<fullName>2</fullName>"
HIDDEN = "<nameHidden>1</nameHidden>"


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("", "", True),
        (HIGH, "", True),
        ("", LOW, True),
        (HIGH, LOW + HIDDEN, True),
        (HIGH, LOW, False),
    ],
)
def test_a_pair_is_two_parts_only_if_both_names_are_printed(
    first: str, second: str, expected: bool
) -> None:
    assert _one_part(first, second) is expected
