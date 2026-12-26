# The Finale 3.x `.mus` format

Reference for Finale 3.5 and 3.7 files (1995-1997), as the converter reads them at commit `8e95621`.
Finale 97 (banner `97`) goes through the same code paths (`mus_document._is_3x` is true for any release
number other than `98`); the evidence below does not cover it beyond "it converts".
Pointers like *(DECISIONS 2026-12-15, "unnamed frames ...")* name the entry in `docs/DECISIONS.md`
that holds the evidence; it is not repeated here.

## 1. Status and evidence base

- **Corpus.** The user's collection holds 750 files of 3.5 and 185 of 3.7, all Windows (`WIN`
  platform stamp) and little-endian; 934 of the 935 convert. The one big-endian 3.x sample seen (3.7,
  Mac, from the PRONOM research samples) is an empty template: it confirms container and byte order
  only, and the reader refuses it as carrying no music.
- **Banners.** `Finale(R) 3.5 Copyright (c) 1995 Coda Music Technology`;
  `Finale(R) 3.7 Copyright (c) 1987-1996 Coda Music Technology`. The banner names a *release*, not a
  year (`MusDetail.release`; `year` is `None`).
- **How it was checked.** Finale NotePad 2012's MusicXML export of the same file is the oracle (about
  600 exports in three sets, a part of them 3.x), compared per feature by `tools/compare_notepad.py`;
  the rest is surveys of record shapes. There is no `.musx` pair for any 3.x file. A fact that rests on
  one or two files says so.
- **The two releases store different things** (tag survey of the 152 3.5/3.7 files of the working sample,
  not of the whole collection):

  | | 3.5 (124 files) | 3.7 (28 files) |
  | --- | --- | --- |
  | page text | `HS`/`HT` (123) | `pT`/`TX` (28), the 2001 layout |
  | page margins | `PO` (121) | none in `PO` |
  | page / system reduction | `PP` (15), `SP` (68) | `SP` (2) |
  | staff names | `IN`/`in` (102/55) | `IS` text-block words, as in 2001 files |
  | groups | `GS` + `IU` slot word (113) | `NG` details (5) |
  | 24-byte `Iu` list | never | never |

## 2. Container

From `0x200` to the last byte, no gaps, a run of pool records:

| offset | size | field |
| --- | --- | --- |
| 0 | 2 | `kind` 1 others, 2 details, 3 entries, 4 text |
| 2 | 4 | `length` of the whole record, **this header included** |
| 6 | `length - 6` | the pool, **uncompressed** |

This is the 2001-2005 DCL container (`mus-dcl-container.md`) without checksum and without the DCL
stream: a 6-byte header, first pool at `0x206`, kinds 1-4 instead of 15-18.
`enigma.mus_payload._raw_pools` reports them under the DCL ids. The byte order is read off the first
record (kind 1 reads as 256 the other way round). Text is cp1252 on `WIN`.

- **Stray bytes.** One 3.7 file has 87 bytes of text at `0x200`; its records start at `0x257`.
  `_pools_after_stray_bytes` looks up to 1 KB past `0x200`, only after every other reader has failed and
  only when the whole chain then tiles. A second such file has not been seen.
- **Header.** `ENIGMA BINARY FILE` at 0x00, banner at 0x20, provenance stamps at 0x66-0x9D, platform tag
  at 0x74/0x9A. It also holds File Info: title 64 bytes at 0xD8, composer 32 at 0x118, copyright 64 at
  0x138 (4.10).
- **No music.** A file with no `GF` hold, or no entries, is refused
  (*DECISIONS 2026-12-15, "LEFT REFUSED: seven blank scores"*: NotePad exports whole-measure rests only).
- The first sample (3.5, 17 measures, one melody staff with lyrics) has pools of 36,864 / 19,232 / 2,698
  / 851 bytes: 2,304 rows, 1,202 rows, 71 entries, and `^text^lyrics^verse(1)1. ...`.

## 3. Rows

Identical to the DCL era (`enigma.mus_rows`): `others` = `[u16 cmper][2-char tag][12 bytes]`, `details`
= `[u16 cmper1][u16 cmper2][2-char tag][10 bytes]`; on a little-endian file the tag characters are stored
reversed. The data is one or more *incidences* of 12 (others) or 10 (details) bytes. Offsets below are
bytes into a record's payload; "word" is a `u16`.

## 4. Records

### 4.1 `GF` (frame hold): one incidence, five words

