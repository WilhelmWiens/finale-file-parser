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
from collections.abc import Mapping

__all__ = ["is_symbol_font_text", "remap_cyrillic_fonts"]

_FONTS = ("murmansk", "cyrillic", "vremya")
"""Lower-case prefixes of the font names this applies to. `Cyrillic` and `Cyrillic-Normal` set
the titles of 7 reference pairs, and the map gives each reference's words (`{hbcnjc djcrhtc` ->
`Христос воскрес`); `VremyaFLF` reads `Jgecnttn cfl` -> `Опустел сад` in one file. Not
`CyrilloSSK` and the like, which the prefix does not match, and not `AGOptimaCyr`, which holds
cp1251 bytes."""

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
            mapped = name.strip().lower().startswith(_FONTS)
            out.append(part)
        elif mapped and not _COMMAND.fullmatch(part):
            out.append("".join(_LAYOUT.get(char, char) for char in part))
        else:
            out.append(part)
    return "".join(out)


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


def is_symbol_font_text(markup: str) -> bool:
    """Is this text set, from its first font command, in a music-symbol font?

    Such a run is glyphs, not words, so it must not be read as lyrics.
    """
    font = _FONT.search(markup)
    return font is not None and font.group(1).strip().lower().startswith(_SYMBOL_FONTS)
