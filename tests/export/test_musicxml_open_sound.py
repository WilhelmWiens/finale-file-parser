"""A part left on the default program lets its name choose the sound."""

from __future__ import annotations

from xml.etree import ElementTree as ET

from finale_file_parser.export.musicxml import _append_instruments
from finale_file_parser.ir import Instrument, Part


def _written(name: str, *instruments: Instrument) -> ET.Element:
    element = ET.Element("score-part")
    _append_instruments(element, Part(id="P1", name=name, instruments=instruments), None)
    return element


def test_a_named_part_on_the_default_program_leaves_the_sound_open() -> None:
    root = _written("Flute", Instrument(id="1", name="Grand Piano", channel=2, volume=127))
    assert root.findtext(".//instrument-name") == "Flute"
    assert root.find(".//instrument-sound") is None
    assert root.find(".//midi-program") is None
    assert root.findtext(".//midi-channel") == "3"
    assert root.findtext(".//volume") == "100"


def test_a_chosen_program_is_kept() -> None:
    root = _written("Flute", Instrument(id="1", name="Any", program=40))
    assert root.findtext(".//instrument-name") == "Any"
    assert root.findtext(".//midi-program") == "41"


def test_an_unnamed_part_keeps_the_piano() -> None:
    root = _written("", Instrument(id="1", name="Grand Piano"))
    assert root.findtext(".//instrument-name") == "Grand Piano"
    assert root.findtext(".//midi-program") == "1"


def test_a_part_with_several_instruments_keeps_them() -> None:
    root = _written("Flute", Instrument(id="1", name="A"), Instrument(id="2", name="B", program=5))
    assert [e.text for e in root.iter("midi-program")] == ["1", "6"]
