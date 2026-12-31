"""A second voice ("V2 launch" then voice-2 entries) sounds with the launching entry.

file 5506 m15/m16: entry 195 is a rest of 1536 EDU flagged V2 launch, entries 192-194 are
three eighths flagged voice 2. NotePad writes the eighths in a voice of their own that starts
where the launcher does, then carries on with the first voice where the launcher ends.
"""

from __future__ import annotations

from fractions import Fraction
from xml.etree import ElementTree as ET

from finale_file_parser.enigma.document import parse_enigma
from finale_file_parser.enigma.to_ir import build_score
from finale_file_parser.export.musicxml import to_musicxml
from finale_file_parser.ir import Score

NS = "http://www.makemusic.com/2012/finale"


def _entry(num: int, nxt: int, prev: int, dura: int, flags: str, step: int) -> str:
    return (
        f'<entry entnum="{num}" prev="{prev}" next="{nxt}"><numNotes>1</numNotes>'
        f"<dura>{dura}</dura>{flags}"
        f'<note id="1"><harmLev>{step}</harmLev><harmAlt>0</harmAlt></note></entry>'
    )


def _score(v2_layer_two: bool = False) -> Score:
    """4/4: a quarter (launcher), two eighths of voice 2, then a half note of the first voice."""
    entries = (
        _entry(1, 2, 0, 1024, "<isNote/>", 0)
        + _entry(2, 3, 1, 1024, "<isNote/><v2Launch/>", 1)
        + _entry(3, 4, 2, 512, "<isNote/><voice2/>", 2)
        + _entry(4, 5, 3, 512, "<isNote/><voice2/>", 3)
        + _entry(5, 0, 4, 2048, "<isNote/>", 4)
    )
    xml = f"""<finale version="18.0" xmlns="{NS}"><entries>{entries}</entries><others>
      <frameSpec cmper="10" inci="0"><startEntry>1</startEntry><endEntry>5</endEntry></frameSpec>
      <measSpec cmper="1"><keySig><key>0</key></keySig><beats>4</beats>
        <divbeat>1024</divbeat></measSpec>
      <staffSpec cmper="1"><x>a</x></staffSpec></others>
      <details><gfhold cmper1="1" cmper2="1"><frame1>10</frame1></gfhold></details></finale>"""
    return build_score(parse_enigma(xml.encode()))


def test_the_second_voice_starts_where_its_launcher_does() -> None:
    voices = _score().parts[0].measures[0].voices
    assert [(v.number, v.offset, len(v.events)) for v in voices] == [
        (1, Fraction(0), 2),
        (2, Fraction(1, 4), 2),
        (1, Fraction(1, 2), 1),
    ]
    assert [e.duration for e in voices[1].events] == [Fraction(1, 8), Fraction(1, 8)]


def test_the_exporter_moves_the_cursor_to_each_voice() -> None:
    root = ET.fromstring(to_musicxml(_score()))
    measure = root.find("part/measure")
    assert measure is not None
    tags = [
        (c.tag, c.findtext("duration"), c.findtext("voice"))
        for c in measure
        if c.tag in ("note", "backup", "forward")
    ]
    divisions = int(root.findtext("part/measure/attributes/divisions") or 0)
    quarter = str(divisions)
    eighth = str(divisions // 2)
    assert tags == [
        ("note", quarter, "1"),
        ("note", quarter, "1"),
        ("backup", quarter, None),
        ("note", eighth, "2"),
        ("note", eighth, "2"),
        ("note", str(2 * divisions), "1"),
    ]