`[frame1, clefID, ?, creation number, ?]`. Word 0 is the layer-1 frame, word 1 the clef index, **word 3 a
running number that rises with the order the holds were made** (not a measure or frame number: 109-169 in a
file with 68 frames). Words 2 and 4 were 0 in the sample; their meaning is unknown. Unlike 2001-2005 (up to
four layer slots at `+4`/`+6`) a 3.x hold **names layer 1 only**; the reader sets `frame1` and nothing else.
Evidence: the sample's holds `(m, 0, 0, 0, 0)` and `(0, 3, 0, 0, 0)`; `psalm47` with 446 frames of which 221
are named. Every other frame is found by the rules below.

`_rows_document` applies them in this order, each only to holds still without a frame. A hold naming a
frame with no `FR` row is dropped; holds on staff 32767 and past the last measure are dead data and dropped
(*DECISIONS 2026-12-14, "frame holds and chains are repaired only where a file would be refused"*).

1. **Unnamed file** (`_UNNAMED_FRAMES`): every hold has word 0 = 0, on one staff, with exactly one `FR` per
   hold, and the file would otherwise be refused: frame *k* is the *k*-th hold's measure (the frame equals
   the measure in 415 of 428 pairs, the rest pickup and complement). No oracle.
   *(2026-12-14, "frame holds and chains are repaired ...")*
2. **Frame = measure** (`_FRAME_IS_MEASURE`): a hold with word 0 = 0 on a staff whose named holds all read
   frame *m* in measure *m* takes the unclaimed frame *m* if its entries sum to the measure. One file
   (`LEHR006`). *(2026-12-14, "a frameless 3.x hold takes frame = measure ...")*
