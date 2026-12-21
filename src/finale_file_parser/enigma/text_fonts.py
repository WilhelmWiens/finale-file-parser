"""Font-dependent text in a `.mus`: keyboard-mapped Cyrillic, and symbol-font runs.

A Finale text run names its font (`^font(MurmanskFLF,8392)`), and some Russian fonts
keep their Cyrillic glyphs at the code points of the Russian *keyboard layout*, so
the file holds Latin letters: `ytn` is `нет`, typed with the keys that print `н`,
`е`, `т` on a ЙЦУКЕН keyboard. Read as plain text that is gibberish, and nothing in
the file but the font name says otherwise.

Only fonts listed in `_FONTS` are remapped. Evidence is one file, "Bin ich zu
schwach (Rus.)", whose verses are set in `MurmanskFLF`; with the table below its
words read as Russian (`pyf-tn Ujc-gjlm` -> `зна-ет Гос-подь`, `,jkm` -> `боль`).
Two punctuation choices are inferred from the same text, not known: `>` is used
where a comma belongs (`Ujc-gjlm>` -> `Господь,`) and `.` where a full stop does,
so both become punctuation rather than the letters `ю` / `Ю`; `,` is the letter
`б` (`xnj,` -> `чтоб`); and `=` is `ё` (`dc=.` -> `всё.`, the only reading that is a
word).

The same file has verse slots 7-9 set in a music-symbol font (`New_1`), whose text
reads `to ep t QO up z t w r eio` and is assigned to every note. That is not a lyric;
`is_symbol_font_text` recognises it by the font so the reader can drop it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar

__all__ = [
    "READINGS",
    "any_reading_chosen",
    "chosen_reading",
    "font_readings",
    "font_runs",
    "is_keyboard_font",
    "is_symbol_font_name",
    "is_symbol_font_text",
    "keyboard_cyrillic",
    "looks_keyboard_mapped",
    "read_run",
    "remap_cyrillic_fonts",
]

_FONTS = ("murmansk", "cyrillic", "vremya")
"""Lower-case prefixes of the font names this applies to. `Cyrillic` and `Cyrillic-Normal` set
the titles of 7 reference pairs, and the map gives each reference's words (`{hbcnjc djcrhtc` ->
`Христос воскрес`); `VremyaFLF` reads `Jgecnttn cfl` -> `Опустел сад` in one file. Not
`CyrilloSSK` and the like, which the prefix does not match, and not `AGOptimaCyr`, which holds
cp1251 bytes."""


def is_keyboard_font(font: str) -> bool:
    """Is `font` one that keeps Russian letters on the keys of a ЙЦУКЕН keyboard?

    By name: the prefixes in `_FONTS`, and the `…FLF` family (`MurmanskFLF`, `VremyaFLF`,
    `SvobodaFLF`, `GlasnostFLF-Demibold`: `Gtcyz vjkxbn` reads `Песня молчит`)."""
    name = font.strip().lower()
    return name.startswith(_FONTS) or re.search(r"flf\b", name) is not None


_LAYOUT = {
    **dict(zip("qwertyuiop[]asdfghjkl;'zxcvbnm,", "йцукенгшщзхъфывапролджэячсмитьб", strict=True)),
    **dict(zip('QWERTYUIOP{}ASDFGHJKL:"ZXCVBNM<', "ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБ", strict=True)),
    ">": ",",
    "=": "ё",
}
"""ЙЦУКЕН by key position. `.` is deliberately absent: it stays a full stop."""

_COMMAND = re.compile(r"(\^[A-Za-z]+(?:\([^)]*\))?|\^[^\x00-\x7f][\x01-\x11]{4})")
_FONT = re.compile(r"\^font\(([^,)]*)")
_NUMERIC_FONT = b"\x85"
"""The font command of the numeric dialect (2001 on): `^<0x85>` and four bytes, each a hex digit
plus one, most significant first, naming a font by its `FN` number."""


def remap_cyrillic_fonts(
    markup: str, fonts: Mapping[int, str] | None = None, encoding: str = "cp1252"
) -> str:
    """Return `markup` with text runs in a keyboard-mapped Cyrillic font turned into Cyrillic.

    Commands (`^size(12)`, `^efx(plain)`, `^font(...)`, `^end`) pass through untouched, and
    only the text between a matching font command and the next one is remapped. A numeric
    font command is resolved through `fonts` (the file's `FN` names by number); `encoding`
    is what the text was decoded with, to recognise the command's opcode byte.
    """
    out: list[str] = []
    mapped = False
    for part in _COMMAND.split(markup):
        font = _FONT.match(part)
        name = font.group(1) if font is not None else _numeric_font(part, fonts, encoding)
        if name is not None:
            mapped = is_keyboard_font(name)
            out.append(part)
        elif mapped and not _COMMAND.fullmatch(part):
            out.append("".join(_LAYOUT.get(char, char) for char in part))
        else:
            out.append(part)
    return "".join(out)


READINGS = ("latin", "keyboard", "cp1251")
"""How the text of one font can be read, for a user who knows better than the heuristic:
`latin` as stored (UTF-8, else the platform code page), `keyboard` through the ЙЦУКЕН key map,
`cp1251` as Windows Cyrillic bytes."""

_CHOSEN: ContextVar[Mapping[str, str] | None] = ContextVar("font_readings", default=None)


def _fold(font: str) -> str:
    return " ".join(font.lower().split())


@contextmanager
def font_readings(readings: Mapping[str, str]) -> Iterator[None]:
    """Read text in the named fonts as chosen (font name -> one of `READINGS`) while active.

    Fonts not named, and unknown readings, keep the heuristic.
    """
    token = _CHOSEN.set({_fold(k): v for k, v in readings.items() if v in READINGS})
    try:
        yield
    finally:
        _CHOSEN.reset(token)


def chosen_reading(font: str) -> str | None:
    """The reading chosen for `font` by an active `font_readings`, if any."""
    chosen = _CHOSEN.get()
    return chosen.get(_fold(font)) if chosen else None


def any_reading_chosen() -> bool:
    """Is a `font_readings` with at least one font active?"""
    return bool(_CHOSEN.get())


_FONT_COMMAND_BYTES = re.compile(rb"\^font\(([^,)]*)[^)]*\)|\^\x85([\x01-\x11]{4})")


def font_runs(raw: bytes, fonts: Mapping[int, str] | None = None) -> list[tuple[str, bytes]]:
    """`raw` cut at each font command: (font name, bytes from that command to the next).

    Text before the first command has the font "". A numeric command (`^<0x85>` and four digit
    bytes) is named through `fonts`; one it lacks has the font "".
    """
    out: list[tuple[str, bytes]] = []
    font, start = "", 0
    for match in _FONT_COMMAND_BYTES.finditer(raw):
        if match.start() > start:
            out.append((font, raw[start : match.start()]))
        if match.group(1) is not None:
            font = match.group(1).decode("latin-1").strip()
        else:
            number = sum((b - 1) << (4 * (3 - i)) for i, b in enumerate(match.group(2)))
            font = (fonts or {}).get(number, "")
        start = match.start()
    if start < len(raw):
        out.append((font, raw[start:]))
    return out


def keyboard_cyrillic(text: str) -> str:
    """`text` through the ЙЦУКЕН key map, markup commands untouched."""
    return "".join(
        part if _COMMAND.fullmatch(part) else "".join(_LAYOUT.get(c, c) for c in part)
        for part in _COMMAND.split(text)
    )


def read_run(run: bytes, reading: str, fallback: str) -> str:
    """One font run decoded the way `reading` says (see `READINGS`)."""
    if reading == "cp1251":
        return run.decode("cp1251", errors="replace")
    try:
        text = run.decode("utf-8")
    except UnicodeDecodeError:
        text = run.decode(fallback, errors="replace")
    return keyboard_cyrillic(text) if reading == "keyboard" else text


_VOWELS = set("aeiouyäöüAEIOUYÄÖÜ")


def looks_keyboard_mapped(text: str) -> bool:
    """Does Latin text look like Russian typed on a ЙЦУКЕН keyboard?

    Russian vowels sit on the keys `f t b j e s ' . z`, so its words have few Latin vowels:
    `Rfpybkb hbcnf` has one in twelve letters, German and English text about two in five
    (`ich zu für den` as much as `schwach Kampf` count). Abbreviations (`Trp.`, `Hrn.`: four
    letters or fewer before a full stop) are left out.
    """
    words = [
        w
        for w in re.findall(r"[A-Za-z\[\];'<>{}]+\.?", text)
        if sum(c.isalpha() for c in w) >= 2  # noqa: PLR2004
        and not (w.endswith(".") and len(w) <= 5)  # noqa: PLR2004
    ]
    letters = [c for w in words for c in w if c.isalpha()]
    return len(letters) >= 12 and sum(c in _VOWELS for c in letters) / len(letters) < 0.2  # noqa: PLR2004


def _numeric_font(part: str, fonts: Mapping[int, str] | None, encoding: str) -> str | None:
    """The font a numeric `^<0x85>` command names, "" if `fonts` lacks it; None for any other
    part."""
    if fonts is None or len(part) != 6 or part[0] != "^":  # noqa: PLR2004 -- ^, opcode, 4 digits
        return None
    try:
        if part[1].encode(encoding) != _NUMERIC_FONT:
            return None
    except UnicodeEncodeError:
        return None
    if not all("\x01" <= c <= "\x11" for c in part[2:]):
        return None
    number = sum((ord(c) - 1) << (4 * (3 - i)) for i, c in enumerate(part[2:]))
    return fonts.get(number, "")


_SYMBOL_FONTS = ("petrucci", "maestro", "new_1", "opus", "sonata", "engraver")
"""Lower-case prefixes of music-symbol fonts. `New_1` is the one seen in a real file;
the rest are Finale's own and the usual engraving fonts, named from their wide use,
not from a file here."""


def is_symbol_font_name(font: str) -> bool:
    """Is `font` a music-symbol font, whose text is glyphs rather than words?"""
    return font.strip().lower().startswith(_SYMBOL_FONTS)


def symbol_font_of_text(markup: str) -> str:
    """The music-symbol font a text is set in from its first font command, else ''."""
    font = _FONT.search(markup)
    if font is not None and font.group(1).strip().lower().startswith(_SYMBOL_FONTS):
        return font.group(1).strip()
    return ""


def is_symbol_font_text(markup: str) -> bool:
    """Is this text set, from its first font command, in a music-symbol font?

    Such a run is glyphs, not words, so it must not be read as lyrics.
    """
    font = _FONT.search(markup)
    return font is not None and font.group(1).strip().lower().startswith(_SYMBOL_FONTS)
