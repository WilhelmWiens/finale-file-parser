"""The instruments of a row-based ``.mus`` (Finale 3.x to 2006) as document records.

Finale's *Instrument List* gives every staff an instrument, and may give each of its four layers
another. The path, all tags in the `others` pool:

* ``PL(staff)`` names the instrument of each layer, counted from 0;
* ``OC(instrument)`` has the MIDI channel in the low byte of its first word. Bit 0x8000 says that
  the program is the channel's own, in ``MP``; without it (2006) the second word is the program;
* ``MP(0)`` lists the channels: two words each (program, bank), one word each in Finale 3.5;
* ``oc(instrument)`` is the instrument's name;
* ``CP`` (2006 only) has volume and pan of a channel.

Channels and programs are counted from 0. See `docs/formats/mus-spec.md`, 7.9.
"""

from __future__ import annotations

from collections.abc import Callable

from finale_file_parser.enigma.document import Record
from finale_file_parser.enigma.mus_rows import MusRows

__all__ = ["instrument_records"]

_LAYERS = 4
_PL_2006_BYTES = 48
"""A 2006 `PL` is six slots of four words; the layers are slots 3 to 6, first word."""
_PL_2006_FIRST = 8
_PL_2006_STEP = 4
_PROGRAM_IN_LIST = 0x8000
_BANK_STORED = 0xFF00
"""High byte of a program word: not 0 where the channel's second word is a bank."""

ONE_WORD_RELEASE = "3.5"
"""The one release whose `MP` has no bank word. Not told by the length: a cut `MP` of two-word
channels is as long (file 2301)."""


def instrument_records(
    rows: MusRows, *, one_word_programs: bool, decode: Callable[[bytes], str]
) -> list[Record]:
    """`staffInstruments` (staff -> layer1..4) and `playInstrument` records of the file."""
    out: list[Record] = []
    used: set[int] = set()
    for (tag, staff), record in rows.others.items():
        if tag != "PL":
            continue
        words = _words(record.payload, rows)
        modern = len(record.payload) >= _PL_2006_BYTES
        at = [
            _PL_2006_FIRST + _PL_2006_STEP * layer if modern else layer for layer in range(_LAYERS)
        ]
        layers = [words[i] + 1 for i in at if i < len(words)]
        used.update(layers)
        out.append(
            Record(
                tag="staffInstruments",
                attrs={"cmper": str(staff)},
                text="",
                fields={f"layer{layer}": str(number) for layer, number in enumerate(layers, 1)},
            )
        )
    listed = rows.others.get(("MP", 0))
    programs = _words(listed.payload, rows) if listed is not None else ()
    for number in sorted(used):
        record_oc = rows.others.get(("OC", number))
        if record_oc is None:
            continue
        head, own, *_ = _words(record_oc.payload, rows)
        channel = head & 0xFF
        word, bank = own, 0
        if head & _PROGRAM_IN_LIST and programs:
            step = 1 if one_word_programs else 2
            slot = programs[channel * step : (channel + 1) * step]
            # A list that ends before the channel leaves it on program 0.
            word = slot[0] if slot else 0
            bank = slot[1] if len(slot) > 1 and word & _BANK_STORED else 0
        fields = {"channel": str(channel), "program": str(word & 0xFF)}
        if word & _BANK_STORED and head & _PROGRAM_IN_LIST:
            fields["bank"] = str(bank)
        named = rows.others.get(("oc", number))
        if named is not None:
            fields["name"] = decode(named.payload.split(b"\0", 1)[0]).strip()
        control = rows.others.get(("CP", channel))
        if control is not None:
            volume, _, pan, *_ = _words(control.payload, rows)
            fields["volume"], fields["pan"] = str(volume & 0x7F), str(pan & 0x7F)
        out.append(
            Record(tag="playInstrument", attrs={"cmper": str(number)}, text="", fields={**fields})
        )
    return out


def _words(payload: bytes, rows: MusRows) -> tuple[int, ...]:
    return tuple(
        int.from_bytes(payload[at : at + 2], rows.byte_order)
        for at in range(0, len(payload) - 1, 2)
    )
