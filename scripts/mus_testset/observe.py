"""What a MusicXML file says, as short lines of musical facts.

The same words describe what a case expects, what our converter writes and what NotePad 2012
writes, so the three can be compared line by line. A place is `m2.s1@1.5`: measure 2, staff 1
counted over the whole score, one and a half quarter notes after the barline. The music of a
measure is written like the notes a case puts in: `m1.s1 C4:4 r:4 F#4:2`.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import defaultdict
from fractions import Fraction

from defusedxml.ElementTree import fromstring

__all__ = ["observe"]

Facts = dict[str, list[str]]

_TYPES = {
    "breve": "b", "whole": "1", "half": "2", "quarter": "4", "eighth": "8",
    "16th": "16", "32nd": "32", "64th": "64", "128th": "128",
}  # fmt: skip
_ALTER = {"0": "", "1": "#", "2": "##", "-1": "b", "-2": "bb"}
_SOUNDS = ("dacapo", "dalsegno", "tocoda", "fine", "segno", "coda")
_MARKS = ("articulations", "ornaments", "technical", "dynamics")


def _words(text: str | None) -> str:
    return " ".join((text or "").split())


def _number(value: str | None) -> str:
    amount = float(value or 0)
    return str(int(amount)) if amount == int(amount) else str(amount)


def _place(at: Fraction) -> str:
    return str(at) if at.denominator not in (1, 2, 4, 8) else _number(str(float(at)))


def _attributes(element: ET.Element, *names: str) -> str:
    return "".join(f" {element.get(name)}" for name in names if element.get(name))


def _style(element: ET.Element | None) -> str:
    """`bold`, `italic`, `underline`, several or nothing."""
    if element is None:
        return ""
    values = (element.get("font-weight"), element.get("font-style"))
    shown = [v for v in values if v in ("bold", "italic")]
    return " ".join(shown + ["underline"] * bool(element.get("underline")))


class _Part:
    """Walks one `<part>`; staves are counted on from `first`."""

    def __init__(self, facts: defaultdict[str, list[str]], first: int, whole: set[str]) -> None:
        self.facts = facts
        self.first = first
        self.whole = whole
        self.divisions = 1
        self.staves = 1
        self.state: dict[tuple[str, int], str] = {}

    def staff(self, element: ET.Element, name: str = "staff") -> int:
        number = element.findtext(name) if name == "staff" else element.get(name)
        return self.first + int(number or 1) - 1

    def once(self, fact: str, kind: str) -> None:
        """A fact of the whole score, however many parts repeat it."""
        if fact not in self.whole:
            self.whole.add(fact)
            self.facts[kind].append(fact)

    def attributes(self, element: ET.Element, measure: int, at: Fraction) -> None:
        self.divisions = int(element.findtext("divisions") or self.divisions)
        self.staves = int(element.findtext("staves") or self.staves)
        for child in element:
            if child.tag == "key":
                value = f"{child.findtext('fifths')} {child.findtext('mode') or 'major'}"
                value += " hidden" if child.get("print-object") == "no" else ""
            elif child.tag == "time":
                pairs = zip(child.findall("beats"), child.findall("beat-type"), strict=False)
                groups = [(n, b.text) for a, b in pairs for n in (a.text or "").split("+")]
                value = "+".join(f"{beats}/{unit}" for beats, unit in groups)
                value += _attributes(child, "symbol")
                if child.get("print-object") == "no":
                    continue
            elif child.tag == "clef":
                value = (child.findtext("sign") or "") + (child.findtext("line") or "")
                change = child.findtext("clef-octave-change") or "0"
                value += f"{int(change) * 8:+d}" if change != "0" else ""
                value += " hidden" if child.get("print-object") == "no" else ""
            elif child.tag == "transpose":
                names = ("diatonic", "chromatic", "octave-change")
                value = " ".join(child.findtext(name) or "0" for name in names)
            elif child.tag == "staff-details" and child.findtext("staff-lines"):
                value = child.findtext("staff-lines") or ""
            else:
                rest = child.findtext("multiple-rest")
                if child.tag == "measure-style" and rest:
                    self.once(f"m{measure} {_words(rest)}", "multirest")
                continue
            numbers = [child.get("number")] if child.get("number") else range(1, self.staves + 1)
            for number in numbers:
                staff = self.first + int(number or 1) - 1
                default = {"transpose": "0 0 0", "staff-details": "5"}.get(child.tag, "")
                if self.state.get((child.tag, staff), default) != value:
                    self.state[child.tag, staff] = value
                    where = f"m{measure}.s{staff}" + (f"@{_place(at)}" if at else "")
                    self.facts[child.tag].append(f"{where} {value}")

    def direction(self, element: ET.Element, measure: int, at: Fraction) -> None:
        at += Fraction(int(element.findtext("offset") or 0), self.divisions)
        where = f"m{measure}.s{self.staff(element)}@{_place(at)}"
        for kind in element.iterfind("direction-type/*"):
            tag = kind.tag
            if tag in ("words", "rehearsal"):
                if _words(kind.text):
                    self.facts[tag].append(f"{where} {_words(kind.text)}")
                    if style := _style(kind):
                        self.once(f"{_words(kind.text)}: {style}", "style")
            elif tag == "dynamics":
                self.facts[tag] += [f"{where} {mark.tag}" for mark in kind]
            elif tag in ("wedge", "octave-shift", "dashes", "bracket"):
                if kind.get("type") != "continue":
                    value = _attributes(kind, "type", "size", "line-type", "line-end")
                    self.facts[tag].append(where + value)
            elif tag == "metronome":
                value = " ".join(_TYPES.get(e.text or "", e.text or ".") for e in kind)
                self.once(f"m{measure} {value}", "metronome")
            elif tag == "symbol":
                self.facts[tag].append(f"{where} {_words(kind.text)}")
            elif tag in ("segno", "coda"):
                self.once(f"m{measure} sign {tag}", "jump")
        for sound in element.findall("sound"):
            self.sound(sound, measure, where)

    def sound(self, element: ET.Element, measure: int, where: str) -> None:
        if tempo := element.get("tempo"):
            self.once(f"m{measure} {_number(tempo)}", "tempo")
        if dynamics := element.get("dynamics"):
            self.facts["velocity"].append(f"{where} {round(float(dynamics))}")
        for name in _SOUNDS:
            if element.get(name) is not None:
                self.once(f"m{measure} {name} {element.get(name)}", "jump")
        for program in element.iterfind("midi-instrument/midi-program"):
            self.facts["program"].append(f"{where} {program.text}")

    def barline(self, element: ET.Element, measure: int) -> None:
        side = element.get("location", "right")
        repeat = element.find("repeat")
        if repeat is not None:
            times = f" times {repeat.get('times')}" if repeat.get("times") else ""
            self.once(f"m{measure} repeat {repeat.get('direction')}{times}", "bar")
        elif (style := element.findtext("bar-style") or "regular") != "regular":
            self.once(f"m{measure} {side} {style}", "bar")
        for ending in element.findall("ending"):
            text = _words(ending.text)
            value = f"{ending.get('type')} {ending.get('number')}" + (f" '{text}'" if text else "")
            self.once(f"m{measure} {value}", "ending")

    def note(self, element: ET.Element, where: str) -> str:
        """The note as its token; its marks go into the facts."""
        chord = element.find("chord") is not None
        pitch = element.find("pitch")
        unpitched = element.find("unpitched")
        head = "r"
        if pitch is not None:
            alter = _ALTER.get(_number(pitch.findtext("alter")), "?")
            head = f"{pitch.findtext('step')}{alter}{pitch.findtext('octave')}"
        elif unpitched is not None:
            head = f"{unpitched.findtext('display-step')}{unpitched.findtext('display-octave')}"
        self._look(element, f"{where} {head}")
        if not chord:
            self._marks(element, where)
        for lyric in element.findall("lyric"):
            pieces = [_words(e.text) or "_" for e in lyric if e.tag in ("text", "elision")]
            if not "".join(pieces).strip("_\u200b"):
                continue  # Only holds the line of the syllable before.
            value = f"verse{lyric.get('number', '1')} {lyric.findtext('syllabic') or 'single'}"
            extend = " extend" if lyric.find("extend") is not None else ""
            self.facts["lyric"].append(f"{where} {value} {'|'.join(pieces)}{extend}")
        return head

    def _look(self, element: ET.Element, where: str) -> None:
        """What belongs to the single notehead."""
        accidental = element.find("accidental")
        if accidental is not None:
            enclosed = " ()" if accidental.get("parentheses") == "yes" else ""
            self.facts["accidental"].append(f"{where} {accidental.text}{enclosed}")
        kind = element.find("type")
        if kind is not None and kind.get("size", "full") != "full":
            self.facts["size"].append(f"{where} {kind.get('size')}")
        if element.find("cue") is not None:
            self.facts["cue"].append(where)
        if element.get("dynamics"):
            self.facts["loudness"].append(f"{where} {element.get('dynamics')}")
        notehead = element.findtext("notehead")
        if notehead and notehead != "normal":
            self.facts["notehead"].append(f"{where} {notehead}")
        if element.findtext("stem") == "double":
            self.facts["stem"].append(f"{where} double")
        ties = {t.get("type") for t in element.iterfind("notations/tied")}
        if "stop" in ties:
            self.facts["tie stop"].append(where)
        if element.find("unpitched") is not None:
            self.facts["unpitched"].append(where)

    def _marks(self, element: ET.Element, where: str) -> None:
        """What belongs to the whole chord."""
        for beam in element.findall("beam"):
            if beam.get("number", "1") == "1":
                self.facts["beam"].append(f"{where} {beam.text}")
        for notations in element.findall("notations"):
            for mark in notations:
                tag = mark.tag
                if tag in _MARKS:
                    for sign in mark:
                        text = _words(sign.text)
                        value = sign.tag + _attributes(sign, "type") + (f" {text}" if text else "")
                        self.facts["dynamics" if tag == "dynamics" else "sign"].append(
                            f"{where} {value}"
                        )
                elif tag == "tuplet":
                    shown = "" if mark.get("bracket") != "no" else " no bracket"
                    shown += " no number" if mark.get("show-number") == "none" else ""
                    ratio = "/".join(
                        element.findtext(f"time-modification/{n}") or "?"
                        for n in ("actual-notes", "normal-notes")
                    )
                    value = f"start {ratio}{shown}" if mark.get("type") == "start" else "stop"
                    self.facts["tuplet"].append(f"{where} {value}")
                elif tag in ("slur", "glissando", "slide"):
                    if mark.get("type") != "continue":
                        dashed = " dashed" if mark.get("line-type") == "dashed" else ""
                        self.facts[tag].append(f"{where} {mark.get('type')}{dashed}")
                elif tag in ("fermata", "arpeggiate"):
                    turned = " inverted" if mark.get("type") == "inverted" else ""
                    self.facts["sign"].append(f"{where} {tag}{turned}")

    def harmony(self, element: ET.Element, measure: int, at: Fraction) -> None:
        at += Fraction(int(element.findtext("offset") or 0), self.divisions)
        root = element.findtext("root/root-step") or ""
        root += _ALTER.get(_number(element.findtext("root/root-alter")), "?")
        kind = element.find("kind")
        value = f"{root} {kind.text if kind is not None else ''}"
        if kind is not None and kind.get("text") == "":
            value += " bare"
        step = element.find("root/root-step[@text]")
        if step is not None:
            value += " small" if step.get("text") else " hidden"
        bass = element.find("bass")
        if bass is not None:
            alter = _ALTER.get(_number(element.findtext("bass/bass-alter")), "?")
            value += f" /{element.findtext('bass/bass-step')}{alter}"
            value += " small" if bass.find("bass-step[@text]") is not None else ""
            value += f" {bass.get('arrangement')}" if bass.get("arrangement") else ""
        for degree in element.findall("degree"):
            value += " " + " ".join(_words(e.text) for e in degree)
        where = f"m{measure}.s{self.staff(element)}@{_place(at)}"
        self.facts["harmony"].append(f"{where} {value}")

    def measure(self, element: ET.Element, number: int) -> None:
        position = onset = Fraction(0)
        voices: defaultdict[tuple[str, int], list[str]] = defaultdict(list)
        starts: dict[tuple[str, int], Fraction] = {}
        for child in element:
            if child.tag == "attributes":
                self.attributes(child, number, position)
            elif child.tag in ("backup", "forward"):
                step = Fraction(int(child.findtext("duration") or 0), self.divisions)
                position += step if child.tag == "forward" else -step
            elif child.tag == "direction":
                self.direction(child, number, position)
            elif child.tag == "sound":
                shift = Fraction(int(child.findtext("offset") or 0), self.divisions)
                self.sound(child, number, f"m{number}.s{self.first}@{_place(position + shift)}")
            elif child.tag == "harmony":
                self.harmony(child, number, position)
            elif child.tag == "barline":
                self.barline(child, number)
            elif child.tag == "note":
                chord = child.find("chord") is not None
                grace = child.find("grace")
                onset = onset if chord else position
                staff = self.staff(child)
                head = self.note(child, f"m{number}.s{staff}@{_place(onset)}")
                key = (child.findtext("voice") or "1", staff)
                starts.setdefault(key, onset)
                if chord and voices[key]:
                    before, _, value = voices[key][-1].rpartition(":")
                    voices[key][-1] = f"{before}+{head}:{value}"
                    continue
                value = _TYPES.get(child.findtext("type") or "", "")
                value = (value or "1") + "." * len(child.findall("dot"))
                token = f"{head}:{value}"
                if grace is not None:
                    token = ("g/" if grace.get("slash") == "yes" else "g") + token
                if any(t.get("type") == "start" for t in child.iterfind("notations/tied")):
                    token += "~"
                if child.get("print-object") == "no":
                    token = f"({token})"
                voices[key].append(token)
                if grace is None:
                    position += Fraction(int(child.findtext("duration") or 0), self.divisions)
        for (_voice, staff), tokens in voices.items():
            start = starts[_voice, staff]
            where = f"m{number}.s{staff}" + (f"@{_place(start)}" if start else "")
            self.facts["notes"].append(f"{where} {' '.join(tokens)}")


def _breaks(root: ET.Element, facts: Facts) -> None:
    for number, measure in enumerate(root.findall("part[1]/measure"), start=1):
        shown = measure.find("print")
        if shown is not None and "yes" in (shown.get("new-page"), shown.get("new-system")):
            kind = "page" if shown.get("new-page") == "yes" else "system"
            facts["break"].append(f"m{number} {kind}")


def _describe(described: ET.Element, part: str, facts: Facts) -> None:
    """Names and instruments of one `<score-part>`. Volume 80 and pan 0 are what NotePad writes
    where the file stores none, so they are no facts of the file."""
    name = described.find("part-name")
    if name is not None and name.get("print-object") != "no" and _words(name.text):
        facts["part name"].append(f"{part} {_words(name.text)}")
    short = _words(described.findtext("part-abbreviation"))
    if short:
        facts["short name"].append(f"{part} {short}")
    for sound in described.findall("midi-instrument"):
        values = []
        for field in ("midi-channel", "midi-program", "midi-unpitched", "volume", "pan"):
            if value := sound.findtext(field):
                values.append(f"{field.removeprefix('midi-')} {_number(value)}")
        line = ", ".join(values).removesuffix(", volume 80, pan 0")
        title = described.findtext(f"score-instrument[@id='{sound.get('id')}']/*") or ""
        facts["instrument"].append(f"{part} {_words(title)}: {line}")


def observe(xml: bytes) -> Facts:
    """Every fact of a MusicXML document, by kind; each kind sorted."""
    root = fromstring(xml)
    facts: defaultdict[str, list[str]] = defaultdict(list)
    listing: dict[str, ET.Element] = {}
    groups: dict[str, str] = {}
    order: list[str] = []
    for item in root.iterfind("part-list/*"):
        number = item.get("number", "")
        if item.tag == "score-part":
            listing[item.get("id", "")] = item
            order.append(item.get("id", ""))
        elif item.get("type") == "start":
            line = item.findtext("group-barline") or "no"
            name = _words(item.findtext("group-name"))
            groups[number] = f"{len(order) + 1}-{{}} {item.findtext('group-symbol')} barline {line}"
            groups[number] += f" '{name}'" if name else ""
        elif number in groups:
            facts["group"].append(groups.pop(number).format(len(order)))
    whole: set[str] = set()
    staff = 1
    for count, part in enumerate(root.findall("part"), start=1):
        described = listing.get(part.get("id", ""))
        if described is not None:
            _describe(described, f"p{count}", facts)
        walker = _Part(facts, staff, whole)
        for place, measure in enumerate(part.findall("measure"), start=1):
            walker.measure(measure, place)
        facts["measures"] = [str(len(part.findall("measure")))]
        staff += walker.staves
    facts["staves"].append(str(staff - 1))
    facts["parts"].append(str(len(order)))
    for credit in root.findall("credit"):
        words = _words(" ".join(w.text or "" for w in credit.findall("credit-words")))
        if words:
            facts["credit"].append(f"page {credit.get('page', '1')} {words}")
            for piece in credit.findall("credit-words"):
                if style := _style(piece):
                    facts["style"].append(f"{_words(piece.text)}: {style}")
    _breaks(root, facts)
    return {kind: sorted(lines) for kind, lines in facts.items() if lines}
