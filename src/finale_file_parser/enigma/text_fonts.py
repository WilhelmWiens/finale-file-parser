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

__all__ = ["is_symbol_font_text", "remap_cyrillic_fonts"]

_FONTS = ("murmansk",)
"""Lower-case prefixes of the font names this applies to."""

_LAYOUT = {
    **dict(zip("qwertyuiop[]asdfghjkl;'zxcvbnm,", "йцукенгшщзхъфывапролджэячсмитьб", strict=True)),
    **dict(zip('QWERTYUIOP{}ASDFGHJKL:"ZXCVBNM<', "ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБ", strict=True)),
    ">": ",",
    "=": "ё",
}
"""ЙЦУКЕН by key position. `.` is deliberately absent: it stays a full stop."""

_COMMAND = re.compile(r"(\^[A-Za-z]+\([^)]*\))")
_FONT = re.compile(r"\^font\(([^,)]*)")


def remap_cyrillic_fonts(markup: str) -> str:
    """Return `markup` with text runs in a keyboard-mapped Cyrillic font turned into Cyrillic.

    Commands (`^size(12)`, `^efx(plain)`, `^font(...)`) pass through untouched, and
    only the text between a matching `^font` and the next one is remapped.
    """
    out: list[str] = []
    mapped = False
    for part in _COMMAND.split(markup):
        font = _FONT.match(part)
        if font is not None:
            mapped = font.group(1).strip().lower().startswith(_FONTS)
            out.append(part)
        elif mapped and not _COMMAND.fullmatch(part):
            out.append("".join(_LAYOUT.get(char, char) for char in part))
        else:
            out.append(part)
    return "".join(out)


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