3. **Creation order** (`_CREATION_ORDER`): frameless holds with a word 3, sorted by it, between two anchors
   (holds that do name a frame) take the frames just below the next anchor, one each; an anchor's own
   layer-2 frame is the one after it. A frame is accepted only if it exists, no hold has it and its entries
   fill the measure (a pickup fits by start time + length; the piece's last measure by at least three
   quarters). Extras: an anchor with no word 3 is tried at its staff's last number and kept only if that
   places more holds; after a staff's last anchor the run continues one frame further (layer 2) only when
   the last two anchors lie in neighbouring measures two frames apart; a run of one staff that does not fit
   below an anchor is tried alone; a run between two anchors of one staff more than twice its length apart is
   left unplaced; a word 0 naming a frame the file lacks is stale, not a wall. Three files read closely
   (`o_mol_vc`, `du_gr_bs`, `G_GNA001`) use frames 1-91 and 1-68 up exactly.
   *(2026-12-15, "frameless 3.x holds take frames in creation order"; 2026-12-17, "more 3.x frames placed by
   creation order ...")*
4. **Layout order** (`_LAYOUT_ORDER`): in a file whose frames were made measure by measure (or staff by
   staff), the longest rising run of named word-0 values (at least 20 holds) is the line; frameless holds
   between two neighbours on it take the free frames between them when frames and holds are as many and
   each fits its measure; a hold off the line followed by frameless holds of its staff takes the free
   frames right after it. One file (`45KAKPRE`, 16 staves, 710 frames; 15 of 15 sampled measures agree
   with NotePad). *(2026-12-18, "3.x frames by layout order, hidden staves ...")*
5. **Later layers** (`_LATER_LAYERS`): frames no hold names are second and third layers, stored as the
   hold's `frame2`..`frame4`.
   - *`LL` rows name them* (`_layers_by_links`, tried first). Details row `LL(n, k)`: `n` = the hold's creation
     number (`GF` word 3), `k` = 0..3 (k = 0 is all zeros); word 0 is the frame of the hold's `k`-th later
     layer, word 3 repeats `n`, word 4 is 0x0200 like the hold's. 164 of 606 files of the NotePad sets have
     them (11,965 rows, word 3 = `n` in all). A frame a hold already has, a frame two holds claim and a number
     two holds share are not taken from `LL`; the readings below stay as the fallback for holds with no row.
     *(2026-12-21, "later layers are named by `LL` rows")*
   - *Gate.* Read only when the free frames are about one per hold (0.85-1.15 of the holds, or of the holds
     of staves with no layer-1 frame at all), or a single staff of four or more framed holds has between half
     and all as many free frames (its layer starts late). Only staves the score's `IU(0)` list shows count
     (every staff again if that does not add up); when the holds of one subset of staves equal the free
     frames, only they take layers (`_staves_filling`).
   - *Alignment* (`_align_layers`). In each of four orders of the holds (measure order; per staff in word-3
     order, the staff whose frames come first first; word 3 over all staves; order of the holds' first
     frames) the holds and free frames are aligned monotonically, skipping holds without a later layer
     and stale frames on either side, maximising `_layer_fit`: 8 for a frame as long as the hold's first
     frame, 4 for one at least half as long, +1 for the same rhythm (a hold with no first frame also takes a
     pickup frame). A fifth reading takes blocks copied at a fixed distance from the layer-1 frames
     (`_layers_by_shift`, distance 42 in `O ti, prastranstwom`). The reading with the best summed fit wins;
     a tie keeps the earlier one.
   - *Remaining fitted threshold.* With fewer free frames than 0.9 of the usable holds the older cursor
     (`_later_layers_plain`) is used instead; fitted to `Der Herr ist mein Hirte` (79 frames, 90 holds)
     and `Klavier (fuer Kinder)` (142 / 163), where the alignment was worse.
   - *Evidence.* Matching the melodic intervals of NotePad's second voice with the frames
     (`Deti wischnewo Otza`, `Der Herr ist mein Hirte`, `O ti`); pitch mean of the r2 set 0.932 -> 0.968.
   *(2026-12-15, "unnamed frames of a 3.x file are later layers ..."; 2026-12-17, "later layers follow word 3
   within a staff ..."; 2026-12-18, "3.x frames by layout order, hidden staves, short layer frames, mirrored
   copies ..."; 2026-12-19, "later layers of a 3.x file by alignment ...")*

### 4.2 `FR` (frame) and the entry chain

`FR`: as in the DCL era, the entry pair `[startEntry u32][endEntry u32]` is in the **last** incidence; a
leading incidence carries `startTime` in EDU (the sample's pickup: 2560, an eighth in 6/8).

The entry pool is 38-byte slots (`mus_entries`, as in 2001-2005). **The chain is one list with later edits
spliced in**: the sample has entries 1-68 plus 69-71 inserted at `10->69->11`, `7->70->8`, `13->71->14`, so
`FR(3)` "entries 7..69" is six entries by walking `next` (`7,70,8,9,10,69`), not a numeric range, and
`FR(4)` (11..) does not overlap it. Frames are read by walking the chain (`_live_entries`, `locate_entries`).
The pool is a live database: entries no frame reaches are stale copies and are dropped.

Repairs, applied only where a file would otherwise be refused (*DECISIONS 2026-12-14, "row-era failures read
leniently ..." and "frame holds and chains are repaired ..."*): stale count-0 slots and orphaned zero-note
continuation slots are skipped; one zeroed `next` is mended when exactly one entry names the stopped one in
`prev` and the walk then reaches the frame's end (`_mended_links`); a frame may begin on the entry its
neighbour ends on. A composite time signature (`MS` +8 bit 0x40, `TL`/`TU`) is summed into one meter; the
grouping is lost, the measure length kept.

### 4.3 `IS` (staff spec)

Three 12-byte incidences per staff, as in 2001 (the sample's third, `-772 -772 -4 0 0 0`, equals the ETF
spec's worked example). Offsets that are read:

- `+12` `defaultClef` (0 and 3 in the sample); `+13` a second clef byte (`clefAlt`): an 8-below clef on a
  non-transposing staff is written an octave down only when set (two samples; meaning unknown).
- `+20` transposition: alteration in bits 0-5, diatonic interval in bits 6-11, both six-bit two's
  complement; an alteration of 7 or more is read as none. Established over all row-era files, not 3.x alone
  (`transposition-octave.md`).
- `+22` `instflag`, **bit 0: the staff ignores the key signature** (3.x only; 3 staves in `082_vla`,
  `082_vln3`, `082_`, of 1,426 3.x files): harmonic levels count from C. `082_vla` pitch 0.203 -> 1.000.
  A second sample is missing. *(2026-12-18, "3.x frames by layout order ...", item 7)*
- `+23` bit 0: the staff name is not printed (`print-object="no"`; 197 of 197 named staves with it, 0 of
  899 without). Bits `0x02` and `0x08` both set: the staff shows no score-wide marks (14 staves in two files;
  meaning unknown).
- `+30` / `+32` full / abbreviated name as a text-block number (4.5).

### 4.4 Clefs

**There is no clef table**: no options record holds a Maestro clef character. The indices are fixed
(`_3X_CLEFS`): 0 treble, 1 alto (C on line 3), 3 bass, 6 bass with an 8 below (F4,
`clef-octave-change` -1; a private character 1000 stands in for Finale's unknown one). Other indices are
left undefined and give no clef. Evidence: NotePad exports G2 / C3 / F4 / F4-8vb for 0 / 1 / 3 / 6 in
59 + 3 + 11 + 4 single-staff, single-clef files. *(2026-12-17, "more 3.x frames placed ...", item 6; for
the octave: "the score's instrument list decides the parts; 8-below clefs ...")*

### 4.5 Staff names

3.5 files keep names in `IN(staff)` (full) and `in(staff)` (abbreviation): 12 bytes of cp1252 text each.
3.7 files name staves through the `IS` text-block words (`+30`/`+32`) and `^block(N)` sections, as 2001
files do; this was not checked on 3.7 separately. An unnamed staff takes the name of the one-staff group
around it unless that group's name is hidden. `^flat()` and the Maestro flat read as "b", a line break as
one space (the broken text goes to `<part-name-display>`), a trailing `^lyrics` is dropped. NotePad's
"MusicXML Part" placeholder for an unnamed staff is deliberately not copied. Part names equal NotePad's in
512 of 554 (small set, all row eras). *(2026-12-19, "part groups and part names against NotePad 2012 ...")*
`mus-staff-names.md` covers the 2011 layout and the text-block route.

### 4.6 Groups: `GS` and the `IU` slot word (3.5), `NG` (3.7)

- **3.5** has no `NG`. The second word of an `IU(0)` slot is a group number (0 none); `GS(number)` holds
  the bracket type in its first word (1 line, 2 and 6 bracket, 3 brace). A group is a run of neighbouring
  slots with the same number; a number with no `GS` draws nothing. `_rows_slot_groups`.
- **3.7** has `NG(0,n)` details (`_rows_groups`): start and end staff at +0/+2, name block at +4, bracket id
  at +10, a word at +18 (a one-staff group is shown only if it is 1), flags at +20 (`0x8000` hides the
  name, `0x0400` marks a barline group), abbreviation block at +22. NotePad writes most records
  (`_group_is_live`): a multi-staff group with a symbol; a one-staff bracket or line only with +18 = 1; a
  no-symbol group only with the barline bit.

The evidence for both is the 2001-2005 and 3.x files together (about 600 exports; groups 176 of 176 /
243 of 249); no 3.x-only count was made. Group reading is little-endian only (the barline flag byte was
not checked on a big-endian file). *(2026-12-18, "a 2001-2005 file without NG records keeps its staff
groups in the instrument list"; 2026-12-19, "part groups and part names ...")*

### 4.7 Instrument list `IU`, part order

3.x files carry **only the 12-byte `IU`**, never the 24-byte `Iu`. `IU(0)` is the score's list; the first
word of each slot is a staff, **in file order** (the sort by vertical offset applies to `Iu(0)` only, so
3.x parts are not reordered). A listed staff is a part even with no music; a staff with music that is not
listed is not exported (*2026-12-17, "the score's instrument list decides the parts"*). The word at +8 is
the staff's top in EVPU below the system's top (negative); the page fit uses it (4.9). A 3.x file has no
per-system `Iu(n)` lists, so no per-system staff stacks.

### 4.8 `MS` (measure spec)

Same record as 2001-2005. In the sample, key word `0x01FD` = bank 1 (minor), -3 accidentals = C minor;
`beats` 2 x `divbeat` 1536 = 6/8. A stored key of 0 is written as no key (inherit). A leading `FR`
incidence's `startTime` gives a pickup.

### 4.9 Page layout: `PS`, `SS`, `PO`, `PP`, `SP`

`_page_or_system_spec`, `layout.py`. What is 3.x-specific:

- `PS(n)`: height and width as u32 (+0, +4) and the first system of the page (+8). A one-incidence `PS` has
  no margins or percent: the margins are `PO(n)` (**top, left, bottom, right**, words 0-3) and the page
  reduction is the first word of `PP(n)` (absent: 100). `SS(n)` as in 2001 (top, left, right, bottom, first
  measure, `mend`, stretch, system percent, `above`), with the system percent from `SP(n)` where `SS` has
  none. **A 3.x file stores no horizontal stretch.** The scale of the score is the *last* page's percent.
- **One page spec** is stored; Finale adds the pages its systems need. For a **one-staff** file with `PO`
  the breaks are inferred: a system takes `stack + top + bottom + above` of its `SS` (`stack` = the staff's
  `IU` top), times page % x system %; a page takes systems up to 1.01 of the text height (`_LEGACY_SLACK`;
  pages that held their systems sum to at most 0.99, others to 1.03 or more on 60 of 61 pages; `navek_bs`
  is the exception at 1.15). With two or more staves the same sum does not separate (0.9-1.2 on both sides
  of 53 pages), so no pages are inferred; nor where one system is taller than the page.
  *(2026-12-19, "layout round 6 ...", rule 1)*
- `PO` margins lay out the staves and the text blocks, but NotePad exports them only when the right margin
  is 68 (5 files, 0 of 7 others) and half an inch (144 EVPU) otherwise. *(2026-12-18, "layout round 4 ...")*
- **Measure widths.** A system with no stretch is filled by adding the **same** amount to every stored
  width, not by scaling (`DERRUFAK`: 75, 75, 75, 106 -> 247, 247, 247, 326 on a 1066-tenth line); a system
  whose stored widths overflow is shrunk the same way. Widths 0.713 -> 0.750 (small set). Not done: the
  exact clef/key/time widths, and widths of unspaced systems (no start is stored). *(layout round 4)*
- Whole layout: *(2026-12-15, "page layout is read from PS, SS, Iu, MS and page text ..."; 2026-12-17,
  "later-page text, per-system staff stacks ...")*

### 4.10 Text blocks and credits

- **3.5, `HS`/`HT`.** `HS(1)` is page 1, `HS(0)` the other pages. A slot is 12 bytes: x, y (words), font
  number, point size, four zero bytes, a flag byte (`0x80` set from the top margin, else from the bottom;
  low bits 0 left, 1 right, 2 centre) and a second flag byte (`0x40` pages after the first only, else every
  page). The words are in `HT(n)`: 48 bytes a block, NUL-padded, `#` standing for the page number.
  Placement (217 blocks of 105 exports, all within a tenth): x counts from the `PO` left, centre or right
  margin; y is *down* from the `PO` top for a top-anchored block and *up* from the bottom margin for a
  bottom-anchored one, and gives the **baseline**; NotePad's `default-y` is the baseline plus 0.91 em of
  the reduced font size (top) or minus 0.27 em (bottom: the foot of the box; 9 of 9 blocks of 7 files).
  Cyrillic fonts go through `remap_cyrillic_fonts`.
- **3.7, `pT`/`TX`.** As in 2001-2005: 24-byte `pT` blocks naming a `TX` row, first and last page (0 or
  0xFFFF: to the end), a flag word (bits 0/1: odd / even pages only).
- **Not credits.** Blocks whose `default-y` falls off the paper (a title stored 7680 EVPU above the top
  beside the real one, 9 files; `Seite 2` 13 tenths below it); short top-anchored blocks set over the
  staves (words over the music), which NotePad drops (`_over_the_music`).
- **File Info.** `^title()`, `^composer()` and the numeric `^™` (0x99, title) and `^Š` (0x8A, composer)
  are filled from the header: a header title is present exactly when NotePad writes `<movement-title>`
  (143 of 143) and a composer exactly when it writes `<creator type="composer">` (60 of 60), the words as
  stored. `^‹` (0x8B) is the **copyright** insert (14 of 14 `<rights>` found at 0x138); 22 files carry it in
  a centred 10-point foot block; an empty one expands to nothing and the rest of the block stays. `<rights>`
  itself is not written. A title read off page 1 (no File Info) is shown, not written as `<work-title>`.
- Credit positions x / y / alignment agree on 0.965 / 0.974 / 0.992 of the matched credits (big set).
  *(2026-12-17, "later-page text ..."; 2026-12-18, "layout round 5 ..."; 2026-12-19, "layout round 6 ...",
  rules 2-4)*

### 4.11 Text pool and lyrics

The text pool holds ETF caret markup: `^verse(n)`, `^chorus(n)`, `^section(n)`, `^block(n)` sections with
**no `^end`** (Finale 97 added it), so a section runs to the next `^verse|^chorus|^section|^block|^end` or
the end of the pool (`_TEXT_SECTION_3X`). Lyric assignments are entry details `ve`, `ch`, `se`, keyed by the
entry number split into two words, one 10-byte incidence per assignment: `[verse, syllable, 0, 0, wext]`
(`wext`: the line's length in EVPU). Evidence (the sample): every assignment indexes a syllable of its own
verse and the syllables land on consecutive entries in playing order, giving the full hymn text (4 verses and
a chorus). Syllable 1 of each verse is the verse number (`1.`), and the file itself assigns it to the pickup
note: that is the file, not a decoding error. Against NotePad, lyrics agree 0.914 / 0.783 / 0.969 (small / r2
/ big sets, all eras); about 14 r2 files are NotePad putting a whole verse into one syllable. Round 7's
lyric and credit work (`wip/lyrics`, `wip/credits`) is not described here.

### 4.12 Expressions, dynamics, repeats, chords

Shared with the other row eras; see `expressions-and-dynamics.md` (the `DT` section) and *DECISIONS
2026-12-19, "words, dynamics and tempo of a .mus"*. The surveyed 3.x files carry `DT`, `DY`, `RT`/`RU`
(text repeats), `BR`/`ES`/`EE` (repeat and ending bars), `Sx` (hairpins; `BR`/`ES`/`EE` and `Sx` are read
little-endian only), and `CH` details (chords). No evidence separates 3.x from the 2001-2005 files for these.
No `AC` (tempo) record was found in the surveyed 3.x files.

## 5. Known gaps and open questions

- **Notes.**
  - `kc011` / `kc011o3`: two frames per hold (layers 2 and 3); we read one.
  - `psalm47` staff 2 m. 68: two layer-3 frames (4096 EDU) look like layer-2 frames.
  - `O ti, prastranstwom` staff 2 m. 1: frame 115 or 117 or 118 (118 taken: 1024 EDU, an octave below, as
    NotePad has it).
  - `Es kommt der Tag`: a mirrored reading gave pitch 0.71 but cannot be told from `Chor.MUS`'s, where it
    costs 0.4; not used.
  - `45KAKPRE`: Man II m. 1 layer 2 (frame 2, 1536 EDU, fits no measure); staves 2, 3, 12, 14, 15 are copies
    of each other's frames.
  - `Der Herr ist mein Hirte`: rest-only staves take frames they do not own.
  - `DuGrosse`, `kc100`, `Begleitung`: free frames that hold exactly the missing notes (395, 35, 79) are not
    taken: the 0.85 gate in `usable` stays (opening it hurt `G_Gnade`, `wawdhech`, `45KAKPRE`).
  - `In dem Herzen ist Ruh (2)` parts 2-3 are about 20-30 notes over NotePad's.
- **Fitted thresholds.** 0.9 free frames per hold (two files); the 0.85-1.15 gate. No file feature tells the
  cases apart.
- **Meaning unknown.** `GF` words 2 and 4; `IS+13`; `IS+22` other bits; `IS+23` bits 0x02/0x08; why
  NotePad shows 144 where about 22 files store other margins.
- **Big-endian 3.x.** One empty template only; group, repeat and hairpin reading are little-endian only.
- **3.5 files with no `PS`/`SS`** (`DIRHE003`, `locruma3`): NotePad lays out its own page; we write no
  page and no breaks.
- **Pages.** Not inferred for 3.x files of two or more staves. MuseScore's taller systems give other page
  counts than Finale's (`45KAKPRE` 12 pages against 2, `Budjtje bodri`, `Nicht schweigen ... (2)`);
  not fixable from the MusicXML.
- **Groups.** `Ein Jubellied`, `Weiss steht schon das Erntefeld`, `78AA~1`, `Generalpartitur`,
  `Partitur_2`: NotePad drops or adds groups unexplained.
- **Not translated.** Other clef indices; smart shapes other than hairpins and trills; the Maestro
  character of the 8-below bass clef.
- **Which file does not convert.** The one of 935 is not identified here; blank scores (no frame holds) are
  refused on purpose.

## 6. Sources

`docs/eeppd.txt`, `docs/etfspec.pdf` (ETF spec v98c.0); `mus-dcl-container.md` (container and rows);
`mus-staff-names.md`, `transposition-octave.md`, `expressions-and-dynamics.md`; `docs/DECISIONS.md` (the
entries cited above); the code in `src/finale_file_parser/enigma/` (`mus_payload.py`, `mus_rows.py`,
`mus_entries.py`, `mus_document.py`, `layout.py`) and `export/musicxml.py`.

### 4.10 `XI` (multi-measure rest)
Same as in 2000-2006 files (`mus-dcl-container.md`): key = first bar, word +2 = first bar after the rest. 47 of 47
sampled 3.5, 8 of 8 3.7, 38 of 38 Finale 97 files list exactly the bars NotePad exports with width 0.
