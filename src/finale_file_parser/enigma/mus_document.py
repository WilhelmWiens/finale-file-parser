"""Build an `EnigmaDocument` from a legacy `.mus` file.

The adapter that closes the loop on `docs/DECISIONS.md`'s hub-and-shape: the
`.mus` pools hold the same record model `parse_enigma` builds from a `.musx`, so
translating them into `Record`s makes every module downstream -- `locate_entries`,
`read_entry`, `time_signatures`, `build_score`, `to_musicxml` -- work on a `.mus`
without a line of change. There is no second pipeline to keep in step.

    read_mus_document(path) -> EnigmaDocument -> build_score -> to_musicxml

**This is an MVP: it translates only the record types whose payloads are
decoded.** What that covers, and what it does not, is the whole of
`UNTRANSLATED` below -- read it before trusting a `.mus`-derived score. Nothing
here guesses at an undecoded layout; a record type this module does not
understand is absent from the document rather than present and wrong, because a
missing part name is obvious and a fabricated one is not.

Translated:

| pool | tag | fields |
| --- | --- | --- |
| entries | `entry` | via `read_mus_entry_records` |
| others | `frameSpec` (146) | `startEntry`, `endEntry` |
| others | `measSpec` (176) | `keySig.key`, `beats`, `divbeat`, the +10 flags byte |
| details | `gfhold` (1044) | `clefID`, `frame1`, `frame2` |
| options | `clefOptions` (109) | the clef table: `adjust`, `clefChar`, `clefYDisp`, `shapeID` |
| details | `tupletDef` (1072) | `symbolicNum`, `symbolicDur`, `refNum`, `refDur` |
| others | `staffSpec` (231) | `transposition.keysig.adjust` only — see below |
| others | `instUsed` (159) | `inst` per 24-byte slot — the staff layout order |
| details | `lyrDataVerse` (1108) | `lyricNumber`, `syll`, `wext`, per 20-byte group |
| details | `articAssign` (1009) | `articDef` |
| others | `articDef` (121) | `charMain` — at +0 (2011) or +2 (2012) |
| others | `repeatBack` (203) | `actuate` — Finale's "Total Passes" |
| others | `repeatEndingStart` (204) | presence only; the bracket's extent comes from `barEnding` |
| others | `repeatPassList` (206) | `act` — the passes the ending is taken on, a u16 array |
| details | `staffGroup` (1057) | `startInst`, `endInst`, `bracket.id`, `fullID`, the barline bit |
| texts | `verse` | the `^verse(N)…^end` sections of the text stream |
| texts | `expression` | the `^expression(N)…^end` sections of the same stream |
| texts | `fileInfo` | title (1), composer (2), copyright (3) |
| others | `textExprDef` (241) | `textIDKey`, `value`, `descStr` |
| others | `measExprAssign` (177) | `textExprID`, `staffAssign`, offsets; per 24-byte slot |

Every field above is confirmed against paired `.musx` files; see
`docs/formats/mus-binary-notes.md` for the evidence behind each.
"""

from __future__ import annotations

import bisect
import math
import os
import re
from dataclasses import dataclass, replace

from finale_file_parser.enigma.document import (
    DetailsPool,
    EnigmaDocument,
    EntriesPool,
    OptionsPool,
    OthersPool,
    Pool,
    Record,
    TextsPool,
    field_int,
)
from finale_file_parser.enigma.metronome import parse_metronome
from finale_file_parser.enigma.models import CorruptScoreError
from finale_file_parser.enigma.mus_details import (
    TAG_ARTIC_ASSIGN,
    TAG_GFHOLD,
    TAG_LYRIC_VERSE,
    TAG_STAFF_GROUP,
    TAG_TUPLET_DEF,
    MusDetailRecord,
    entry_key,
    read_mus_details,
)
from finale_file_parser.enigma.mus_entries import read_mus_entry_records
from finale_file_parser.enigma.mus_others import (
    OPTIONS_CMPER,
    TAG_ARTIC_DEF,
    TAG_CLEF_OPTIONS,
    TAG_FRAME_SPEC,
    TAG_INST_USED,
    TAG_MEAS_EXPR_ASSIGN,
    TAG_MEAS_SPEC,
    TAG_REPEAT_BACK,
    TAG_REPEAT_ENDING_START,
    TAG_REPEAT_PASS_LIST,
    TAG_STAFF_SPEC,
    TAG_TEXT_EXPR_DEF,
    MusOther,
    read_mus_others,
)
from finale_file_parser.enigma.mus_payload import ByteOrder, read_mus_pools, read_mus_streams
from finale_file_parser.enigma.mus_rows import MusRowRecord, MusRows, read_mus_rows
from finale_file_parser.enigma.music import duration_from_edu
from finale_file_parser.enigma.text import plain_text, staff_names
from finale_file_parser.enigma.text_fonts import (
    any_reading_chosen,
    chosen_reading,
    font_runs,
    is_symbol_font_name,
    looks_keyboard_mapped,
    read_run,
    remap_cyrillic_fonts,
)
from finale_file_parser.formats.dynamics import DYNAMICS, dynamic_for
from finale_file_parser.ir import MetronomeMark
from finale_file_parser.version import mus as mus_header

__all__ = ["UNTRANSLATED", "read_mus_document"]

UNTRANSLATED = (
    "Smart shapes in a .mus: type 14 (trill) IS read as a trill mark on the nearest note -- see "
    "enigma.trills; its extension line (`<wavy-line>`) is not, the file's words do not say when "
    "the reference draws one.",
    "Slur direction (above/below) and notehead changes (`CN`, a size percentage) in a .mus are "
    "not read: see the 'LEFT OUT' entry in docs/DECISIONS.md for the evidence.",
    "Tempo in a .mus: `AC` (playback tempo changes) IS read as absolute quarter-note bpm and "
    "exported as a hidden metronome plus `<sound tempo>` on the top part -- see enigma.tempo. "
    "Not read: relative changes (flag bit 0: a percentage of the tempo in force), flag bit "
    "0x8000 (meaning unknown, ignored), a beat unit other than the quarter (the record names "
    "none), and the 2011-era tempo record. No paired .musx or oracle covers an `AC`; the "
    "scale is checked by two files whose tempi come out as exactly 60.0 and 80.0 bpm.",
    "Chord symbols in a .mus: `CH` (chord on an entry, root/bass/suffix) with `IV` (suffix "
    "characters) and `IK` (suffix playback) ARE read -- see enigma.chords. Not read: the .musx "
    "reading (none exists), learned chords (`hC`), chord roots with unexplained flag bits, "
    "chords not shown on the page, the suffix's own text where its font is a symbol font "
    "(the quality comes from the playback intervals instead), and the chord's position offset. "
    "No paired .musx or oracle was available: the roots are checked only against the harmony of "
    "the pieces themselves (D A D Bm in D major).",
    "staffSpec part names: the names ARE in the file -- text stream 3 carries "
    "them as ^block(N) sections, and staffSpec +30 selects one. What is missing "
    "is the FIXED TABLE from that id to the block number. This entry has twice "
    "described the unknown as a per-document base; that was wrong both times. "
    "The mapping does not vary by document: name id 2 selects block 30 in ten "
    "documents of ten different pieces, and across 25 anchors no id ever "
    "selects two blocks. The delta looked document-dependent only because "
    "different documents use different ids. Nine ids are known (2->30, 89->20, "
    "91/92/93->22, 94/95->24, 97->26, 98->37), which is enough to show the "
    "answer is a many-to-one table and far too few to ship one -- fitting a "
    "formula to nine points would repeat the palette trap. This closes when "
    "more paired documents cover more ids, or Finale's own table is obtained "
    "from outside this corpus; it does not close by looking harder at these "
    "files. Parts still fall back to positional names. See "
    "docs/formats/mus-staff-names.md.",
    "Bibliographic metadata in a 2001-2005 .mus. The 2011-era text stream "
    "carries tagged fileInfo sections, and kinds 1, 2 and 3 are read as title, "
    "composer and copyright. None of the 139 DCL-era text streams carries a "
    "fileInfo section. Those files may carry text in the fixed preamble block, "
    "but its field boundaries are only approximate and are not read, so a "
    "DCL-derived Score still has empty bibliographic metadata.",
    "Instrument-derived clefs: where a gfhold stores clefID 0 it means 'use the "
    "staff's defaultClef', and for some staves the .mus stores 0 there too while "
    "the .musx materialises a real clef. Those measures come out treble. Same "
    "root cause as the transposition gap above -- the value lives with the "
    "instrument, not in the file.",
    "measSpec display time signatures (useDisplayTimesig, dispBeats, dispDivbeat).",
    "Expressions in a 2001-2005 document. The 2011 era IS read -- others 241 is "
    "the definition and 177 the assignment, giving 3,022 markings across 186 "
    "documents that agree with the paired .musx on 1,464 of 1,476 "
    "(staff, measure, marking) triples. The DCL era spells them ^DT and ^DY. "
    "Only one DT field is decoded: the uint16 playback value at +4, confirmed "
    "434 times out of 434 by the record's own description, which states the "
    "velocity in words. DT's remaining offsets do not reproduce the 2011 layout "
    "-- no offset separates the 'Below Staff' descriptions from the rest -- and "
    "^DY is not decoded at all, so a DCL document carries no expressions rather "
    "than guessed ones. See docs/formats/expressions-and-dynamics.md.",
    "Expression category and layer, in every .mus era. The 241 record's "
    "categoryID is not identified (its best offset agrees 20.3% of the time, "
    "which is noise) and layer collides with staffAssign at +8. A .mus "
    "expression therefore reports no category and no layer. Its dynamics are "
    "still named, from descStr, which is the stronger signal anyway.",
    "Final barlines: measSpec's flags byte at +10 holds the barline style in its "
    "high nibble, and 1 (normal) and 2 (double) ARE read -- see enigma.barlines. "
    "A final bar is not: nibble 3 is the obvious reading and it does not occur "
    "once in 8,540 measures across all 238 corpus .mus documents -- re-derived, "
    "and the DCL cohort's 4,113 measures had never been measured for it -- so "
    "nothing checks a guess. A .mus therefore ends a piece with an ordinary barline where the "
    ".musx draws a final one.",
    "Staff group names: a staffGroup's fullID IS recovered, but resolving it "
    "needs the textBlock -> blockText chain, which a .mus does not supply -- "
    "the same missing chain as staffSpec part names. Groups therefore come out "
    "unnamed rather than labelled with a raw block number. 26 of the 95 paired "
    "documents carry a group, and the ones differing from their .musx in "
    "nothing but the name are pinned as GROUP_NAME_ONLY_DIFFERENCES.",
    "Staff layout order in a 2001-2005 .mus: the 2011 tag IS identified (159, "
    "see mus_others.TAG_INST_USED) and read, so a 2011 .mus now lays its staves "
    "out in score order rather than numeric order. The DCL era carries an ETF "
    "^Iu row, which is very likely the same record, but that cohort has no "
    "paired .musx anywhere -- so there is nothing to check a slot layout "
    "against, and this reader does not guess at one. A 2001-2005 document whose "
    "staves are laid out out of order therefore still comes out numerically.",
    "Percussion in a 2001-2005 .mus. The DCL palette IS read: ^DL names each "
    "map, ^DF(map,input-note) gives playback MIDI, staff position and raw "
    "appearance words, and all 18,647 ^DN note names join to an exact ^DF key. "
    "What is not identified is the record that selects one of those 1,282 maps "
    "for a staff or assigns a map input to an entry note. A DCL-derived Score "
    "therefore still treats percussion as pitched music. See "
    "enigma.mus_percussion and docs/ARCHITECTURE.md.",
    "Mirror transposition: Finale's Mirror Tool appears to let a mirrored "
    "staff carry its own transposition or octave displacement. Mirrors "
    "themselves ARE read -- an entry holds a location per placement and the "
    "music is built onto every staff that displays it -- but no field carrying "
    "a per-mirror offset has been identified, and the only corpus document "
    "where a mirror reaches the score has both staves transposing by zero. So "
    "nothing here can test one, and fitting an offset to a single point would "
    "be a guess. A mirror is therefore read as the same music in both places, "
    "which is right for this corpus and may be incomplete in general. "
    "Pinned as MIRRORED_ENTRIES.",
    "Text repeats (Fine, D.C. al Coda): the words are read -- `RT` is the palette and `RU` "
    "(cmper = measure, the uint16 at +6 of each 12-byte incidence = the `RT` number) the "
    "assignment, checked against Finale NotePad 2012 on `G_Gnade.mus` (Fine at 24, D.S. al "
    "Fine at 56, segno at 9) -- but the jump's action and target, and which staves show the "
    "mark (NotePad shows it on 2 of 3 parts there, on 1 of 5 in `Das große Wunder`), are not.",
    "Repeat jumps: repeatBack's target/trigger/action, and textRepeatAssign's "
    "action/target, describe where a repeat sends the player rather than what is "
    "printed. Neither container reads them, so both are equally silent -- a "
    "missing feature rather than a .mus gap.",
    "Fingering fonts: articDef's fontMain cannot be read from a .mus -- its "
    "offset moves within the 2011 era, and the best single offset matches only "
    "363 of 373 paired records. Fingerings themselves ARE read, from the "
    "character alone; see enigma.fingerings for why that is sufficient.",
    "Chorus and section lyrics: the .mus tag for lyrDataVerse is identified, but "
    "no paired corpus document uses a chorus or section track, so their tags are "
    "unknown and those lyrics are absent from a .mus-derived score.",
    "gfhold frame3-4 in a 2011 .mus: layers 3 and 4. Frames 1 and 2 are at "
    "payload +6 and +8, confirmed against the corpus. This entry used to say no "
    "corpus .musx carries a frame3 or frame4; that is wrong -- 141 frame3 and "
    "147 frame4 slots exist. What is true, and is the reason the next two slots "
    "stay a guess, is that NONE of them is in a PAIRED document: 0 of 95. A "
    ".musx with no .mus cannot verify a .mus offset. A 2011 document using "
    "layer 3 or 4 therefore leaves those entries "
    "unplaced, which locate_entries rejects as orphans -- a loud failure rather "
    "than a silent misplacement. The 2001-2005 rows reader does read all four "
    "slots; see _FRAME_LAYERS for why the number is the format's, not a guess.",
)
"""What a `.mus`-derived score does not yet carry, and the consequence of each.

Kept as data rather than prose so a caller can surface it, and so closing one
gap is a visible deletion here.
"""

_VERSION = "mus"
"""`EnigmaDocument.version` is the EnigmaXML schema version, which a `.mus` has
no equivalent of. A distinct value is better than a plausible-looking lie."""

_CLEF_ENTRY_STRIDE = {2011: 18, 2012: 20}
"""Bytes per clef-table entry, by the banner year that wrote the file.

The two eras lay the entry out differently, and the file says which it is --
the same era split `mus_payload` already uses to choose a codec. Deriving the
stride from the payload length instead would need the entry count assumed, and
324 and 360 are both divisible by 18 and 20, so the ambiguity is real.
"""

_CLEF_FIELD_OFFSETS = {
    18: {"adjust": 0, "clefChar": 2, "clefYDisp": 4, "shapeID": 8},
    20: {"adjust": 0, "clefChar": 2, "clefYDisp": 6, "shapeID": 10},
}
"""Field offsets within a clef entry, per stride. 2012 inserts two bytes after
`clefChar` and two more before `shapeID`; everything else is shared."""

_ARTIC_CHAR_OFFSET = {48: 0, 60: 2}
"""Where `charMain` sits in an `articDef` payload, by payload length.

The same era split as the clef table: 2011 writes 48 bytes with the character
first, 2012 writes 60 with two bytes ahead of it. Keyed by length rather than by
banner year because the length is right there and the two agree on every corpus
record -- 4,841 at 48 bytes, all 2011, and 311 at 60, all 2012.
"""

_ARTIC_DEF_REFERENCE = 0
"""Where an `articAssign` payload names its definition."""

_LYRIC_GROUP = 20
"""Bytes per verse assignment inside a `lyrDataVerse` payload."""

_LYRIC_NUMBER = 0
_LYRIC_SYLL = 2
_LYRIC_WEXT = 8
"""Word-extension flag; matches the `.musx` `wext` on every corpus assignment."""

_TEXT_STREAM = 3
"""The payload stream holding ETF tagged text (`^verse(1)...^end`)."""

_TEXT_SECTION = re.compile(
    rb"\^(verse|chorus|section|expression|fileInfo|block)\((\d+)\)(.*?)\^end", re.DOTALL
)
"""One tagged text section. The body keeps its markup; `plain_text` strips it."""

_FILE_INFO_TYPES = {b"1": "title", b"2": "composer", b"3": "copyright"}
"""The bibliographic kinds confirmed by exact text matches to paired `.musx`.

Kinds 6 and 7 each have one exact match to arranger and subtitle, respectively,
which is not enough evidence to ship either mapping. Kind 4 appears widely but
does not match the paired text exactly. Unknown kinds are omitted rather than
given plausible-looking names.
"""

_FALLBACK_ENCODING = {"MAC": "mac_roman", "WIN": "cp1252"}
"""What a text section is if it is not UTF-8.

Most corpus sections decode as UTF-8, but not all -- five verses in the paired
corpus are legacy 8-bit text -- and which legacy encoding depends on the
platform that wrote the file, which its header records.
"""

_STAFF_TRANSPOSITION = 20
"""Offset of `staffSpec`'s `transposition` field, per ETF's documented field
order (`... topBarlineOffset transposition instflag dw_wRest ...`)."""

_GROUP_BRACKET_ID = 10
_GROUP_ABBRV_ID = 22
_GROUP_BARLINE_BYTE = 21
_GROUP_BARLINE_BIT = 0x04
"""`staffGroup`'s "barlines run through the group" bit -- 0x0400 of the flag
word at +20.

Found by testing every (byte, bit) against the paired `.musx`, where it is the
only exact candidate. One negative example is thin on its own, but
`etfspec.pdf` corroborates it independently: its worked example reads
`flag: 1088 = 0x0440 (barline through all staves, connecting; normal barline
style)`, and 0x0400 is the bit that example sets."""

_MEAS_FLAGS = 10
_MEAS_AUX = 8
_TL_PAIRS = 3
"""`TL`: twelve bytes, three `(edu, 1)` pairs. `TU`: twelve bytes, two `(beats, 0, 1)` groups."""
_MEAS_COMPOSITE = 0x40
"""Bit of the `measSpec` word at +8: the time signature is **composite**, and `divbeat` is
the number of a `TL` record rather than a duration in EDU.

Evidence, 48 documents (40 sampled passing, 8 that failed with "division of N EDU is not a
notatable note value"): all 22 measures with the bit have a `TL` record numbered `divbeat`,
and none of 1,956 other measures does. `TL` holds up to three `(edu, 1)` pairs, one per group;
a `TU` record with the same number, when present, holds `(beats, 0, 1)` per group (3 + 4 quarter
beats is `TU` 3, 4 over `TL` 1024, 1024). Where there is no `TU`, `beats` is the whole count of
`TL`'s first unit. The measure's content agrees with the total on 20 of the 22 (6 to 7
quarters in `O gaspod, w malitwe`, 5/2 in `Ein Jubellied`, 9/2 and 6 in `Priwet wam
Christowa`); the two others are a pickup bar and a final bar of 6 quarters under 3 + 4."""
_MEAS_BARLINE_STYLES = {1: "normal", 2: "double"}
"""The flags byte's **high nibble** is the barline style, as `.musx` names it.

Paired documents agree on 3,960 ordinary measures and all 11 double bars, with
no counterexample. **`final` is deliberately absent**: nibble 3 would be the
obvious reading and it does not occur once in 4,427 measures across 99 `.mus`
documents, so there is nothing to check it against. See `enigma.barlines`."""

_MEAS_REPEAT_BITS = {"barEnding": 0x02, "bacRepBar": 0x04, "forRepBar": 0x08}
"""`measSpec`'s repeat-barline flags, all in the byte at +10.

Found by testing every (byte, bit) in the payload against the paired `.musx`:
each of the three has exactly one candidate that agrees on all 1,025 measures of
the 20 paired documents that use repeats, with no second candidate anywhere
close. That they land on three adjacent bits of one byte is the corroboration
the correlation alone would not give -- this is a flags byte, not three
coincidences. Its high nibble is the barline style (1 normal, 2 double), which
is deliberately not read: the paired corpus holds 11 double barlines and no
final one, which is too thin to commit to."""

_ALTERATION_MAGNITUDE = 0x07
_ALTERATION_SIGN = 0x08
"""The transposition's key alteration is its low nibble, read the way
`eeppd.txt` documents a note TCD's alteration: sign and magnitude, bit 3 being
the sign, not two's complement. Every corpus value is positive, so the two
readings agree here -- the TCD is what decides which to use, not the corpus."""

_CLEF_SIGNED = {"adjust", "clefYDisp"}
"""`clefChar` and `shapeID` are unsigned; the two displacements are not."""

_EMPTY: tuple[Record, ...] = ()


def read_mus_document(path: str | os.PathLike[str]) -> EnigmaDocument:
    """Read the `.mus` file at `path` as an `EnigmaDocument`.

    Raises:
        FileNotFoundError: no such path.
        CorruptScoreError: the payload does not decode, or a pool is missing or
            malformed.
    """
    try:
        others = read_mus_others(path)
        details = read_mus_details(path)
    except CorruptScoreError:
        # A 2001-2005 file stores its pools as ETF-tagged rows, which those two
        # readers refuse by design. Checked here rather than up front so the
        # common path stays one decode, and so the error a genuinely corrupt
        # 2011 file raises is still the one the caller sees.
        if any(pool.kind is not None for pool in read_mus_pools(path)):
            return _rows_document(path)
        raise
    return EnigmaDocument(
        version=_VERSION,
        header=Pool(records=_EMPTY),
        mappings=Pool(records=_EMPTY),
        options=OptionsPool(records=tuple(_options_records(others, _banner_year(path)))),
        others=OthersPool(
            records=tuple(
                _others_records(
                    others,
                    _FALLBACK_ENCODING.get(_banner_platform(path) or "", "cp1252"),
                )
            )
        ),
        details=DetailsPool(records=tuple(_details_records(details))),
        entries=EntriesPool(records=_positioned_rests_as_rests(read_mus_entry_records(path))),
        texts=TextsPool(records=tuple(_texts_records(path))),
    )


_FRAME_BASE_2001 = 4
_FRAME_BASE_2005 = 6
"""Where a `GF` record's frame array starts. The 2005 layout carries two more
bytes ahead of it, and the staff spec's incidence count is what tells the eras
apart -- three in a 2001 file, six in a 2005 one. See
`docs/formats/mus-dcl-container.md`."""

_GF_3X_FRAME = 0
_GF_3X_CLEF = 2
"""Where a Finale 3.x `GF` record keeps its one frame reference and its clef.

A 3.x `GF` is a single 10-byte incidence, not the 2001-2005 era's two or three:
`[frame1, clefID, ...]`. First read on one file (Finale 3.5): staff 1, measure *m*
holds `(m, 0, 0, 0, 0)` -- frame *m* with the default clef, 17 of 17 -- and staff 2
holds a single record `(0, 3, 0, 0, 0)`, no frame and clef 3, which is the bass clef
that staff's `staffSpec.defaultClef` already names. Since checked on the 3.5, 3.7 and 97
files of the NotePad sets: word 3 is the hold's creation number (`_CREATION_ORDER`), and a
later layer's frame is not in the record at all -- `LL` details rows name it where the file has them
(`_LATER_LAYERS`). See `docs/formats/mus-3x-container.md`."""

_DEAD_HOLDS = """Frame holds with no measure spec, dropped by `_rows_details`.

Seen in 3 of 3 examined files that failed with "gfhold places entries in measure N, which has
no measSpec key" (Finale 2001-2006): 4 to 10 holds on staff 32767 or after the last measure
of the piece, which has 13-17 measure specs."""

_LAST_BASE_4_YEAR = 2003
"""Banner years up to this put the frame reference at +4; later ones at +6."""

_FRAME_LAYERS = 4
"""Frame slots per `GF` record, one per Finale layer.

Four, not the two the 2011 reader takes: a fifth slot never resolves to a frame
in any corpus document, and reading the third and fourth reaches 1,058 entries
that two leave orphaned. Finale has four layers, so this is the format's own
number rather than a fitted one."""

_ROW_DATA = 12
"""Bytes of data in one `others` row, so `incidences` gives the payload's shape."""

_FRAME_START_TIME = "startTime"
"""The field the leading incidence carries.

**The entry pair sits in a frame's LAST incidence.** Most `FR` records have one
incidence and the pair is the whole of it. 114 of 13,322 have two, and the first
holds a `startTime` in EDU -- a frame whose entries do not begin at the start of
its measure.

That is the format's own shape, not a reading of this corpus: a `.musx` does the
same thing. Exactly 15 `.musx` frameSpec cmpers carry more than one incidence and
exactly 15 records carry a `startTime`, its values 2048/3072/3584 all appearing
among the DCL leading blocks (1024, 1536, 2048, 2560, 3072, 3584, 5632 -- every
one a multiple of 512). `enigma.location` already reads that shape for the 2011
era: "a frame cmper can carry two, where the first is empty and the second holds
the entry chain".

This replaced a fallback that tried +0, then +12, and kept whichever named
entries the pool held. The two agree on all 13,306 frames the fallback resolved
and drop the same 16 -- so nothing moved, but the reader can now say which
reading is right rather than only which one worked.
"""


_POSITIONED_RESTS = """Entries whose NOTEBIT is clear are rests, though a note may give a position.

`mus_entries` keeps counting the note record of a rest moved off the midline (FLOATREST clear,
NOTEBIT clear), because the paired `.musx` reports one note there. Finale NotePad 2012's export of
the same files writes a rest: `In dem Herzen ist Ruh (2).MUS` has 57 such entries (ours 464 notes,
NotePad's 408; 407 once they are rests), `G_Gnade.mus` 32 (863 against 831), `AUFMERCR.MUS` 170
(1259 against 1089). Over the three sets the notes mean goes 0.989-0.993 to 0.995-1.000."""


def _positioned_rests_as_rests(entries: tuple[Record, ...]) -> tuple[Record, ...]:
    """`entries`, the ones marked `positionedRest` made rests (`_POSITIONED_RESTS`)."""
    out: list[Record] = []
    for record in entries:
        if "positionedRest" in record.fields:
            fields = {k: v for k, v in record.fields.items() if k not in ("note", "positionedRest")}
            fields["numNotes"] = "0"
            record = Record(tag=record.tag, attrs=record.attrs, text=record.text, fields=fields)
        out.append(record)
    return tuple(out)


def _rows_document(path: str | os.PathLike[str]) -> EnigmaDocument:
    """Build a document from a 2001-2005 file's ETF-tagged rows.

    Its pools hold the same records as the 2011 era at the same offsets -- the
    2011 binary *is* the ETF layout -- so only the byte order and the framing
    differ, and the field decoders above are shared rather than reimplemented.
    """
    rows = read_mus_rows(path)
    legacy = _is_3x(path)
    if not any(tag == "GF" for tag, _, _ in rows.details):
        # No frame holds means nothing places music on a staff. Three corpus
        # documents are like this, and all three also carry an empty entry pool:
        # they are blank scores. Building one yields a Score with no parts,
        # which is not valid MusicXML and is worse than saying so.
        raise CorruptScoreError(f"{path} has no frame holds; the document carries no music")
    entries = _positioned_rests_as_rests(read_mus_entry_records(path))
    original = {int(record.attrs["entnum"]): record for record in entries}
    dead = _unrenderable_hidden(entries)
    if dead:
        entries = _without_entries(entries, dead)
    live = {int(record.attrs["entnum"]) for record in entries}
    frames, dropped = _rows_frames(rows, live, original, dead)
    entries = _mended_links(entries, frames)
    base = _frame_base(path, rows)
    gfholds = _rows_details(rows, dropped, legacy_3x=legacy, frame_base=base)
    kept = _live_entries(entries, frames, gfholds)
    if entries and not kept and legacy and not dropped:
        # See `_UNNAMED_FRAMES`: holds that name no frame, taken in order.
        ranked = _rows_details(rows, dropped, legacy_3x=legacy, frame_base=base, ranked=frames)
        if ranked != gfholds:
            gfholds, kept = ranked, _live_entries(entries, frames, ranked)
    if legacy and kept:
        filled = _holds_by_measure_number(rows, gfholds, frames, entries)
        if filled != gfholds:
            gfholds, kept = filled, _live_entries(entries, frames, filled)
    if legacy:
        # See `_CREATION_ORDER`; a file no frame reaches gets the unanchored reading too.
        filled = _holds_by_creation_order(rows, gfholds, frames, entries, unanchored=not kept)
        if filled != gfholds:
            gfholds, kept = filled, _live_entries(entries, frames, filled)
        # See `_LAYOUT_ORDER`.
        filled = _holds_by_layout_order(rows, gfholds, frames, entries)
        if filled != gfholds:
            gfholds, kept = filled, _live_entries(entries, frames, filled)
        # See `_LATER_LAYERS`.
        filled = _later_layers_in_order(rows, gfholds, frames, entries)
        if filled != gfholds:
            gfholds, kept = filled, _live_entries(entries, frames, filled)
    if entries and not kept:
        # The pool holds music but no frame reaches any of it. Pruning would
        # leave an empty pool and `build_score` would return a Score with no
        # parts -- a silent nothing, which is worse than saying so. Three corpus
        # documents are like this: they carry a frame hold, so they do not fall
        # to the check above, but nothing it names resolves.
        raise CorruptScoreError(
            f"{path} has {len(entries)} entries but no frame reaches any of them"
        )
    fallback = _FALLBACK_ENCODING.get(_banner_platform(path) or "", "cp1252")
    texts = _with_expression_texts(
        rows, _texts_records(path, legacy_3x=legacy, fonts=_font_names(rows)), fallback
    )

    shape_words = _text_shape_articulations(rows, fallback)
    if shape_words:
        gfholds, texts, extra = _shape_words_as_expressions(gfholds, texts, shape_words)
    else:
        extra = ()
    others = _lift_silent_top_staff_marks(rows, tuple(_rows_others(rows, frames, legacy)), gfholds)
    others += extra
    others += _text_repeats(rows, fallback)

    def build(records: list[Record], credits: tuple[Record, ...] = ()) -> EnigmaDocument:
        return EnigmaDocument(
            version=_VERSION,
            header=Pool(records=_EMPTY),
            mappings=Pool(records=_EMPTY),
            options=OptionsPool(records=tuple(_rows_options(rows, legacy_3x=legacy))),
            others=OthersPool(records=(*others, *credits)),
            details=DetailsPool(records=tuple(gfholds)),
            entries=EntriesPool(records=kept),
            texts=TextsPool(records=tuple(records)),
        )

    # The page text is read against the staff names, so the document is built once without the
    # credits to read them from.
    names = {
        _fold(name)
        for each in staff_names(build(texts)).values()
        for name in (each.full, each.abbreviated)
    } - {""}
    full = _texts_with_credits(rows, texts, names, fallback, _header_file_info(path, fallback))
    info = {r.attrs.get("type", ""): r.text for r in full if r.tag == "fileInfo"}
    credits = _credit_records(_page_blocks(rows, texts, fallback), info) + _credit_records(
        _page_blocks(rows, texts, fallback, later=True), info, later=True
    )
    return build(full, tuple(credits))


