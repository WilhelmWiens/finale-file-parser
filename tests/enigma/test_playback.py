"""Instruments from the document to the parts and into MusicXML."""

from __future__ import annotations

from xml.etree import ElementTree as ET

from finale_file_parser.enigma.document import parse_enigma
from finale_file_parser.enigma.to_ir import build_score
from finale_file_parser.export.musicxml import _pan_degrees, to_musicxml
from finale_file_parser.formats.general_midi import instrument_sound

NS = "http://www.makemusic.com/2012/finale"

INSTRUMENTS = """
<playInstrument cmper="4"><name>Alpha</name><channel>2</channel><program>60</program>
  <volume>101</volume><pan>32</pan></playInstrument>
<playInstrument cmper="7"><name>Beta</name><channel>17</channel><program>95</program>
  <bank>1025</bank></playInstrument>"""


def _export(staves: str, layers: int = 1) -> ET.Element:
    """One staff, one bar, a whole note in each layer."""
    frames = "".join(f"<frame{n}>{9 + n}</frame{n}>" for n in range(1, layers + 1))
    note = "<note id='1'><harmLev>0</harmLev><harmAlt>0</harmAlt></note>"
    entries = "".join(
        f"<entry entnum='{n}' prev='0' next='0'><numNotes>1</numNotes><dura>4096</dura>"
        f"<isNote/>{note}</entry>"
        for n in range(1, layers + 1)
    )
    specs = "".join(
        f"<frameSpec cmper='{9 + n}' inci='0'><startEntry>{n}</startEntry>"
        f"<endEntry>{n}</endEntry></frameSpec>"
        for n in range(1, layers + 1)
    )
    xml = f"""<finale version="18.0" xmlns="{NS}"><entries>{entries}</entries><others>
      {specs}
      <measSpec cmper="1"><keySig><key>0</key></keySig><beats>4</beats>
        <divbeat>1024</divbeat></measSpec>
      <staffSpec cmper="1"><x>a</x></staffSpec>{INSTRUMENTS}{staves}</others>
      <details><gfhold cmper1="1" cmper2="1">{frames}</gfhold></details></finale>"""
    return ET.fromstring(to_musicxml(build_score(parse_enigma(xml.encode()))))


def _children(element: ET.Element) -> dict[str, str | None]:
    return {child.tag: child.text for child in element}


def test_a_part_names_what_plays_it() -> None:
    root = _export(
        '<staffInstruments cmper="1"><layer1>4</layer1><layer2>7</layer2></staffInstruments>'
    )
    (score,) = root.iter("score-instrument")
    (midi,) = root.iter("midi-instrument")
    assert score.get("id") == midi.get("id") == "P1-I4"
    assert _children(score) == {
        "instrument-name": "Alpha",
        "instrument-sound": "brass.french-horn",
    }
    assert _children(midi) == {
        "midi-channel": "3",
        "midi-program": "61",
        "volume": "80",
        "pan": "-45",
    }
    assert root.find(".//note/instrument") is None, "one instrument needs no mark on the notes"


def test_notes_name_their_instrument_where_a_part_has_several() -> None:
    root = _export(
        '<staffInstruments cmper="1"><layer1>4</layer1><layer2>7</layer2></staffInstruments>',
        layers=2,
    )
    assert [e.get("id") for e in root.iter("score-instrument")] == ["P1-I4", "P1-I7"]
    assert [e.get("id") for e in root.findall(".//note/instrument")] == ["P1-I4", "P1-I7"]
    second = _children(list(root.iter("midi-instrument"))[1])
    # Channel 17 is the first of a second port; no volume is stored, so none is written.
    assert second == {"midi-channel": "2", "midi-bank": "514", "midi-program": "96"}
    assert list(root.iter("score-instrument"))[1].find("instrument-sound") is None


def test_a_document_without_instruments_names_none() -> None:
    root = _export("")
    assert root.find(".//score-instrument") is None and root.find(".//midi-instrument") is None


def test_only_the_named_programs_have_a_sound() -> None:
    assert instrument_sound(0) == "keyboard.piano.grand"
    assert instrument_sound(79) == "wind.flutes.ocarina"
    assert instrument_sound(80) is None and instrument_sound(-1) is None


def test_a_program_change_names_the_instrument_it_changes() -> None:
    root = _export(
        """<staffInstruments cmper="1"><layer1>4</layer1><layer2>7</layer2></staffInstruments>
        <textExprDef cmper="5"><playType>192</playType><value>45</value></textExprDef>
        <measExprAssign cmper="1" inci="0"><textExprID>5</textExprID><staffAssign>1</staffAssign>
          </measExprAssign>
        <measExprAssign cmper="1" inci="1"><textExprID>5</textExprID><staffAssign>1</staffAssign>
          <layer>2</layer></measExprAssign>""",
        layers=2,
    )
    changes = root.findall(".//sound/midi-instrument")
    assert [(e.get("id"), e.findtext("midi-program")) for e in changes] == [
        ("P1-I4", "46"),
        ("P1-I7", "46"),
    ]


def test_a_program_change_without_an_instrument_is_not_written() -> None:
    root = _export(
        """<textExprDef cmper="5"><playType>192</playType><value>45</value></textExprDef>
        <measExprAssign cmper="1" inci="0"><textExprID>5</textExprID><staffAssign>1</staffAssign>
          </measExprAssign>"""
    )
    assert root.find(".//sound") is None


def test_pan_reaches_both_sides() -> None:
    assert [_pan_degrees(value) for value in (0, 32, 64, 82, 127)] == [-90, -45, 0, 26, 90]
