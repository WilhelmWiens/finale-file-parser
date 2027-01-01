"""Staff styles: other staff settings for a run of measures (2000 on).

`SY` defines a style: words 0 to 16 as in `IS`, a mask that says which of them it sets, and a name.
`Sy` puts styles on a staff, 24 bytes each: the number of the style, the first and the last measure
and the times in them. Where two styles set the same thing the later one counts. Finale's own
library names the values ("Blank Notation: Layer 1", "Slash Notation"), and NotePad 2012 followed
all of it on made files (2000, 2001, 2005).

Two things are read, both for whole measures (every one of the 42 placements in real files is):

* **blank notation**: the notes of one layer, or of all, are not drawn, but they sound;
* **the transposition**, where one style covers the whole staff. MuseScore 4.7.5 does not follow a
  `<transpose>` in the middle of a part: it would play the written notes. There the staff keeps its
  own transposition, so the sound stays right.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from finale_file_parser.enigma.document import EnigmaDocument, Record
from finale_file_parser.enigma.mus_rows import MusRows

__all__ = ["blank_layer_records", "undrawn_layers", "with_styled_staves"]

_BLANK = "blankLayers"
_USE = 24
_STYLE, _FIRST, _START, _LAST, _END = 0, 12, 14, 18, 20
_TO_THE_END = 0x7FFFFFFF
_NOTATION, _CLEF_ALT, _TRANSPOSITION = 4, 13, 20
_MASK_AT = {96: 36, 132: 72}
"""Where the two mask words stand: records of 96 bytes up to 2002, of 132 from 2003 on."""
_SETS_TRANSPOSITION = 0x0100
"""First mask word."""
_SETS_NOTATION = 0x1000
"""Second mask word."""
_KIND, _LAYER_SHIFT, _LAYER = 0x0F, 4, 3
_BLANK_KINDS = {5, 6}
_OTHER_LAYERS_DRAWN = 0x0200
_LAYERS = 4


@dataclass(frozen=True)
class _Use:
    """One style on one staff, for whole measures `first` to `last`."""

    staff: int
    first: int
    last: int
    style: bytes
    mask: tuple[int, int]


def _uses(rows: MusRows) -> Iterator[_Use]:
    def number(data: bytes, at: int, size: int = 2) -> int:
        """Four bytes are two words in the file's order, the low word first."""
        low = int.from_bytes(data[at : at + 2], rows.byte_order)
        return low if size == 2 else low | number(data, at + 2) << 16  # noqa: PLR2004

    for (tag, staff), record in rows.others.items():
        if tag != "Sy":
            continue
        for at in range(0, len(record.payload) - _USE + 1, _USE):
            use = record.payload[at : at + _USE]
            style = rows.others.get(("SY", number(use, _STYLE)))
            mask_at = _MASK_AT.get(len(style.payload)) if style is not None else None
            if style is None or mask_at is None:
                continue
            yield _Use(
                staff=staff,
                first=number(use, _FIRST) + (number(use, _START, 4) > 0),
                last=number(use, _LAST) - (number(use, _END, 4) < _TO_THE_END),
                style=style.payload,
                mask=(number(style.payload, mask_at), number(style.payload, mask_at + 2)),
            )


def with_styled_staves(rows: MusRows) -> MusRows:
    """`rows` with the transposition of a style that covers the whole staff put into its `IS`."""
    measures = [cmper for tag, cmper in rows.others if tag == "MS"]
    others = dict(rows.others)
    for use in _uses(rows):
        spec = others.get(("IS", use.staff))
        if (
            spec is None
            or not measures
            or not use.mask[0] & _SETS_TRANSPOSITION
            or use.first > min(measures)
            or use.last < max(measures)
        ):
            continue
        data = bytearray(spec.payload)
        data[_CLEF_ALT] = use.style[_CLEF_ALT]
        data[_TRANSPOSITION : _TRANSPOSITION + 2] = use.style[_TRANSPOSITION : _TRANSPOSITION + 2]
        others["IS", use.staff] = replace(spec, payload=bytes(data))
    return replace(rows, others=others)


def blank_layer_records(rows: MusRows) -> list[Record]:
    """The layers a style leaves undrawn, one record per staff and measure."""
    measures = sorted(cmper for tag, cmper in rows.others if tag == "MS")
    blank: dict[tuple[int, int], range] = {}
    for use in _uses(rows):
        if not use.mask[1] & _SETS_NOTATION:
            continue
        look = int.from_bytes(use.style[_NOTATION : _NOTATION + 2], rows.byte_order)
        layer = (look >> _LAYER_SHIFT & _LAYER) + 1
        layers = range(layer, layer + 1) if look & _OTHER_LAYERS_DRAWN else range(1, _LAYERS + 1)
        for measure in measures:
            if use.first <= measure <= use.last:
                blank[use.staff, measure] = layers if look & _KIND in _BLANK_KINDS else range(0)
    return [
        Record(
            tag=_BLANK,
            attrs={"cmper1": str(staff), "cmper2": str(measure)},
            text="",
            fields={"layers": " ".join(map(str, layers))},
        )
        for (staff, measure), layers in blank.items()
        if layers
    ]


def undrawn_layers(document: EnigmaDocument) -> set[tuple[int, int, int]]:
    """(staff, measure, layer) whose notes sound but are not drawn: a style, or a 3.x frame hold."""

    def place(record: Record) -> tuple[int, int]:
        return int(record.attrs["cmper1"]), int(record.attrs["cmper2"])

    return {
        (*place(record), 1)
        for record in document.details.of_tag("gfhold")
        if "hidesLayer1" in record.fields
    } | {
        (*place(record), int(layer))
        for record in document.details.of_tag(_BLANK)
        for layer in str(record.fields["layers"]).split()
    }