_SCORE_WIDE_KINDS = 0x10 | 0x08
"""Bits of a `DT` definition's byte +11 that mark a tempo word (0x10: `Adagio`, `Tempo 1`) or a
rehearsal mark (0x08: `A`, `B`, also `Solo`/`a2` in some templates). The other values seen are
0x20 (other text: `rit.`, `simile`) and 0 (dynamics).

**Finale's part extraction makes these marks score-wide.** Many part files on the share are plain
copies of their score; two folders hold parts Finale really extracted (22 part files, every staff
still present). In those, each top-staff mark of kind 0x08 or 0x10 moved to staff 0 (201 of 201
incidences) and no mark of kind 0 or 0x20 did (0 of 2,600). The `DY` flag's high byte (0x08, 0x14
on the moved marks) echoes this but is confounded with the staff, so the kind byte is used."""


def _text_repeats(rows: MusRows, fallback: str) -> tuple[Record, ...]:
    """Text repeats ("Fine", "D.S. al Fine") as `enigma.jumps` reads them.

    `RT` is the palette of definitions (the words up to a NUL, in 12-byte rows) and `RU` the
    assignment: its cmper is the measure and each 12-byte incidence names its definition in the
    `uint16` at +6. In `G_Gnade.mus` the three `RU` rows (measures 9, 24, 56) name `RT` 7 (`%`,
    the segno glyph), 5 (`Fine`) and 2 (`D.S. al Fine`), and Finale NotePad 2012 exports the
    segno at measure 9, `Fine` at 24 and `D.S. al Fine` at 56. The jump's action and target are
    not read (see `jumps`).
    """
    out: list[Record] = []
    for (tag, cmper), record in rows.others.items():
        if tag == "RT":
            raw = record.payload.split(b"\x00")[0]
            if raw:
                out.append(
                    Record(
                        tag="textRepeatText",
                        attrs={"cmper": str(cmper)},
                        text="",
                        fields={"rptText": _decode(raw, fallback)},
                    )
                )
        elif tag == "RU":
            for inci in range(len(record.payload) // _ROWS_EXPR_SLOT):
                repnum = _u16(record.payload, inci * _ROWS_EXPR_SLOT + 6, rows.byte_order)
                if repnum:
                    flags = _u16(record.payload, inci * _ROWS_EXPR_SLOT + 10, rows.byte_order)
                    fields = {"repnum": str(repnum)}
                    if _text_repeat_top_only(flags):
                        fields["topOnly"] = "1"
                    out.append(
                        Record(
                            tag="textRepeatAssign",
                            attrs={"cmper": str(cmper), "inci": str(inci)},
                            text="",
                            fields=fields,
                        )
                    )
    return tuple(out)


def _lift_silent_top_staff_marks(
    rows: MusRows, others: tuple[Record, ...], gfholds: list[Record]
) -> tuple[Record, ...]:
    """`others`, with tempo and rehearsal marks on a top staff that has no music made score-wide.

    A band template keeps its woodwind staves when a piece uses only the brass; the empty top
    staff is not exported, and the tempo words placed on it (`Andante`, `Tempo 1` in `000 O
    godi.MUS`) went with it, where a MuseScore re-entry shows them in every part. This does what
    Finale's own part extraction does (`_SCORE_WIDE_KINDS`), and only when the top staff is
    silent: a top staff with music keeps its marks, as the score prints them there.
    """
    order = [
        field_int(r.fields.get("inst"))
        for r in sorted(
            (r for r in others if r.tag == "instUsed"),
            key=lambda r: field_int(r.attrs.get("inci")) or 0,
        )
    ]
    staves = [staff for staff in order if staff] or sorted(
        cmper for (tag, cmper) in rows.others if tag == "IS"
    )
    if not staves:
        return others
    top = staves[0]
    if any(
        hold.attrs.get("cmper1") == str(top) and any(k.startswith("frame") for k in hold.fields)
        for hold in gfholds
        if hold.tag == "gfhold"
    ):
        return others

    def lifted(record: Record) -> bool:
        if record.tag != "measExprAssign" or record.fields.get("staffAssign") != str(top):
            return False
        definition = rows.others.get(("DT", field_int(record.fields.get("textExprID")) or 0))
        if definition is None or len(definition.payload) < _ROWS_EXPR_SLOT:
            return False
        return bool(_u16(definition.payload, 10, rows.byte_order) >> 8 & _SCORE_WIDE_KINDS)

    return tuple(
        replace(record, fields={**record.fields, "staffAssign": "0"}) if lifted(record) else record
        for record in others
    )


_SHAPE_WORD_BASE = 20000
"""Expression numbers made up for the words an articulation shape draws
(`_text_shape_articulations`); no `DT` of a file reaches them (the corpus maximum is 400)."""

_SHAPE_TEXT_TAGS = frozenset({b"os", b"fs", b"cd", b"ts"})
"""Shape instructions a text-only shape holds: start object, font, draw character, end object."""

_CHARSET_CYRILLIC = 0xCC
"""First byte of an `FN` row: the font's Windows character set (204, `RUSSIAN_CHARSET`).

NotePad reads an expression's text in such a font as Windows-1251 (`\xe02` is `а2` with a
Cyrillic а in 8 of 8 files whose font has it, `à2` in the 8 files whose font has charset 0)."""


def _font_charsets(rows: MusRows) -> dict[int, int]:
    return {
        cmper: record.payload[0]
        for (tag, cmper), record in rows.others.items()
        if tag == "FN" and record.payload
    }


def _text_shape_articulations(rows: MusRows, fallback: str) -> dict[int, str]:
    """Articulation definitions (`IX`) that draw a word, by number: the word.

    A band-template file defines `a2` (and `Solo`, `Tutti`, `.`) as an **articulation whose
    shape is text**: `IX` +32 names a shape (`SD`), its instruction list (`SL`) is font + one
    draw-character instruction per letter and its data (`SB`) holds the font number and the
    characters. NotePad 2012 exports an entry's use of it (`IM`) as `<words>`, and no
    articulation. Only a shape of those four instruction kinds in a text font counts: the
    shapes in `Maestro` (`Ùi`) and the drawn ones (lines, curves) are marks.
    """
    names = _font_names(rows)
    charsets = _font_charsets(rows)
    out: dict[int, str] = {}
    for (tag, number), record in rows.others.items():
        if tag != "IX" or len(record.payload) < _IX_SHAPE_AT + 2:
            continue
        shape = rows.others.get(("SD", _u16(record.payload, _IX_SHAPE_AT, rows.byte_order)))
        if shape is None or len(shape.payload) < 4:
            continue
        instructions = rows.others.get(("sL", _u16(shape.payload, 0, rows.byte_order)))
        data = rows.others.get(("sb", _u16(shape.payload, 2, rows.byte_order)))
        if instructions is None or data is None:
            continue
        values = [
            int.from_bytes(data.payload[at : at + 4], rows.byte_order, signed=True)
            for at in range(0, len(data.payload) - 3, 4)
        ]
        word, font, position, plain = [], None, 0, True
        for at in range(0, len(instructions.payload) - 3, 4):
            code = bytes(instructions.payload[at : at + 2])
            if code == b"\0\0":
                break
            count = instructions.payload[at + 2]
            if code not in _SHAPE_TEXT_TAGS or position + count > len(values):
                plain = False
                break
            if code == b"fs":
                font = values[position]
            elif code == b"cd":
                word.append(values[position] & 0xFF)
            position += count
        name = names.get(font, "") if font is not None else ""
        if not plain or not word or not name or is_symbol_font_name(name):
            continue
        raw = bytes(word)
        if font is not None and charsets.get(font) == _CHARSET_CYRILLIC:
            # NotePad draws a character above 0x7F of such a font as `0` (`\xe0` + `2`: `02`).
            text = "".join(chr(b) if b < 0x80 else "0" for b in raw)  # noqa: PLR2004
        else:
            text = _decode(raw, fallback)
        if text.strip() and all(c.isprintable() for c in text):
            out[number] = text
    return out


_IX_SHAPE_AT = 32
"""Byte of an `IX` row that holds the number of the shape drawn for the articulation (its second
copy is at +34); 0 on the articulations drawn from a character."""


def _shape_words_as_expressions(
    holds: list[Record], texts: list[Record], words: dict[int, str]
) -> tuple[list[Record], list[Record], tuple[Record, ...]]:
    """Details with the word-drawing articulations made staff expressions on their entry.

    The articulation record goes (it would print an accent from the `IX` main character); a
    `staffExprAssign` of a made-up expression number takes its place, with a definition and a
    text of that number so that `enigma.expressions` prints it as words on the entry's note.
    """
    out: list[Record] = []
    for record in holds:
        definition = field_int(record.fields.get("articDef")) if record.tag == "articAssign" else 0
        if record.tag == "articAssign" and definition in words:
            entry = field_int(record.attrs.get("entnum")) or 0
            out.append(
                Record(
                    tag="staffExprAssign",
                    attrs={
                        "cmper1": str(entry >> 16),
                        "cmper2": str(entry & 0xFFFF),
                        "inci": f"{record.attrs.get('inci', '0')}s",
                    },
                    text="",
                    fields={"textExprID": str(_SHAPE_WORD_BASE + (definition or 0))},
                )
            )
        else:
            out.append(record)
    added_texts = [
        Record(
            tag="expression", attrs={"number": str(_SHAPE_WORD_BASE + number)}, text=text, fields={}
        )
        for number, text in words.items()
    ]
    definitions = tuple(
        Record(
            tag="textExprDef", attrs={"cmper": str(_SHAPE_WORD_BASE + number)}, text="", fields={}
        )
        for number in words
    )
    return out, [*texts, *added_texts], definitions


_PAGE_TEXT_BLOCK = 24
"""A `pT` block is two 12-byte incidences: `[TX id, x, y, first page, last page, flags]` then a
second incidence of placement detail (`^pT(1) 3 592 -904 1 1 0` in etfspec.pdf)."""


_STAFF_MARKS_AT = 23
_STAFF_NO_MARKS = 0x0A
"""Bits 0x02 and 0x08 of `IS` byte 23, both set: the staff does not show the marks that are
placed on every staff (section words, `rit.`). In the 14 staves of two files where NotePad's
parts lack marks that ours has on all (`Stille Nacht DA.MUS` staves 3, 6, 11: 0x0e; `So sehr hat
Gott die Welt geliebet.MUS`: 8 of 9 staves, 0x0e/0x0a) and in none of the 343 staves of 41 files
where the marks are on every part (byte 23 there: 0x00, 0x01, 0x04, 0x05, 0x06, 0x08). What the
two bits mean in Finale is not known."""

_SHIFT_RANGE = range(1, 9)
"""The offsets between a definition's number and its text's that `_shift_expression_texts` tries."""


def _shift_expression_texts(rows: MusRows, texts: list[Record]) -> list[Record]:
    """`texts` with the expression texts renumbered when the file's pool starts a few texts early.

    A definition (`DT` cmper n) is printed by the pool text of the same number -- in 385 of 389
    files whose dynamics can be told apart. In six files of the band-template family (the numeric
    `^<0x85>` markup; `000 Wenn dein Lebenslauf - mit Flöte.MUS`, `Kornett (Bb) 1`) the pool has
    three leading texts (`Solo`, `4`, `5`) before the library starts: the dynamics definitions
    1-7, whose playback levels are the ten graded levels, print the texts 4-10 (`f`, `F`, `P`,
    `p`, `pp`, ...) and `Moderato` (definition 14, level 100, kind tempo) is text 17. NotePad shows
    `Moderato` where the unshifted join gave the sforzando glyph. The offset is found from the
    dynamics (a definition of kind 0 whose level is one of the graded levels and whose text at
    the shifted number is that glyph), and taken only when at least three definitions agree and
    at least four times as many as at offset 0.
    """
    by_number = {
        int(r.attrs["number"]): plain_text(r.text)
        for r in texts
        if r.tag == "expression" and (r.attrs.get("number") or "").isdigit()
    }
    glyph_at = {
        velocity: dynamic.glyph
        for dynamic in DYNAMICS
        if (velocity := dynamic.velocity) is not None and len(dynamic.glyph) == 1
    }
    hits = dict.fromkeys((0, *_SHIFT_RANGE), 0)
    for (tag, cmper), record in rows.others.items():
        if tag != "DT" or len(record.payload) < _ROWS_EXPR_SLOT:
            continue
        level = _u16(record.payload, 4, rows.byte_order)
        if _u16(record.payload, 10, rows.byte_order) >> 8 or level not in glyph_at:
            continue
        for shift in hits:
            if by_number.get(cmper + shift) == glyph_at[level]:
                hits[shift] += 1
    best = max(_SHIFT_RANGE, key=lambda shift: hits[shift])
    if hits[best] < 3 or hits[best] < 4 * hits[0]:
        return texts
    out: list[Record] = []
    for text in texts:
        number = field_int(text.attrs.get("number")) if text.tag == "expression" else None
        if number is None:
            out.append(text)
        elif number > best:
            out.append(replace(text, attrs={**text.attrs, "number": str(number - best)}))
    return out


_KEY_MIN_HITS = 3
"""Dynamics that must agree before a file's `DT` keys are trusted over the definitions' numbers."""


def _key_expression_texts(rows: MusRows, texts: list[Record]) -> list[Record] | None:
    """`texts` renumbered by each definition's own key, or `None` when the file does not show one.

    The first `uint16` of a `DT` row is not a counter: it is the number of the pool text the
    definition prints, plus a constant that is the same all through one file (211 in the
    band-template family, 4 in `Ein Jubellied`, 0 in `Fröhlich, frölich ist das Volk Komprimiert`).
    Definition numbers follow the key only as long as nothing was deleted or added later. In
    `005 Kornett (Bb) 1  2.MUS` definitions 1-35 follow it at a shift of 3 and the ones after do
    not: 43-48 (keys 212, 213, 239-246) were added in gaps of the sequence, and the dynamics at
    30/31 (`Soli`, `Tutti`) printed `Risoluto` and `8`. The constant is found from the
    dynamics (a definition of kind 0 whose playback level is one of the graded levels and whose
    pool text is that glyph) and taken when at least three agree. A definition whose key names no
    text (`Ein Jubellied - 004 Cello.MUS` definition 20, key 42, `Pizz`; `Fröhlich ... Komprimiert`
    44-46, keys 75-77, `D.C. al Fine`, a text of 1x players, `Fine`) takes the next texts past the
    highest one a key names.
    """
    by_number = {
        int(r.attrs["number"]): plain_text(r.text)
        for r in texts
        if r.tag == "expression" and (r.attrs.get("number") or "").isdigit()
    }
    glyph_at = {
        velocity: dynamic.glyph
        for dynamic in DYNAMICS
        if (velocity := dynamic.velocity) is not None and len(dynamic.glyph) == 1
    }
    keys: dict[int, int] = {}
    hits: dict[int, int] = {}
    for (tag, cmper), record in rows.others.items():
        if tag != "DT" or len(record.payload) < _ROWS_EXPR_SLOT:
            continue
        keys[cmper] = _u16(record.payload, 0, rows.byte_order)
        level = _u16(record.payload, 4, rows.byte_order)
        if _u16(record.payload, 10, rows.byte_order) >> 8 or level not in glyph_at:
            continue
        for pooled, printed in by_number.items():
            if printed == glyph_at[level]:
                offset = keys[cmper] - pooled
                hits[offset] = hits.get(offset, 0) + 1
    if not hits:
        return None
    constant = max(hits, key=lambda k: hits[k])
    if hits[constant] < _KEY_MIN_HITS:
        return None
    by_key: dict[int, list[int]] = {}
    keyless: list[int] = []
    for cmper, key in sorted(keys.items(), key=lambda item: item[1]):
        if key - constant in by_number:
            by_key.setdefault(key - constant, []).append(cmper)
        else:
            keyless.append(cmper)
    # A definition made after the pool was last renumbered has a key past it: it prints the next
    # texts that no definition claims, in key order.
    spare = (n for n in sorted(by_number) if n > max(by_key, default=0))
    for cmper, pooled in zip(keyless, spare, strict=False):
        by_key.setdefault(pooled, []).append(cmper)
    out: list[Record] = []
    for item in texts:
        number = field_int(item.attrs.get("number")) if item.tag == "expression" else None
        if number is None:
            out.append(item)
            continue
        out.extend(
            replace(item, attrs={**item.attrs, "number": str(cmper)})
            for cmper in by_key.get(number, ())
        )
    return out


def _text_fits(kind: int, level: int, flavour: int, text: str) -> int:
    """+1 when `text` is what a `DT` row of this kind would print, -1 when it cannot be, else 0.

    A definition of kind 0 with a playback level of one of the graded dynamics prints that
    dynamic's glyph. Kind 0x08/0x0c (a rehearsal mark) prints a short label, kind 0x10 (a tempo)
    a word, 0x20/0x28 (other expression text) a word.
    """
    if not text:
        return 0
    if kind == 0:
        glyph = {d.velocity: d.glyph for d in DYNAMICS if d.velocity is not None}.get(level)
        if flavour == 2 and glyph is not None and len(glyph) == 1:
            return 1 if text == glyph else -1
        return 0
    word = len(text) > 2 and text.isascii() and any(c.isalpha() for c in text)
    if kind & 0x08 and not kind & 0x10:
        return 1 if len(text) <= 3 and text.isalnum() else -1
    if kind & 0x30:
        return 1 if word else -1
    return 0


def _definition_fits(
    rows: MusRows, texts: list[Record] | None
) -> dict[int, tuple[int, Record | None]]:
    """For each `DT` row: the fit of its own text (the pool text numbered like it), and the text."""
    found: dict[int, Record] = {}
    for r in texts or ():
        if r.tag == "expression" and (r.attrs.get("number") or "").isdigit():
            found.setdefault(int(r.attrs["number"]), r)
    out: dict[int, tuple[int, Record | None]] = {}
    order = rows.byte_order
    for (tag, cmper), record in rows.others.items():
        if tag != "DT" or len(record.payload) < _ROWS_EXPR_SLOT:
            continue
        text = found.get(cmper)
        fit = (
            _text_fits(
                record.payload[11],
                _u16(record.payload, 4, order),
                record.payload[10],
                plain_text(text.text),
            )
            if text is not None
            else 0
        )
        out[cmper] = (fit, text)
    return out


_NEIGHBOURS = 4
"""How many definitions either side vote on a row whose two readings fit alike."""


def _better_numbering(
    rows: MusRows, by_number: list[Record], by_key: list[Record] | None
) -> list[Record]:
    """The texts numbered by the definitions' numbers, or by their keys where that fits better.

    See `_key_expression_texts`. Each row is read both ways and scored on how well its text fits
    its kind (`_text_fits`). The better-fitting reading wins; where they fit alike the row goes
    with its neighbours (`Kornett (Bb) 1  2` 30, 31: `Soli`, `Tutti` by key, `Risoluto`, `8` by
    number). A tie everywhere keeps the numbers, which are right in most files, and in
    `Budjtje bodri.MUS` 42-45 (`Tempo di marcia`, `Maestoso`, `sostenuto`, `cresc.`: the pool's
    own 42-45 while the keys read 43, `P`, `F`, `F`) while 47-65 read by key.
    """
    if by_key is None:
        return by_number
    number = _definition_fits(rows, by_number)
    key = _definition_fits(rows, by_key)
    cmpers = sorted(number)
    gain = {c: key.get(c, (0, None))[0] - number[c][0] for c in cmpers}
    chosen: set[int] = set()
    for index, cmper in enumerate(cmpers):
        vote = gain[cmper]
        if not vote:
            near = cmpers[max(0, index - _NEIGHBOURS) : index + _NEIGHBOURS + 1]
            vote = sum((gain[c] > 0) - (gain[c] < 0) for c in near)
        if vote > 0:
            chosen.add(cmper)
    if not chosen:
        return by_number
    claimed = {c for c in cmpers if c in chosen}
    pool = [
        r
        for r in by_number
        if not (r.tag == "expression" and field_int(r.attrs.get("number")) in claimed)
    ]
    pool.extend(
        r for r in by_key if r.tag == "expression" and field_int(r.attrs.get("number")) in claimed
    )
    return pool


def _with_expression_texts(rows: MusRows, texts: list[Record], fallback: str) -> list[Record]:
    """`texts` with every expression's text, and a music-font marker on a lone dynamics glyph.

    A text expression stores its text one of two ways: in the text pool as `^expression(N)`
    (51 of 200 sampled files), or inline after the first incidence of its `DT` row (the glyph
    byte of a dynamic, or the words of `cresc.`). A first byte below 0x20 there marks the pool
    form -- `\x03` in the sample -- and is not text.

    A one-character text that is in the shipped dynamics library (`Ä` for ff, `p`, `f`...) is
    marked `^fontMus(` so `enigma.expressions` reads it as a glyph. These eras do not say which
    font the text is in, and an expression that is exactly one such character is a dynamic.
    """
    texts = _better_numbering(
        rows, _shift_expression_texts(rows, texts), _key_expression_texts(rows, texts)
    )
    present = {r.attrs.get("number") for r in texts if r.tag == "expression"}
    charsets = _font_charsets(rows)
    out = list(texts)
    for (tag, cmper), record in rows.others.items():
        if tag != "DT" or str(cmper) in present or len(record.payload) <= _ROWS_EXPR_SLOT:
            continue
        raw = record.payload[_ROWS_EXPR_SLOT:].split(b"\x00")[0]
        if not raw or raw[0] < 0x20:
            continue
        font = _u16(record.payload, 0, rows.byte_order) & 0xFF
        if charsets.get(font) == _CHARSET_CYRILLIC and any(b >= 0x80 for b in raw):  # noqa: PLR2004
            text = raw.decode("cp1251", errors="replace").strip()
        else:
            text = _decode(raw, fallback).strip()
        if text:
            out.append(Record(tag="expression", attrs={"number": str(cmper)}, text=text, fields={}))
    fonts = _font_names(rows)
    inline_font = {
        cmper: _u16(record.payload, 0, rows.byte_order) & 0xFF
        for (tag, cmper), record in rows.others.items()
        if tag == "DT" and len(record.payload) >= _ROWS_EXPR_SLOT
    }
    inline_numbers = {
        str(cmper)
        for (tag, cmper), record in rows.others.items()
        if tag == "DT" and str(cmper) not in present and len(record.payload) > _ROWS_EXPR_SLOT
    }
    inline_raw = {
        str(cmper): record.payload[_ROWS_EXPR_SLOT:].split(b"\x00")[0]
        for (tag, cmper), record in rows.others.items()
        if tag == "DT" and str(cmper) in inline_numbers
    }
    marked = []
    for item in out:
        if item.tag == "expression" and "fontMus" not in item.text:
            glyph = plain_text(item.text)
            mark = (
                parse_metronome(inline_raw.get(item.attrs.get("number") or "", b""))
                if _in_symbol_font(item, fonts, inline_font)
                else None
            )
            if mark is not None:
                item = replace(item, fields={**item.fields, "metronome": _metronome_field(mark)})
                marked.append(item)
                continue
            raw_text = inline_raw.get(item.attrs.get("number") or "", b"")
            if _TEMPO_EQUALS in raw_text and _in_symbol_font(item, fonts, inline_font):
                # A music-font tempo sign NotePad does not export in any form (`q = q.`: 6 marks
                # in `Kakoj Wastorg.MUS`, no words and no metronome).
                marked.append(replace(item, fields={**item.fields, "symbol": "1"}))
                continue
            if glyph in _SFORZANDO_GLYPHS and item.attrs.get("number") in inline_numbers:
                # Two or three Maestro letters (`sp`, `fsp`: a forzando piano), which NotePad
                # exports as the dynamic it ends in (`sp` -> `<p/>`, 44 of 44 marks in 19 files)
                # or not at all (`fsp`, 6 of 6).
                if _in_symbol_font(item, fonts, inline_font):
                    reduced = _SFORZANDO_GLYPHS[glyph]
                    item = replace(
                        item,
                        text="^fontMus(0)" + reduced if reduced else item.text,
                        fields={**item.fields, "symbol": "1"} if not reduced else item.fields,
                    )
                    marked.append(item)
                    continue
            symbol = len(glyph) == 1 and _in_symbol_font(item, fonts, inline_font)
            if (
                len(glyph) == 1
                and dynamic_for(glyph) is not None
                and not _in_text_font(item, fonts, inline_font, inline_numbers)
            ):
                item = replace(item, text="^fontMus(0)" + glyph)
            if symbol:
                item = replace(item, fields={**item.fields, "symbol": "1"})
        marked.append(item)
    return marked


_TEMPO_EQUALS = b"\xc8"
"""The equals sign of a music-font tempo mark (`enigma.metronome`)."""

_SFORZANDO_GLYPHS = {"sp": "p", "fsp": ""}
"""Maestro letter runs that stand for a dynamic: the glyph it is exported as, `""` for none."""


def _metronome_field(mark: MetronomeMark) -> str:
    """`MetronomeMark` as the text field of an expression record (`enigma.expressions` reads it)."""
    return ";".join(
        (
            mark.beat_unit,
            str(mark.dots),
            "" if mark.per_minute is None else str(mark.per_minute),
            mark.beat_unit2 or "",
            str(mark.dots2),
            "1" if mark.parentheses else "0",
        )
    )


_NUMERIC_FONT_COMMAND = re.compile(r"^\^[^\x00-\x7f]([\x01-\x11]{4})")
_NAMED_FONT_COMMAND = re.compile(r"^\^font\(([^,)]*)")


def _in_text_font(
    item: Record, fonts: dict[int, str], inline_font: dict[int, int], inline_numbers: set[str]
) -> bool:
    """Is this text set in a named font that is not a symbol font?"""
    named = _NAMED_FONT_COMMAND.match(item.text)
    if named:
        # `Font0` is the file's font number 0 under a placeholder name, not a font.
        return not re.fullmatch(r"Font\d+", named.group(1)) and not is_symbol_font_name(
            named.group(1)
        )
    numeric = _NUMERIC_FONT_COMMAND.match(item.text)
    if numeric:
        index = sum((ord(c) - 1) << (4 * (3 - i)) for i, c in enumerate(numeric.group(1)))
        name = fonts.get(index, "")
        return bool(name) and not is_symbol_font_name(name)
    number = item.attrs.get("number") or ""
    if number not in inline_numbers:
        return False
    name = fonts.get(inline_font.get(int(number), -1), "")
    return bool(name) and not is_symbol_font_name(name)


def _in_symbol_font(item: Record, fonts: dict[int, str], inline_font: dict[int, int]) -> bool:
    """Is this expression text set in a music-symbol font (`Maestro`, `Petrucci`...)?

    A text that opens with a font command names its font there (`^<0x85>` and four digits, the
    number 1-based on the wire, or `^font(Name,...)`); an inline text (no command) takes the low
    byte of its definition's first word, 0 in a definition whose text is a Maestro glyph (`u`/`U`
    the fermata, `ò`, `Ã`, `×` the tempo-change signs: `Sieh, das ist Gottes Lamm - 004
    Klarinette in B.MUS` definitions 16-18 and 27-28, `FN` 0 = `Petrucci`). NotePad exports none
    of them as words."""
    named = _NAMED_FONT_COMMAND.match(item.text)
    if named:
        return is_symbol_font_name(named.group(1))
    numeric = _NUMERIC_FONT_COMMAND.match(item.text)
    if numeric:
        number = sum((ord(c) - 1) << (4 * (3 - i)) for i, c in enumerate(numeric.group(1)))
        return is_symbol_font_name(fonts.get(number, ""))
    # An inline text takes the low byte of its definition's first word as its font. In some eras
    # that byte differs per definition of one file (`Der Meister bracht viel treue Schnitter 2`),
    # so it counts only where it names a font of the file that is a symbol font: font 0, or the
    # `Petrucci` of the fermata `u` (`Jerusalem-Chor.MUS`: font 6, 255 words over 31 files that
    # NotePad leaves out).
    number = int(item.attrs.get("number") or 0)
    font = inline_font.get(number)
    return font is not None and is_symbol_font_name(fonts.get(font, ""))


@dataclass(frozen=True)
class _PageBlock:
    """One text block shown on page 1."""

    body: str
    """The literal text, one line. Empty when the block is only inserts."""
    literal: bool
    """False for an insert (`^title()`, or the numeric `^\u2122`) that File Info would fill."""
    size: int
    align: int
    x: int
    fonts: int
    """How many distinct fonts the block sets. A name in a second font may be a Cyrillic font read
    as Latin letters (`Arr.: F Lfdsltyrj`), which no text check can tell from a name."""
    y: int = 0
    raw: str = ""
    """The block's markup, before it is reduced to text."""
    first: int = 1
    """The first page the block is set on (`later` blocks only)."""
    bottom: bool = False
    """Set from the bottom margin up (page numbers) rather than from the top margin down."""
    baseline: bool = False
    """`y` places the baseline (a 3.x block) rather than the top of the text."""
    last: int = 0
    """The last page the block is set on; 0 is the last page of the score."""
    parity: int = 0
    """1: odd pages only, 2: even pages only, 0: every page."""


_PAGE_ALIGN = 0x3C
_PAGE_PARITY = 0x03
"""Bits 0-1 of a page text block's flags: 1 odd pages only, 2 even pages only. A page number
set left and right (`Chor.MUS`: flags 2 then 0x15, first page 1 then 2) shows each on its own
side: NotePad writes page 2's number once, at the left. A value of 3 is read as every page."""
_ALIGN_LEFT = 0x00
_ALIGN_RIGHT = 0x14
"""Bits 2-5 of a page text block's flags: left 0x00, right 0x14, centre 0x28. Counted over 107
files (2000-2006): 70 left, 52 right, 122 centre, and no other value under the mask. Higher bits
(0x100, 0x200, 0x400) also occur and are ignored; centre and bottom-of-page blocks carry them."""

_FAR_RIGHT_X = 1500
"""A left-aligned block this far from the margin is a number or credit set at the right edge
('Nr. 6' at 2144, 'V 7' at 2050, 'Arr. A. E.' at 2694); the 12 titles seen sit at x <= 600."""

_NUMERIC_SIZE = re.compile(r"\^([^\x00-\x7f])([\x01-\x11]{4})")
_FONT_OPCODE = b"\x85"
_SIZE_OPCODE = b"\x86"
"""The size command of the numeric dialect: `^<0x86>` and four bytes, each a hex digit plus one,
most significant first. In `000 Hast du schon empfangen.MUS`, 5 of 5 blocks agree with the
paired Finale export's `font-size` at one scale (sizes 9, 8, 9, 16, 16 against 14.8, 13.2, 14.8,
26.4, 26.4: 1.65 each). One file; no other numeric-dialect file has a size to check against."""


def _fold(name: str) -> str:
    return " ".join(name.lower().split())


def _markup_size(raw: str, fallback: str) -> int:
    """The point size a block's text starts in, or 0 when the markup carries none."""
    named = re.search(r"\^size\((\d+)\)", raw)
    if named:
        return int(named.group(1))
    for match in _NUMERIC_SIZE.finditer(raw):
        try:
            opcode = match.group(1).encode(fallback)
        except UnicodeEncodeError:
            continue
        if opcode == _SIZE_OPCODE:
            return sum((ord(c) - 1) << (4 * (3 - i)) for i, c in enumerate(match.group(2)))
    return 0


def _font_count(raw: str, fallback: str) -> int:
    """How many distinct fonts a block's markup sets, named (`^font(`) or numeric (`^<0x85>`)."""
    fonts = set(re.findall(r"\^font\(([^)]*)\)", raw))
    for match in _NUMERIC_SIZE.finditer(raw):
        try:
            if match.group(1).encode(fallback) == _FONT_OPCODE:
                fonts.add(match.group(2))
        except UnicodeEncodeError:
            continue
    return len(fonts)


def _parity(flags: int) -> int:
    value = flags & _PAGE_PARITY
    return value if value in (1, 2) else 0


_PAGE_INSERT = re.compile(r"\^page\((-?\d+)\)|\^\u2022[\x01-\x11]{8}")
_TRAILING_COMMAND = re.compile(r"\^[A-Za-z]+\s*$")
"""A bare command at the end of a page block (`^lyrics` after `Seite 1`, a title line, `Melodie:
...`: 7 blocks of 5 files). NotePad shows the words without it, as it does for a staff name."""
_PAGE_AT_BOTTOM = 0x100
"""Flag bit of a page text block set from the bottom margin (every page number seen has it)."""


def _page_blocks(
    rows: MusRows, texts: list[Record], fallback: str, *, later: bool = False
) -> list[_PageBlock]:
    """The text blocks shown on page 1, in row order, without running heads.

    A page-text block names a `TX` row, whose first word is the `^block(N)` it shows. Page 1 is
    where `first page <= 1 <= last page`. A block with `^page(` is a running head.
    """
    if any(tag == "HS" for tag, _ in rows.others):
        return _page_blocks_3x(rows, fallback, later=later)
    text_of = {r.attrs.get("number"): r.text for r in texts if r.tag == "blockText"}
    block_of = {
        cmper: str(_u16(record.payload, 0, rows.byte_order))
        for (tag, cmper), record in rows.others.items()
        if tag == "TX"
    }
    out: list[_PageBlock] = []
    for (tag, cmper), record in rows.others.items():
        if tag != "pT":
            continue
        for at in range(0, len(record.payload) - _PAGE_TEXT_BLOCK + 1, _PAGE_TEXT_BLOCK):
            first = _u16(record.payload, at + 6, rows.byte_order)
            last = _u16(record.payload, at + 8, rows.byte_order)
            if later:
                # `pT(0)` holds the blocks set on every page from `first` on (last page 0 = the
                # end): running heads and page numbers. NotePad's export shows exactly these;
                # a block of any other `pT` runs from `first` to `last` (`Vers 3` on page 2).
                if first < 2 or (cmper != 0 and last in (0, 0xFFFF)):
                    continue
            elif first > 1 or not (last in (0, 0xFFFF) or last >= 1):
                continue
            # A block that runs from page 1 to the last page, or to a later one, is on every
            # page of that run, the first too (`Seite 1`; a title shown again on page 2).
            every = not later and (last in (0, 0xFFFF) or last >= 2)
            raw = text_of.get(block_of.get(_u16(record.payload, at, rows.byte_order), ""), "")
            raw = _TRAILING_COMMAND.sub("", raw).replace("^flat()", "\u266d")
            if later or every:
                if not raw:
                    continue
                raw = _PAGE_INSERT.sub("{page}", raw)
            elif "^page(" in raw:
                continue
            body = " ".join(plain_text(raw).split())
            x = _u16(record.payload, at + 2, rows.byte_order)
            y = _u16(record.payload, at + 4, rows.byte_order)
            out.append(
                _PageBlock(
                    body=body if body and "^" not in body and "^title(" not in raw else "",
                    literal=bool(body) and "^" not in body and "^title(" not in raw,
                    size=_markup_size(raw, fallback),
                    align=_u16(record.payload, at + 10, rows.byte_order) & _PAGE_ALIGN,
                    x=x - 0x10000 if x >= 0x8000 else x,
                    fonts=_font_count(raw, fallback),
                    y=y - 0x10000 if y >= 0x8000 else y,
                    raw=raw,
                    first=0 if every else first,
                    bottom=bool(_u16(record.payload, at + 10, rows.byte_order) & _PAGE_AT_BOTTOM),
                    last=0 if last in (0, 0xFFFF) else last,
                    parity=_parity(_u16(record.payload, at + 10, rows.byte_order)),
                )
            )
    return out


_HS_SLOT = 12
_HT_SLOT = 48
_HS_FROM_TOP = 0x80
_HS_ALIGN = {0: _ALIGN_LEFT, 1: _ALIGN_RIGHT, 2: 0x28}
_HS_LATER_ONLY = 0x40
_HS_PAGE_MARK = "#"


def _page_blocks_3x(rows: MusRows, fallback: str, *, later: bool) -> list[_PageBlock]:
    """A 3.x file's page text: `HS` rows place it, the `HT` rows of the same number hold the words.

    `HS` 1 is page 1's blocks and `HS` 0 the blocks of other pages. A slot is 12 bytes: x and y
    (words), the font number and its point size (bytes), four zero bytes, then a flag byte (bit
    0x80 set from the top margin down, else from the bottom margin; the low bits 0 left, 1 right,
    2 centre) and a second one (0x40: pages after the first only, else every page). Its words sit
    in `HT` of the same number, 48 bytes each, NUL-padded, `#` standing for the page number.
    Checked against 217 blocks of 105 NotePad exports: a block's x, y and size give
    `default-x`/`default-y`/`font-size` to a tenth of a unit (see `export.musicxml`). A block set
    from the top has its y *down* (stored -73 sits 73 EVPU above the margin line: the title); one
    set from the bottom has it *up* from the bottom margin (stored 75: `Seite 1` 75 EVPU above it).
    The bottom sign was read wrong at first: the common 27 hid it, since 144 - 27 + 0.86 em of 12
    points equals 144 + 27 - 0.27 em.
    """
    fonts = _font_names(rows)
    out: list[_PageBlock] = []
    for (tag, cmper), record in rows.others.items():
        words = rows.others.get(("HT", cmper))
        if tag != "HS" or words is None or cmper not in (0, 1):
            continue
        for index in range(len(record.payload) // _HS_SLOT):
            slot = record.payload[index * _HS_SLOT : (index + 1) * _HS_SLOT]
            flags, extra = slot[10], slot[11]
            only_later = cmper == 0 and bool(extra & _HS_LATER_ONLY)
            if only_later != later:
                continue
            raw = words.payload[index * _HT_SLOT : (index + 1) * _HT_SLOT].split(b"\0")[0]
            if not raw:
                continue
            marked = f"^font({fonts.get(slot[4], '')})" + _decode(raw, fallback)
            body = " ".join(plain_text(remap_cyrillic_fonts(marked, fonts, fallback)).split())
            if cmper == 0:
                body = body.replace(_HS_PAGE_MARK, "{page}")
            from_top = bool(flags & _HS_FROM_TOP)
            out.append(
                _PageBlock(
                    body=body,
                    literal=bool(body) and "{page}" not in body,
                    size=slot[5],
                    align=_HS_ALIGN.get(flags & 3, _ALIGN_LEFT),
                    x=_i16(slot, 0, rows.byte_order),
                    fonts=1,
                    y=(1 if not from_top else -1) * _i16(slot, 2, rows.byte_order),
                    raw=body,
                    first=(2 if only_later else 0) if cmper == 0 else 1,
                    bottom=not from_top,
                    baseline=True,
                )
            )
    return out


_ALIGN_ALTERNATE = 0x10
"""Bits 2-5 equal to 0x10 (31 blocks in 14 of 608 files, all page numbers from page 2 on): NotePad
sets the block at the left of even pages and at the right of odd ones."""
_CREDIT_ALIGN = {
    _ALIGN_LEFT: "left",
    _ALIGN_RIGHT: "right",
    0x28: "center",
    _ALIGN_ALTERNATE: "alternate",
}
_DEFAULT_CREDIT_SIZE = 12
_LATER_CREDITS = 1000
"""Credit numbers from here on are blocks set on pages after the first."""


_INSERTS = {
    "^title()": "title",
    "^\u2122": "title",
    "^composer()": "composer",
    "^\u0160": "composer",
    "^\u2039": "copyright",
    "^copyright()": "copyright",
}
"""File Info inserts a page block can hold, by the kind of File Info that fills them: `^title()`
and `^composer()` in the named dialect, `^\u2122` and `^\u0160` (cp1252 0x99 and 0x8A) in the
numeric one. The numeric pair is read off the layout: 0x99 is the largest centred block and
0x8A a right-aligned 12-point one, as the named pair is. `^\u2039` (0x8B) is the copyright: it
sits in a centred 10-point footer block (`^\u2026 ^\u2020 ^\u201e` set its font, then the insert) of
22 files, and 21 of those export no `<rights>` and no footer; `Partitur III` follows it with
` Verlag Friedensstimme` and NotePad's credit is that text, the empty insert as nothing."""


def _filled(block: _PageBlock, info: dict[str, str]) -> str:
    """The block's words, with the File Info inserts it holds replaced; "" if one is unknown."""
    marked = [insert for insert in _INSERTS if insert in block.raw]
    if not marked:
        return block.body
    raw = block.raw
    for insert in marked:
        if not info.get(_INSERTS[insert]):
            if _INSERTS[insert] == "copyright":
                # An empty copyright is an empty insert: the block's other words stay.
                raw = raw.replace(insert, "")
                continue
            return ""
        raw = raw.replace(insert, info[_INSERTS[insert]])
    return " ".join(plain_text(raw).split())


def _credit_records(
    blocks: list[_PageBlock], info: dict[str, str], *, later: bool = False
) -> list[Record]:
    """A `pageCredit` per text block of page 1 that has words to show.

    `x` is from the left margin, the text area's centre or the right margin by `align`; `y` is
    above the top margin (negative below), as `pT` stores them (`^pT(1) 3 592 -904`). A block
    that holds an insert shows File Info's words when those are known and is skipped otherwise.
    """
    out = []
    for index, block in enumerate(blocks):
        text = _filled(block, info)
        if not text or "^" in text:
            continue
        out.append(
            Record(
                tag="pageCredit",
                attrs={"cmper": str(index + (_LATER_CREDITS if later else 0))},
                text=text,
                fields={
                    "x": str(block.x),
                    "y": str(block.y),
                    "size": str(block.size or _DEFAULT_CREDIT_SIZE),
                    "align": _CREDIT_ALIGN.get(block.align, "left"),
                }
                | (
                    {
                        "first": str(block.first),
                        "bottom": str(int(block.bottom)),
                        "last": str(block.last),
                        "parity": str(block.parity),
                    }
                    if later or block.baseline or block.first != 1
                    else {}
                )
                | ({"baseline": "1"} if block.baseline else {}),
            )
        )
    return out


def _page_title(blocks: list[_PageBlock], part_names: set[str]) -> str:
    """The literal text of the largest title-like block on page 1, or "" if there is none.

    Right-aligned blocks are numbers and credits, never titles (52 of 52 seen: `Nr. 98`, `Lb. 21`,
    composer lines). A left-aligned block that reads as a staff name is the part's name
    (`Violine I`), and one at the far right edge is a number; both are skipped. Without that the
    part name won in 7 of 107 sampled files because it is set larger than the title, and a stray
    `V 7` or `Nr. 6` in 3 more. An insert (`^title()`) takes part in the contest: when the biggest
    block is the placeholder for File Info, the file has no literal title, and a smaller line must
    not stand in for it. Biggest wins, longer text on a tie.
    """
    best: tuple[int, int, str] | None = None
    for block in blocks:
        if block.align == _ALIGN_RIGHT or "{page}" in block.body:
            continue
        if block.align == _ALIGN_LEFT and (
            block.x > _FAR_RIGHT_X or _fold(block.body) in part_names
        ):
            continue
        key = (block.size, len(block.body) if block.literal else -1)
        if best is None or key > best[:2]:
            best = (*key, block.body)
    return best[2] if best else ""


_WORK_NUMBER = re.compile(r"(?:Nr|No)\.?\s*\d+[a-z]?", re.IGNORECASE)


def _page_work_number(blocks: list[_PageBlock]) -> str:
    """`Nr. 8` from a block at the right edge of page 1, or "" if there is none.

    The number a hymn or song carries in its book. In the reference pairs the right-aligned
    `Nr. N` block is the subtitle of the MuseScore copy in 9 of 9 files; it is exported as
    `<work-number>`, which MuseScore shows as the subtitle. Only `Nr.`/`No.` with digits is
    read: other right-edge blocks (`Lb. 21`, `V 7`) have no reference to say what they are.
    """
    for block in blocks:
        at_right = block.align == _ALIGN_RIGHT or (
            block.align == _ALIGN_LEFT and block.x > _FAR_RIGHT_X
        )
        if at_right and block.literal and _WORK_NUMBER.fullmatch(block.body):
            return block.body
    return ""


_CREDIT_KIND = {
    "text und melodie": ("lyricist", "composer"),
    "text u. melodie": ("lyricist", "composer"),
    "wort und weise": ("lyricist", "composer"),
    "worte und weise": ("lyricist", "composer"),
    "text and music": ("lyricist", "composer"),
    "text/melodie": ("lyricist", "composer"),
    "text/musik": ("lyricist", "composer"),
    "text/weise": ("lyricist", "composer"),
    "wort/weise": ("lyricist", "composer"),
    "worte/weise": ("lyricist", "composer"),
    "words and music": ("lyricist", "composer"),
    "text": ("lyricist",),
    "worte": ("lyricist",),
    "wort": ("lyricist",),
    "dichter": ("lyricist",),
    "words": ("lyricist",),
    "lyrics": ("lyricist",),
    "musik": ("composer",),
    "melodie": ("composer",),
    "mel.": ("composer",),
    "komponist": ("composer",),
    "komposition": ("composer",),
    "weise": ("composer",),
    "music": ("composer",),
    "melody": ("composer",),
    "composer": ("composer",),
    "satz": ("arranger",),
    "arr.": ("arranger",),
    "arrangement": ("arranger",),
    "bearbeitung": ("arranger",),
    "bearb.": ("arranger",),
    "arranged by": ("arranger",),
    "deutsch": (),
    "übers.": (),
    "übersetzung": (),
    "translation": (),
}
"""Credit labels and who they name. An empty tuple is a label that ends the previous value but is
no credit this reader keeps (a translator)."""

_CREDIT_LABEL = re.compile(
    r"(?<![\w./])("
    + "|".join(re.escape(label) for label in sorted(_CREDIT_KIND, key=len, reverse=True))
    + r")(?:\s*\([^)]*\))?(?:\s*:|(?<=Arr\.)(?=\s))\s*",
    re.IGNORECASE,
)
_GIBBERISH = re.compile("[\u00c0-\u00ff]")


def _credit_value_ok(value: str) -> bool:
    """A name worth keeping: not blank, not 'unbekannt', not a Cyrillic font read as Latin-1."""
    if len(value) < 2 or len(value) > 80 or "^" in value:
        return False
    if re.search(r"unbekannt|unknown|\?", value, re.IGNORECASE):
        return False
    umlauts = str.maketrans("", "", "\u00e4\u00f6\u00fc\u00df\u00c4\u00d6\u00dc")
    return len(_GIBBERISH.findall(value.translate(umlauts))) < 2


def _page_credits(blocks: list[_PageBlock]) -> dict[str, str]:
    """Composer, lyricist and arranger named by a labelled line on page 1.

    Only a line that says who it names -- `Text:`, `Musik:`, `Melodie:`, `Mel.:`, `Satz:`,
    `Arr.` -- is read; a bare name at the right edge could as well be either and is left alone.
    The first block to name a role wins; a value is the text up to the next label.
    """
    found: dict[str, str] = {}
    for block in blocks:
        if not block.literal or block.fonts > 1:
            continue
        labels = list(_CREDIT_LABEL.finditer(block.body))
        for index, label in enumerate(labels):
            end = labels[index + 1].start() if index + 1 < len(labels) else len(block.body)
            value = block.body[label.end() : end].strip(" ,;")
            if not _credit_value_ok(value):
                continue
            for role in _CREDIT_KIND[label.group(1).lower()]:
                found.setdefault(role, value)
    return found


_HEADER_FILE_INFO = {
    "title": (0xD8, 0x118),
    "composer": (0x118, 0x138),
    "copyright": (0x138, 0x178),
}
"""Where a rows-era file's header keeps File Info's title and composer: NUL-padded, 64 and 32 bytes
from 0xD8 (3.5 and 2006 files alike), then the copyright (64 bytes from 0x138: NotePad's `<rights>`
holds it in 14 of 14 files that have one). Of the 143 files with a title there, 0 contradict the
NotePad export: `movement-title` and `creator type="composer"` carry these words as written
(`Arr.: J.Wiebe`, `Lb. 1112`)."""


def _header_file_info(path: str | os.PathLike[str], fallback: str) -> dict[str, str]:
    """The title and composer a rows-era file's header stores, as File Info shows them."""
    try:
        with open(path, "rb") as stream:
            head = stream.read(0x200)
    except OSError:
        return {}
    out: dict[str, str] = {}
    for kind, (start, end) in _HEADER_FILE_INFO.items():
        raw = head[start:end].split(b"\0")[0].strip()
        if raw:
            out[kind] = " ".join(_decode(raw, fallback).split())
    return out


def _texts_with_credits(
    rows: MusRows,
    texts: list[Record],
    part_names: set[str],
    fallback: str,
    header: dict[str, str] | None = None,
) -> list[Record]:
    """`texts`, plus `fileInfo` records for what the header or page 1 holds and the file does not
    store as text.

    The header's File Info comes first. A file whose header names a composer keeps no creator
    read off a labelled page line (NotePad writes the one `composer`, with its label, and no more).
    """
    header = header or {}
    present = {r.attrs.get("type") for r in texts if r.tag == "fileInfo"}
    blocks = _page_blocks(rows, texts, fallback)
    credits = _page_credits(blocks)
    if "composer" in header or "composer" in present:
        credits = {}
    found = {
        **header,
        "title": header.get("title") or _page_title(blocks, part_names),
        "workNumber": _page_work_number(blocks),
        **credits,
    }
    extra = [
        Record(
            tag="fileInfo",
            attrs={"type": kind},
            text=text,
            fields={} if kind in header else {"derived": "1"},
        )
        for kind, text in found.items()
        if text and kind not in present
    ]
    return [*texts, *extra]


def _live_entries(
    entries: tuple[Record, ...],
    frames: dict[int, tuple[int, int, int | None]],
    gfholds: list[Record],
) -> tuple[Record, ...]:
    """The entries some frame reaches, in pool order.

    **The entry pool is a live database, not a list of the music.** A `.mus` is
    written in place, so an entry deleted in Finale keeps its slot until the file
    is compacted, and the pool holds both the current music and whatever earlier
    music has not been overwritten. The frames are what say which is which.

    That this is dead space rather than music the reader fails to place is the
    corpus's verdict, not an assumption: of the entries no frame reaches, 88% are
    *exact duplicates of passages the frames do reach* -- matched as whole
    `next`-chains, so shape-for-shape coincidence in tonal music is not the
    explanation. One document keeps entries 1-858 as a stale copy of the live
    859-1717, 824 of them identical field for field.

    Dropping them here rather than tolerating them downstream keeps
    `locate_entries`' orphan check meaning what it says in both eras: an entry no
    frame places is still an error there, and it still fires for `.musx` and for
    2011 `.mus`. What stops this from hiding a real misplacement is that the
    corpus sweep pins how many entries it discards -- a reader that stopped
    reaching music would discard more, and the pin only permits fewer. See
    `docs/formats/mus-dcl-container.md`.
    """
    by_num = {int(record.attrs["entnum"]): record for record in entries}
    reached: set[int] = set()
    for gfhold in gfholds:
        for layer in range(_FRAME_LAYERS):
            value = gfhold.fields.get(f"frame{layer + 1}")
            if not isinstance(value, str):
                continue
            span = frames.get(int(value))
            if span is None:
                continue
            start, end, _ = span
            entnum = start
            # Bounded by the pool, so a chain that cycles or never meets its
            # endEntry still terminates. An entry another frame already reached
            # is walked through, not stopped at: a frame may begin on the entry
            # its neighbour ends on (`_FRAMES_SHARING_AN_ENTRY`).
            for _ in range(len(by_num)):
                record = by_num.get(entnum)
                if record is None:
                    break
                reached.add(entnum)
                if entnum == end:
                    break
                entnum = int(record.attrs.get("next", 0))
    return tuple(record for record in entries if int(record.attrs["entnum"]) in reached)


def _rows_frame_base(rows: MusRows) -> int:
    specs = [record for (tag, _), record in rows.others.items() if tag == "IS"]
    return _FRAME_BASE_2001 if specs and specs[0].incidences == 3 else _FRAME_BASE_2005


def _unrenderable_hidden(entries: tuple[Record, ...]) -> set[int]:
    """Hidden entries whose `dura` is no note value: spacers, not music.

    Finale lets a hidden ("ignored") entry carry any duration -- 1, 2, 24, 85, 122, 230 EDU
    -- and uses them as invisible spacers. Over the whole collection, **83 of 83 files
    holding a reached entry that does not decode have it only on a hidden entry**, never on
    a visible one, so nothing printed is lost by dropping them.
    """
    dead: set[int] = set()
    for record in entries:
        if "isHidden" not in record.fields:
            continue
        try:
            duration_from_edu(int(str(record.fields.get("dura", "0"))))
        except Exception:
            dead.add(int(record.attrs["entnum"]))
    return dead


def _without_entries(entries: tuple[Record, ...], dead: set[int]) -> tuple[Record, ...]:
    """The pool minus `dead`, with the doubly linked list closed up around each gap."""
    by_num = {int(record.attrs["entnum"]): record for record in entries}

    def skip(number: int, direction: str) -> int:
        for _ in range(len(by_num) + 1):
            if number not in dead or number not in by_num:
                return number
            number = int(by_num[number].attrs[direction])
        return 0

    out: list[Record] = []
    for record in entries:
        if int(record.attrs["entnum"]) in dead:
            continue
        prev = skip(int(record.attrs["prev"]), "prev")
        following = skip(int(record.attrs["next"]), "next")
        out.append(
            replace(record, attrs={**record.attrs, "prev": str(prev), "next": str(following)})
        )
    return tuple(out)


def _live_span(
    start: int, end: int, original: dict[int, Record], dead: set[int]
) -> tuple[int, int] | None:
    """A frame's first and last entry once `dead` ones are gone; None if nothing is left."""
    chain: list[int] = []
    number = start
    for _ in range(len(original) + 1):
        if number not in original:
            break
        if number not in dead:
            chain.append(number)
        if number == end:
            break
        number = int(original[number].attrs["next"])
    return (chain[0], chain[-1]) if chain else None


def _rows_frames(
    rows: MusRows,
    live: set[int],
    original: dict[int, Record] | None = None,
    dead: set[int] | None = None,
) -> tuple[dict[int, tuple[int, int, int | None]], set[int]]:
    """Each `FR` record's entry span, and the frames that could not be read.

    A frame naming entries the pool does not hold is dropped rather than
    emitted: `build_score` rejects a chain it cannot walk, so keeping one would
    cost the whole document instead of one frame's music.
    """
    found: dict[int, tuple[int, int, int | None]] = {}
    dropped: set[int] = set()
    for (tag, cmper), record in rows.others.items():
        if tag != "FR":
            continue
        span = _frame_span(record.payload, record.incidences, rows.byte_order)
        if (
            span is not None
            and dead
            and original is not None
            and (span[0] in dead or span[1] in dead)
        ):
            trimmed = _live_span(span[0], span[1], original, dead)
            span = None if trimmed is None else (trimmed[0], trimmed[1], span[2])
        if span is None or span[0] not in live or span[1] not in live:
            dropped.add(cmper)
            continue
        found[cmper] = span
    return found, dropped


def _frame_span(
    payload: bytes, incidences: int, order: ByteOrder
) -> tuple[int, int, int | None] | None:
    """A frame's `startEntry`, `endEntry` and `startTime`, or None if malformed.

    The pair is in the last incidence; a leading one carries the start time. See
    `_FRAME_START_TIME`.
    """
    if incidences < 1 or len(payload) < incidences * _ROW_DATA:
        return None
    base = (incidences - 1) * _ROW_DATA
    start = _u32(payload, base, order)
    end = _u32(payload, base + 4, order)
    # A stored 0 is written as no startTime at all, the same omission convention
    # as measSpec.key and gfhold.clefID.
    start_time = _u32(payload, 0, order) if incidences > 1 else 0
    return start, end, start_time or None


_ROWS_CLEF_OPTIONS = "95"
"""The 2001-2005 tag holding the clef table -- `clefOptions` in the later era.

Identified by its bytes, not by inference. The payload of this record is
**byte-for-byte identical** to the 2011 era's `clefOptions` (tag 176's
neighbour, 109) in 98 of the 102 little-endian corpus documents that carry it,
over all 288 bytes; and identical again in 24 of the 37 big-endian ones once
each field is read in the document's own order, with the rest differing in a
handful of bytes as one document's table differs from another's.

The 288-byte payload is 16 entries of the 18-byte stride the 2011 era uses, and
the 324-byte one is 18 of them -- the same entries, the same layout, one era
earlier. Without this the whole 2001-2005 cohort exported no clef at all: 132
documents and 416 parts, where a consumer given no clef assumes treble and a
bass staff reads an octave and a half wrong.
"""

_ROWS_CLEF_STRIDE = 18
"""Bytes per clef entry in a 2001-2005 table. Not derived from the payload
length -- 288 and 324 are both divisible by 18 and by 12 -- but from the byte
identity above: these are the 2011 era's own 18-byte entries."""


_3X_BASS_8VB = 1000
_3X_CLEFS = {0: (-10, 38), 1: (-4, 66), 3: (2, 63), 6: (2, _3X_BASS_8VB)}
"""Finale 3.x's clefs by index: `(adjust, Maestro character)`.

A 3.x file carries **no clef table** -- no options record holds a Maestro clef
character, and the clef indices are fixed by the program. Index 0 is treble and 3 is
bass: `staffSpec.defaultClef` 0 and 3 in the sample (ETF's own `IS` example says
"clefs: 0 (treble clef)"), and the same two indices are the ones the 2011 corpus
selects, with the same `adjust` the module derives for them (`to_ir._CLEF_ANCHORS`).
Index 1 is the alto clef (C on line 3) and 6 a bass clef with an 8 below: in every
3.x file read with one staff and one clef index, NotePad 2012 exports C line 3 for 1 (3 of 3
files) and F line 4 with `<clef-octave-change>-1` for 6 (4 of 4), and G line 2 / F line 4 for 0 and
3 (59 and 11). `_3X_BASS_8VB` is not a Maestro character -- Finale's own for that clef is not
known here -- but a private stand-in that `clef.py` reads as an F clef an octave down.
Other indices are left undefined rather than guessed, so a staff selecting one gets
no clef rather than a wrong one."""


def _rows_options(rows: MusRows, legacy_3x: bool = False) -> list[Record]:
    """The document-wide options the 2001-2005 reader can translate: the clef
    table, so far -- and, until this, nothing at all."""
    if legacy_3x:
        return [_3x_clef_options()]
    record = rows.others.get((_ROWS_CLEF_OPTIONS, OPTIONS_CMPER))
    if record is None or not record.payload:
        return []
    if len(record.payload) % _ROWS_CLEF_STRIDE:
        # The stride is known; a payload that is not a whole number of entries
        # means this is not the table after all. Emit nothing rather than a
        # mis-strided one, which would produce plausible wrong clefs.
        return []
    definitions = tuple(
        _clef_def(record.payload[at : at + _ROWS_CLEF_STRIDE], _ROWS_CLEF_STRIDE, rows.byte_order)
        for at in range(0, len(record.payload), _ROWS_CLEF_STRIDE)
    )
    return [Record(tag="clefOptions", attrs={}, text="", fields={"clefDef": definitions})]


def _3x_clef_options() -> Record:
    """An 18-entry clef table holding the clefs a 3.x file can select."""
    stride = _ROWS_CLEF_STRIDE
    definitions = []
    for index in range(18):
        adjust, char = _3X_CLEFS.get(index, (0, 0))
        entry = bytearray(stride)
        entry[0:2] = adjust.to_bytes(2, "little", signed=True)
        entry[2:4] = char.to_bytes(2, "little")
        definitions.append(_clef_def(bytes(entry), stride))
    return Record(tag="clefOptions", attrs={}, text="", fields={"clefDef": tuple(definitions)})


def _attached_shapes(rows: MusRows) -> set[int]:
    """Smart shape ids some entry points at, through its `Ex` detail (first word = the id)."""
    return {
        _u16(record.payload, 0, rows.byte_order)
        for (tag, _a, _b), record in rows.details.items()
        if tag == "Ex" and len(record.payload) >= 2
    }


_DEFAULT_PAGE = 65534
_NO_PAGE_PERCENT = 82
"""The reduction NotePad exports for a 3.x file with no page spec (`<millimeters>` 6.9427 of 8.47:
2 of 2 files)."""


def _default_page_spec(rows: MusRows) -> Record | None:
    """The page of a 3.x file that has no `PS` record, from the document's own page rows.

    Rows `14`, `15` and `16` of list 65534 hold the paper's height (word 1 of `14`), its width
    (word 3 of `15`) and the margins (top and right negative, then left, bottom, in that order:
    `[-top, left, bottom, -right]`). In `DIRHE003` they read 2381, 3368 and 147/170/68/170 and
    NotePad exports a page of 1711 x 1210 tenths with margins 75/86/35/86 (landscape A4 at 82 %);
    `locruma3`: 3368, 2381 and 249/181/0/45 against 1711 x 1210 and 127/92/0/23. In files with a
    `PS` the rows agree with it (`ich_brau`: 3368, 2381, 144 each)."""
    height_row = rows.others.get(("14", _DEFAULT_PAGE))
    width_row = rows.others.get(("15", _DEFAULT_PAGE))
    margin_row = rows.others.get(("16", _DEFAULT_PAGE))
    if height_row is None or width_row is None or margin_row is None:
        return None
    if min(len(height_row.payload), len(width_row.payload), len(margin_row.payload)) < 8:  # noqa: PLR2004
        return None
    height = _u16(height_row.payload, 2, rows.byte_order)
    width = _u16(width_row.payload, 6, rows.byte_order)
    if height not in _PAGE_EVPU_RANGE or width not in _PAGE_EVPU_RANGE:
        return None
    top, left, bottom, right = (_i16(margin_row.payload, 2 * i, rows.byte_order) for i in range(4))
    return Record(
        tag="pageSpec",
        attrs={"cmper": "1"},
        text="",
        fields={
            "height": str(height),
            "width": str(width),
            "firstSystem": "0",
            "top": str(abs(top)),
            "left": str(abs(left)),
            "bottom": str(abs(bottom)),
            "right": str(abs(right)),
            "percent": str(_NO_PAGE_PERCENT),
            "stored": "1",
        },
    )


def _page_defaults(rows: MusRows) -> Record | None:
    """The document's default page margins, which NotePad exports as the score's page margins.

    Row `16` of list 65534 holds `[-top, left, bottom, -right]` (see `_default_page_spec`); row
    `02` of the same list has a flag in word 4 that is 1 when the file's pages are mirrored
    (even and odd pages with their own margins). NotePad's `<page-margins>` equal row `16` in
    7,385 of 7,387 corpus files with a page, whatever the page specs say (a page spec's own
    margins differ from it in about a third of the files); the signs are kept as stored."""
    row = rows.others.get(("16", _DEFAULT_PAGE))
    if row is None or len(row.payload) < 8:  # noqa: PLR2004
        return None
    top, left, bottom, right = (_i16(row.payload, 2 * i, rows.byte_order) for i in range(4))
    flags = rows.others.get(("02", _DEFAULT_PAGE))
    mirrored = (
        flags is not None
        and len(flags.payload) >= 10
        and _i16(  # noqa: PLR2004
            flags.payload, 8, rows.byte_order
        )
        == 1
    )
    return Record(
        tag="pageDefaults",
        attrs={"cmper": str(_DEFAULT_PAGE)},
        text="",
        fields={
            "top": str(top),
            "left": str(left),
            "bottom": str(bottom),
            "right": str(right),
            "mirrored": "1" if mirrored else "0",
        },
    )


def _rows_others(
    rows: MusRows, frames: dict[int, tuple[int, int, int | None]], legacy_3x: bool = False
) -> list[Record]:
    out: list[Record] = []
    attached = _attached_shapes(rows)
    solo_names = _one_staff_group_names(rows)
    if legacy_3x and not any(tag == "PS" for tag, _ in rows.others):
        default_page = _default_page_spec(rows)
        if default_page is not None:
            out.append(default_page)
    defaults = _page_defaults(rows)
    if defaults is not None:
        out.append(defaults)
    for (tag, cmper), record in rows.others.items():
        attrs = {"cmper": str(cmper)}
        if tag == "MS":
            out.append(
                Record(
                    tag="measSpec",
                    attrs=attrs,
                    text="",
                    fields=_meas_spec(record.payload, rows.byte_order)
                    | _composite_time(rows, record.payload),
                )
            )
        elif tag == "XI" and len(record.payload) >= 4:
            # A multi-measure rest: the record's measure number is its first bar, `+2` the
            # first bar after it. See `docs/formats/mus-binary-notes.md`.
            out.append(
                Record(
                    tag="multiMeasRest",
                    attrs=attrs,
                    text="",
                    fields={"nextMeas": str(_u16(record.payload, 2, rows.byte_order))},
                )
            )
        elif tag in ("PS", "SS"):
            layout = _page_or_system_spec(tag, record.payload, rows.byte_order)
            if layout is not None:
                spec = layout[1]
                # A 3.x file keeps the reduction apart, in `PP` (page) and `SP` (system): a
                # first word and a repeat of it, each a percent.
                reduction = rows.others.get(("PP" if tag == "PS" else "SP", cmper))
                if "percent" not in spec and reduction is not None and len(reduction.payload) >= 2:
                    spec = spec | {"percent": str(_u16(reduction.payload, 0, rows.byte_order))}
                margins = rows.others.get(("PO", cmper)) if tag == "PS" else None
                if "top" not in spec and margins is not None and len(margins.payload) >= 8:
                    # A 3.x page's `PO` holds top, left, bottom, right margins.
                    po = (str(_i16(margins.payload, 2 * i, rows.byte_order)) for i in range(4))
                    spec = spec | dict(
                        zip(("poTop", "poLeft", "poBottom", "poRight"), po, strict=True)
                    )
                out.append(Record(tag=layout[0], attrs=attrs, text="", fields=spec))
        elif tag == "Iu" and cmper == 0:
            gap = _staff_gap(record.payload, rows.byte_order)
            stack = _staff_stack(record.payload, rows.byte_order)
            if gap is not None or stack is not None:
                gap_fields = {"gap": str(gap)} if gap is not None else {}
                if stack is not None:
                    gap_fields["stack"] = str(stack)
                out.append(Record(tag="staffGap", attrs=attrs, text="", fields=gap_fields))
            # List 0 is the score's own instrument list: the staves the score shows, in order.
            # The slot's first word is the staff, as in the 12-byte `IU` slots below. The order is
            # the slots' vertical offsets (the int32 at +8, 0 at the top and more negative below):
            # the list itself is in creation order in 7 of 601 corpus files, and NotePad 2012
            # writes the parts by offset in all 7 (`Weiss sind die Felder` 3, 5, 4, 1 against 3, 1,
            # 5, 4; `A6A3~1` 7, 5, 6, 1 ...; four part files of two staves).
            slots = [
                (inci, _u16(record.payload, inci * _IU_SLOT, rows.byte_order))
                for inci in range(len(record.payload) // _IU_SLOT)
            ]
            offset = {
                inci: int.from_bytes(
                    record.payload[inci * _IU_SLOT + _IU_OFFSET : inci * _IU_SLOT + _IU_OFFSET + 4],
                    rows.byte_order,
                    signed=True,
                )
                for inci, _ in slots
            }
            for rank, (_, staff) in enumerate(sorted(slots, key=lambda slot: -offset[slot[0]])):
                if staff:
                    out.append(
                        Record(
                            tag="instUsed",
                            attrs={**attrs, "inci": str(rank)},
                            text="",
                            fields={"inst": str(staff)},
                        )
                    )
        elif tag == "Iu" and 0 < cmper < _IU_SYSTEM_LIMIT:
            # ETF `^Iu(n)`: the staves system n shows (Finale's "optimize staves" hides empty
            # ones) and their tops; the system's own stack is what its page has room for.
            stack = _staff_stack(record.payload, rows.byte_order)
            if stack is not None:
                out.append(
                    Record(
                        tag="systemStaves",
                        attrs=attrs,
                        text="",
                        fields={
                            "stack": str(stack),
                            "count": str(len(record.payload) // _IU_SLOT),
                            "staves": ",".join(
                                str(_u16(record.payload, at, rows.byte_order))
                                for at in range(0, len(record.payload) - 1, _IU_SLOT)
                            ),
                        },
                    )
                )
        elif tag == "IS":
            staff_fields = _row_staff_transposition(record.payload, rows.byte_order)
            staff_fields.update(_staff_names(record.payload, rows.byte_order))
            if len(record.payload) > _STAFF_MARKS_AT and record.payload[_STAFF_MARKS_AT] & 1:
                # `IS+23` bit 0: the staff name is not printed. NotePad 2012 writes
                # `print-object="no"` on the part's name exactly there (197 of 197 named staves
                # with the bit, 0 of 899 without).
                staff_fields["nameHidden"] = "1"
            staff_fields.update(solo_names.get(cmper, {}))
            for field_name, tag_name in (("fullNameText", "IN"), ("abbrvNameText", "in")):
                typed = rows.others.get((tag_name, cmper))
                text = (
                    typed.payload.rstrip(b"\0 ").decode("cp1252", errors="replace") if typed else ""
                )
                if text:
                    staff_fields[field_name] = text
            if len(record.payload) > _STAFF_CLEF_ALT and record.payload[_STAFF_CLEF_ALT]:
                # `IS+13`: a second clef byte beside the staff's clef at +12. Not identified.
                # Set on the one tenor-voice staff whose 8-below clef NotePad writes an octave
                # down (`E644~1.MUS`: 5 beside 5), clear on a mandola staff with the same clef
                # that it writes as stored (`Wieder geht ein Tag zu Ende_Mandolinen.MUS`).
                staff_fields["clefAlt"] = str(record.payload[_STAFF_CLEF_ALT])
            if len(record.payload) > _STAFF_MARKS_AT and (
                record.payload[_STAFF_MARKS_AT] & _STAFF_NO_MARKS == _STAFF_NO_MARKS
            ):
                staff_fields["noScoreMarks"] = "1"
            if (
                legacy_3x
                and len(record.payload) > _STAFF_INSTFLAG + 1
                and _u16(record.payload, _STAFF_INSTFLAG, rows.byte_order) & _INSTFLAG_NO_KEY
            ):
                staff_fields["noKey"] = "1"  # see `_INSTFLAG_NO_KEY`
            out.append(Record(tag="staffSpec", attrs=attrs, text="", fields=staff_fields))
        elif tag in _ROWS_REPEAT_TAGS and rows.byte_order == "little":
            # ETF `BR`, `ES`, `EE`: the same records as the 2011 layout, keyed by measure -- a
            # backward repeat (total passes at +2), where an ending bracket starts, and which
            # passes an ending is taken on (`EE(8) = 1`, `EE(9) = 2` for a 1st and 2nd ending).
            if tag == "BR":
                out.append(
                    Record(
                        tag="repeatBack",
                        attrs=attrs,
                        text="",
                        fields=_repeat_back(record.payload),
                    )
                )
            elif tag == "ES":
                out.append(Record(tag="repeatEndingStart", attrs=attrs, text="", fields={}))
            else:
                acts = _pass_list(record.payload)
                if acts:
                    out.append(
                        Record(
                            tag="repeatPassList",
                            attrs=attrs,
                            text="",
                            fields={"act": acts[0] if len(acts) == 1 else acts},
                        )
                    )
        elif tag == "DT" and len(record.payload) >= _ROWS_EXPR_SLOT:
            # ETF: the first incidence of a text expression is placement and font; its text
            # follows (see `_rows_expression_texts`). Word 2 of that first incidence is the
            # playback velocity (127 in a sample file's dynamics).
            expr_fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
                "textIDKey": str(cmper)
            }
            value = _u16(record.payload, 4, rows.byte_order)
            if value:
                expr_fields["value"] = str(value)
            if len(record.payload) >= 12:
                expr_fields["kind"] = str(_u16(record.payload, 10, rows.byte_order) >> 8)
            out.append(Record(tag="textExprDef", attrs=attrs, text="", fields=expr_fields))
        elif tag == "DY":
            # ETF: one incidence per score expression in a measure: `[expression id, horizontal,
            # vertical, ..., flags]`. In the row eras the staff word is always 0 and the file
            # does not say which staves a score expression covers; a Finale-made export puts
            # each one on every part (53 marks for 9 assignments over 6 parts), so 0 here
            # means "every staff". An assignment of a *shape* (flag bit 0x20 of the high byte)
            # is a hairpin or similar and is not read.
            for inci in range(len(record.payload) // _ROWS_EXPR_SLOT):
                at = inci * _ROWS_EXPR_SLOT
                expr_id = _u16(record.payload, at, rows.byte_order)
                flags = _u16(record.payload, at + 10, rows.byte_order)
                if not expr_id or (flags >> 8) & _ROWS_EXPR_SHAPE:
                    continue
                # The low byte of the flag word is a staff number when bit 0x10 of the high byte
                # is set (`0x1404` = staff 4) and otherwise the number of a staff list (`DC`,
                # see `_staff_list_targets`); 0 means every staff. A mark on several staves is
                # one row per staff, each with its own offsets.
                for copy, target in enumerate(_staff_list_targets(rows, flags)):
                    out.append(
                        Record(
                            tag="measExprAssign",
                            # One row per staff of the list; the identity needs a distinct `inci`.
                            attrs={**attrs, "inci": str(inci + copy * 4096)},
                            text="",
                            fields={
                                "textExprID": str(expr_id),
                                "staffAssign": str(target),
                                "flagHigh": str(flags >> 8),
                            },
                        )
                    )
        elif tag == "AC" and len(record.payload) >= _ROWS_EXPR_SLOT:
            # ETF `AC`, a tempo: 12-byte incidences, one per change; see `enigma.tempo`.
            for inci in range(len(record.payload) // _ROWS_EXPR_SLOT):
                at = inci * _ROWS_EXPR_SLOT
                order = rows.byte_order
                out.append(
                    Record(
                        tag="tempoChange",
                        attrs={**attrs, "inci": str(inci)},
                        text="",
                        fields={
                            "edu": str(_u32(record.payload, at, order)),
                            "ratio": str(_u32(record.payload, at + 4, order)),
                            "unit": str(_u16(record.payload, at + 8, order)),
                            "flags": str(_u16(record.payload, at + 10, order)),
                        },
                    )
                )
        elif tag == "IU" and len(record.payload) >= _ROWS_INST_SLOT:
            # ETF: one `IU` incidence per slot of an instrument list, its first word the staff
            # (`^IU(0) 1 0 0 0 -80`). `staff_order` reads the list's order from these.
            if cmper == 0 and ("Iu", 0) not in rows.others:
                # A 3.x file's list holds each staff's top in its 12-byte slots too (the word at
                # +8, EVPU below the system's top). Finale 3.x spaces a system by its lowest
                # staff's top plus the system's own `bottom`: see `layout._systems_per_page`.
                tops = [
                    -_i16(record.payload, at + 8, rows.byte_order)
                    for at in range(0, len(record.payload) - _ROWS_INST_SLOT + 1, _ROWS_INST_SLOT)
                ]
                if max(tops) > 0:
                    out.append(
                        Record(
                            tag="staffGap",
                            attrs=attrs,
                            text="",
                            fields={"stack": str(max(tops)), "rows": "1", "staves": str(len(tops))},
                        )
                    )
            for inci in range(len(record.payload) // _ROWS_INST_SLOT):
                staff = _u16(record.payload, inci * _ROWS_INST_SLOT, rows.byte_order)
                if staff:
                    out.append(
                        Record(
                            tag="instUsed",
                            attrs={**attrs, "inci": str(inci)},
                            text="",
                            fields={"inst": str(staff)},
                        )
                    )
        elif (
            tag == "Sx"
            and rows.byte_order == "little"
            and len(record.payload) >= _SX_END_POS + 4
            and _u16(record.payload, 0, rows.byte_order) in _SX_HAIRPINS
        ):
            # ETF smart shape of type 3 (crescendo) or 2 (diminuendo): no entry is named, each
            # end is placed by staff, measure and a position in EDU (1024 to a quarter). See the
            # `_SX_HAIRPINS` note for the evidence.
            payload, order = record.payload, rows.byte_order
            out.append(
                Record(
                    tag="hairpin",
                    attrs=attrs,
                    text="",
                    fields={
                        "kind": _SX_HAIRPINS[_u16(payload, 0, order)],
                        "staff": str(_u16(payload, _SX_START_STAFF, order)),
                        "startMeasure": str(_u16(payload, _SX_START_MEASURE, order)),
                        "startEdu": str(_u32(payload, _SX_START_POS, order)),
                        "endMeasure": str(_u16(payload, _SX_END_MEASURE, order)),
                        "endEdu": str(_u32(payload, _SX_END_POS, order)),
                    },
                )
            )
        elif (
            tag == "Sx"
            and rows.byte_order == "little"
            and len(record.payload) >= _SX_START_POS + 4
            and _u16(record.payload, 0, rows.byte_order) == _SX_TRILL
        ):
            # Type 14 is a trill; see `_SX_TRILL`. Placed like a hairpin's start: staff, measure
            # and EDU position, no entry named.
            payload, order = record.payload, rows.byte_order
            out.append(
                Record(
                    tag="trill",
                    attrs=attrs,
                    text="",
                    fields={
                        "staff": str(_u16(payload, _SX_START_STAFF, order)),
                        "measure": str(_u16(payload, _SX_START_MEASURE, order)),
                        "edu": str(_u32(payload, _SX_START_POS, order)),
                    },
                )
            )
        elif tag == "Sx" and cmper in attached and len(record.payload) >= _SX_END_ENTRY + 4:
            # ETF smart shape: a type word, then the left and right endpoints, each naming its
            # entry as a u32 (`Sx(507)` = type 15, start entry 3914, end entry 3918). Type 15 is
            # a slur: all 10 shapes the sample attaches are, at the measures of the 10 slurs
            # in a Finale-made export of the same piece. Other types are not translated.
            if _u16(record.payload, 0, rows.byte_order) == _SX_SLUR:
                out.append(
                    Record(
                        tag="smartShape",
                        attrs=attrs,
                        text="",
                        fields={
                            "kind": "slur",
                            "startEntry": str(
                                _u32(record.payload, _SX_START_ENTRY, rows.byte_order)
                            ),
                            "endEntry": str(_u32(record.payload, _SX_END_ENTRY, rows.byte_order)),
                        },
                    )
                )
        elif tag == "IX" and len(record.payload) >= _ROWS_ARTIC_DEF_MIN:
            # ETF: an `IX` other is an articulation definition; its first word is the main
            # character (46 staccato, 62 accent, ...), at +0 in every one of 12 versions sampled.
            out.append(
                Record(
                    tag="articDef",
                    attrs=attrs,
                    text="",
                    fields={"charMain": str(_u16(record.payload, 0, rows.byte_order))},
                )
            )
        elif tag == "IV" and len(record.payload) >= _ROWS_CHORD_CHAR:
            out.append(_chord_suffix(rows, cmper, record, attrs))
        elif tag == "TX":
            # ETF: `^TX(cmper) textID ...`: the first field is the `^block(N)` the row shows.
            out.append(
                Record(
                    tag="textBlock",
                    attrs=attrs,
                    text="",
                    fields={"textID": str(_u16(record.payload, 0, rows.byte_order))},
                )
            )
        elif tag == "FR" and cmper in frames:
            start, end, start_time = frames[cmper]
            fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
                "startEntry": str(start),
                "endEntry": str(end),
            }
            if start_time is not None:
                fields[_FRAME_START_TIME] = str(start_time)
            out.append(Record(tag="frameSpec", attrs=attrs, text="", fields=fields))
    return out


def _rows_details(
    rows: MusRows,
    dropped: set[int],
    legacy_3x: bool = False,
    frame_base: int | None = None,
    ranked: dict[int, tuple[int, int, int | None]] | None = None,
) -> list[Record]:
    base = (
        _GF_3X_FRAME
        if legacy_3x
        else frame_base
        if frame_base is not None
        else _rows_frame_base(rows)
    )
    clef_at = _GF_3X_CLEF if legacy_3x else 0
    layers = 1 if legacy_3x else _FRAME_LAYERS
    out: list[Record] = []
    measures = {cmper for (tag, cmper) in rows.others if tag == "MS"}
    existing = {cmper for (tag, cmper) in rows.others if tag == "FR"}
    order = _ranked_frames(rows, measures, ranked) if ranked else {}
    for (tag, cmper1, cmper2), record in rows.details.items():
        if tag != "GF":
            continue
        if measures and cmper2 not in measures:
            # A hold past the last measure of the piece -- or on staff 32767, which no
            # staff spec names. "There is exactly one MS record for every measure"
            # (etfspec.pdf), so a hold with no measure is dead data, the same kind of
            # leftover the entry pool keeps. See `_DEAD_HOLDS`.
            continue
        fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
            "clefID": str(_u16(record.payload, clef_at, rows.byte_order))
        }
        for layer in range(layers):
            frame = _u16(record.payload, base + 2 * layer, rows.byte_order)
            if order and layer == 0:
                frame = order.get((cmper1, cmper2), 0)
            # A dropped frame's reference goes too: a gfhold naming a frameSpec
            # that is not there is rejected the same way a broken chain is. So is
            # one naming a frame with no `FR` row at all (`_HOLDS_WITHOUT_FRAME`).
            if frame and frame not in dropped and frame in existing:
                fields[f"frame{layer + 1}"] = str(frame)
        out.append(
            Record(
                tag="gfhold",
                attrs={"cmper1": str(cmper1), "cmper2": str(cmper2)},
                text="",
                fields=fields,
            )
        )
    out.extend(_rows_lyrics(rows))
    out.extend(_rows_articulations(rows))
    out.extend(_rows_tuplets(rows))
    out.extend(_rows_chords(rows))
    out.extend(_rows_staff_expressions(rows))
    out.extend(_rows_measure_texts(rows))
    out.extend(_rows_groups(rows))
    return out


_HOLDS_WITHOUT_FRAME = """Frame holds naming a frame no `FR` row has; `_rows_details` drops them.

Seen in 2 of 2 examined files that failed with "gfhold ... has no matching frameSpec"
(Finale 3.7, 191,140 and 289,302 bytes): 3 of 450 and 12 of 705 holds, the rest of each file
resolving. The pool is untouched by this: no entry is reached through a frame that is not
there, so the same entries are kept and only those measures stay empty."""

_UNNAMED_FRAMES = """A Finale 3.x file whose `GF` holds all carry frame 0, read in order.

13 of 13 examined files that failed with "has N entries but no frame reaches any of them"
(Finale 3.5 and 3.7; two are byte-size twins) have this shape: one staff of holds, every hold's
first word 0, and `FR` rows numbered 1..N. In 12 of them N equals the number of holds (the
13th has two more frames than holds and stays refused). Frame k read as the k-th hold's
measure sums to that measure's length (beats x divbeat) in 415 of 428 pairs. The other 13 are
the pickup measure and its complement in the last measure (1536+3072, 1536+2560, 1024+3072
EDU against 4608/4096) in 6 files, and one measure 512 EDU over. Holds that skip measures
(ENTF005, WIEG010: 44 holds over 47 and 51 measures) still end on the complement of the
pickup, which another order would not. **Unverified:** that frames are in measure order in
every such file -- no oracle exists for any of them, and in files that do name their frames
the numbers do not always rise with the measure."""


_FRAME_IS_MEASURE = """A 3.x hold whose word 0 is 0, on a staff whose other holds name frame m in
measure m: frame m is its frame.

Seen in `LEHR006.MUS` (Finale 3.x, one staff): holds 1-16 name frames 1-16, holds 17-48 carry 0,
and frames 17-48 exist, are named by no hold, and each fills its measure (3072 EDU). Without
the rule the export kept 52 of 154 notes and printed 32 empty measures. Taken only when the
staff's named holds all follow frame = measure, the frame is unclaimed, and its entries sum
to the measure's length. **Unverified:** one file, no reference pair."""


def _holds_by_measure_number(
    rows: MusRows,
    gfholds: list[Record],
    frames: dict[int, tuple[int, int, int | None]],
    entries: tuple[Record, ...],
) -> list[Record]:
    """`gfholds`, with frameless 3.x holds given frame = measure where `_FRAME_IS_MEASURE` holds."""
    holds = [r for r in gfholds if r.tag == "gfhold"]
    claimed = {int(str(r.fields["frame1"])) for r in holds if "frame1" in r.fields}
    named: dict[int, list[tuple[int, int]]] = {}
    for record in holds:
        if "frame1" in record.fields:
            named.setdefault(int(record.attrs["cmper1"]), []).append(
                (int(record.attrs["cmper2"]), int(str(record.fields["frame1"])))
            )
    patterned = {staff for staff, pairs in named.items() if all(m == f for m, f in pairs)}
    by_num = {int(r.attrs["entnum"]): r for r in entries}
    out: list[Record] = []
    for record in gfholds:
        staff = int(record.attrs.get("cmper1", "0"))
        measure = int(record.attrs.get("cmper2", "0"))
        raw = rows.details.get(("GF", staff, measure))
        if (
            record.tag == "gfhold"
            and "frame1" not in record.fields
            and staff in patterned
            and raw is not None
            and raw.payload[:2] == b"\x00\x00"
            and measure in frames
            and measure not in claimed
            and _frame_edu(frames[measure], by_num) == _measure_edu(rows, measure)
        ):
            claimed.add(measure)
            record = Record(
                tag=record.tag,
                attrs=record.attrs,
                text=record.text,
                fields={**record.fields, "frame1": str(measure)},
            )
        out.append(record)
    return out


_GF_3X_SEQUENCE = 3
_CREATION_ORDER = """A 3.x hold with no frame in word 0 but a word 3: frames sit in creation order.

Word 3 (byte 6) of a 3.x `GF` is a running number that rises with the order the holds were made
(not the measure order, not a frame number: 109-169 in a file with 68 frames). Holds that carry a
frame in word 0 are the anchors; in 3 of 3 files read closely (`o_mol_vc.MUS`, `du_gr_bs.MUS`,
`G_GNA001.MUS`) the holds between two anchors, in word-3 order, take the frames just below the
next anchor, one each, and the anchor's own layer-2 frame is the one after it (so an anchor is
followed by a step of 2): frames 1-91 and 1-68 are used up exactly (59 holds + 32 anchors = 91;
61 + 7 = 68), with no gap and no overlap. `Blagadarju tebja, sasdatel.MUS` has staff 2 between two
runs of staff 1, and the frames just below the next anchor are the bass-register ones
(17-26); word 3 itself reads 8 too low there.
Taken only where every frame of the run exists, is claimed by no hold, and fills its measure (a
pickup does too: its start time and length add up to the measure; so may the piece's last measure
cut short by up to a quarter). Three more cases from NotePad's exports (see `docs/DECISIONS.md`):
an anchor with no word 3 ends the run before it, tried at its staff's last number and kept only if
that places more holds (`017_bas.MUS`: measure 18 names frame 18, measures 1-17 take 1-17); a run
after its staff's last anchor takes the frames that follow it, past a layer 2 only when the last
two anchors, in neighbouring measures, stepped by 2 (`navek_bs.MUS`: 71 holds, anchors 13..29,
then 31-80); and a run
of one staff that does not fit below an anchor, in a run mixed with another staff's, is tried on its
own (`45KAKPRE.MUS`). A word 0 that no frame answers to is stale, not a wall."""


def _holds_by_creation_order(
    rows: MusRows,
    gfholds: list[Record],
    frames: dict[int, tuple[int, int, int | None]],
    entries: tuple[Record, ...],
    unanchored: bool = False,
) -> list[Record]:
    """`gfholds`, with frameless 3.x holds that carry a word 3 given frames by `_CREATION_ORDER`.

    With `unanchored`, a file where no hold names a frame at all takes frame k for the k-th hold
    in word-3 order; the caller passes it only for a file that would otherwise be refused.
    """
    by_num = {int(r.attrs["entnum"]): r for r in entries}
    last_number: dict[int, int] = {}
    plain: list[tuple[int, int, int, Record, int | None]] = []
    padded: list[tuple[int, int, int, Record, int | None]] = []
    for record in sorted(
        (r for r in gfholds if r.tag == "gfhold"),
        key=lambda r: (int(r.attrs["cmper1"]), int(r.attrs["cmper2"])),
    ):
        staff = int(record.attrs["cmper1"])
        measure = int(record.attrs["cmper2"])
        raw = rows.details.get(("GF", staff, measure))
        if raw is None or len(raw.payload) < 2 * (_GF_3X_SEQUENCE + 1) or staff == 32767:
            continue
        number = _u16(raw.payload, 2 * _GF_3X_SEQUENCE, rows.byte_order)
        named = _u16(raw.payload, 0, rows.byte_order)
        frame = int(str(record.fields["frame1"])) if "frame1" in record.fields else None
        if named and frame is None and named in frames:
            # Names a frame that is there but not usable: a wall. A name no frame answers to is a
            # stale word 0 (`45KAKPRE.MUS`: staff 2, measures 11-34 name frames 95-320, none
            # of which the file has), and the hold is one more with no frame.
            frame = -1
        if number:
            last_number[staff] = number
            plain.append((number, staff, measure, record, frame))
            padded.append((number, staff, measure, record, frame))
        elif frame is not None and frame > 0 and staff in last_number:
            # An anchor with no number of its own: tried at its staff's last number, where it
            # ends the run before it (`017_bas.MUS`: measure 18 names frame 18, so measures 1-17
            # take 1-17), and kept only if that places more holds than leaving it out.
            padded.append((last_number[staff], staff, measure, record, frame))
    plain.sort(key=lambda item: item[:3])
    padded.sort(key=lambda item: item[:3])
    anchors = {
        int(str(r.fields["frame1"])) for r in gfholds if r.tag == "gfhold" and "frame1" in r.fields
    }
    last_measure = max((item[2] for item in plain), default=0)

    def solve(
        sequence: list[tuple[int, int, int, Record, int | None]], unanchored: bool
    ) -> dict[tuple[int, int], dict[str, str]]:
        claimed = set(anchors)

        def fits(frame: int, measure: int) -> bool:
            span = frames.get(frame)
            if span is None or frame in claimed:
                return False
            edu, wanted = _frame_edu(span, by_num), _measure_edu(rows, measure)
            # A pickup starts late (its start time plus its length fill the measure) and the
            # last measure of a piece may be cut short, by up to a quarter (`_CREATION_ORDER`).
            return (
                edu == wanted
                or (span[2] is not None and edu > 0 and span[2] + edu == wanted)
                or (measure == last_measure and 4 * edu >= 3 * wanted and edu < wanted)
            )

        given: dict[tuple[int, int], dict[str, str]] = {}
        if unanchored and sequence and all(item[4] is None for item in sequence):
            ordered = sorted(frames)
            if len(ordered) >= len(sequence):
                for (_, staff, measure, _, _), frame in zip(sequence, ordered, strict=False):
                    if not fits(frame, measure):
                        return {}
                    claimed.add(frame)
                    given[(staff, measure)] = {"frame1": str(frame)}
            return given
        index = 0
        while index < len(sequence):
            if sequence[index][4] is not None:
                index += 1
                continue
            end = index
            while end < len(sequence) and sequence[end][4] is None:
                end += 1
            run = sequence[index:end]
            if (
                end == len(sequence)
                and index
                and sequence[index - 1][4] not in (None, -1)
                and sequence[index - 1][1] == sequence[index][1]
            ):
                # A run after the last anchor: the frames that follow it, past its layer 2 when
                # the anchors before it each took two (`_CREATION_ORDER`).
                last = int(str(sequence[index - 1][4]))
                pair = [item for item in sequence[:index] if item[4] is not None and item[4] > 0][
                    -2:
                ]
                # The last two anchors in neighbouring measures two frames apart: each took two
                # (`navek_bs.MUS`: 13, 15, ... 29; `017_bas.MUS`: measures 38 and 39 name 38, 40).
                skip = int(
                    len(pair) == 2
                    and pair[0][1] == pair[1][1]
                    and abs(pair[1][2] - pair[0][2]) == 1
                    and pair[1][4] - pair[0][4] == 2  # type: ignore[operator]
                )
                top = max(claimed | {last}) + 1 + skip
                chosen = list(range(top, top + len(run)))
                if all(fits(frame, item[2]) for frame, item in zip(chosen, run, strict=True)):
                    for frame, item in zip(chosen, run, strict=True):
                        claimed.add(frame)
                        given[(item[1], item[2])] = {"frame1": str(frame)}
            elif end < len(sequence) and sequence[end][4] is not None and sequence[end][4] != -1:
                # The whole run takes the frames just below the anchor; failing that, the last
                # staff's part of it (`45KAKPRE.MUS`: 20 holds of staff 16, then 17 of staff 2,
                # which are the 17 frames below measure 28's).
                tail = len(run)
                while tail and run[tail - 1][1] == run[-1][1]:
                    tail -= 1
                prior = sequence[index - 1] if index else None
                gap = (
                    int(str(sequence[end][4])) - int(str(prior[4])) - 1
                    if prior is not None and prior[4] is not None and prior[4] > 0
                    else 0
                )
                for part in (run, run[tail:]):
                    # Anchors of one staff on both sides more than twice the run apart leave
                    # room for other holds' frames: the run's place is not known
                    # (`45KAKPRE.MUS`: staff 3 measures 2-10 between frames 688 and 713).
                    if prior is not None and prior[1] == part[0][1] and gap > 2 * len(part) + 1:
                        continue
                    top = int(str(sequence[end][4])) - len(part)
                    chosen = list(range(top, top + len(part)))
                    floor = sequence[index - 1][4] if index and sequence[index - 1][4] else 0
                    if (
                        top > int(str(floor))
                        and all(fits(f, item[2]) for f, item in zip(chosen, part, strict=True))
                        and len(set(chosen)) == len(chosen)
                    ):
                        for frame, item in zip(chosen, part, strict=True):
                            claimed.add(frame)
                            given[(item[1], item[2])] = {"frame1": str(frame)}
                        break
            index = end
        # The layer-2 frame of an anchor is the one after it, when the next hold skips exactly it.
        for position, item in enumerate(sequence[:-1]):
            own = given.get((item[1], item[2]), {}).get("frame1") or (
                str(item[4]) if item[4] and item[4] > 0 else None
            )
            after = sequence[position + 1]
            following = given.get((after[1], after[2]), {}).get("frame1") or (
                str(after[4]) if after[4] and after[4] > 0 else None
            )
            if (
                own is not None
                and following is not None
                and "frame2" not in item[3].fields
                and int(following) == int(own) + 2
                and fits(int(own) + 1, item[2])
            ):
                claimed.add(int(own) + 1)
                given.setdefault((item[1], item[2]), {})["frame2"] = str(int(own) + 1)
        return given

    given = solve(plain, unanchored)
    if padded != plain:
        wider = solve(padded, False)
        if len(wider) > len(given):
            given = wider
    if not given:
        return gfholds
    out: list[Record] = []
    for record in gfholds:
        key = (int(record.attrs.get("cmper1", "0")), int(record.attrs.get("cmper2", "0")))
        extra = given.get(key)
        if record.tag == "gfhold" and extra:
            record = Record(
                tag=record.tag,
                attrs=record.attrs,
                text=record.text,
                fields={**record.fields, **extra},
            )
        out.append(record)
    return out


def _frame_edu(span: tuple[int, int, int | None], by_num: dict[int, Record]) -> int:
    """The time a frame's entries take, grace notes aside; -1 if its chain does not close."""
    total, number = 0, span[0]
    for _ in range(len(by_num) + 1):
        record = by_num.get(number)
        if record is None:
            return -1
        if "graceNote" not in record.fields:
            total += int(str(record.fields.get("dura", "0")))
        if number == span[1]:
            return total
        number = int(record.attrs["next"])
    return -1


_LAYOUT_ORDER = """A 3.x hold with no frame sits between its neighbours' frames, in layout order.

`45KAKPRE.MUS` (16 staves, 50 measures, 710 frames; NotePad exports 13 parts): the first 483 frames
were made measure by measure, the staves of a measure one after another (measure 3 is frames
15-24 for staves 2-11, measure 4 25-34). Most holds name their frame (word 0), but 76 of those
frames are named by no hold (staff 6 "Viol II" has no name for any of its 50 holds, staff 3
"Man II" for 9 of them). Matched against NotePad's export by rhythm and melodic intervals, each of
them is the frame that sits between its neighbours' (staff 6 measure 17 is frame 156, between
staff 5's 155 and staff 7's 157; measures 6-10 are 46, 56, 66, 76, 86; 15 of 15 sampled measures
agree, the count of free frames between two named neighbours equals the count of holds without a
frame in 45 of 45 gaps). Word 0 of a hold whose frame is gone (95, 104 ... in staff 2) still
marks its place. The holds whose number does not rise with (measure, staff) -- copies made later
(staff 3 names 713-736, staff 12 491-539) -- are not on the line: its longest rising run is.
Taken between two neighbours on that line only when the free frames between them and the holds
without a frame are as many, and each frame fills its measure. The order is measure-major (this
file) or staff-major, whichever has the longer rising run (a file entered staff by staff has
frames rising with the staff). A hold off the line that names a frame, followed by holds of its
staff with none (or a stale word), takes the free frames right after it when they are as many
(`45KAKPRE.MUS` staff 2: measure 28 names 754, measures 29-34 are 755-760)."""


def _increasing_run(values: list[int]) -> list[int]:
    """Indices of a longest strictly rising run of `values`."""
    tails: list[int] = []
    at: list[int] = []
    previous = [-1] * len(values)
    for index, value in enumerate(values):
        place = bisect.bisect_left(tails, value)
        if place == len(tails):
            tails.append(value)
            at.append(index)
        else:
            tails[place] = value
            at[place] = index
        previous[index] = at[place - 1] if place else -1
    out: list[int] = []
    cursor = at[-1] if at else -1
    while cursor >= 0:
        out.append(cursor)
        cursor = previous[cursor]
    return out[::-1]


def _layout_given(
    rows: MusRows,
    gfholds: list[Record],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    staff_major: bool,
) -> tuple[int, dict[tuple[int, int], dict[str, str]]]:
    """The frames holds take in one of the two orders, and how long the line they sit on is."""
    holds = sorted(
        (
            r
            for r in gfholds
            if r.tag == "gfhold"
            and r.attrs["cmper1"] != "32767"
            and ("GF", int(r.attrs["cmper1"]), int(r.attrs["cmper2"])) in rows.details
        ),
        key=lambda r: (
            (int(r.attrs["cmper1"]), int(r.attrs["cmper2"]))
            if staff_major
            else (int(r.attrs["cmper2"]), int(r.attrs["cmper1"]))
        ),
    )
    words = [
        _u16(
            rows.details[("GF", int(r.attrs["cmper1"]), int(r.attrs["cmper2"]))].payload,
            0,
            rows.byte_order,
        )
        for r in holds
    ]
    marked = [index for index, word in enumerate(words) if word]
    line = [marked[i] for i in _increasing_run([words[index] for index in marked])]
    if len(line) < 20 or 2 * len(line) < len(marked):
        return 0, {}
    used = {
        int(str(v))
        for r in gfholds
        if r.tag == "gfhold"
        for k, v in r.fields.items()
        if k.startswith("frame")
    }
    free = sorted(set(frames) - used)
    given: dict[tuple[int, int], dict[str, str]] = {}
    for left, right in zip(line, line[1:], strict=False):
        low, high = words[left], words[right]
        wanted = [
            r
            for index, r in enumerate(holds[left + 1 : right], left + 1)
            if not words[index] and "frame1" not in r.fields
        ]
        between = [f for f in free if low < f < high]
        if not wanted or len(between) != len(wanted):
            continue
        chosen = []
        for frame, record in zip(between, wanted, strict=True):
            span = frames[frame]
            edu, length = _frame_edu(span, by_num), _measure_edu(rows, int(record.attrs["cmper2"]))
            if edu != length and not (span[2] is not None and edu > 0 and span[2] + edu == length):
                break
            chosen.append((record, frame))
        else:
            for record, frame in chosen:
                given[(int(record.attrs["cmper1"]), int(record.attrs["cmper2"]))] = {
                    "frame1": str(frame)
                }
    # A hold off the line that names a frame, followed by holds of its staff with none: the frames
    # right after it, when they are free and as many as those holds.
    taken = {int(v["frame1"]) for v in given.values()}
    by_staff: dict[int, list[Record]] = {}
    for record in sorted(holds, key=lambda r: int(r.attrs["cmper2"])):
        by_staff.setdefault(int(record.attrs["cmper1"]), []).append(record)
    off_line = {id(holds[index]) for index in line}
    for staff_holds in by_staff.values():
        for position, record in enumerate(staff_holds):
            if id(record) in off_line or "frame1" not in record.fields:
                continue
            follow = int(str(record.fields["frame1"]))
            run: list[Record] = []
            for other in staff_holds[position + 1 :]:
                gap = int(other.attrs["cmper2"]) - int((run[-1] if run else record).attrs["cmper2"])
                word = _u16(
                    rows.details[
                        ("GF", int(other.attrs["cmper1"]), int(other.attrs["cmper2"]))
                    ].payload,
                    0,
                    rows.byte_order,
                )
                # A word that no frame answers to is stale (`_CREATION_ORDER`).
                if gap != 1 or "frame1" in other.fields or word in frames:
                    break
                run.append(other)
            ahead = 0
            while follow + 1 + ahead in free and follow + 1 + ahead not in taken:
                ahead += 1
            if not run or ahead != len(run):
                continue
            measures = [int(other.attrs["cmper2"]) for other in run]
            frames_run = [follow + 1 + n for n in range(ahead)]
            if all(
                _frame_edu(frames[f], by_num) == _measure_edu(rows, m)
                for f, m in zip(frames_run, measures, strict=True)
            ):
                for other, frame in zip(run, frames_run, strict=True):
                    given[(int(other.attrs["cmper1"]), int(other.attrs["cmper2"]))] = {
                        "frame1": str(frame)
                    }
                    taken.add(frame)
    return len(line), given


def _holds_by_layout_order(
    rows: MusRows,
    gfholds: list[Record],
    frames: dict[int, tuple[int, int, int | None]],
    entries: tuple[Record, ...],
) -> list[Record]:
    """`gfholds`, with holds that have no frame given the free frames between neighbours.

    See `_LAYOUT_ORDER`. The order is measure-major or staff-major, whichever has the longer rising
    run of named frames.
    """
    by_num = {int(r.attrs["entnum"]): r for r in entries}
    by_measure = _layout_given(rows, gfholds, frames, by_num, False)
    by_staff = _layout_given(rows, gfholds, frames, by_num, True)
    given = (by_staff if by_staff[0] > by_measure[0] else by_measure)[1]
    if not given:
        return gfholds
    out: list[Record] = []
    for record in gfholds:
        extra = given.get(
            (int(record.attrs.get("cmper1", "0")), int(record.attrs.get("cmper2", "0")))
        )
        if record.tag == "gfhold" and extra:
            record = Record(
                tag=record.tag,
                attrs=record.attrs,
                text=record.text,
                fields={**record.fields, **extra},
            )
        out.append(record)
    return out


_LATER_LAYERS = """Frames no hold names are the later layers, staff by staff, measure by measure.

In a 3.x file the second (and third) layer of a measure has no word in its `GF` hold: the hold
names layer 1 only (word 0), and the other frames sit in the frame table unreferenced. Read
from Finale NotePad 2012's export of the same file: `psalm47.mus` has 446 frames, 221 named; the
225 others, in number order, are layer 2 of staff 1's 107 holds (measure order), then of staff 2's
116 holds, then 2 more (NotePad's voice 3, measures 66-67); each fits the measure it takes (or
the hold's own layer-1 frame, for a pickup). `Blagadarju tebja, sasdatel.MUS`: 36 unnamed
frames = staff 1 layer 2 in 17 measures (frames 19-26 and 36-44) and staff 2 layer 3 in
measures 9-17 (45-53), as NotePad has them. Taken with a cursor over the unnamed frames: a hold
takes the next frame if it fits, else (its measure has no second layer) is skipped. A hold of a
staff with no layer-1 frame at all takes a pickup frame too. Also taken: about one free frame per
hold of the staves that have no frame at all (`Meine Seele ist stille zu Gott (2).MUS`), and a
single staff of four or more framed holds with between half and all as many free frames (the layer
starts late; `Jesus ist erstanden/Chor.MUS`). See `docs/DECISIONS.md`.

Round 5 (`Hoch tut euch auf/Chor.MUS`, `O ti, prastranstwom.MUS`): only the staves the score lists
(`IU` 0) count and take frames, a third order is tried (all holds in word-3 order, one cursor),
staves are left out when the others' holds are exactly as many as the free frames, and where the
free frames sit a fixed distance from the first-layer frames of runs of neighbouring holds (a
copied block) that reading is taken whole (`_layers_by_shift`).

Round 6 replaces the cursor and its gates (`look`, a made-order cursor taken only when the plain
reading placed under 0.7 of the frames, the copies taken only when mirrored) by one reading: in
each of four orders of the holds (measure order, creation order per staff, word-3 order over all
staves, the order of the first frames) the holds and the free frames are aligned (`_align_layers`):
a frame goes to a hold after the frames of the holds before it, holds without a later layer and
stale frames are skipped, and the alignment with the most frames that fit wins. A frame fits a
hold when it is as long as the hold's first frame (8), or at least half as long (4: a layer that
stops early), plus 1 when it repeats the first layer's rhythm. The reading of the four orders and
of the copies whose frames fit best is kept, a tie keeping the earlier one. Not told by anything in
the file, and so left to the old cursor: files with fewer free frames than 0.9 of the holds.

Round 7 reads what the file does tell (`_layers_by_marks`), in `kc011.mus`, `Der Herr ist mein
Hirte.MUS`, `DuGrosse.mus`, `kc100.MUS`, `Begleitung.MUS`, `G_Gnade.mus`, `wawdhech.mus` and
others, and checked against NotePad's export:

- Word 3 of a hold (its creation number) is non-zero exactly for the holds that have a later layer
  (`G_Gnade.mus` staff 1: the 19 holds NotePad gives a voice 2 are the 19 with a number; the
  others have 0 though they hold music). A staff whose holds all have 0 has no later layer
  (`Der Herr ist mein Hirte.MUS` staff 3; the old cursor gave it 3 notes).
- The last entry of a frame points at the first entry of the next frame of the same layer
  and staff: every layer of a staff is one chain of frames, in measure order, however the frame
  numbers run (`kc011.mus`: layer 1 is frames 1-16, layer 2 is 17-24, 33-36, 29-32 and measures 9-12
  have 33-36, though 29-32 come first; a hold with a layer 2 in only some measures chains just
  those, so `G_Gnade.mus` staff 1's 19 frames are measures 1, 2, 3, 4, 6, 10, ...).
- So a chain of free frames goes, in its order, to the staff's holds that have a number and no
  second layer yet; a chain that finds no such hold is a third layer. The staff takes the chain
  that places most frames, then the one whose rhythm repeats its first layer clearly better (more
  than a tenth of the frames), then the one whose first layer comes first in the file; a third
  layer goes to the staff whose frames lie next to it in number.
- The reading is sound when every second-layer chain is as long as its staff's holds left, give or
  take one. Then it replaces the gated readings. When it is not (`Hoch tut euch auf/Chor.MUS`:
  chains of 3, 12, 28 or 37 frames among 109 holds; `45KAKPRE.MUS`: 29 stale frames and 284 holds
  with a number), the place of a chain is a choice and the old readings stay as they were.

Round 7b: the file names the later layers itself (`_layers_by_links`), so the choices above are
only the fallback. `LL` rows (details, `cmper1` = a hold's creation number = word 3 of its `GF`,
`cmper2` = the layer index 1-3) carry the frame as word 0 and the same number again in word 3. In
`O heilger Geist, wir bitten.MUS` LL(1..17, 1) name frames 18-34 (staff 1) and LL(18..34, 1) frames
52-68 (staff 2), where the chains' order, the rhythm and the register could not tell the staves
apart (staff 1 got staff 2's second layer: pitch 0.99 -> 0.45); `Partitur - 008 Vocal.MUS`:
LL(89, 1) = frame 2 for measure 6 (hold 6 has no layer-1 frame), the last frame a short one that no
alignment had to fit. 11,965 rows with a frame in 164 of the 606 files of the three NotePad sets:
word 3 equals `cmper1` in every one. A frame a hold already has, one two holds claim, and a number
two holds share are left to the readings above."""


def _shown_staves(rows: MusRows) -> set[int]:
    """The staves of the score's own instrument list (`IU` 0); empty where the file has none."""
    record = rows.others.get(("IU", 0))
    if record is None:
        return set()
    slots = len(record.payload) // _ROWS_INST_SLOT
    words = (_u16(record.payload, n * _ROWS_INST_SLOT, rows.byte_order) for n in range(slots))
    return {word for word in words if word}


def _gf_creation_number(rows: MusRows, record: Record) -> int:
    """Word 3 of a 3.x hold: 0 for a hold nothing was ever written on."""
    raw = rows.details.get(("GF", int(record.attrs["cmper1"]), int(record.attrs["cmper2"])))
    if raw is None or len(raw.payload) < 2 * (_GF_3X_SEQUENCE + 1):
        return 0
    return _u16(raw.payload, 2 * _GF_3X_SEQUENCE, rows.byte_order)


def _layers_by_links(
    rows: MusRows,
    holds: list[Record],
    frames: dict[int, tuple[int, int, int | None]],
) -> dict[tuple[int, int], dict[str, str]]:
    """The later layers the file names itself: `LL` rows, one per hold number and layer."""
    named = {int(str(v)) for r in holds for k, v in r.fields.items() if k.startswith("frame")}
    by_number: dict[int, list[Record]] = {}
    for record in holds:
        number = _gf_creation_number(rows, record)
        if number:
            by_number.setdefault(number, []).append(record)
    claimed: dict[int, list[tuple[Record, int]]] = {}
    for number, owners in by_number.items():
        if len(owners) != 1:
            continue
        for layer in (1, 2, 3):
            raw = rows.details.get(("LL", number, layer))
            if raw is None or len(raw.payload) < 2:
                continue
            frame = _u16(raw.payload, 0, rows.byte_order)
            if frame in frames and frame not in named:
                claimed.setdefault(frame, []).append((owners[0], layer))
    taken: dict[tuple[int, int], dict[int, int]] = {}
    for frame, claimants in claimed.items():
        if len(claimants) == 1:
            record, layer = claimants[0]
            key = (int(record.attrs["cmper1"]), int(record.attrs["cmper2"]))
            taken.setdefault(key, {})[layer] = frame
    given: dict[tuple[int, int], dict[str, str]] = {}
    by_key = {(int(r.attrs["cmper1"]), int(r.attrs["cmper2"])): r for r in holds}
    for key, layers in taken.items():
        fields = by_key[key].fields
        slots = [n for n in (2, 3, 4) if f"frame{n}" not in fields]
        for slot, layer in zip(slots, sorted(layers), strict=False):
            given.setdefault(key, {})[f"frame{slot}"] = str(layers[layer])
    return given


def _later_layers_in_order(
    rows: MusRows,
    gfholds: list[Record],
    frames: dict[int, tuple[int, int, int | None]],
    entries: tuple[Record, ...],
) -> list[Record]:
    """`gfholds`, with the frames no hold names given to holds as later layers (`_LATER_LAYERS`)."""
    by_num = {int(r.attrs["entnum"]): r for r in entries}
    shown = _shown_staves(rows)
    # The staves the score does not list are not exported, and a frame no hold names is not theirs
    # either (`_LATER_LAYERS`); unless the free frames only add up counting them too.
    everyone = [r for r in gfholds if r.tag == "gfhold"]
    visible = [r for r in everyone if not shown or int(r.attrs["cmper1"]) in shown]
    named = {
        int(str(v))
        for r in gfholds
        if r.tag == "gfhold"
        for k, v in r.fields.items()
        if k.startswith("frame")
    }
    free = sorted(set(frames) - named)
    # Only a file whose unnamed frames are about one per hold (every measure has a second
    # layer). A few unnamed frames among hundreds of holds (16 of 18 files so changed lost
    # pitch agreement with NotePad's export) cannot be told apart from stale ones by order.
    # Every hold counts, an empty one or one whose named frame is gone too.
    if not free:
        return gfholds

    def usable(pool: list[Record]) -> list[Record] | None:
        holds = [
            r
            for r in pool
            if ("frame1" in r.fields or _gf_creation_number(rows, r))
            and int(r.attrs["cmper1"]) != 32767
        ]
        if not holds:
            return None
        counted = sum(1 for r in pool if r.attrs["cmper1"] != "32767")
        # About one per hold, or about one per hold of the staves with no layer-1 frame at all
        # (`Meine Seele ist stille zu Gott (2).MUS`: 17 free; staff 1 has 17 holds named, staff 2
        # none, staff 4 one empty hold).
        framed = {r.attrs["cmper1"] for r in pool if "frame1" in r.fields}
        unframed = sum(1 for r in pool if r.attrs["cmper1"] not in framed | {"32767"})
        # A staff alone in the file whose later layer starts late: fewer frames than holds, the
        # frames going to the holds at its end (`give_later_layers`; `Chor.MUS` of "Jesus ist
        # erstanden": 8 holds, 4 free frames, NotePad has a second layer in the last 4 measures).
        alone = (
            len({r.attrs["cmper1"] for r in holds}) == 1
            and all("frame1" in r.fields for r in holds)
            and len(holds) >= 4
            and len(holds) // 2 <= len(free) <= len(holds)
        )
        if alone or any(0.85 * n <= len(free) <= 1.15 * n for n in (counted, unframed)):
            return holds
        return None

    linked = _layers_by_links(rows, everyone, frames)
    if linked:
        return _with_frames(gfholds, linked)
    # See `_LATER_LAYERS`: the holds that carry a creation number are the ones with a later layer.
    pool = [r for r in everyone if r.attrs["cmper1"] != "32767" and _gf_creation_number(rows, r)]
    if pool:
        chained, sound = _layers_by_marks(pool, free, frames, by_num, rows)
        if sound and chained:
            return _with_frames(gfholds, chained)
    holds = usable(visible)
    if holds is None and len(visible) != len(everyone):
        holds = usable(everyone)
    if holds is None:
        return gfholds
    holds = _staves_filling(holds, len(free))
    # Frames fewer than 0.9 of the holds: some holds have no later layer, and which ones the
    # frames do not say (`Der Herr ist mein Hirte.MUS`: 79 frames, 90 holds, `Klavier (fuer
    # Kinder).MUS`: 142 frames, 163 holds; an alignment placed every frame, notes 0.94 -> 0.69
    # and pitch 0.97 -> 0.71 for Klavier). The cursor, which stops at the first frame that fits
    # no hold, stays there: a threshold, fitted to these two files.
    if 10 * len(free) < 9 * len(holds):
        return _with_frames(gfholds, _later_layers_plain(holds, free, frames, by_num, rows))
    # Each order is read as an alignment of the holds with the free frames (`_align_layers`); copies
    # at a fixed distance (`_layers_by_shift`) are the one reading that is not in order. The
    # reading whose frames fit their holds best wins, a tie keeping the earlier one.
    by_measure = sorted(holds, key=lambda r: (int(r.attrs["cmper1"]), int(r.attrs["cmper2"])))
    readings = [
        _align_layers(ordered, free, frames, by_num, rows)
        for ordered in (
            by_measure,
            _in_creation_order(rows, holds),
            _made_order(rows, holds),
            _in_frame_order(holds),
        )
    ]
    readings.append(_layers_by_shift(holds, free, frames, by_num, rows))
    given: dict[tuple[int, int], dict[str, str]] = {}
    best = -1
    for trial in readings:
        score = _layers_score(trial, holds, frames, by_num, rows)
        if score > best:
            given, best = trial, score
    return _with_frames(gfholds, given)


def _later_layers_plain(
    holds: list[Record],
    free: list[int],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
) -> dict[tuple[int, int], dict[str, str]]:
    """The later layers by a cursor over the free frames, in measure order or the order made.

    The reading under which more holds find a frame that fits its measure is kept; when both use
    every unnamed frame (`Priklonis ko me, o Bosche.MUS`, 23 of 23) the creation order wins, else a
    tie keeps measure order.
    """
    by_measure = sorted(holds, key=lambda r: (int(r.attrs["cmper1"]), int(r.attrs["cmper2"])))
    given: dict[tuple[int, int], dict[str, str]] = {}
    for ordered in (by_measure, _in_creation_order(rows, holds)):
        trial = _give_later_layers(ordered, free, frames, by_num, rows)
        # The order of the staves' own runs wins a tie.
        ties = len(trial) == len(free) and given != trial and bool(given)
        if len(trial) > len(given) or ties:
            given = trial
    return given


def _with_frames(
    gfholds: list[Record], given: dict[tuple[int, int], dict[str, str]]
) -> list[Record]:
    """`gfholds` with the frames of `given` (by staff and measure) added to their holds."""
    if not given:
        return gfholds
    out: list[Record] = []
    for record in gfholds:
        extra = given.get(
            (int(record.attrs.get("cmper1", "0")), int(record.attrs.get("cmper2", "0")))
        )
        if record.tag == "gfhold" and extra:
            record = Record(
                tag=record.tag,
                attrs=record.attrs,
                text=record.text,
                fields={**record.fields, **extra},
            )
        out.append(record)
    return out


_MAX_ALIGN_CELLS = 3_000_000


def _rhythm(
    number: int, frames: dict[int, tuple[int, int, int | None]], by_num: dict[int, Record]
) -> tuple[tuple[int, int], ...]:
    """The (duration, notes) of a frame's entries, grace notes aside."""
    out: list[tuple[int, int]] = []
    at = frames[number][0]
    for _ in range(len(by_num) + 1):
        record = by_num.get(at)
        if record is None:
            break
        if "graceNote" not in record.fields:
            out.append(
                (
                    int(str(record.fields.get("dura", "0"))),
                    int(str(record.fields.get("numNotes", "0"))),
                )
            )
        if at == frames[number][1]:
            break
        at = int(record.attrs["next"])
    return tuple(out)


def _layer_fit(
    record: Record,
    frame: int,
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
    cache: dict[int, tuple[tuple[int, int], ...]],
    whole_only: bool = False,
) -> int:
    """How well `frame` suits `record` as a later layer: 0 no, 4 shorter, 8 as long, +1 same rhythm.

    The frame is as long as the hold's first frame (or its measure, for a hold with none); one at
    least half as long is a layer that stops early; a hold with no first frame also takes a pickup
    (start time and length fill the measure), and with `whole_only` takes nothing shorter, being
    its only layer. A later layer often repeats the rhythm of the first (`_LATER_LAYERS`).
    """
    first = frames.get(int(str(record.fields.get("frame1", 0))))
    wanted = (
        _frame_edu(first, by_num)
        if first is not None
        else _measure_edu(rows, int(record.attrs["cmper2"]))
    )
    span = frames[frame]
    edu = _frame_edu(span, by_num)
    if edu <= 0:
        return 0
    if edu == wanted or (first is None and span[2] is not None and span[2] + edu == wanted):
        weight = 8
    elif wanted > edu >= wanted / 2 and not (whole_only and first is None):
        weight = 4
    else:
        return 0
    if first is not None:
        number = int(str(record.fields["frame1"]))
        if number not in cache:
            cache[number] = _rhythm(number, frames, by_num)
        if frame not in cache:
            cache[frame] = _rhythm(frame, frames, by_num)
        weight += cache[number] == cache[frame]
    return weight


def _align_layers(
    ordered: list[Record],
    free: list[int],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
    near: bool = False,
) -> dict[tuple[int, int], dict[str, str]]:
    """The later-layer frames of `ordered`, by the alignment with the free frames that fits best.

    Holds and free frames each come in an order, and a frame belongs to a hold after the frames
    of the holds before it: a monotone alignment, holds without a later layer and frames of no
    hold (stale ones) skipped on either side, scored by `_layer_fit`. Among equal alignments the
    one that takes the later holds wins (a staff whose second layer starts late).
    """
    cells = (len(ordered) + 1) * (len(free) + 1)
    if cells > _MAX_ALIGN_CELLS:
        return {}
    cache: dict[int, tuple[tuple[int, int], ...]] = {}
    width = len(free) + 1
    best = [0] * cells
    for i in range(len(ordered) - 1, -1, -1):
        record = ordered[i]
        for j in range(len(free) - 1, -1, -1):
            here = best[(i + 1) * width + j]
            if best[i * width + j + 1] > here:
                here = best[i * width + j + 1]
            fit = _layer_fit(record, free[j], frames, by_num, rows, cache, near)
            if fit and near:
                # A frame numbered next to the hold's own first frame breaks a tie.
                fit = fit * 4 + (abs(free[j] - int(str(record.fields.get("frame1", -9)))) == 1) * 3
                # A hold with no first layer has nothing else.
                fit += 8 * ("frame1" not in record.fields)
            if fit:
                via = fit + best[(i + 1) * width + j + 1]
                if via > here:
                    here = via
            best[i * width + j] = here
    pairs: list[tuple[int, int]] = []
    i = j = 0
    while i < len(ordered) and j < len(free):
        here = best[i * width + j]
        if here == best[(i + 1) * width + j]:
            i += 1
        elif here == best[i * width + j + 1]:
            j += 1
        else:
            pairs.append((i, j))
            i += 1
            j += 1
    given: dict[tuple[int, int], dict[str, str]] = {}
    for i, j in pairs:
        record = ordered[i]
        slot = next((n for n in (2, 3, 4) if f"frame{n}" not in record.fields), None)
        if slot is not None:
            given[(int(record.attrs["cmper1"]), int(record.attrs["cmper2"]))] = {
                f"frame{slot}": str(free[j])
            }
    return given


def _layers_score(
    given: dict[tuple[int, int], dict[str, str]],
    holds: list[Record],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
) -> int:
    """The summed `_layer_fit` of the frames `given` gives its holds."""
    cache: dict[int, tuple[tuple[int, int], ...]] = {}
    total = 0
    for record in holds:
        extra = given.get((int(record.attrs["cmper1"]), int(record.attrs["cmper2"])))
        if extra is not None:
            total += _layer_fit(
                record, int(next(iter(extra.values()))), frames, by_num, rows, cache
            )
    return total


def _give_later_layers(
    ordered: list[Record],
    free: list[int],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
    split: bool = True,
) -> dict[tuple[int, int], dict[str, str]]:
    """The later-layer frames each hold of `ordered` takes, with a cursor over `free`.

    With `split` the last staff's holds come after the others'; without, `ordered` is one run.
    """
    given: dict[tuple[int, int], dict[str, str]] = {}
    # The last staff, when fewer frames are left than it has holds, has its second layer in the
    # holds at the end: the layer starts late, it does not stop early (`_LATER_LAYERS`).
    last = ordered[-1].attrs["cmper1"]
    head = [r for r in ordered if not split or r.attrs["cmper1"] != last]
    tail = [r for r in ordered if split and r.attrs["cmper1"] == last]

    def wanted(record: Record) -> int:
        first = frames.get(int(str(record.fields.get("frame1", 0))))
        measure = int(record.attrs["cmper2"])
        return _frame_edu(first, by_num) if first is not None else _measure_edu(rows, measure)

    def take(group: list[Record], at: int) -> int:
        lengths = [wanted(record) for record in group]

        def fits(record: Record, index: int, frame: int) -> bool:
            # A hold with no layer-1 frame also takes a pickup (start time and length fill the
            # measure).
            span = frames[frame]
            edu = _frame_edu(span, by_num)
            return edu == lengths[index] or (
                "frame1" not in record.fields
                and span[2] is not None
                and edu > 0
                and span[2] + edu == lengths[index]
            )

        for position, record in enumerate(group):
            if at >= len(free):
                break
            # A hold with no layer-1 frame holds its first frame in layer 2 (`_LATER_LAYERS`).
            slot = next((n for n in (2, 3, 4) if f"frame{n}" not in record.fields), None)
            frame = free[at]
            if slot is not None and fits(record, position, frame):
                given[(int(record.attrs["cmper1"]), int(record.attrs["cmper2"]))] = {
                    f"frame{slot}": str(frame)
                }
                at += 1
        return at

    cursor = take(head, 0)
    left = len(free) - cursor
    cursor = take(tail[max(0, len(tail) - left) :], cursor)
    return given


def _staves_filling(holds: list[Record], free: int) -> list[Record]:
    """`holds` of the staves that account for every free frame, when some staves can be left out.

    One later-layer frame per hold, and more frames than holds is the usual excess; but when the
    holds of some of the staves are exactly as many as the free frames, the others have no later
    layer (`O ti, prastranstwom.MUS`: 153 free frames, staves 1 and 2 have 76 + 77 holds and staff 3
    has 16 holds that NotePad shows with one layer; leaving it out the 40 of 153 frames that fitted
    became 153 of 153). The fewest holds left out wins; a tie leaves every staff in.
    """
    counts: dict[str, int] = {}
    for record in holds:
        counts[record.attrs["cmper1"]] = counts.get(record.attrs["cmper1"], 0) + 1
    staves = sorted(counts)
    if len(holds) == free or len(staves) < 2 or len(staves) > _MAX_SUBSET_STAVES:
        return holds
    best: list[tuple[str, ...]] = []
    for mask in range(1, (1 << len(staves)) - 1):
        chosen = tuple(staff for n, staff in enumerate(staves) if mask >> n & 1)
        if sum(counts[staff] for staff in chosen) == free:
            best.append(chosen)
    if not best:
        return holds
    most = max(len(chosen) for chosen in best)
    top = [chosen for chosen in best if len(chosen) == most]
    if len(top) != 1:
        return holds
    return [r for r in holds if r.attrs["cmper1"] in top[0]]


_MAX_SUBSET_STAVES = 14


_MAX_SHIFT_WORK = 4_000_000
_MIN_SHIFT_RUN = 3
_SHIFT_SHARE = 0.7


def _layers_by_shift(
    holds: list[Record],
    free: list[int],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
) -> dict[tuple[int, int], dict[str, str]]:
    """Later-layer frames found as copies of a block of layer-1 frames at a fixed distance.

    See `_LATER_LAYERS`: the free frames come in runs, each the second layer of a run of
    neighbouring holds, and the frame is its hold's first frame plus one distance for the whole run
    (`O ti, prastranstwom.MUS` staff 1: measures 1-21 hold frames 1-18 and their second layer is
    43-60, measures 22-25 hold 61-64 and have 19-22, measures 26-27 hold 23-24 and have 65-66; the
    distance is 42 each time, with the sign changing).
    """
    by_staff: dict[int, list[Record]] = {}
    for record in sorted(holds, key=lambda r: (int(r.attrs["cmper1"]), int(r.attrs["cmper2"]))):
        if "frame1" in record.fields:
            by_staff.setdefault(int(record.attrs["cmper1"]), []).append(record)
    owner: dict[int, tuple[int, int] | None] = {}
    for staff, listed in by_staff.items():
        for index, record in enumerate(listed):
            frame = int(str(record.fields["frame1"]))
            owner[frame] = None if frame in owner else (staff, index)
    if len(free) * len(owner) > _MAX_SHIFT_WORK:
        return {}

    def fits(record: Record, frame: int) -> bool:
        wanted = _frame_edu(frames[int(str(record.fields["frame1"]))], by_num)
        edu = _frame_edu(frames[frame], by_num)
        return 0 < edu <= wanted or edu == _measure_edu(rows, int(record.attrs["cmper2"]))

    used: set[int] = set()
    taken: set[tuple[int, int]] = set()
    given: dict[tuple[int, int], dict[str, str]] = {}

    def runs_from(order: list[int], start: int, place: tuple[int, int]) -> list[tuple[int, Record]]:
        shift = int(str(by_staff[place[0]][place[1]].fields["frame1"])) - order[start]
        run: list[tuple[int, Record]] = []
        at = start
        here: tuple[int, int] | None = place
        while at < len(order) and here is not None and here not in taken:
            record = by_staff[here[0]][here[1]]
            if order[at] + shift != int(str(record.fields["frame1"])) or not fits(
                record, order[at]
            ):
                break
            run.append((order[at], record))
            at += 1
            following = here[1] + 1
            here = (here[0], following) if following < len(by_staff[here[0]]) else None
        return run

    def candidates() -> list[tuple[int, int, list[tuple[int, Record]]]]:
        """Every maximal run, as (distance, start, run); a run begins where none extends back."""
        order = [f for f in free if f not in used]
        found = []
        for start, first in enumerate(order):
            for frame, place in owner.items():
                if (
                    place is None
                    or place in taken
                    or "frame2" in by_staff[place[0]][place[1]].fields
                ):
                    continue
                run = runs_from(order, start, place)
                if run:
                    found.append((frame - first, first, run))
        return found

    # How much of the free frames each distance explains, over every run of three or more: the
    # copies of one score part share one distance (42 for both staves of `O ti, prastranstwom.MUS`),
    # so among equally long runs the distance the others also use wins, and a run of one or two
    # frames is taken at such a distance (the 2 frames of staff 2's last two measures).
    support: dict[int, int] = {}
    for shift, first, run in candidates():
        before = [f for f in free if f < first]
        place = owner.get(first + shift)
        if before and place is not None and place[1] and run[0][1] is by_staff[place[0]][place[1]]:
            previous = by_staff[place[0]][place[1] - 1]
            if int(str(previous.fields["frame1"])) == before[-1] + shift:
                continue  # not where the run begins
        if len(run) >= _MIN_SHIFT_RUN:
            support[abs(shift)] = support.get(abs(shift), 0) + len(run)
    usual = {shift for shift, total in support.items() if total >= _USUAL_SHIFT}
    while True:
        pool = [
            (
                len(run) >= _MIN_SHIFT_RUN or abs(shift) in usual,
                len(run),
                support.get(abs(shift), 0),
                run,
            )
            for shift, _, run in candidates()
        ]
        pool = [item for item in pool if item[0]]
        if not pool:
            break
        best = max(pool, key=lambda item: item[1:3])[3]
        for frame, record in best:
            key = (int(record.attrs["cmper1"]), int(record.attrs["cmper2"]))
            given[key] = {"frame2": str(frame)}
            used.add(frame)
            taken.add((key[0], by_staff[key[0]].index(record)))
    return given


_USUAL_SHIFT = 10


def _frame_chains(
    frames: dict[int, tuple[int, int, int | None]], by_num: dict[int, Record]
) -> list[list[int]]:
    """The frames in the order their entries are linked: the last entry of a frame, when it
    points at the first entry of another frame, makes that frame the next of its chain.

    See `_LATER_LAYERS`. Chains come in the order of their first frames; a frame no chain
    reaches (a cycle) starts its own.
    """
    starts: dict[int, int] = {}
    for number in sorted(frames, reverse=True):
        starts[frames[number][0]] = number
    follow: dict[int, int] = {}
    for number, (_, end, _) in frames.items():
        record = by_num.get(end)
        target = starts.get(int(record.attrs["next"])) if record is not None else None
        if target is not None and target != number:
            follow[number] = target
    behind = set(follow.values())
    seen: set[int] = set()
    chains: list[list[int]] = []
    for head in [n for n in sorted(frames) if n not in behind] + sorted(frames):
        if head in seen:
            continue
        chain = [head]
        seen.add(head)
        while chain[-1] in follow and follow[chain[-1]] not in seen:
            chain.append(follow[chain[-1]])
            seen.add(chain[-1])
        chains.append(chain)
    return chains


def _align_with_near(
    ordered: list[Record],
    later: list[int],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
) -> dict[tuple[int, int], dict[str, str]]:
    """`_align_layers`, where a frame numbered next to a hold's own frame breaks a tie."""
    return _align_layers(ordered, later, frames, by_num, rows, near=True)


def _layers_by_marks(
    holds: list[Record],
    free: list[int],
    frames: dict[int, tuple[int, int, int | None]],
    by_num: dict[int, Record],
    rows: MusRows,
) -> tuple[dict[tuple[int, int], dict[str, str]], bool]:
    """Later-layer frames of the holds that carry a creation number, in the order of the chains.

    The second value says whether the reading is sound: every chain that is a second layer took
    as many frames as its staff has holds left, give or take one (so its place was not a choice).

    See `_LATER_LAYERS`. Only holds with a number have a second layer; the chains of free frames
    give the order of the frames, the holds' measures the order of the holds. Chains are taken in
    frame order. While holds are left without a second layer a chain is aligned with each staff's
    such holds and goes to the staff that takes most of its frames, exhausts its holds, lies
    next to it in frame numbers, fits best. A chain that no such hold takes is a third (or fourth)
    layer, aligned the same way with each staff's holds that have the one before.
    """
    chains = _frame_chains(frames, by_num)
    free_set = set(free)
    marked = {
        (int(r.attrs["cmper1"]), int(r.attrs["cmper2"]))
        for r in holds
        if _gf_creation_number(rows, r)
    }
    current: dict[tuple[int, int], Record] = {
        (int(r.attrs["cmper1"]), int(r.attrs["cmper2"])): r for r in holds
    }
    by_staff: dict[int, list[tuple[int, int]]] = {}
    for key in sorted(current):
        by_staff.setdefault(key[0], []).append(key)
    named_by_staff: dict[int, list[int]] = {
        staff: sorted(
            int(str(v))
            for key in keys
            for k, v in current[key].fields.items()
            if k.startswith("frame")
        )
        for staff, keys in by_staff.items()
    }
    given: dict[tuple[int, int], dict[str, str]] = {}
    cache: dict[int, tuple[tuple[int, int], ...]] = {}
    sound = True

    first_layer = {
        int(str(r.fields["frame1"])): int(r.attrs["cmper1"]) for r in holds if "frame1" in r.fields
    }

    def attempt(
        later: list[int], members: set[int], third: bool, owners: set[int]
    ) -> tuple[dict[tuple[int, int], dict[str, str]], bool] | None:
        found: list[
            tuple[tuple[int, int], int, int, int, dict[tuple[int, int], dict[str, str]], int]
        ] = []
        for staff, keys in by_staff.items():
            if owners and staff not in owners:
                continue
            ordered = [
                current[key]
                for key in keys
                if key in marked
                and not any(
                    int(str(v)) in members
                    for k, v in current[key].fields.items()
                    if k.startswith("frame")
                )
                and (("frame2" in current[key].fields) == third)
            ]
            if not ordered:
                continue
            trial = _align_with_near(ordered, later, frames, by_num, rows)
            if not trial:
                continue
            same = 0
            for record in ordered:
                extra = trial.get((int(record.attrs["cmper1"]), int(record.attrs["cmper2"])))
                if extra is not None:
                    fit = _layer_fit(
                        record, int(next(iter(extra.values()))), frames, by_num, rows, cache
                    )
                    same += fit & 1
            below = [n for n in named_by_staff[staff] if n < later[0]]
            near = later[0] - max(below) if below else 1 << 20
            first = min(
                (int(str(r.fields["frame1"])) for r in ordered if "frame1" in r.fields),
                default=1 << 20,
            )
            found.append(
                (
                    (len(trial), int(len(trial) == len(ordered))),
                    same,
                    near,
                    first,
                    trial,
                    len(ordered),
                )
            )
        if not found:
            return None
        top = max(item[0] for item in found)
        found = [item for item in found if item[0] == top]
        if third:
            # A third layer lies next to the frames of its holds.
            pick = min(found, key=lambda item: (item[2], -item[1]))
            return pick[4], True
        # The frames go to the staff whose first layer they repeat the rhythm of, when one staff
        # does so clearly better than the others (`Moi brat, para usch prabuditza.MUS`,
        # `Der auferstandne Jesus_Gesang.MUS`: 17 of 17 frames against half); else the staff
        # whose first layer comes first in the file is next (`wawdhech.mus`: 35 of 36 against 34;
        # `Deti wischnewo Otza.MUS`: 17 of 17 for both, though word 3 says staff 2 was first).
        margin = max(1, len(later) // 10)
        most = max(item[1] for item in found)
        pick = min((item for item in found if item[1] >= most - margin), key=lambda item: item[3])
        return pick[4], abs(pick[5] - len(later)) <= 1

    # Chains that run on from a first-layer frame say whose they are, so they come first.
    chains = [c for c in chains if any(f in first_layer for f in c)] + [
        c for c in chains if not any(f in first_layer for f in c)
    ]
    for chain in chains:
        later = [f for f in chain if f in free_set]
        if not later:
            continue
        members = set(chain)
        # A chain that runs on from a first-layer frame is that staff's (`W nebe Pakoi.MUS`:
        # frame 35 of staff 2 is followed by the 16 free frames 52-67, staff 1 has 17 holds too).
        owners = {first_layer[f] for f in chain if f in first_layer}
        best = None
        for staves in [owners, set()] if owners else [set()]:
            best = attempt(later, members, False, staves) or attempt(later, members, True, staves)
            if best is not None:
                break
        if best is None:
            continue
        sound = sound and best[1]
        for key, extra in best[0].items():
            given.setdefault(key, {}).update(extra)
            record = current[key]
            current[key] = Record(
                tag=record.tag,
                attrs=record.attrs,
                text=record.text,
                fields={**record.fields, **extra},
            )
            named_by_staff[key[0]].extend(int(v) for v in extra.values())
            named_by_staff[key[0]].sort()
    return given, sound


def _made_order(rows: MusRows, holds: list[Record]) -> list[Record]:
    """`holds` in the order they were made, over all staves (word 3; a hold with none first)."""
    return sorted(
        holds,
        key=lambda r: (
            _gf_creation_number(rows, r),
            int(r.attrs["cmper1"]),
            int(r.attrs["cmper2"]),
        ),
    )


def _in_frame_order(holds: list[Record]) -> list[Record]:
    """`holds` in the order of their first frames (a hold with none last, in measure order)."""
    return sorted(
        holds,
        key=lambda r: (
            int(str(r.fields.get("frame1", 1 << 30))),
            int(r.attrs["cmper1"]),
            int(r.attrs["cmper2"]),
        ),
    )


def _in_creation_order(rows: MusRows, holds: list[Record]) -> list[Record]:
    """`holds` staff by staff, the staff whose frames come first first, each in word-3 order.

    The order is word 3 (a hold with none, which has a frame but nothing in the later layers,
    first); a staff with no number at all falls back to measure order and its staff number.
    """

    def key(record: Record) -> tuple[int, int]:
        return _gf_creation_number(rows, record), int(record.attrs["cmper2"])

    staves: dict[int, list[Record]] = {}
    for record in holds:
        staves.setdefault(int(record.attrs["cmper1"]), []).append(record)

    def first(staff: int) -> tuple[int, int, int]:
        # The staff whose layer-1 frames come first in the file comes first (`Moi brat, para usch
        # prabuditza.MUS`: word 3 says staff 2 was made first, its frames come after staff 1's).
        named = [int(str(r.fields["frame1"])) for r in staves[staff] if "frame1" in r.fields]
        numbers = [n for n, _ in map(key, staves[staff]) if n]
        return (min(named) if named else 1 << 16, min(numbers) if numbers else 1 << 16, staff)

    return [r for staff in sorted(staves, key=first) for r in sorted(staves[staff], key=key)]


def _measure_edu(rows: MusRows, measure: int) -> int:
    spec = rows.others.get(("MS", measure))
    if spec is None:
        return -2
    return _u16(spec.payload, 4, rows.byte_order) * _u16(spec.payload, 6, rows.byte_order)


def _ranked_frames(
    rows: MusRows,
    measures: set[int],
    frames: dict[int, tuple[int, int, int | None]],
) -> dict[tuple[int, int], int]:
    """Frame numbers for holds that name none, or {} unless the file has the shape of
    `_UNNAMED_FRAMES`: one staff of holds, none naming a frame, one frame per hold."""
    keys = sorted(
        (cmper1, cmper2)
        for tag, cmper1, cmper2 in rows.details
        if tag == "GF" and (not measures or cmper2 in measures)
    )
    if (
        len({staff for staff, _ in keys}) != 1
        or len(keys) != len(frames)
        or any(
            rows.details[("GF", staff, measure)].payload[:2] != b"\x00\x00"
            for staff, measure in keys
        )
    ):
        return {}
    return dict(zip(keys, sorted(frames), strict=True))


_FRAMES_SHARING_AN_ENTRY = """A frame whose first entry is the last entry of another frame.

Seen in 1 of 10 examined files that failed with "chain references missing entry" (Finale 2006,
`000 hast du schon einmal.MUS`): frame 718 is 4487..4488, and 4487 also ends an earlier frame.
`_live_entries` stopped at an entry that was already reached, so 4488 was never kept."""

_MENDED_LINKS = """A frame's chain broken by one zeroed `next`, closed again by `_mended_links`.

Seen in 6 of 6 files printed out of the 10 that failed with "chain references missing entry"
(Finale 3.5 to 2006): one frame each, whose entries are all in the pool but one has `next` 0
while the entry after it still names it in `prev`. In the 3 whose durations were summed, the
frame fills its measure only with the entries after the break (4096 against 3072 and 3584
EDU). 9 of the 10 convert with this; the tenth is `_FRAMES_SHARING_AN_ENTRY`."""


def _mended_links(
    entries: tuple[Record, ...], frames: dict[int, tuple[int, int, int | None]]
) -> tuple[Record, ...]:
    """`entries`, with a `next` that is 0 reconnected where a frame needs it to be.

    Only a frame whose walk from its start entry stops on a missing `next` before it reaches
    its end entry is touched, and only if the entry that names the stopped one in `prev` is
    unique and the walk then reaches the end. See `_MENDED_LINKS`.
    """
    by_num = {int(record.attrs["entnum"]): record for record in entries}
    followers: dict[int, list[int]] = {}
    for number, record in by_num.items():
        followers.setdefault(int(record.attrs["prev"]), []).append(number)
    patched: dict[int, int] = {}
    for start, end, _ in frames.values():
        found: dict[int, int] = {}
        number = start
        for _ in range(len(by_num)):
            current = by_num.get(number)
            if current is None:
                break
            if number == end:
                patched.update(found)
                break
            following = int(current.attrs["next"])
            if following not in by_num:
                candidates = followers.get(number, [])
                if len(candidates) != 1:
                    break
                following = found[number] = candidates[0]
            number = following
    if not patched:
        return entries
    return tuple(
        replace(record, attrs={**record.attrs, "next": str(patched[int(record.attrs["entnum"])])})
        if int(record.attrs["entnum"]) in patched
        else record
        for record in entries
    )


def _one_staff_group_names(rows: MusRows) -> dict[int, dict[str, str]]:
    """The name a one-staff group gives its staff: `{staff: {"groupName": block, ...}}`.

    NotePad 2012 names an unnamed staff after the group that holds only that staff, whether or not
    the group is drawn (`Ja slichal o nebesnom`: a one-staff section bracket "Chor" the file keeps
    with the word at +18 clear, and the part is "Chor", abbreviation "Chor"; 3 of 3). A group whose
    name is switched off (flag 0x8000) gives none: `Warum sollt ich entmutigt` has the same
    bracket hidden and the part stays unnamed.
    """
    out: dict[int, dict[str, str]] = {}
    for (tag, cmper1, _), detail in sorted(rows.details.items(), key=lambda item: item[0][2]):
        payload = detail.payload
        if tag != "NG" or cmper1 != 0 or len(payload) < _GROUP_FLAGS + 2:
            continue
        staff = _u16(payload, 0)
        if staff != _u16(payload, 2) or _u16(payload, _GROUP_FLAGS) & _GROUP_NAME_HIDDEN:
            continue
        found = out.setdefault(staff, {})
        for field_name, at in (("groupName", 4), ("groupAbbrv", _GROUP_ABBRV_ID)):
            if _u16(payload, at) and field_name not in found:
                found[field_name] = str(_u16(payload, at))
    return out


def _rows_groups(rows: MusRows) -> list[Record]:
    """`NG` details as `staffGroup` records: the braces and brackets down the left edge.

    ETF: `^NG(0,1) 1 2 0 -48 0 / 3 -24 0 0 0 / 1088 ...` over three incidences -- start and end
    staff, name, then the bracket type -- the order `_staff_group` already reads in the 2011
    layout. Little-endian files only: the barline flag is a byte inside a word, and which byte
    holds it in a big-endian file has not been checked.

    The row eras keep every group an edit ever made, and NotePad 2012 writes most of them
    (`_group_is_live`), so each score-level record (`cmper1` 0) is kept unless it is one of the
    stale kinds below -- not one per span, as before.
    """
    if rows.byte_order != "little":
        return []
    if not any(key[0] == "NG" for key in rows.details):
        return _rows_slot_groups(rows)
    wanted: list[tuple[int, bytes, str, Record]] = []
    for (tag, cmper1, cmper2), detail in rows.details.items():
        if tag != "NG" or cmper1 != 0 or len(detail.payload) < _GROUP_FLAGS + 2:
            continue
        fields = _staff_group(detail.payload)
        bracket = fields["bracket"]
        symbol = bracket.fields.get("id", "0") if isinstance(bracket, Record) else "0"
        if symbol not in _GROUP_SYMBOL_IDS:
            continue
        if _u16(detail.payload, _GROUP_FLAGS) & _GROUP_NAME_HIDDEN:
            # "Hide the name": 7 of 7 such groups with a text block are written without a name.
            fields["nameHidden"] = "true"
        if _rows_staff_name(rows, int(str(fields["endInst"]))):
            fields["lastStaffNamed"] = "true"
        group = Record(
            tag="staffGroup",
            attrs={"cmper1": str(cmper1), "cmper2": str(cmper2)},
            text="",
            fields=fields,
        )
        wanted.append((cmper2, detail.payload, symbol, group))
    out: list[Record] = []
    seen: set[tuple[str, str, str]] = set()
    for _, payload, symbol, group in sorted(wanted, key=lambda item: item[0]):
        if not _group_is_live(wanted, payload, symbol):
            continue
        if group.fields["startInst"] == group.fields["endInst"]:
            identity = (str(group.fields["startInst"]), str(group.fields["endInst"]), symbol)
            if identity in seen:
                continue
            seen.add(identity)
        out.append(group)
    return out


def _group_is_live(
    wanted: list[tuple[int, bytes, str, Record]], payload: bytes, symbol: str
) -> bool:
    """Whether NotePad 2012 writes this `NG` record as a `<part-group>`.

    Against 183 row-era files whose part count equals the score's (601 exports, 3 sets): of the
    records that draw a symbol, a multi-staff group is written in 206 of 210 cases; a one-staff
    group only when it is a bracket (type 2 or 6) and the word at +18 is 1 (34 of 36 such records
    written, one duplicate each -- 0 of 78 with the word 0, 0 of 60 of any other kind: line, brace,
    square, none). A record with no symbol is a barline-only group: written when the barline bit
    (0x0400) is set (46 of 49 multi-staff ones, none of the 34 one-staff ones) and not when it is
    not (0 of 39). The 15 it misses are the template pair "hide-name + barline" sitting next to a
    "hide-name" record on the same staves (`Gottes Liebe`: records 6 and 8 over staves 11-18).
    """
    start, end = _u16(payload, 0), _u16(payload, 2)
    flags = _u16(payload, _GROUP_FLAGS)
    if start == end:
        return symbol in ("1", "2", "6") and _u16(payload, _GROUP_SHOWN_ALONE) == 1
    if symbol != "0":
        return True
    if not flags & _GROUP_BARLINE_FLAG:
        return False
    if flags & _GROUP_NAME_HIDDEN:
        return not any(
            _u16(other, 0) == start
            and _u16(other, 2) == end
            and _u16(other, _GROUP_FLAGS) & _GROUP_NAME_HIDDEN
            and not _u16(other, _GROUP_FLAGS) & _GROUP_BARLINE_FLAG
            for _, other, _, _ in wanted
        )
    return True


_SLOT_GROUP = 2
"""Byte offset, in an `IU` slot, of the word naming the slot's staff group (0 = none)."""

_SLOT_GROUP_TYPES = {1: "1", 2: "2", 3: "3", 6: "6"}
"""`GS` first word -> the bracket id `BRACKET_SYMBOLS` draws (1 line, 2 and 6 bracket, 3 brace)."""


def _rows_staff_name(rows: MusRows, staff: int) -> bool:
    """Whether `IN(staff)`, the staff's name in a 2001-2005 file, names an instrument of its own.

    A name that only marks the left hand ("Piano LH") does not: NotePad still writes the pair as
    one two-staff part (G_Gnade, 111pno, 3 of 3), where "Klavier Baß." under "Klavier Mel." stays
    two parts (isusdus, 1 of 1).
    """
    record = rows.others.get(("IN", staff))
    name = record.payload.rstrip(b"\0 ").decode("latin-1").casefold() if record else ""
    return bool(name) and not name.rstrip(". ").endswith(("lh", "l.h"))


def _rows_slot_groups(rows: MusRows) -> list[Record]:
    """Staff groups of a file that has no `NG` records: the slots of the score's instrument list.

    Some 2001-2005 files (91 of 571 little-endian ones in the corpus, every one without an `NG`)
    keep their groups in the instrument list: the second word of an `IU` slot is a group number,
    0 for none, and the `others` record `GS(number)` holds the bracket type (1 line, 2 bracket,
    3 brace) and its offset. A group is a run of neighbouring slots with the same number; a number
    with no `GS` record draws nothing and is skipped.
    """
    iu = rows.others.get(("IU", 0))
    if iu is None:
        return []
    slots: list[tuple[int, int]] = []
    for at in range(0, len(iu.payload) - _ROWS_INST_SLOT + 1, _ROWS_INST_SLOT):
        staff = _u16(iu.payload, at)
        if staff:
            slots.append((staff, _u16(iu.payload, at + _SLOT_GROUP)))
    out: list[Record] = []
    index = 0
    while index < len(slots):
        number = slots[index][1]
        end = index
        while end + 1 < len(slots) and slots[end + 1][1] == number:
            end += 1
        spec = rows.others.get(("GS", number)) if number else None
        kind = _SLOT_GROUP_TYPES.get(_u16(spec.payload, 0)) if spec and spec.payload else None
        if kind is not None:
            fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
                "startInst": str(slots[index][0]),
                "endInst": str(slots[end][0]),
                "bracket": Record(tag="bracket", attrs={}, text="", fields={"id": kind}),
            }
            # Where the barline joins the group is not found in the record. Against NotePad it is
            # drawn for every group except a plain bracket over exactly two staves (26 of 27 such
            # groups have none; 61 of 61 others have one), so that is the rule.
            if not (kind == "2" and end - index == 1):
                fields["groupBarlineStyle"] = "group"
            # The staves' names are `IN` records here, which `staff_names` does not reach; a
            # grand staff is only formed over an unnamed second staff, so say if there is a name.
            if end - index == 1 and _rows_staff_name(rows, slots[end][0]):
                fields["lastStaffNamed"] = "true"
            out.append(
                Record(
                    tag="staffGroup",
                    attrs={"cmper1": "0", "cmper2": str(number)},
                    text="",
                    fields=fields,
                )
            )
        index = end + 1
    return out


_GROUP_SYMBOL_IDS = {"0", "1", "2", "3", "6", "8"}
"""The bracket ids NotePad 2012 writes a group for (`groups.BRACKET_SYMBOLS`: 1 line, 2 and 6
bracket, 3 brace, 8 square; 0 draws nothing and is only a barline group).

The row eras keep **stale groups** from earlier edits (`_group_is_live` says which ones NotePad
2012 still writes)."""

_GROUP_FLAGS = 20
_GROUP_SHOWN_ALONE = 18
_GROUP_NAME_HIDDEN = 0x8000
_GROUP_BARLINE_FLAG = 0x0400
"""Offsets and bits of an `NG` record: the flag word at +20 (bit 0x8000 hides the name, 0x0400 is
the barline bit `_GROUP_BARLINE_BIT` reads) and the word at +18 that lets a one-staff bracket
show."""


_SX_SLUR = 15
_SX_START_ENTRY = 10
_SX_END_ENTRY = 40
"""Byte offsets of the two endpoints' entry numbers inside an `Sx` payload (words 5 and 20)."""

_SX_START_STAFF = 6
_SX_START_MEASURE = 8
_SX_START_POS = 10
_SX_END_MEASURE = 38
_SX_END_POS = 40
_SX_HAIRPINS = {3: "crescendo", 2: "diminuendo"}
"""A hairpin is an `Sx` of type 3 (crescendo) or 2 (diminuendo): words at +6 / +8 / +10 give the
start staff, measure and EDU position, those at +36 / +38 / +40 the end's (the staff repeats).

Checked against re-entries of the same pieces in MuseScore: three files (6 of 6, 6 of 6 and 10 of 11
hairpins agree in staff, start measure, stop measure and kind, the 11th being absent from the
file), and the two other files with a reference disagree (it has hairpins the file lacks, and
lacks ones the file has), so a record may be stale or the reference edited. In a 40-file sample
every type 2 or 3 record has the same staff at both ends and an end no earlier than its start. The
EDU positions are not snapped to notes in the file, the reference puts them on notes."""

_SX_TRILL = 14
"""An `Sx` of type 14 is a trill, laid out like a hairpin (staff, measure, EDU position).

Against Finale-made MusicXML of the same pieces: `K trudu, k trudu` has 8 type-14 shapes at
measures 7, 10-15 and 21 of staff 1 and the reference 8 trill marks at 6, 9-14 and 20 (one lower: a
pickup is its measure 0), the notes the trills sit on; `Schitj dlja iisusa` 3 of 3 at measures 3, 9
and 11 of staff 11; `Zuende an dein Feuer` 1 of 1 at measure 4 of staff 13. Type 5 there is the
octave shift the reference holds at measure 94. Where the reference also draws an extension line
(`<wavy-line>`) the file's own words do not say, so only the trill mark is read."""

_ROWS_REPEAT_TAGS = {"BR", "ES", "EE"}


def _text_repeat_top_only(flags: int) -> bool:
    """Whether an `RU` incidence's flag word (+10) puts the text on the top part only.

    NotePad 2012 writes `D.S.` once, in the first part, where a score had it on every staff:
    flags `0x0000` (`Das grosse Wunder.mus`: 1 of 5 parts) and high byte bit 0x04 (`0x0400`:
    `Herr, du bist da.MUS` 1 of 2, `Der Herr ist mein Hirte.MUS` 2 of 3, `G_Gnade.mus` 2 of 3). A
    non-zero low byte or the other high-byte values (`0x0001`, `0x0011`, `0x3c40`, `0x3000`: 5
    files, 3 to 14 parts) show on every part. Thin evidence: 8 multi-part files.
    """
    return flags == 0 or bool(flags >> 8 & _DY_TOP_ONLY and not flags & 0xFF)


_DY_OWN_STAFF = 0x10
_DY_TOP_ONLY = 0x04
_ALL_STAVES = 0xFFFF


def _staff_list_targets(rows: MusRows, flags: int) -> tuple[int, ...]:
    """The `staffAssign` values one score-expression incidence (`DY`) stands for.

    The flag word's low byte is **not** always a staff. Its high-byte bit 0x10 says it is one;
    otherwise it names a staff list, a `DC` record (cmper = list number, up to six `uint16` staff
    numbers, zero-filled; a first word of `0xFFFF` means every staff, and a `0xFFFF` after a
    staff ends the list). Evidence, NotePad 2012 exports of 608 files: a mark with bit 0x10 clear
    and a list shows on exactly the staves of the list (`Ich liebe Herr, Deine Verheissungen`:
    marks on "staff 1" show on the two mandolins, the staves of `DC` 1; 244 matches against 121
    for the other bits), a mark with 0x10 set shows on its own staff (own-staff match in 70, 46
    and 22 of the list cases that decide it, none for the list reading). Bit 0x04 with an
    all-staves list shows on the top staff only (`000 O godi.MUS`: `Andante`, `rit.`, `Fine`
    appear once, in the first part); so do the other all-staves lists, with exceptions. A list
    of named staves shows on every staff it names, whatever the 0x04 bit says (round 6: the bit
    cut a list to its first staff, so a part file whose staff was not the first showed nothing;
    big set words 0.871 -> 0.876, dynamics 0.902 -> 0.931). With the 0x04 bit, a low byte that
    names no `DC` shows nowhere (the 0x04nn copies of a band-template file, which NotePad omits:
    `Tutti`, 9 of 9 parts), and 0 is an unrestricted mark (every staff). Without the bit it stays
    a staff number.
    """
    low = flags & 0xFF
    high = flags >> 8
    if low == 0 or high & _DY_OWN_STAFF:
        return (low,)
    record = rows.others.get(("DC", low))
    if record is None or len(record.payload) < 2:
        # The 0x04 bit with a number that names no list is a copy for a staff the file keeps no
        # list for: NotePad shows none of them (`Budjtje bodri.MUS`, `Kornett (Bb) 1`: 0x040b).
        return () if high & _DY_TOP_ONLY else (low,)
    payload = record.payload
    words = [_u16(payload, at, rows.byte_order) for at in range(0, len(payload) - 1, 2)]
    if words[0] == _ALL_STAVES:
        # An all-staves list prints once, on the top staff, unless the score says otherwise: 22
        # of the 31 marks (words of 5+ letters, 3+ parts) NotePad exports from one are in one
        # part, and 21 of those 22 in the first (`O godi`, `amazing.MUS`, `O molitwa.MUS`); 9 are
        # on every part (`naweki ne ostawlju (1).MUS`). A flag word with a low byte of 0 is the
        # other thing, "every staff", and stays on every staff (93 of 161 in every part).
        return (-1,)
    staves: list[int] = []
    for word in words:
        if word in (0, _ALL_STAVES):
            break
        staves.append(word)
    return tuple(staves) or (low,)


_ROWS_EXPR_SLOT = 12
_ROWS_EXPR_SHAPE = 0x20
"""`DY`/`DT` incidences are 12 bytes; bit 0x20 in a `DY` flag word's high byte marks a shape."""

_ROWS_ARTIC_DEF_MIN = 12
_ROWS_INST_SLOT = 12
"""One `IU` incidence is one slot of an instrument list (the 2011 reader's slots are 24 bytes)."""
_ROWS_ARTIC_INCIDENCE = 10


def _rows_articulations(rows: MusRows) -> list[Record]:
    """`IM` entry details as `articAssign` records, one per (entry, definition).

    ETF: `^IM(0,1) 1 0 0 10 0` -- entry 1 carries articulation definition 1. Each incidence is
    one assignment whose first word is the definition. A file stores an assignment **twice** on
    the notes that carry it (`accent, accent`): in the oracle, 38 notes with two identical
    incidences each, and a Finale-made export repeating the mark. Printing one is right, and is
    what the 2011 reader does with the same artifact.
    """
    out: list[Record] = []
    seen: set[tuple[int, int]] = set()
    counts: dict[int, int] = {}
    for (tag, cmper1, cmper2), record in rows.details.items():
        if tag != "IM":
            continue
        entnum = (cmper1 << 16) | cmper2
        for index in range(len(record.payload) // _ROWS_ARTIC_INCIDENCE):
            definition = _u16(record.payload, index * _ROWS_ARTIC_INCIDENCE, rows.byte_order)
            if not definition or (entnum, definition) in seen:
                continue
            seen.add((entnum, definition))
            inci = counts.get(entnum, 0)
            counts[entnum] = inci + 1
            out.append(
                Record(
                    tag="articAssign",
                    attrs={"entnum": str(entnum), "inci": str(inci)},
                    text="",
                    fields={"articDef": str(definition)},
                )
            )
    return out


def _rows_tuplets(rows: MusRows) -> list[Record]:
    """`TP` entry details as `tupletDef` records (ETF `^TP(0,entry)`).

    The payload is the 2011 record's: four words `symbolicNum symbolicDur refNum refDur`
    (`_TUPLET_FIELDS`), then 22 bytes this reader does not use. Keyed by entry number as
    `(cmper1 << 16) | cmper2`, like the other entry details. Without these, every tuplet of a
    3.x or 2000-2006 file sounded for its written length (DECISIONS 2026-12-26, "TP tuplets").
    """
    out: list[Record] = []
    for (tag, cmper1, cmper2), record in rows.details.items():
        if tag != "TP" or len(record.payload) < 8:
            continue
        out.append(
            Record(
                tag="tupletDef",
                attrs={"entnum": str((cmper1 << 16) | cmper2)},
                text="",
                fields={
                    name: str(_u16(record.payload, offset, rows.byte_order))
                    for name, offset in _TUPLET_FIELDS
                },
            )
        )
    return out


_ROWS_MEASURE_TEXT = 10
"""One `mt` incidence attaches a text block: `[TX cmper, x, y, 0, 0]`, five words."""


def _rows_measure_texts(rows: MusRows) -> list[Record]:
    """`mt` details as `measureText` records, one per text block on a measure of a staff.

    ETF: `^mt(1,1) 1 224 -236 0 0` -- instrument 1, measure 1, text block `TX` 1 at (224, -236).
    The cmpers are kept raw (staff, measure), as for the other details.
    """
    out: list[Record] = []
    for (tag, staff, measure), record in rows.details.items():
        if tag != "mt":
            continue
        for index in range(len(record.payload) // _ROWS_MEASURE_TEXT):
            block = _u16(record.payload, index * _ROWS_MEASURE_TEXT, rows.byte_order)
            if block:
                out.append(
                    Record(
                        tag="measureText",
                        attrs={"cmper1": str(staff), "cmper2": str(measure), "inci": str(index)},
                        text="",
                        fields={"textBlock": str(block)},
                    )
                )
    return out


_ROWS_STAFF_EXPR = 10
"""One `ED` incidence is a staff expression: `[expression id, x, y, 0, flags]`, five words."""


def _rows_staff_expressions(rows: MusRows) -> list[Record]:
    """`ED` entry details as `staffExprAssign` records, one per expression on an entry.

    ETF: `^ED(0,1460) 4 -3 -171 0 -32768` -- entry 1460 carries expression 4 (the same id space
    as a score expression's `DY`) at offset (-3, -171). The last word was `0x8000` in 293 of 296
    incidences over the 140-file set and 0 in 3; the fourth word 0 in all; not interpreted.
    """
    out: list[Record] = []
    for (tag, cmper1, cmper2), record in rows.details.items():
        if tag != "ED":
            continue
        for index in range(len(record.payload) // _ROWS_STAFF_EXPR):
            expr_id = _u16(record.payload, index * _ROWS_STAFF_EXPR, rows.byte_order)
            if expr_id:
                out.append(
                    Record(
                        tag="staffExprAssign",
                        attrs={"cmper1": str(cmper1), "cmper2": str(cmper2), "inci": str(index)},
                        text="",
                        fields={
                            "textExprID": str(expr_id),
                            "flags": str(
                                _u16(
                                    record.payload,
                                    index * _ROWS_STAFF_EXPR + _ROWS_STAFF_EXPR - 2,
                                    rows.byte_order,
                                )
                            ),
                        },
                    )
                )
    return out


_ROWS_CHORD_CHAR = 12
"""One `IV` incidence is one character of a chord suffix: `[char, x, y, font, ?, flags]`."""

_ROWS_CHORD_INCIDENCE = 10
"""One `CH` incidence is a chord: `[root, bass, suffix, x, y]`, five u16s."""

_CHORD_DETAIL_TAGS = ("CH", "Ch")
"""The chord entry detail: `CH` in the 2001-2005 files, `Ch` in 3.x and 2000 ones (same
10-byte incidence; in 61 of 150 files that carry chords the tag is `Ch`)."""

_CHORD_NUMBER = 0x0800
"""Bit of an `IV` character's flag word: the character is a number (`7`, `13`), not a letter."""


def _rows_chords(rows: MusRows) -> list[Record]:
    """`CH` entry details as `chordAssign` records, one per chord on an entry.

    ETF: `^CH(0,1) 97 99 1 0 10` -- entry 1 shows a chord whose root word is 97, bass word 99 and
    suffix 1. See `enigma.chords` for what the words mean and the evidence.
    """
    out: list[Record] = []
    for (tag, cmper1, cmper2), record in rows.details.items():
        if tag not in _CHORD_DETAIL_TAGS:
            continue
        for index in range(len(record.payload) // _ROWS_CHORD_INCIDENCE):
            at = index * _ROWS_CHORD_INCIDENCE
            out.append(
                Record(
                    tag="chordAssign",
                    # Keyed by the raw (cmper1, cmper2), not `entnum`: that attribute marks a
                    # record with a numeric 2011 tag in `mus_details.ENTRY_DETAIL_TAGS`, and a
                    # `CH` has none identified. `enigma.chords` joins them back into an entry.
                    attrs={"cmper1": str(cmper1), "cmper2": str(cmper2), "inci": str(index)},
                    text="",
                    fields={
                        "root": str(_u16(record.payload, at, rows.byte_order)),
                        "bass": str(_u16(record.payload, at + 2, rows.byte_order)),
                        "suffix": str(_u16(record.payload, at + 4, rows.byte_order)),
                    },
                )
            )
    return out


def _chord_letter(char: int) -> str | None:
    """A suffix character above ASCII as the Windows letter it draws (`0xF7` is `÷`).

    NotePad 2012 writes a no-playback suffix as the characters' own code points: `Bn÷` in
    `007_tag.mus`. The word is a signed byte there: `0xFFF7` is `0xF7`. Anything else above ASCII
    is not read."""
    if char >= 0xFF80:
        char &= 0xFF
    if not 0x80 <= char <= 0xFF:
        return None
    try:
        return bytes([char]).decode("cp1252")
    except UnicodeDecodeError:
        return None


def _chord_suffix(rows: MusRows, cmper: int, record: MusRowRecord, attrs: dict[str, str]) -> Record:
    """A `chordSuffix`: the printed characters and the playback's semitone offsets.

    The playback is `IK` under the same cmper: u16 words as signed semitones from the root, ended
    by a zero. The text is kept only when every character is plain ASCII.
    """
    order = rows.byte_order
    text: str | None = ""
    shown: str | None = ""
    for at in range(0, len(record.payload) - _ROWS_CHORD_CHAR + 1, _ROWS_CHORD_CHAR):
        char = _u16(record.payload, at, order)
        if _u16(record.payload, at + 10, order) & _CHORD_NUMBER:
            text = None if text is None else text + str(char)
            shown = None if shown is None else shown + str(char)
        elif 0x20 <= char < 0x7F:
            text = None if text is None else text + chr(char)
            shown = None if shown is None else shown + chr(char)
        else:
            text = None
            letter = _chord_letter(char)
            shown = None if shown is None or letter is None else shown + letter
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {}
    if text is not None:
        fields["text"] = text
    if shown:
        fields["printed"] = shown
    playback = rows.others.get(("IK", cmper))
    if playback is not None:
        notes: list[int] = []
        for at in range(0, len(playback.payload) - 1, 2):
            raw = _u16(playback.payload, at, order)
            value = raw - 0x10000 if raw >= 0x8000 else raw
            if not value:
                break
            notes.append(value)
        fields["intervals"] = ",".join(str(value) for value in notes)
    return Record(tag="chordSuffix", attrs=attrs, text="", fields=fields)


_ROWS_LYRIC_TAGS = {"ve": "lyrDataVerse", "ch": "lyrDataChorus", "se": "lyrDataSection"}
"""ETF's lyric entry details: `ve` verse, `ch` chorus, `se` section (etfspec.pdf)."""

_ROWS_LYRIC_INCIDENCE = 10
"""One assignment per incidence: `[verse, syllable, 0, 0, wext]`, five u16s.
`^ve(0,1) 1 1 0 0 0` in the ETF spec is "verse 1, syllable n"; the last word is the
word extension, matching `_LYRIC_WEXT` (byte 8) in the packed 2011 layout."""


def _rows_lyrics(rows: MusRows) -> list[Record]:
    """The lyric assignments of a row-based file (3.x and 2000-2005), one record per
    (entry, verse).

    Entry details are keyed by entry number split into two words, high first. Each
    incidence names a verse and a 1-based syllable of that verse's text. First
    verified on one file: every `ve` and `ch` assignment indexes a syllable of its own
    verse (verse maximums 34/33/36/35 against 34/34/36/36 tokens; chorus 31 against 31),
    and the syllables land on consecutive entries in playing order. Since compared with
    NotePad's lyrics on the 606 files of the three reference sets.
    """
    out: list[Record] = []
    seen: set[tuple[str, int, int]] = set()
    counts: dict[tuple[str, int], int] = {}
    for (tag, cmper1, cmper2), record in rows.details.items():
        name = _ROWS_LYRIC_TAGS.get(tag)
        if name is None:
            continue
        entnum = (cmper1 << 16) | cmper2
        for index in range(len(record.payload) // _ROWS_LYRIC_INCIDENCE):
            at = index * _ROWS_LYRIC_INCIDENCE
            number = _u16(record.payload, at, rows.byte_order)
            if not number or (name, entnum, number) in seen:
                continue
            seen.add((name, entnum, number))
            fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
                "lyricNumber": str(number),
                "syll": str(_u16(record.payload, at + 2, rows.byte_order)),
            }
            length = _u16(record.payload, at + 8, rows.byte_order)
            if length:
                # The value is the line's length in EVPUs (54, 83, 129, 136 ... in the sample),
                # not a flag: kept so the exporter can end the line near the right note.
                fields["wext"] = str(length)
            inci = counts.get((name, entnum), 0)
            counts[(name, entnum)] = inci + 1
            out.append(
                Record(
                    tag=name,
                    attrs={"entnum": str(entnum), "inci": str(inci)},
                    text="",
                    fields=fields,
                )
            )
    return out


def _u16(payload: bytes, offset: int, order: ByteOrder = "little") -> int:
    return int.from_bytes(payload[offset : offset + 2], order)


def _u32(payload: bytes, offset: int, order: ByteOrder = "little") -> int:
    return int.from_bytes(payload[offset : offset + 4], order)


_LYRIC_TEXT_TAGS = ("verse", "chorus", "section")

_TEXT_SECTION_3X = re.compile(
    rb"\^(verse|chorus|section|block)\((\d+)\)(.*?)(?=\^(?:verse|chorus|section|block|end)\b|\Z)",
    re.DOTALL,
)
"""A 3.x text section runs to the next section or the end of the pool.

Finale 97 added `^end` (`etfspec.pdf`: "added for Finale97"); a 3.x pool has none, so
`_TEXT_SECTION` finds nothing in it. Finale 97 does write `^end` and `^block` sections (staff
names), and this pattern reads those too; the 3.5 sample holds lyrics only."""


def _font_names(rows: MusRows) -> dict[int, str]:
    """Font names by number, from the `FN` rows: the name is NUL-padded from byte 12.

    25 of 25 numeric-dialect files sampled resolve every font command this way (`FN` 13 is
    `Cyrillic`, 2 `Times New Roman` in `000 O godi.MUS`)."""
    out: dict[int, str] = {}
    for (tag, cmper), record in rows.others.items():
        if tag == "FN" and len(record.payload) > _FONT_NAME_AT:
            out[cmper] = record.payload[_FONT_NAME_AT:].split(b"\0")[0].decode("latin-1")
    return out


_FONT_NAME_AT = 12


def _texts_records(
    path: str | os.PathLike[str],
    legacy_3x: bool = False,
    fonts: dict[int, str] | None = None,
) -> list[Record]:
    """The text stream's tagged sections as Enigma text records.

    A `.mus` keeps these as ETF tagged text rather than as binary records, so
    they are read straight out of the stream. The body keeps its markup, exactly
    as the `.musx` texts pool does, and `plain_text` handles both dialects.

    Lyric and expression sections are keyed by `number`. A `fileInfo` section's
    numeric kind is translated to the semantic `type` that `file_info` expects.
    """
    streams = read_mus_streams(path)
    if len(streams) <= _TEXT_STREAM:
        return []
    fallback = _FALLBACK_ENCODING.get(_banner_platform(path) or "", "cp1252")
    out: list[Record] = []
    seen: set[tuple[str, str]] = set()
    section = _TEXT_SECTION_3X if legacy_3x else _TEXT_SECTION
    for match in section.finditer(streams[_TEXT_STREAM]):
        tag = match.group(1).decode("ascii")
        # `^block` is `blockText` in a `.musx`, and `enigma.text.text_block` reads that name.
        tag = "blockText" if tag == "block" else tag
        number = match.group(2).decode("ascii")
        if tag == "fileInfo":
            kind = _FILE_INFO_TYPES.get(match.group(2))
            if kind is None:
                continue
            identity = (tag, kind)
            attrs = {"type": kind}
        else:
            identity = (tag, number)
            attrs = {"number": number}
        if identity in seen:
            # TextsPool rejects a duplicate identity, and a repeated section is
            # the writer's business rather than something to fail a read over.
            continue
        seen.add(identity)
        if tag == "blockText":
            body = _decode_block(match.group(3), fallback, fonts)
        else:
            body = _decode_section(match.group(3), fallback, fonts)
        out.append(Record(tag=tag, attrs=attrs, text=body, fields={}))
    return out


_FONT_COMMAND = re.compile(rb"\^font\([^)]*\)")
_FONT_CHARSET = re.compile(rb"\^font\([^,)]*,(\d+)\)")
"""A named font command of a text block, `^font(Times New Roman,8396)`: the second number is the
font's flags, and its low byte the Windows character set (0xCC = 204 `RUSSIAN_CHARSET`). Of 7,397
files, 661 have a font tagged 0xCC (and 0x00, 0x01, 0x02, 0xC8, 0xEE, 0xFF besides)."""


def _decode_block(raw: bytes, fallback: str, fonts: dict[int, str] | None) -> str:
    """A text block's markup, where a run in a Russian-charset font is read as Windows-1251.

    NotePad reads the words of such a font as cp1251 whatever else they look like: `Ïñ. 134` is
    `Пс. 134`, `für` is `fьr`, and a block that mixes `àð.` and Cyrillic words reads both so
    (checked on 8 files of the NotePad set, where the heuristic left them as Latin-1)."""
    if not any(int(m.group(1)) & 0xFF == _CHARSET_CYRILLIC for m in _FONT_CHARSET.finditer(raw)):
        return _decode_section(raw, fallback, fonts)
    cuts = sorted({0, len(raw), *(m.start() for m in _FONT_COMMAND.finditer(raw))})
    parts: list[str] = []
    for begin, end in zip(cuts, cuts[1:], strict=False):
        piece = raw[begin:end]
        mark = _FONT_CHARSET.match(piece)
        if mark is not None and int(mark.group(1)) & 0xFF == _CHARSET_CYRILLIC:
            parts.append(piece.decode("cp1251", errors="replace"))
        else:
            parts.append(_decode_section(piece, fallback, fonts))
    return "".join(parts)


def _decode_section(raw: bytes, fallback: str, fonts: dict[int, str] | None) -> str:
    """A text section's markup as text: the heuristic, or per font where the user chose.

    With no reading chosen (`text_fonts.font_readings`) for a font the section uses, the
    whole section is decoded at once (UTF-8, else the code page, with the cp1251 test) and
    keyboard-mapped fonts are remapped. Otherwise each font's run is read on its own: as
    chosen, or by the same heuristic.
    """
    runs = font_runs(raw, fonts) if any_reading_chosen() else []
    if not any(chosen_reading(font) for font, _ in runs):
        return remap_cyrillic_fonts(_decode(raw, fallback), fonts, fallback)
    parts = []
    for font, run in runs:
        reading = chosen_reading(font)
        parts.append(
            read_run(run, reading, fallback)
            if reading
            else remap_cyrillic_fonts(_decode(run, fallback), fonts, fallback)
        )
    return "".join(parts)


@dataclass(frozen=True)
class FontUse:
    """A font a file sets words in, for a user to say how its text should be read."""

    font: str
    runs: int
    """How many text runs use it."""
    previews: dict[str, str]
    """A sample of its text under each reading in `text_fonts.READINGS`."""
    default: str
    """The reading the converter picks by itself."""
    doubtful: bool
    """Could the default be wrong? True when the converter reads the font as stored but its text
    reads like Russian typed on a Latin keyboard, or has letters outside German and French
    (Windows Cyrillic too short for the cp1251 test)."""


_PREVIEW_LENGTH = 80
_NUMERIC_COMMAND = re.compile(r"\^[^\x00-\x7f][\x01-\x11]*")
"""A numeric-dialect command `plain_text` leaves behind (`^Š`, an insert with no digits)."""


def text_font_uses(path: str | os.PathLike[str]) -> list[FontUse]:
    """The fonts the file's text sections (titles, lyrics, staff names, expressions) use.

    Music-symbol fonts, and runs with no letters, are left out. Empty for a file whose text
    cannot be read this way.
    """
    try:
        rows = read_mus_rows(path)
        legacy = _is_3x(path)
        streams = read_mus_streams(path)
    except Exception:  # noqa: BLE001 -- no list is the answer for a file this cannot read
        return []
    if len(streams) <= _TEXT_STREAM:
        return []
    fonts = _font_names(rows)
    fallback = _FALLBACK_ENCODING.get(_banner_platform(path) or "", "cp1252")
    section = _TEXT_SECTION_3X if legacy else _TEXT_SECTION
    runs: dict[str, list[bytes]] = {}
    for match in section.finditer(streams[_TEXT_STREAM]):
        for font, run in font_runs(match.group(3), fonts):
            if font and not is_symbol_font_name(font) and _fold(font) != "font0":
                text = _NUMERIC_COMMAND.sub("", plain_text(read_run(run, "latin", fallback)))
                if any(c.isalpha() for c in text):
                    runs.setdefault(font, []).append(run)
    out = []
    for font, found in runs.items():
        sample: list[bytes] = []
        for run in found:
            if run not in sample:
                sample.append(run)
        previews = {
            reading: _preview([read_run(run, reading, fallback) for run in sample])
            for reading in ("latin", "keyboard", "cp1251")
        }
        heuristic = _preview(
            [remap_cyrillic_fonts(_decode(run, fallback), fonts, fallback) for run in sample]
        )
        default = next(
            (r for r in ("keyboard", "cp1251") if previews[r] == heuristic != previews["latin"]),
            "latin",
        )
        latin = previews["latin"]
        # Two or more: one Italian `più` is no sign of Cyrillic.
        odd = sum(c.isalpha() and ord(c) > 127 and c not in _GERMAN_LATIN for c in latin) >= 2  # noqa: PLR2004
        out.append(
            FontUse(
                font=font,
                runs=len(found),
                previews=previews,
                default=default,
                doubtful=default == "latin" and (odd or looks_keyboard_mapped(latin)),
            )
        )
    return sorted(out, key=lambda use: (not use.doubtful, -use.runs, use.font))


def _preview(texts: list[str]) -> str:
    """Plain text of the first runs, joined, cut to `_PREVIEW_LENGTH`."""
    joined = " / ".join(
        t for t in (" ".join(_NUMERIC_COMMAND.sub("", plain_text(x)).split()) for x in texts) if t
    )
    return joined if len(joined) <= _PREVIEW_LENGTH else joined[: _PREVIEW_LENGTH - 1] + "…"


def _decode(raw: bytes, fallback: str) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode(fallback, errors="replace")
        return _cyrillic_if_that_reads_better(raw, text) if fallback == "cp1252" else text


_MARKUP_COMMAND = re.compile(r"\^[A-Za-z]+\([^)]*\)|\^[A-Za-z]+")
"""Markup commands (`^font(Times New Roman,8192)`, `^end`), whose letters are no part of the
text: counted, a title block's font name outweighed its 13 Cyrillic letters."""

_ALL_ACCENTED_MIN = 5
_GERMAN_LATIN = set("äöüÄÖÜßéèàáâêëîïôûçñ")


def _cyrillic_if_that_reads_better(raw: bytes, latin: str) -> str:
    """Windows-1251 text that was read as Windows-1252, and decoded the right way instead.

    A file records its platform (`WIN`) but not the code page, and a Russian user's Windows
    writes Cyrillic as single bytes of 0xC0-0xFF -- which cp1252 turns into `Íà ðàññâåòå ëè
    äíÿ` for `На рассвете ли дня`. Used only when the cp1252 reading is mostly accented Latin
    letters other than the usual German and French ones **and** the cp1251 reading is almost
    entirely Cyrillic, so ordinary German text (umlauts, eszett) is never touched.
    """
    letters = [c for c in _MARKUP_COMMAND.sub("", latin) if c.isalpha()]
    if len(letters) < 3:
        return latin
    odd = sum(1 for c in letters if ord(c) > 127 and c not in _GERMAN_LATIN)
    # Real German or French has plain ASCII letters; cp1251 read as cp1252 has none, though its
    # letters may all look French (`Î ìîëèòâà` is `О молитва`: only 3 of 8 count as odd).
    no_ascii = len(letters) >= _ALL_ACCENTED_MIN and not any(c.isascii() for c in letters)
    if odd / len(letters) < 0.4 and not no_ascii:
        return _cyrillic_words(latin)
    cyrillic = raw.decode("cp1251", errors="replace")
    letters_c = [c for c in _MARKUP_COMMAND.sub("", cyrillic) if c.isalpha()]
    if letters_c and sum("\u0400" <= c <= "\u04ff" for c in letters_c) / len(letters_c) >= 0.9:
        return cyrillic
    return _cyrillic_words(latin)


def _mostly_accented(word: str) -> bool:
    """No ASCII letter, or one among at least two others (`<cp1251 Сиb>`, a flat typed as `b`)."""
    ascii_letters = sum(c.isascii() and c.isalpha() for c in word)
    other = sum(c.isalpha() and not c.isascii() for c in word)
    return other > 0 and (ascii_letters == 0 or (ascii_letters == 1 and other >= 2))  # noqa: PLR2004


def _cyrillic_words(latin: str) -> str:
    """Windows-1251 words among Latin ones: `nr. 111 <cp1251 words>`, `... memorando`.

    A text that mixes a number or a word of Latin letters with Cyrillic words fails the test on
    the whole text (`nr.5 <8 cp1251 letters>` is a fifth Latin). The words that have no ASCII
    letter are tested as a group instead and, if their cp1251 reading is Cyrillic, read so; the
    others are left. Seen in 7 files' page text (title lines, a part's name)."""
    parts = _MARKUP_SPLIT.split(latin)
    words = [
        (i, w)
        for i, part in enumerate(parts)
        if i % 2 == 0
        for w in re.findall(r"\S+", part)
        if _mostly_accented(w)
    ]
    letters = [c for _, w in words for c in w if c.isalpha()]
    if len(letters) < 3:  # noqa: PLR2004
        return latin
    odd = sum(1 for c in letters if ord(c) > 127 and c not in _GERMAN_LATIN)
    if odd / len(letters) < 0.4 and len(letters) < _ALL_ACCENTED_MIN:  # noqa: PLR2004
        return latin
    try:
        decoded = {w: w.encode("cp1252").decode("cp1251") for _, w in words}
    except (UnicodeEncodeError, UnicodeDecodeError):
        return latin
    cyr = [c for w in decoded.values() for c in w if c.isalpha() and not c.isascii()]
    if not cyr or sum("\u0400" <= c <= "\u04ff" for c in cyr) / len(cyr) < 0.9:  # noqa: PLR2004
        return latin
    out = []
    for i, part in enumerate(parts):
        out.append(
            part if i % 2 else re.sub(r"\S+", lambda m: decoded.get(m.group(0), m.group(0)), part)
        )
    return "".join(out)


_MARKUP_SPLIT = re.compile(r"(\^[A-Za-z]+\([^)]*\)|\^[A-Za-z]+)")


def _banner_platform(path: str | os.PathLike[str]) -> str | None:
    with open(path, "rb") as handle:
        stamp = mus_header.parse(handle.read(mus_header.MUS_METADATA_SIZE))
    return stamp.created.platform if stamp.created else None


def _is_3x(path: str | os.PathLike[str]) -> bool:
    """Was this file written by Finale 3.x or 97, which share the one-record `GF` layout?

    Finale 98 names its release the same way but belongs with 2000-2003 (see
    `_frame_base`), so it is excluded."""
    with open(path, "rb") as handle:
        release = mus_header.parse(handle.read(mus_header.MUS_METADATA_SIZE)).release
    return release is not None and release != "98"


def _frame_base(path: str | os.PathLike[str], rows: MusRows) -> int:
    """Where a `GF` record's frame array starts, chosen by the Finale version.

    Measured over a collection of 7,393 files (25 per version, 12 versions): the frame
    reference sits at +4 in 98 and 2000-2003 and at +6 in 2004-2006, and 22-25 of 25
    files agree in every version but 2001 (14 of 24 name +4 alone, the rest name +4
    among others). **The staff spec's incidence count does not tell them apart**: 2003
    writes six incidences, as 2004 does, and still uses +4, which sent 2003 down the
    wrong layout. An unrecognised banner falls back to that count, as before.
    """
    with open(path, "rb") as handle:
        detail = mus_header.parse(handle.read(mus_header.MUS_METADATA_SIZE))
    if detail.release == "98" or (detail.year is not None and detail.year <= _LAST_BASE_4_YEAR):
        return _FRAME_BASE_2001
    if detail.year is not None:
        return _FRAME_BASE_2005
    return _rows_frame_base(rows)


def _banner_year(path: str | os.PathLike[str]) -> int | None:
    """The Finale version that wrote the file, which fixes the clef-entry width.

    Read from the plaintext header rather than guessed from a payload length --
    see `_CLEF_ENTRY_STRIDE`.
    """
    with open(path, "rb") as handle:
        return mus_header.parse(handle.read(mus_header.MUS_METADATA_SIZE)).year


def _options_records(records: tuple[MusOther, ...], year: int | None) -> list[Record]:
    """The document-wide options this can translate: the clef table, so far."""
    stride = _CLEF_ENTRY_STRIDE.get(year or 0)
    if stride is None:
        return []
    for record in records:
        if record.tag != TAG_CLEF_OPTIONS or record.cmper != OPTIONS_CMPER:
            continue
        if not record.payload or len(record.payload) % stride:
            # The era says how wide an entry is; a payload that is not a whole
            # number of them means one of the two is wrong. Emit no table rather
            # than a mis-strided one, which would produce plausible wrong clefs.
            continue
        definitions = tuple(
            _clef_def(record.payload[at : at + stride], stride)
            for at in range(0, len(record.payload), stride)
        )
        return [Record(tag="clefOptions", attrs={}, text="", fields={"clefDef": definitions})]
    return []


def _clef_def(entry: bytes, stride: int, order: ByteOrder = "little") -> Record:
    """One clef-table entry.

    A zero `clefChar` or `shapeID` is written as an absent field, not as "0":
    `clef_definitions` reads absent as "there is no character/shape", and a
    clef with neither is what makes `Clef.sign` report UNKNOWN rather than
    inventing a G clef.

    `order` is the document's, not a constant: the 2001-2005 era carries this
    same table big-endian in 37 corpus documents, where reading it little-endian
    turns every clef character into a different one.
    """
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {}
    for name, offset in _CLEF_FIELD_OFFSETS[stride].items():
        raw = entry[offset : offset + 2]
        value = int.from_bytes(raw, order, signed=name in _CLEF_SIGNED)
        if value or name in _CLEF_SIGNED:
            fields[name] = str(value)
    return Record(tag="clefDef", attrs={}, text="", fields=fields)


_IU_OFFSET = 8
"""Byte offset, in an `Iu` slot, of the staff's vertical offset (int32, EVPU below the top)."""

_INST_SLOT = 24
"""Bytes per `instUsed` slot, one slot per staff, staff number in the first u16.

The slot size is not inferred from one document: the record's length is exactly
`24 x` the staff count in all 95 paired documents, which is what distinguishes
this record from a sequence that merely happens to fit. The remaining 22 bytes of
a slot are not decoded. See `mus_others.TAG_INST_USED`.
"""


_EXPR_ASSIGN_SLOT = 24
"""Bytes per marking inside a `measExprAssign` payload. Measured; see
`mus_others.TAG_MEAS_EXPR_ASSIGN`."""

_EXPR_DEF_DESC = 36
"""Where a `textExprDef` payload's description begins, NUL-terminated.

The wording is identical to the `.musx` `descStr` -- `'forte (velocity = 88)'` --
which is what lets one reader name a dynamic from either container.
"""


def _text_expr_def(
    payload: bytes, fallback: str
) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """The two fields an expression definition needs, plus its description.

    Only what is confirmed at 100% against the paired corpus. `categoryID` is
    absent because it is not identified, so a `.mus` expression has no category
    and `enigma.expressions` names its dynamics from the description instead --
    the stronger signal anyway.
    """
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "textIDKey": str(_u16(payload, 0)),
    }
    value = _u16(payload, 4)
    if value:
        # A definition with no playback level writes zero; the `.musx` omits the
        # field entirely, and `expressions` reads absent as "no level".
        fields["value"] = str(value)
    description = _decode(payload[_EXPR_DEF_DESC:].split(b"\x00")[0], fallback).strip()
    if description:
        fields["descStr"] = description
    return fields


_EXPR_ASSIGN_SHAPE = 0x20
"""Bit of the flags byte at `+11` that marks a **shape** assignment.

A shape assignment names a drawn shape rather than an expression, so its `+0` is
a `shapeExprID` and reading it as a `textExprID` places whatever definition
happens to share that number -- 44 spurious markings across the paired corpus
before this was found.

The bit separates the two groups completely: across 1,554 slots joined to a
paired `.musx`, it is set on all 57 that name a shape and on none of the 1,497
that name an expression. Every shape slot in the corpus carries exactly `0x20`
and nothing else, so the bit test is a small generalisation of what is seen.
"""


def _is_shape_assignment(slot: bytes) -> bool:
    return bool(slot[11] & _EXPR_ASSIGN_SHAPE)


def _meas_expr_assign(
    slot: bytes,
) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """One placed marking. `staffAssign` is signed: -1 means a staff list."""
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "textExprID": str(_u16(slot, 0)),
        "staffAssign": str(_s16(slot, 8)),
    }
    for name, offset in (("horzEduOff", 2), ("horzEvpuOff", 4), ("vertOff", 6)):
        value = _s16(slot, offset)
        if value:
            fields[name] = str(value)
    return fields


def _s16(data: bytes, offset: int) -> int:
    value = _u16(data, offset)
    return value - 0x10000 if value >= 0x8000 else value


def _others_records(records: tuple[MusOther, ...], fallback: str) -> list[Record]:
    out: list[Record] = []
    for record in records:
        attrs = {"cmper": str(record.cmper)}
        if record.part:
            # A part-variant record; `part` absent means the score record, which
            # is the convention every downstream module filters on.
            attrs["part"] = str(record.part)
        if record.tag == TAG_FRAME_SPEC and len(record.payload) >= _ROW_DATA:
            # The pair is in the record's LAST incidence, exactly as in the
            # 2001-2005 era: a frameSpec carrying a `startTime` is 24 bytes, the
            # start time block first. Reading +0 regardless took the start time
            # as the entry pair -- "chain references missing entry 3584", 3584
            # EDU being a start time. 15 of the 10,465 corpus records are this
            # shape. See `_FRAME_START_TIME`.
            span = _frame_span(record.payload, len(record.payload) // _ROW_DATA, "little")
            if span is not None:
                start, end, start_time = span
                frame_fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
                    "startEntry": str(start),
                    "endEntry": str(end),
                }
                if start_time is not None:
                    frame_fields[_FRAME_START_TIME] = str(start_time)
                out.append(Record(tag="frameSpec", attrs=attrs, text="", fields=frame_fields))
        elif record.tag == TAG_MEAS_SPEC and len(record.payload) >= 8:
            out.append(
                Record(tag="measSpec", attrs=attrs, text="", fields=_meas_spec(record.payload))
            )
        elif record.tag == TAG_ARTIC_DEF:
            offset = _ARTIC_CHAR_OFFSET.get(len(record.payload))
            if offset is not None:
                out.append(
                    Record(
                        tag="articDef",
                        attrs=attrs,
                        text="",
                        fields={"charMain": str(_u16(record.payload, offset))},
                    )
                )
        elif record.tag == TAG_STAFF_SPEC and len(record.payload) >= _STAFF_TRANSPOSITION + 2:
            out.append(
                Record(tag="staffSpec", attrs=attrs, text="", fields=_staff_spec(record.payload))
            )
        elif record.tag == TAG_REPEAT_BACK and len(record.payload) >= 4:
            out.append(
                Record(tag="repeatBack", attrs=attrs, text="", fields=_repeat_back(record.payload))
            )
        elif record.tag == TAG_REPEAT_ENDING_START:
            # The bracket's geometry is not read; its presence is what says an
            # ending opens here, and `measSpec.barEnding` says where it closes.
            out.append(Record(tag="repeatEndingStart", attrs=attrs, text="", fields={}))
        elif record.tag == TAG_INST_USED and len(record.payload) >= _INST_SLOT:
            # One Record per slot, keyed by `inci`, because that is the shape
            # `groups.staff_order` reads -- and the shape a `.musx` writes.
            for inci in range(len(record.payload) // _INST_SLOT):
                staff = _u16(record.payload, inci * _INST_SLOT)
                out.append(
                    Record(
                        tag="instUsed",
                        attrs={**attrs, "inci": str(inci)},
                        text="",
                        fields={"inst": str(staff)},
                    )
                )
        elif record.tag == TAG_TEXT_EXPR_DEF and len(record.payload) >= _EXPR_DEF_DESC:
            out.append(
                Record(
                    tag="textExprDef",
                    attrs=attrs,
                    text="",
                    fields=_text_expr_def(record.payload, fallback),
                )
            )
        elif record.tag == TAG_MEAS_EXPR_ASSIGN and len(record.payload) >= _EXPR_ASSIGN_SLOT:
            # One Record per 24-byte slot, keyed by `inci` -- the shape a `.musx`
            # writes, so `enigma.expressions` reads both without knowing which
            # container it came from.
            for inci in range(len(record.payload) // _EXPR_ASSIGN_SLOT):
                at = inci * _EXPR_ASSIGN_SLOT
                slot = record.payload[at : at + _EXPR_ASSIGN_SLOT]
                if _is_shape_assignment(slot):
                    # Its id names a shape, not an expression; emitting it as a
                    # textExprID places an unrelated definition.
                    continue
                out.append(
                    Record(
                        tag="measExprAssign",
                        attrs={**attrs, "inci": str(inci)},
                        text="",
                        fields=_meas_expr_assign(slot),
                    )
                )
        elif record.tag == TAG_REPEAT_PASS_LIST and len(record.payload) >= 2:
            acts = _pass_list(record.payload)
            if acts:
                out.append(
                    Record(
                        tag="repeatPassList",
                        attrs=attrs,
                        text="",
                        # One pass stays a scalar, which is the shape the `.musx`
                        # reader writes too; `repeats._acts` accepts either.
                        fields={"act": acts[0] if len(acts) == 1 else acts},
                    )
                )
    return out


def _pass_list(payload: bytes) -> tuple[str, ...]:
    """Which passes an ending is taken on: a u16 array from +0, ended by a zero.

    **An array, not a value.** An ending marked "1., 2." is taken on both, and
    Finale stores one entry per pass; reading only +0 turns it into a "1."
    ending -- the same notes under a different repeat structure. The `.musx`
    reader has always allowed for this (`repeats._acts` accepts a tuple because
    "an ending taken on both the first and second pass writes it twice"); only
    the `.mus` side read a single value.

    The array reading agrees with the paired `.musx` on 40 of 40 records, where
    reading +0 alone agrees on 38. The two it fixes were invisible until oracle
    pairing stopped discarding the document that contains them.
    """
    out: list[str] = []
    for offset in range(0, len(payload) - 1, 2):
        value = _u16(payload, offset)
        if not value:
            break
        out.append(str(value))
    return tuple(out)


def _repeat_back(payload: bytes) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """`actuate` -- Finale's "Total Passes" -- at +2.

    A stored 0 is written as **no `actuate` at all**, the same omission
    convention as `measSpec.key` and `gfhold.clefID`: a `.musx` omits the
    element where the value is the default rather than writing it out. Across
    the paired corpus the two agree on every record that has one, and the `.mus`
    holds 0 exactly where the `.musx` omits it.
    """
    actuate = _u16(payload, 2)
    return {"actuate": str(actuate)} if actuate else {}


def _staff_spec(
    payload: bytes, order: ByteOrder = "little"
) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """Only the transposition's key alteration -- which is all written pitch needs.

    `transpose_key` uses `adjust` alone; `interval` is accepted "for symmetry
    with transpose_pitch and does not affect the key". So recovering `adjust`
    fixes the written key, and with it every transposing staff's note letters,
    without the octave the `.mus` does not store.

    **`interval` is deliberately left absent, which reads as 0.** That is
    correct for the written pitch the IR uses and *wrong* for the concert pitch
    `spell_note` also returns -- a `.mus` cannot supply it. See UNTRANSLATED.
    """
    raw = _u16(payload, _STAFF_TRANSPOSITION, order)
    magnitude = raw & _ALTERATION_MAGNITUDE
    adjust = -magnitude if raw & _ALTERATION_SIGN else magnitude
    if not adjust:
        return {}
    keysig = Record(tag="keysig", attrs={}, text="", fields={"adjust": str(adjust)})
    return {
        "transposition": Record(tag="transposition", attrs={}, text="", fields={"keysig": keysig})
    }


_SIX_BITS = 0x3F
_SIX_BIT_SIGN = 0x20
_INTERVAL_SHIFT = 6


def _signed_six(value: int) -> int:
    return value - (_SIX_BITS + 1) if value & _SIX_BIT_SIGN else value


_MAX_ALTERATION = 7
"""An alteration of seven accidentals or more is read as **no transposition**.

Word 0x00F9 (interval 3, alteration -7) sits on 3 staves in 3 documents, a "Solo" and a "Tenor"
staff. Taken at face value it moves the written key by seven flats and raised
`UnsupportedKeyError` ("transposed key out of range: -5 + -7 = -12 fifths"). What the word means
is unknown; keeping the notes as stored and the key as the file's is the conservative reading.

A wider rule was tried and rejected: requiring `4 * alteration = interval (mod 7)` (true of a
real transposition) also dropped words such as 0x0002, 0x00C2, 0x4FFF and 0x0580 on 16 files that
already converted, among them trumpet parts whose B-flat reading was right."""


def _row_staff_transposition(
    payload: bytes, order: ByteOrder = "little"
) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """A row-era staff's transposition: key alteration **and** diatonic interval.

    The `u16` at `IS+20` holds two signed 6-bit fields: the alteration in bits 0-5 and the
    diatonic interval in bits 6-11 (bits 12-15 are flags, uninterpreted). Read across 27,184
    row-era staves in 7,397 files, the same words keep meeting the same instruments, with the
    instrument names read from the file itself:

        0x0042 interval 1, alteration +2    B-flat clarinets and trumpets (3,228 staves)
        0x0101 interval 4, alteration +1    F horns
        0x0143 interval 5, alteration +3    E-flat horns, alto saxophone
        0x8202 interval 8, alteration +2    tenor horn, bass clarinet (a ninth: an octave)
        0x01C0 interval 7, alteration  0    double bass, guitar
        0x0E40 interval -7, alteration 0    piccolo, recorders
        0x0C80 interval -14, alteration 0   glockenspiel
        0x00BD interval 2, alteration -3    clarinet in A

    The alteration is **six-bit two's complement, not the four-bit sign-and-magnitude the
    2011 reader uses**: for the A clarinet that gives -3 (a third down is three flats), where
    four bits read -5. It also turns a French horn's 0x00FF into -1 rather than -7, which is
    what produced "transposed key out of range" on the files that use it.

    The 2011-era `.mus` stores the interval folded into -4..+2 (`docs/formats/
    mus-binary-notes.md`), so `_staff_spec` leaves it absent there. The row eras do not fold.
    """
    raw = _u16(payload, _STAFF_TRANSPOSITION, order)
    adjust = _signed_six(raw & _SIX_BITS)
    interval = _signed_six((raw >> _INTERVAL_SHIFT) & _SIX_BITS)
    if not adjust and not interval:
        return {}
    if abs(adjust) >= _MAX_ALTERATION:
        return {}  # see `_MAX_ALTERATION`
    fields = {"adjust": str(adjust)}
    if interval:
        fields["interval"] = str(interval)
    keysig = Record(tag="keysig", attrs={}, text="", fields=fields)
    return {
        "transposition": Record(tag="transposition", attrs={}, text="", fields={"keysig": keysig})
    }


_STAFF_CLEF_ALT = 13

_STAFF_INSTFLAG = 22
_INSTFLAG_NO_KEY = 1
"""`IS+22` (`instflag`) bit 0: a 3.x staff that ignores the key signature.

Set on 3 staves in 3 files, all "Oft zagt das Herz" parts (`082_vla.mus`, `082_vln3.mus`,
`082_.mus`); no other of the 1,426 3.x files sets it. Every measure of `082_vla.mus` stores the key
word 255 (one flat), and Finale NotePad 2012 exports that staff with a hidden key of 0 and every
note a fourth below ours (Bb3 -> F3, A3 -> E3, D4 -> A3): the note's harmonic level counts from C,
not from the key's tonic. The other 25 staves of the files that store a key read it as it is
(`082_chr.mus`: -1 -1). Nothing says what the bit is called in Finale's dialog; "no key signature"
is the reading the pitches agree with. **Unverified:** a second sample, and non-3.x files (not
scanned)."""

_STAFF_FULL_NAME = 30
_STAFF_ABBRV_NAME = 32
"""`staffSpec`'s `fullName` and `abbrvName`, the last two fields of ETF's `^IS` order
(`... stemReversal fullName abbrvName`). Each is a `^TX` row's number."""


def _staff_names(payload: bytes, order: ByteOrder = "little") -> dict[str, str]:
    """`fullName` and `abbrvName` where set, for the row eras.

    Not used for a 2011-era record: there the same offsets did not resolve (a saxophone part
    came out as 'B-flat Trumpet'), which is why names stay untranslated for that era.
    """
    out: dict[str, str] = {}
    for name, offset in (("fullName", _STAFF_FULL_NAME), ("abbrvName", _STAFF_ABBRV_NAME)):
        block = _u16(payload, offset, order)
        if block:
            out[name] = str(block)
    return out


_Fields = dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]

_STAFF_HEIGHT = 96
"""EVPU from a staff's top line to its bottom: four spaces of 24."""

_PS_WORDS = 6
"""A page spec or staff system spec is two 12-byte incidences of six words. Files of 1997-1998
store only the first (`incidences == 1`); the later words (margins, `mend`, stretch) are then
absent."""

_PAGE_EVPU_RANGE = range(288, 28_800)
"""A paper side between one and a hundred inches; anything else is not a page spec."""


def _i16(payload: bytes, offset: int, order: ByteOrder = "little") -> int:
    return int.from_bytes(payload[offset : offset + 2], order, signed=True)


def _page_or_system_spec(tag: str, payload: bytes, order: ByteOrder) -> tuple[str, _Fields] | None:
    """`PS` as a `pageSpec` and `SS` as a `staffSystemSpec`, with the ETF spec's field names.

    `PS`: height and width are 32-bit (each followed by a zero word), then `stavestr` (first
    system on the page) and a flag word; the second incidence holds the top, left, bottom and
    right margins (top and right stored negative) and the page reduction percent.
    `SS`: top, left, right, bottom, `mestart` (first measure), flags; then `mend` (first measure
    of the next system, 0 = Finale decides), the horizontal stretch in hundredths of a percent
    as a high and low word, the system's own percent, and a distance above the system
    (the file's own name for it is unknown; it adds to `top` in the gap before the system).
    """
    if len(payload) < _PS_WORDS * 2:
        return None
    if tag == "PS":
        height, width = _u32(payload, 0, order), _u32(payload, 4, order)
        if height not in _PAGE_EVPU_RANGE or width not in _PAGE_EVPU_RANGE:
            return None
        page: _Fields = {
            "height": str(height),
            "width": str(width),
            "firstSystem": str(_u16(payload, 8, order)),
        }
        if len(payload) >= 4 * _PS_WORDS:
            page.update(
                top=str(_i16(payload, 12, order)),
                left=str(_i16(payload, 14, order)),
                bottom=str(_i16(payload, 16, order)),
                right=str(_i16(payload, 18, order)),
                percent=str(_u16(payload, 20, order)),
            )
        return "pageSpec", page
    system: _Fields = {
        "top": str(_i16(payload, 0, order)),
        "left": str(_i16(payload, 2, order)),
        "right": str(_i16(payload, 4, order)),
        "bottom": str(_i16(payload, 6, order)),
        "firstMeasure": str(_u16(payload, 8, order)),
    }
    if len(payload) >= 4 * _PS_WORDS:
        system["nextMeasure"] = str(_u16(payload, 12, order))
        system["horzPercent"] = str((_u16(payload, 14, order) << 16) | _u16(payload, 16, order))
        system["percent"] = str(_u16(payload, 18, order))
        system["above"] = str(_i16(payload, 20, order))
    if len(payload) >= 4 * _PS_WORDS:
        # The staff height in sixteenths of an EVPU (0 = the nominal 96), as NotePad's export
        # shows: 1312 -> 82, 1536 -> 96, 1290 -> 81 EVPU, in the tenths-per-staff of <scaling>.
        sixteenths = _u16(payload, 22, order)
        if sixteenths:
            system["staffHeight"] = str(round(sixteenths / 16))
    return "staffSystemSpec", system


_IU_SLOT = 24
_IU_SYSTEM_LIMIT = 0x8000
"""`Iu` lists 1 to here belong to the systems of that number; the ones above are not systems'."""
"""An `Iu` slot is two incidences: `[staff, 0, 0, 0, distance, -1]`, then a fixed tail."""


def _staff_stack(payload: bytes, order: ByteOrder) -> int | None:
    """EVPU from the top line of the first staff of a system to the bottom line of the last,
    taken from the instrument list's slots (the last staff's top plus a staff's height)."""
    tops = [-_i16(payload, at + 8, order) for at in range(0, len(payload) - _IU_SLOT + 1, _IU_SLOT)]
    if not tops:
        return None
    return max(tops) + _STAFF_HEIGHT


def _staff_gap(payload: bytes, order: ByteOrder) -> int | None:
    """EVPU between one staff's bottom line and the next one's top line, or None for one staff.

    Each slot of the score's instrument list carries its staff's top line as a distance below
    the first staff's. The median step less a staff's height is the gap.
    """
    tops = [-_i16(payload, at + 8, order) for at in range(0, len(payload) - _IU_SLOT + 1, _IU_SLOT)]
    steps = sorted(b - a for a, b in zip(tops, tops[1:], strict=False) if b > a)
    if not steps:
        return None
    gap = steps[len(steps) // 2] - _STAFF_HEIGHT
    return gap if gap > 0 else None


def _meas_spec(
    payload: bytes, order: ByteOrder = "little"
) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """`width, key, beats, divbeat` from offset zero, as `.musx` names them.

    A stored key of 0 is written as **no `keySig` at all**, which is what a
    `.musx` does: it omits the element rather than writing zero, and
    `locate_entries` reads an absent key as "inherit the previous measure's".
    Emitting `key="0"` instead would silently turn every inheriting measure into
    C major. Verified over the corpus: a `.musx` never writes `key="0"`, and
    `.mus` stores 0 exactly where the `.musx` omits the element.
    """
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "width": str(_u16(payload, 0, order)),
        "beats": str(_u16(payload, 4, order)),
        "divbeat": str(_u16(payload, 6, order)),
    }
    key = _u16(payload, 2, order)
    if key:
        fields["keySig"] = Record(tag="keySig", attrs={}, text="", fields={"key": str(key)})
    if len(payload) > _MEAS_FLAGS + 1:
        # The **low byte of the u16 at +10**, not the byte at +10. ETF stores
        # `others` data as two-byte values, so the flags sit at +10 in a
        # little-endian file and +11 in a big-endian one. Reading +10 either way
        # took the high byte from all 37 big-endian DCL documents: their barline
        # nibble came out {0, 4, 6, 8, 12} where every little-endian file shows
        # {1, 2} -- normal and double -- and where those same documents show
        # {1, 2} at +11.
        flags = _u16(payload, _MEAS_FLAGS, order) & 0xFF
        for name, bit in _MEAS_REPEAT_BITS.items():
            if flags & bit:
                # Written as a bare presence, matching the `.musx`, where these
                # are empty elements rather than values.
                fields[name] = ""
        style = _MEAS_BARLINE_STYLES.get(flags >> 4)
        if style is not None:
            fields["barline"] = style
    return fields


def _composite_time(rows: MusRows, payload: bytes) -> dict[str, str]:
    """`beats` and `divbeat` of a composite time signature, as one evenly divided measure.

    The groups are summed into a single run of the greatest common unit (3 + 4 quarter beats is
    seven quarters, a 2/4 + 1/8 measure five eighths), which keeps the measure's length. How
    the beats are grouped goes in `compositeGroups`, `count:unitEdu` pairs joined by `+`
    (`3:1024+4:1024`), for the printed signature. Empty when the bit is clear or `TL` is missing.
    """
    order = rows.byte_order
    if not _u16(payload, _MEAS_AUX, order) & _MEAS_COMPOSITE:
        return {}
    index = _u16(payload, 6, order)
    lower = rows.others.get(("TL", index))
    if lower is None or len(lower.payload) < _TL_PAIRS * 4:
        return {}
    units = [_u16(lower.payload, 4 * k, order) for k in range(_TL_PAIRS)]
    counts = [_u16(payload, 4, order)] + [0] * (_TL_PAIRS - 1)
    upper = rows.others.get(("TU", index))
    if upper is not None and len(upper.payload) >= 6 * (_TL_PAIRS - 1):
        counts = [_u16(upper.payload, 6 * k, order) for k in range(_TL_PAIRS - 1)]
        counts.append(0)
    groups = [(n, unit) for n, unit in zip(counts, units, strict=True) if n and unit]
    if not groups:
        return {}
    unit = math.gcd(*(unit for _, unit in groups))
    beats = sum(n * u for n, u in groups) // unit
    return {
        "beats": str(beats),
        "divbeat": str(unit),
        "compositeGroups": "+".join(f"{n}:{u}" for n, u in groups),
    }


def _staff_group(payload: bytes) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """The staff span, the bracket, and whether barlines join the group.

    Field order follows `etfspec.pdf`'s ETF `NG` record — `startInst endInst
    fullNameID fullXadj fullYadj | bracketType bracPos ...` — and every offset
    below was confirmed against the paired `.musx`, each with exactly one
    candidate.

    A text-block id of 0 means "no name", so it is written as **no field at
    all**, matching a `.musx` and the same omission convention as
    `measSpec.key`.
    """
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "startInst": str(_u16(payload, 0)),
        "endInst": str(_u16(payload, 2)),
        "bracket": Record(
            tag="bracket",
            attrs={},
            text="",
            fields={"id": str(_u16(payload, _GROUP_BRACKET_ID))},
        ),
    }
    for name, offset in (("fullID", 4), ("abbrvID", _GROUP_ABBRV_ID)):
        number = _u16(payload, offset) if len(payload) >= offset + 2 else 0
        if number:
            fields[name] = str(number)
    if payload[_GROUP_BARLINE_BYTE] & _GROUP_BARLINE_BIT:
        fields["groupBarlineStyle"] = "group"
    return fields


def _gfhold(payload: bytes) -> dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]]:
    """`clefID` at +0, then a frame number per layer from +6.

    A frame of 0 means the layer is empty and is omitted, matching a `.musx`,
    where `locate_entries` reads an absent slot as "this layer holds nothing".
    """
    fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
        "clefID": str(_u16(payload, 0)),
    }
    for layer, offset in ((1, 6), (2, 8)):
        frame = _u16(payload, offset)
        if frame:
            fields[f"frame{layer}"] = str(frame)
    return fields


_TUPLET_FIELDS = (("symbolicNum", 0), ("symbolicDur", 2), ("refNum", 4), ("refDur", 6))
"""ETF's documented field order, and the layout the payload actually has.

**Every corpus tuplet is 3:2 over a 512-EDU reference**, so no offset sweep can
tell these four apart -- any offset holding the right constant matches. What
pins them is the ETF order agreeing with the natural u16 reading at 0/2/4/6,
and then the end-to-end check: with these offsets every `.mus` sounded duration
matches its `.musx`, which a transposed or swapped pair would not survive
(swapping the two pairs inverts every ratio).
"""


def _lyric_records(
    record: MusDetailRecord, seen: dict[int, int], emitted: set[tuple[int, int]]
) -> list[Record]:
    """One `lyrDataVerse` Record per verse the entry sings.

    A `.mus` packs every verse into one record as consecutive 20-byte groups; a
    `.musx` writes one record per verse. Splitting here is what lets
    `lyrics_by_entry` read either container.

    **A `.mus` repeats an entry's assignments**, typically as two identical
    records, so the same (entry, verse) is emitted once and later copies are
    dropped. Corpus-wide, 697 of 2,524 assignments are such repeats and 23 of
    those disagree with the first about the syllable or the extension. None of
    the 23 falls in a document whose `.musx` can arbitrate, so keeping the first
    is unvalidated for exactly those; both orders match the oracle on all 971
    assignments it does cover.

    `inci` only has to make the identities distinct, so it counts assignments
    per entry.
    """
    out: list[Record] = []
    entnum = entry_key(record)
    groups = len(record.payload) // _LYRIC_GROUP
    for index in range(groups):
        at = index * _LYRIC_GROUP
        number = _u16(record.payload, at + _LYRIC_NUMBER)
        if not number:
            # An empty slot, not a verse.
            continue
        identity = (entnum, number)
        if identity in emitted:
            continue
        emitted.add(identity)
        fields: dict[str, str | tuple[str, ...] | Record | tuple[Record, ...]] = {
            "lyricNumber": str(number),
            "syll": str(_u16(record.payload, at + _LYRIC_SYLL)),
        }
        if _u16(record.payload, at + _LYRIC_WEXT):
            fields["wext"] = ""
        out.append(
            Record(
                tag="lyrDataVerse",
                attrs={"entnum": str(entnum), "inci": str(seen.get(entnum, 0))},
                text="",
                fields=fields,
            )
        )
        seen[entnum] = seen.get(entnum, 0) + 1
    return out


def _details_records(records: tuple[MusDetailRecord, ...]) -> list[Record]:
    out: list[Record] = []
    lyric_incidence: dict[int, int] = {}
    lyric_seen: set[tuple[int, int]] = set()
    artic_seen: set[tuple[int, int]] = set()
    for record in records:
        if record.tag == TAG_GFHOLD and len(record.payload) >= 10:
            out.append(
                Record(
                    tag="gfhold",
                    attrs={"cmper1": str(record.cmper1), "cmper2": str(record.cmper2)},
                    text="",
                    fields=_gfhold(record.payload),
                )
            )
        elif record.tag == TAG_ARTIC_ASSIGN and len(record.payload) >= 2:
            entnum = entry_key(record)
            definition = _u16(record.payload, _ARTIC_DEF_REFERENCE)
            # A `.mus` repeats an assignment the way it repeats a lyric: 23
            # corpus entries carry the same articDef twice. No `.musx` ever
            # does (0 of 11,404), so a repeat is a storage artifact and
            # emitting it would print the accent twice.
            if (entnum, definition) in artic_seen:
                continue
            artic_seen.add((entnum, definition))
            out.append(
                Record(
                    tag="articAssign",
                    attrs={"entnum": str(entnum), "inci": str(record.inci)},
                    text="",
                    fields={"articDef": str(definition)},
                )
            )
        elif record.tag == TAG_LYRIC_VERSE:
            out.extend(_lyric_records(record, lyric_incidence, lyric_seen))
        elif record.tag == TAG_STAFF_GROUP and len(record.payload) >= _GROUP_BARLINE_BYTE + 1:
            out.append(
                Record(
                    tag="staffGroup",
                    attrs={"cmper1": str(record.cmper1), "cmper2": str(record.cmper2)},
                    text="",
                    fields=_staff_group(record.payload),
                )
            )
        elif record.tag == TAG_TUPLET_DEF and len(record.payload) >= 8:
            out.append(
                Record(
                    tag="tupletDef",
                    attrs={"entnum": str(entry_key(record))},
                    text="",
                    fields={
                        name: str(_u16(record.payload, offset)) for name, offset in _TUPLET_FIELDS
                    },
                )
            )
    return out
