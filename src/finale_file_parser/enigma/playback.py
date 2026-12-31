"""What plays each part: the document's instruments, given to parts and voices.

A `staffInstruments` record names an instrument for each layer of a staff, a `playInstrument` record
describes one (`enigma.mus_playback`). A part lists the instruments of the layers that have notes,
in the order of the layers, and a silent part the first layer's, as Finale NotePad 2012 does.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from types import MappingProxyType

from finale_file_parser.enigma.document import EnigmaDocument, Record, field_int
from finale_file_parser.enigma.drum_staves import DrumStaff
from finale_file_parser.ir import Expression, Instrument, Part, Voice

__all__ = ["with_instruments"]


_DRUM_CHANNEL = 9
"""General MIDI's percussion channel, for a percussion staff without an instrument."""


def with_instruments(
    parts: list[Part],
    staves: list[int],
    document: EnigmaDocument,
    drums: Mapping[int, DrumStaff] = MappingProxyType({}),
) -> list[Part]:
    """`parts` (one per staff of `staves`) with their instruments, where the document has any."""
    known = _instruments(document)
    layers = {
        field_int(record.attrs.get("cmper")): {
            layer: known[number]
            for layer in range(1, 5)
            if (number := field_int(record.fields.get(f"layer{layer}"))) in known
        }
        for record in document.others.of_tag("staffInstruments")
    }
    return [
        _with_drums(part, drums[staff], layers.get(staff, {}))
        if staff in drums
        else _with_instruments(part, layers[staff])
        if layers.get(staff)
        else part
        for staff, part in zip(staves, parts, strict=True)
    ]


def _with_drums(part: Part, drums: DrumStaff, by_layer: dict[int, Instrument]) -> Part:
    """A percussion part: an instrument for each sound it uses."""
    own = by_layer[min(by_layer)] if by_layer else Instrument(id="I1", channel=_DRUM_CHANNEL)
    used = {
        pitch.instrument
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        for pitch in event.pitches
    }
    return replace(
        part,
        instruments=drums.instruments(used, own) or (own,),
        staff_lines=1 if drums.one_line else None,
    )


def _with_instruments(part: Part, by_layer: dict[int, Instrument]) -> Part:
    first = by_layer[min(by_layer)]

    def played(voice: Voice) -> Instrument:
        return by_layer.get(voice.layer or voice.number, first)

    def given(expressions: tuple[Expression, ...], default: Instrument) -> tuple[Expression, ...]:
        """A program change names what changes: its layer's instrument, else `default`."""
        return tuple(
            replace(e, instrument=by_layer.get(e.layer or 0, default).id)
            if e.program is not None
            else e
            for e in expressions
        )

    sounding = {
        voice.layer or voice.number
        for measure in part.measures
        for voice in measure.voices
        if any(event.pitches for event in voice.events)
    }
    listed = {
        by_layer.get(layer, first).id: by_layer.get(layer, first) for layer in sorted(sounding)
    }
    return replace(
        part,
        instruments=tuple(listed.values()) or (first,),
        measures=tuple(
            replace(
                measure,
                expressions=given(measure.expressions, first),
                voices=tuple(
                    replace(
                        voice,
                        instrument=played(voice).id,
                        events=tuple(
                            replace(event, expressions=given(event.expressions, played(voice)))
                            if event.expressions
                            else event
                            for event in voice.events
                        ),
                    )
                    for voice in measure.voices
                ),
            )
            for measure in part.measures
        ),
    )


def _instruments(document: EnigmaDocument) -> dict[int | None, Instrument]:
    return {
        field_int(record.attrs.get("cmper")): _instrument(record)
        for record in document.others.of_tag("playInstrument")
    }


def _instrument(record: Record) -> Instrument:
    def number(name: str) -> int | None:
        return field_int(record.fields.get(name))

    bank = number("bank")
    return Instrument(
        id=f"I{record.attrs['cmper']}",
        name=str(record.fields.get("name") or ""),
        channel=number("channel") or 0,
        program=(number("program") or 0) & 0x7F,
        # The word is the two controller values, high byte CC0 and low byte CC32.
        bank=None if bank is None else (bank >> 8) * 128 + (bank & 0x7F),
        volume=number("volume"),
        pan=number("pan"),
    )
