# Decisions

The log of decisions made and questions still open. **Standing rule: don't silently resolve an open
question in code — propose it here, get a decision, then build.** Newest entries at the top.

## Format

Each entry: a date, the decision or open question, and a one-line reason. Mark open items **OPEN**
and resolved ones **DECIDED**.

---

## 2027-01-01 — DECIDED: a line never ends inside a rest drawn as one (goal 3, round 25)

- **Why:** the ends of systems the file leaves to Finale are worked out from the stored widths. The bars folded into a multi-measure
  rest have width 0, so the line seemed full before them, and the next system started inside the rest. NotePad starts it after the
  rest, or has no such system where the piece ends with it: 29 of the 31 places in 24 files; the other two are in lines it wraps anew.
- **Tried, not taken:** the share of the line the file's own stored systems fill, in place of 0.92 for all files. In 166 files with
  such open ends the starts are all right in 147 in place of 145 (three more, one less). In the other 18 NotePad's lines are
  0.65 to 0.86 or 1.15 to 1.7 full, mostly where the stored stretch no longer belongs to the bars of the line.

## 2027-01-01 — DECIDED: staves a system or the view leaves out are marked hidden (goal 3, round 24)

- **Written:** `<staff-details print-object="no"/>` where a system starts that leaves a staff out, `"yes"` where it comes back.
  The list is the system's own (`IU`/`Iu` n); where no system has one it is the list the view shows (preference 23, +8; 65528 is
  the special part extraction). 2,496 of NotePad's 2,540 marks in 802 files are the same and 45 are extra, nearly all at systems
  that are laid out anew. The staves and their music stay in the file, as the user decided on 2026-12-28.
- **MuseScore 4.7.5** reads such a mark as "hide empty staves" for the whole score; staves with notes stay. The plugin sets each
  system by itself.
- **Distances:** the room between staves counts from the bottom line of the upper staff at its own size (`LP`), that between
  systems from the last staff's. Staves of a view have the view's distances, all others the score's. Distances of shown staves
  equal to NotePad's: 11,596 -> 12,273 of 14,352 in those files; systems 3,388 -> 3,456 of 4,220.
- **No difference after all:** in 13 files (1869, 3323, 4692 and others) NotePad keeps the systems' reduction out of `<scaling>`
  and writes it as staff sizes; on paper both are the same.

## 2027-01-01 — DECIDED: endings tell how often a repeat is played, and every ending has its pass

Replaces the `times` rule of 2026-12-30 (jumps and endings) and widens the one of 2026-12-31 (printed numbers).

- **Why:** MuseScore 4.7.5 counts the passes by `times` alone. With `1., 2. | 3.` and no `times` it plays two passes and stops before
  the third ending, and an ending right behind a repeat with the number 1 is never played. Found with one note per bar and the MIDI
  export, on made patterns and on the repeats of 64 real files, one for each pattern.
- **`times`** is the pass the next ending is for, less the other backward repeats of the same section. Without an ending behind it: Finale's
  number (`BR`) where it is over 2, else one more than the passes of an ending for several. `BR` agrees where it was filled in (`1,2` has
  3, `1,2,3` has 4); in most files it was left at 2.
- **Numbers:** the printed text wins over the pass list (2310, 2442, 2860, 4944 store other numbers than they print, and only the printed
  ones fit the repeats), unless the list has the same and more. An ending with the 1 of a new one and no number in its text is the pass
  after the repeat in front of it (`Schluss`), or goes on with the one it touches.
- **Differs from NotePad 2012**, which writes the lists as they are stored and no `times` beside endings. The drawn text stays the same.
- Left: endings reached by a jump only, and `1. | 3.` with one repeat (5303, 5322).

## 2027-01-01 — DECIDED: the level line with a bent end is vibrato, written as a line with a word

The owner of the files reads it so (spec 7.4.4); the file has neither name nor playback for it. `<bracket>` with a hook and "vibr." reaches
MuseScore 4.7.5 as one line with its text. `<wavy-line>` becomes a trill there and sounds as one; `<other-technical>` loses the length.

## 2027-01-01 — DECIDED: staff styles hide notes and transpose whole staves, no more

`Sy` puts a staff style on a run of bars (spec 7.12). Blank notation becomes `print-object="no"`; the notes sound on. A transposition is
read only where the style covers the whole staff: MuseScore 4.7.5 passes over a `<transpose>` inside a part and would play the written
notes. Slashes and bar repeats are decoded but not written: no file has slashes, and the only bar repeat stands on bar 1, where
MuseScore would replace the notes. Ossias show bars that are exported at their own place, and stay out.

## 2027-01-01 — DECIDED: a text is written in the pieces it is styled in, and underlined

`<words>` and `<credit-words>` become one element for each stretch of one style (bold, italic, underlined; in a credit also the size).
MuseScore 4.7.5 reads both and `underline="1"`. Each piece of a credit states its size, as MuseScore carries the one before on. NotePad
writes the same pieces in every file with a change of style but one (6652, whose text we do not show). Fonts are not written.

## 2027-01-01 — DECIDED: left-overs in the records are not exported

An `mt` row counts only where `MS` +10 has 0x0100 (680 of 3,488 lack it; 11 files show the difference, NotePad agrees in all). An entry
whose `prev` is 0 though another entry's `next` leads to it is no head of a chain: it follows that entry (NotePad agrees in 7188, 0107).

## 2027-01-01 — DECIDED: staves without the key, with any number of lines, and sound changes of the MIDI tool

`IS` +22 bit 0 (the staff ignores the key) holds in all releases, not only 3.x. `topLines` 1 makes `botLines` a mask of the lines, 0 their
number. A program event in `ME` after the first measure becomes `<sound><midi-instrument>`; MuseScore 4.7.5 ignores it.

## 2027-01-01 — DECIDED: gaps looked at and left

Tablature staves (21 in 6 files) are in no staff list and hold no music. NotePad splits a two-staff part into two in 11 files and joins one
in 2; no byte explains it (only a hint: an upper staff with nothing but an abbreviated name, 5 of 6), and the notes are equal. A tie
with both a start and an end bit across a rest (1749) is written as stored.

## 2027-01-01 — DECIDED: endings, barlines, registers and rehearsal marks that are drawings

- **Endings** (spec 7.4.6): a bracket drawn by hand is an `<ending>` only as one of a pair around a backward repeat, never from
  its place alone. 15 files; 9 more have a stored ending prolonged by a drawn line. Four files stay as they were.
- **`times`** is written at these repeats, because MuseScore 4.7.5 ignores endings when it counts the passes. Stored endings
  with more than two passes still go without it (**OPEN**: the same would help them).
- **Double barline inside a measure** (7.4.4): `<barline location="middle">` before the next note.
- **Registers** (7.4.5): `<symbol>` with the SMuFL name, without `<accordion-registration>`, which MuseScore drops and which would
  double the sign elsewhere.
- **Framed numbers as articulations** (7.4.7) are rehearsal marks, like those drawn by expressions.
- **Cyrillic letters in an articulation's shape** are read as letters. This replaces the `0` of 2026-12-26, which copied NotePad.

## 2027-01-01 — DECIDED: signs drawn with lines are read by their lines

Breath marks, pick strokes, accents and strong accents that somebody drew instead of taking them from a font (spec 7.4.4), about 1,000
marks. A `V` and `^` as expressions count only where one part has both. NotePad 2012 exports no drawing, so it cannot confirm them;
the evidence is where they stand and, for articulations, the character the definition keeps beside the drawing.

## 2027-01-01 — DECIDED: how a chord is drawn is written, though MuseScore does not show it

From 3.7 on a root word without 0x2000 hides the suffix and 0x8000 draws a small letter; the bass has bits for a small letter and its
place. NotePad 2012 draws all of it and writes none of it. We write MusicXML's own words (`kind text=""`, `root-step text`,
`bass arrangement`); the sounding `kind` stays. MuseScore 4.7.5 prints `Dm` whatever these say. 3.5 has no such bits.

## 2027-01-01 — DECIDED: recorded playing gives loudness and silence, not time

`ac` holds how a note was played. The change of velocity goes to `<note dynamics>` on top of the marking in force (64 before the
first), a change of -120 or less makes `<cue/>`; MuseScore plays both. The shifts of start and end are not written: MuseScore
ignores `attack` and `release`. What an articulation does to playback (`IX`) is not written either, as MuseScore plays its own.
A clef that the staff hides is `print-object="no"`, a hidden barline `none`.

## 2026-12-31 — DECIDED: framed numbers that are drawings are rehearsal marks

A shape expression that draws one or two characters in a rectangle, four lines or an ellipse becomes `<rehearsal>`, a drawn word
`<words>` (spec 7.4.3). NotePad 2012 leaves out every drawing, so it is no witness; the reading is that of a framed text, where NotePad
agrees in 3,419 of 3,419. Drawings without a certain meaning stay out: single letters without a frame, lines, filled curves.

## 2026-12-31 — DECIDED: strong accents point as drawn, and any one-line staff says so

Both were found with the generated files (`scripts/mus_testset`).

- `<strong-accent type>` is `up` for a drawn `^` and `down` for a `v`, wherever the sign stands. The side decided
  before; NotePad 2012 writes "above, down" 878 times and "below, up" 1,085 times, and we never did.
- `IS` topLines 1 with botLines 4 gives `<staff-lines>1</staff-lines>` on every staff. It was read on percussion
  staves only; NotePad writes it on 20 files more.

## 2026-12-31 — DECIDED: expressions of playback type 0xC0 change the program

`<sound><midi-instrument><midi-program>` in the marking's direction, as NotePad 2012 has it; the id is
the instrument of the marking's layer or note, else the part's first. Judgement calls:

- A score expression with `DY` flag 0x80 is hidden but plays: 82 of the 87 are program changes, and
  NotePad writes a bare `<sound>` for them. They were left out whole before.
- No volume or pan changes: no expression type NotePad exports holds one. Controllers (0xB0, two
  definitions), channel pressure and pitch wheel have no MusicXML form and are left out.
- A percussion part gets none: its instruments are single sounds, and the change is the channel's.
- MuseScore 4.7.5 ignores a program change inside a part. The marking stays readable for others.

## 2026-12-31 — DECIDED: a note's own notehead (`CN`, `cn`) is written

Word 4 of `CN` (to 2000) and word 3 of `cn` (from 2001) is the character of the notehead, one byte with
its sign, not a horizontal shift: -30 is 226, a filled diamond, and NotePad 2012 writes `diamond`,
`x` or an open `normal` head on exactly these notes. Judgement calls:

- An ordinary head is written only where it differs from the one the length gives.
- File 6709 has 580 notes with character 243, a slash. NotePad writes no head for them; the bytes are
  as clear as in the other files, so ours writes `slash`.
- Size (percent) and shifts of the same records are not written. No file shows a hidden or
  parenthesised head stored for a note.

## 2026-12-31 — DECIDED: percussion staves are written unpitched, by `IS` +10 bit 0x2000

The bit stands on exactly the 40 parts NotePad 2012 writes unpitched. `IS` +6, taken for the map before,
is the staff's notehead font; the map is `DS(staff)`. So the "38 staves that name a map and stay
pitched" name a font. Judgement calls:

- A one-line staff gets `<staff-lines>1</staff-lines>` and display octaves with the line at E4, as
  NotePad has them; without the element MuseScore draws five lines and the notes on the lowest. A
  pitched one-line staff is left as it was.
- Heads are read in the staff's own font. NotePad reads them in the music font and writes a triangle
  where Finale draws an x (one staff of file 0478, 51 notes); the bytes win.
- Each input note is one `<score-instrument>`, named by `DN`, else by the staff's instrument, on the
  channel and program of the staff. It gets no `<instrument-sound>`: the program is the channel's.
- A map entry counts only for the input notes in the staff's own mask (`DS` words 1 to 8). A library
  map has an entry for all 128 notes, so without the mask its notes would all fall on one line.
- The older, strict `dcl_percussion_maps` stays as a palette reader; the score reader skips what it
  does not understand instead of refusing the file.

## 2026-12-31 — DECIDED: a part says what plays it (`score-instrument`, `midi-instrument`)

Staff to instrument is `PL` -> `OC` -> `MP` -> `oc` (`enigma/mus_playback.py`); channel and program are
NotePad 2012's for 20,552 of 20,574 parts. Judgement calls:

- Volume and pan are written only where `CP` stores them (2006). NotePad writes 80 and 0 for older
  files; that is its own default, not in the bytes.
- `<midi-bank>` only where the file sets one; NotePad writes bank 1 in the same cases and none else.
- `<instrument-sound>` comes from the stored General MIDI program (0 to 79), not from names. NotePad's
  follows the staff's name. MuseScore 4.7.5 looks at the instrument's name, then this sound, then the
  program, and from the program alone takes the first instrument that has it (a natural horn for 60).
  It sets neither clef, transposition, names nor the number of staves from it.
- **Grand piano leaves the sound open.** 2,665 named parts of 1,269 files that are no piano (flutes,
  violins, voices) stand on program 0, Finale's default. For a named part with that one instrument
  the part's name is written as the instrument's, without sound or program, so that MuseScore
  chooses by the name as it did before; a name it does not know still plays as piano. NotePad writes
  program 1 there, so these parts count as different on purpose.
- `<virtual-instrument>` is left out: MuseScore does nothing with it and the file does not say it.
- Instruments are listed for layers with notes. NotePad also lists some of layers that hold only rests
  (file 0245); nothing sounds there.
- Two staves written as one part share the instruments they both name.

## 2026-12-30 — DECIDED: the `.mus` specification stands alone; rules changed after a blind decode

A reader that decoded ten files from `docs/formats/mus-spec.md` alone listed what was missing or
wrong. The document now carries the DCL format, the 3.x frame rules, transposition, time and clef
rules and the text rules itself. Each changed rule was measured by the extended reader against
NotePad 2012's export of 7,395 files, once as written and once with the rejected reading. Judgement
calls:

- A valid stored system beats `FM` in every release (98 files to 2), not only in 3.5.
- `CD` moves the named notes in both directions; rests stay.
- `MS` +8 bit 0x0010 prints no new time signature; a displayed signature with bit 0x02 clear can
  be composite (`TU`, `TL`).
- The final barline is added for compressed files only.
- A staff list starting with -1 means the top staff, not every staff.
- The verse-number rule of the lyric reading (the number's note sings the next word) is left out:
  against NotePad it lost in 12 files and gained in none. (Corrected by "lines 6".)

Docs only. Whether the converter follows these rules was not checked; they are candidates.

## 2026-12-30 — DECIDED: a tie stops after a start, not by TEBIT

A stop is written where the previous entry of the same layer and voice has the same pitch with
TSBIT. TEBIT stands on notes no tie reaches: against NotePad, of 190 notes with TEBIT whose previous
note has another pitch 185 get no stop; of 6,797 whose previous note starts a tie 6,771 do. Starts
follow TSBIT alone, also where no stop follows (NotePad writes 362 of those). The first entry after a
backward repeat (a second ending) takes TEBIT: its tie starts before the first ending.

## 2026-12-30 — DECIDED: a beam passes over short rests; grace notes are beamed apart

BEATBIT says "not beamed to the entry before", so an eighth or shorter rest without it does not end
a beam (NotePad's `beam` elements span such rests; 2 begin/continue/end stay on the notes). The beam
neither starts nor ends on a rest and the rest itself carries none; secondary beams stop at it.
Consecutive grace notes form their own beam and are passed over by the main one.

## 2026-12-30 — DECIDED: a grace slash is the file's option or the entry's bit

Document option `44` +8 bit 0 slashes every flagged grace note: of NotePad's exports with unbeamed
grace notes, 114 of 114 files with the bit have slashes, and of 62 without it the 16 that have them
are exactly those whose entries carry extended flag 0x0100. A beamed grace note has none. A grace
note takes no time and no longer gets a `<time-modification>` of 1:0.

## 2026-12-30 — DECIDED: note signs take their name from the `IX` character, their side from flags and `IM` y

- The character (low byte of `IX` +0) names the sign; a shape instead of a character (play flags
  0x02/0x04) names nothing; a letter of a text font names nothing (digits excepted: fingerings).
  Glyph 77 (`mordent`) was seen on no note and is read by its place in the music-font layout.
- Sides: `IX` +10 bits 0-2. Sides 0 and 1 follow UPSTEMBIT even where the stem is not frozen, and a
  negative `IM` y (+6) puts the sign across the note (a fermata already above stays there).
  Against NotePad (2,400 files): 99 % for sides 2/3, about 92 % for side 0, 84 % for side 1. Writing nothing would leave MuseScore to put a fermata above
  that the file has below; the y sign alone raised side 1 from 63 %.
- A fermata drawn below is `inverted`; fermatas drawn by expressions (DT text `U`) are expressions.

## 2026-12-30 — DECIDED: `<stem>` only for double and frozen stems

Frozen stems agree with NotePad on 99.8 % (one layer; 93 % with more, where pairing of layers is
unsure), double on 244 of 244. Unfrozen: 91 % / 75 %, so MuseScore chooses them. Split stems
(`double` on 212 of 271) and whole notes get none.

## 2026-12-30 — DECIDED: printed accidentals come from the note flag, the sign from the alteration

Note flag 0x01000000 (ACCIBIT) says an accidental is printed, 0x00800000 that it is in parentheses
(spec 5.3). The sign is not stored: it is the written pitch's alteration (-2 `flat-flat` to 2
`double-sharp`). ACCIBIT is Finale's own cached decision, so nothing is recomputed from the key or
the measure; entry flag CHECKACCIS (recompute on load) is ignored, as NotePad shows no effect of it.

## 2026-12-29 — DECIDED: the last systems stay on a page that holds their stored heights (round 13, spill)

**Found** (NotePad exports, 4.x files). NotePad's `system-distance` follows
`-top - bottom(system above) + above + stack - 96`: a system is as tall as its stored margins
(negative), the space above it and the lowest staff's offset. Summed at page x system reduction x
staff height against the margins of the page being filled (its own `PS`), this places most page
breaks better than `stack + max(top, bottom above)`, but not all: used everywhere it still made
files fall (simulated: 120 up, 17 down; with the later pages' margins for every page, measured:
sysbreaks 125 up, 34 down). So it only decides the spill: where the old count leaves systems over
and their heights all fit, the page takes them all.

**Left open.** (a) The wider use of the height: `Kornett`, piece 1132, piece 2167 break
where the sum still fits (0.86-0.91 of the page, 0.95-0.99 with the next system). (b) 3.x files:
the same height made 46 fall in `sysbreaks` against 2 rising, so it is not used. (c) `PS` of page 2
names a first system that NotePad keeps on page 1 (3.x piece 1646, piece 4511); no flag word
separates them from honoured names.

## 2026-12-28 — DECIDED: a definition's text is the one its text block names; round-12 fixes

1. **`DT` +0 is a `TX` number**, not a pool number plus an offset. `TX` +0 is the `^expression(N)` and the third
   incidence (+24) reads `xp` (`bl` for a `^block(N)`). piece 1230 definition 128 (key 801):
   `TX 801` -> 575 `F`, NotePad's *mf*; pool text 128 is `cresc.`. This explains the "offset that grows" of round 9.
   Older files hold a year-like number at +24 and link the same way. The numbering guesses
   (`_shift_expression_texts`, `_key_expression_texts`, `_better_numbering`) remain for definitions without a
   usable `TX`. All files: words 0.918 -> 0.933 (146 up, 1 down: a `Partitur II` gains a second `Allegretto`).
2. **Transposition word whose two fields disagree** (`4 * alteration != interval` mod 7; file 3865 0x0F02):
   the alteration gives the key, the interval no longer chooses an octave. With alteration 0 the interval stays
   (file 1898 0x0580 fell without it).
3. **A metronome is not repeated on a piano pair's second staff** (words still are): NotePad writes it once in
   11 of 11 such measures; 3 files where NotePad has two marks (other assignment flags) had matched by count.
4. **Left as they are.** `Solo`/`Tutti` of piece 164 are page text blocks and measure texts with
   the same word; NotePad writes the measure text only, and no byte of the block says so. The `,` and `-` blocks
   of piece 3815: NotePad does write a lone `.` elsewhere, so punctuation is no rule.
   Clefs under 0.9: every file but file 7355 differs only in which part or staff number carries the clef
   (grand-staff grouping, staff order), not in any clef; no change.

## 2026-12-28 — DECIDED: dropped page text is written as words; stored system room has a sign (round 11, credits)

- The page text we dropped as "words over the music" is now written as a `<words>` direction of the
  top part (first system of its page beginning below the block), which is what NotePad does with it.
- `SS` `top`/`bottom` are stored negative for room. 14 piece 6866 part files (and piece 6877)
  store +91/+113: NotePad exports `system-distance -92`, the systems climb the page, and every
  block set from the top is words, the title above the first system too. Rule: when
  `bottom(1) + top(2)` (as stored) exceeds the staves' height, page 1's top-set blocks are words.
  The layout export still writes the absolute values (pagination, not this round's area).
- **Looked at, not changed.** NotePad's own `top-system-distance` separates words (block top below
  the first staff line) from credits far better than our `top + above` + 400 EVPU rule, but we do
  not reproduce that staff line (first staff's offset) exactly, so the threshold stays.
- Result on 7,395 files: words 0.900 -> 0.918 (178 up, 2 down), credits 0.983 -> 0.984 (13 up, 0
  down). Down: piece 164 (`Solo`, `Tutti` also exist as measure text; NotePad
  writes them once), piece 3815 (blocks `,` and `-`). Four files with no
  NotePad words now have one (`rit.`, piece 7351, `note`, `(= Komma)`): NotePad writes those blocks as
  credits, so the old drop rule was wrong for them before; open.

## 2026-12-28 — DECIDED: systems Finale flows itself; page-number credits typed (round 10, pages)

**Found** (NotePad exports of 7,388 files with a page).
- NotePad writes `<credit-type>page number</credit-type>` on every credit of a block with the page
  insert (page 1 too); we wrote no credit type. Now typed when the text has the insert. Cosmetic: the
  comparison does not measure it.
- Fewer pages than NotePad (120 files) mostly means fewer systems. One clean class: a file with no
  system specs, or whose only stored system is the first (no end, no stretch; the other specs all
  zero: piece 5373, 25 specs, 39 systems). Finale fills each line with the stored measure widths.
  `auto_flow`: room = the system's text area, the first system starting at 320 EVPU (clef, key,
  staff names), later ones at 140; exact systems on 41 of 53 such files (fitted on them).
- In such a file the page fit uses the 3.x stack whatever the staff count, and a system taller than
  the page takes a page of its own (14 of 14 `optimize staves` scores). Page starts exact on 46 of 53.
  Other 3.x files with two or more staves stay without breaks, as before (not separable).
- `staffHeight` outside 60..200 EVPU is read as 96 (piece 1716, 2 files: 2, which
  exported a scaling of 0.14 mm and a page 82,000 tenths high).

**Open, not done.** (a) About 70 files where we write more pages than NotePad: mostly the last
system alone on a new page where the fit overflows by up to 30 %; no rule found that does not also
remove true breaks. (b) Scaling 0.0 (41 files): 3.x pages with a percent NotePad does not apply (10
of 652 3.x files with a reduced page), and percents NotePad writes that no record holds. (c) Margins:
piece 1634's negative left/top and the 33 odd-page margins stay (a negative margin is of no use in
MuseScore).

## 2026-12-26 — DECIDED: page text between the systems is words; text blocks in a Russian-charset font are cp1251 (round 9, credits)

**Baseline** (e794cc5, 7,279 files with credits): mean 0.980, 347 files under 0.9. Causes of those 347, by
the texts left over after the folds (`work/credits9/*.py`):
- **Page numbers on pages 2+ (about 88 files)**: ours has fewer pages than NotePad (84 of 88; piece 5373 1 against 9).
  Pagination, not text: layout9's area. Not touched.
- **Blocks NotePad writes as words of a measure, we as credits (about 120 files)**: piece 42 (16 verse lines
  set between the systems), the 14 piece 6866 part files (title, arranger, part name), `Allegretto`,
  `a2`, `Solo`, part names. Rule below for the part the bytes explain.
- **Text NotePad garbles that the tool's folds cannot undo (about 30 files)**: the keyboard-layout reading of a
  Latin+Cyrillic line (`arr.: f gthtgbcxbr`, 12 files), `i` for `і` (8), U+F0xx symbol-font Cyrillic with cut
  text. Our text is the right one; not changed.
- **Charset of the font (about 12 files)**: see below.
- **Not explained**: `fьr` for `für` in 6 files with the same charset-1 font as 144 files that keep `für`
  (checked: no header byte, no FN charset differs); 14 piece 6866 files (page reduced to 70 %, NotePad
  `system-distance -92`: every block is words); piece 3419 (`Allegretto` above the system, words).
- **Lyrics (54 files under 0.9)**: 30 files with symbol-font Cyrillic verses, where NotePad writes a whole line as
  one lyric and we one per syllable (ours is the musical one; kept), 9 with `ю ё э` (tool fold drops those
  letters), 7 with our zero-width-space lyric that ends an extension line (decided in round 7; kept),
  piece 6181 (NotePad writes two lyrics per note; one file; open).

**Changed.**
1. *A long block of page 1 between the first system and the foot of the last one is words*, as a short one
   from 400 EVPU down always was. The foot is estimated from the systems the file fixes (first system's top,
   `bottom` of each further one, one staff per part) and only used when it ends inside the text area.
   A short block between the first system and 400 EVPU stays a credit: dropping it made 21 files fall and
   5 rise (`Satz: E.M.`, `Ganze Pause`, `Arr.: E.M.`, but part names `Flöte` are words).
2. *Text block fonts*: `^font(name,N)`, N's low byte is the Windows charset; 0xCC runs are read as cp1251
   (`Ïñ. 134` -> `Пс. 134`, mixed blocks too). Of 7,397 files 661 have such a font; the heuristic had
   left 8 files in Latin-1 mojibake. Blocks only (lyrics of those files already agree: 0.998).
Results: see the round 9 report in `work/credits9`. Format notes: `docs/formats/page-text.md`.

## 2026-12-26 — DECIDED: the exported page margins are the document's default page (row 16), not a page spec (round 8)

**Found** (NotePad exports of 7,387 files with a page; our `<page-margins>` matched in 5,009 before):
list 65534's row `16` -- `[-top, left, bottom, -right]`, the same row `_default_page_spec` reads for a
file with no `PS` -- equals NotePad's margins (left, right, top, bottom, to a tenth) in 6,669 of 6,671
2000-2006 files and all 716 3.x files, whatever the page specs say (a page spec's margins differ from it in about a third of the files:
left 227 against a stored 143, a stored bottom of 0, a top above half an inch). The earlier rules (second
page, `shown_top`, 3.x `PO`) stay only for a file with no row 16.
`PS` page margins stay as read for the
page fit and page text; only the export changed.
- **Mirrored pages**: word 4 of row `02` (same list) is 1 in exactly the 472 files where NotePad
  writes `even` and `odd`. `even` is row 16; `odd` is page 1's own spec in 430 of 469 (not explained
  in 33; not pursued).
- **Negative margins**: the sign is kept in row 16 (piece 2901: `[-288, 144, -288, -144]`, NotePad writes
  top 120, bottom -120); the bottom is negative when the file stores it so (343 files; the page text set
  from the bottom already uses it). A negative margin is not usable in MuseScore: we write the absolute
  value (`PageGeometry.default_bottom_sign` records the sign).
- Row `02` is not the margins (its top differs); piece 1634 stores left and top positive in row 16 and
  NotePad writes them negative: written positive.

## 2026-12-19 — DECIDED: later layers of a 3.x file by alignment, not by gated cursors (round 6)

**Context.** Round 5 read the frames no hold names (the later layers) with a cursor over them and
three gates fitted to a handful of files: short-frame lookahead only when the plain cursor placed
under 0.7 of the frames and they were at least 0.9 of the holds and it added a fifth; a made-order
cursor taken only when it placed more; copies at a fixed distance only when mirrored. The gates
kept piece 6697, piece 7301, piece 5515 at baseline and let
piece 5589 stay at pitch 0.59 although a mirrored reading was known to give 0.71.

**Found.** No file feature told the gates apart: the frame counts, the shares of short frames, the
spread of shift distances, whether the frame numbers follow word 3 (0.92 to 1.00 in all of them) and
whether the mirrored copies cover every frame were tried and read the same for piece 6681
 (copies right, cursor right) and piece 5589 (copies better). What does tell a
reading right is how well its frames fit their holds. Checked against NotePad's export by
matching each hold's second-layer melodic intervals with the frames (piece 5409,
piece 6697, piece 5500): the later layers come in the order of the holds' *first
frames* (staff 2's holds m. 10-17 have first frames below staff 1's, and their second layers
37-44 lie below staff 1's 45-52; the made order and the staff order say the opposite), and
a staff with no later layer in some measures (rests, deleted frames) simply has fewer holds
than frames.

**Decided.** `_later_layers_in_order` aligns, in each of four orders of the holds (measure, creation
per staff, word 3 over all staves, first frame; `_align_layers`), the holds with the free frames:
monotone, holds and frames skipped on either side, scored per pair by `_layer_fit` (8 a frame as long
as the hold's first frame, 4 one at least half as long, +1 for the same rhythm, the entries' lengths
and note counts). The copies at a fixed distance (`_layers_by_shift`) are a fifth reading. The
reading with the best summed fit wins, a tie keeping the earlier one. The two cursors, `look`
and `_mirrored` are gone. Kept, as a threshold fitted to two files and said so in the code: with
fewer free frames than 0.9 of the holds the old plain cursor (`_later_layers_plain`) stays
(one song: 79 frames, 90 holds, pitch 0.79 -> 0.74 with the alignment; one piano file: 142 frames,
163 holds, notes 0.94 -> 0.69, pitch 0.97 -> 0.71).

**Results** (bundle of the final commit, full sets, against `r6_base`; pitch and exact fall in
no file in any set). small: piece 5373 pitch 0.92 -> 1.00, exact 0.91 -> 0.99 (the two layer-3
frames of staff 2 m. 68 now follow from the lengths). r2, pitch / exact: piece 5589
0.59 -> 0.80 / 0.68 -> 0.81, piece 5500 0.67 -> 0.90 / 0.59 -> 0.85, piece 5535 0.24 -> 0.98,
piece 5410 0.71 -> 0.94, piece 5501 0.87 -> 1.00, piece 5515 0.83 -> 0.97, piece 5409
 0.82 -> 0.92, piece 7301 0.81 -> 0.91, piece 2705 0.73 -> 0.88, piece 6488 0.84 -> 0.99,
piece 6587 0.94 -> 1.00, piece 6720 0.86 -> 0.92; pitch r2 0.932 -> 0.968,
exact 0.917 -> 0.952. big: file 6954 (piece 6681) exact 0.99 -> 1.00, nothing else moves.
Small-set hashes: 133 of 140 convert as before; only file 5373 changes.
piece 5500 staff 2 m. 1 takes frame 118 (1024 EDU like its pickup first frame 75, an octave below it
in NotePad's export), not 115 or 117, which are 3072 long.

**Falling files.** piece 6720 notes 0.98 -> 0.88 (464 notes against NotePad's 408,
417 before; pitch and exact rise 0.06): 81 frames for 81 holds are all placed, NotePad's export shows
fewer of them; not found why. piece 6488 notes 1.00 -> 0.98 (80 of 82 notes; pitch 0.84 -> 0.99),
piece 5500 967 -> 959 of 966 and piece 5373 1093 -> 1092 of 1095 are one to eight notes, against large
gains in pitch. piece 7 pclass 0.944 -> 0.934 (pitch unchanged, exact up);
lyrics piece 2705 1.00 -> 0.97 and piece 7301 0.97 -> 0.95 (the syllables follow the notes
that are now placed: pitch +0.15 / +0.10).

**Not fixed.** piece 6467, piece 6466: the frames come two per hold (layers 2 and 3 side by side, 4096
and 3072 EDU), one frame per hold is read. one song: the staves whose first layer is a rest take
frames they do not own (3 staves, blocks at distance 15). Files with far fewer free frames
than holds hold exactly the missing notes in them (piece 2988 83 frames carrying 395 of the 395
missing notes, piece 6474 35 of 35, one file 79 of 79) but taking
them by alignment with the gate off lost pitch in 8 files (piece 3205 0.95 -> 0.69,
piece 2175 0.99 -> 0.44, piece 107, piece 2501, piece 4698, `Partitur - 008 Klavier`, piece 2691,
`Klavier`), so the 0.85 gate in `usable` stays.

---

## 2026-12-19 — DECIDED: part groups and part names against NotePad 2012 (NG records kept by rule, group names, `IN`/`in` names, staves by offset)

Evidence: 601 NotePad exports (133 + 68 + 400 files that convert; part counts equal in all of them, so
no brace pair is merged where NotePad keeps two parts or the reverse -- piece 4956
10 = 10). Agreement counted as a multiset of (first part, last part, symbol) per file.

- **`NG` records (row eras with `NG`; 183 files).** NotePad writes most records, not one per span.
  Of the records that draw a symbol, a multi-staff one is written in 206 of 210 cases (line 1, bracket
  2 and 6, brace 3, **square 8** -- 15 of 15 placeable ones). A one-staff record is written only when it
  is a bracket or line and the word at +18 is 1 (34 of 36, duplicates collapsed; 0 of 78 with the word 0,
  0 of 60 of any other kind). A record with no symbol is a barline-only group, written when flag bit
  0x0400 is set (46 of 49 multi-staff, 0 of 34 one-staff) and not otherwise (0 of 39); the 15 misses
  are a "hide name + barline" record next to a "hide name" record on the same staves (the template pair
  of records 6 and 8 over the choir). Groups: 108 of 176 -> 176 of 176 (small), 173 -> 243 of 249 (big),
  59 of 59 (r2, unchanged); symbol 107 -> 149 of 149 matched spans (small), 172 -> 233 (big).
  Open: piece 3058 (NotePad drops the two groups over the unnamed staves 1-2), piece 1419,
  piece 2427, piece 3419, `Partitur_2` (single-staff leftovers) -- 5 files.
- **Group names.** Names sit in the same record (`fullID` +4, `abbrvID` +22, text blocks); flag bit
  0x8000 hides them: 7 of 7 groups with a block and the bit are written without a name, all
  others (Chor, Vokal, Klavier, Violine over a square group, "4/4" on a line group) with. Before: 7 of 11
  names right and 6 false ones (`Chor`, `Piano`); now 11 of 11. The 363 files without `NG` records (the
  `GS` groups included) have no group name in NotePad's export at all, so no other record is needed.
- **Part order.** `Iu(0)` slots carry a vertical offset (int32 at +8, 0 at the top). The list is not
  in that order in 7 of 601 files and NotePad's parts follow the offsets in all 7 (piece 223: 7, 5, 6, 1
  ...; piece 1417 (2): 3, 5, 4, 1; four two-staff part files). The reversed groups
  of those four files (start after end in the list) were dropped; they now fall in order.
- **Part names.** `IN(staff)` (12 bytes) is the full name and `in(staff)` the abbreviation in a
  2001-2005 file whose `IS` names no text block (`S/A`, `T/B`, `Klavier`, 213 parts); the text-block names
  are read as before. An unnamed staff takes the name (and abbreviation) of the one-staff group around
  it unless the group's name is hidden (piece 3690: "Chor"; 3 of 3). A piano brace written as
  one part is named after its group where the group has a name (4 of 4). `^flat()` and the Maestro flat
  are "b" (`Trumpet in Bb`; 219 of 219 flat names agree), a line break is one space with every other
  space kept, and the broken text goes to `<part-name-display>`. Trailing `^lyrics` is dropped.
  Part names equal NotePad's: 402 -> 512 of 554 (small), 2 -> 67 of 112 (r2), 695 -> 830 of 962 (big),
  of which 42 / 45 / 130 left are NotePad's "MusicXML Part" for an unnamed staff (we write an empty
  name, which is what hides the label in MuseScore). Abbreviations written: 128 -> 553 of 554 equal,
  108 -> 112, 259 -> 959 (the empty ones agree trivially; the reference has 426 / 4 / 703).
- **`print-object="no"`.** `IS+23` bit 0 is "name not printed": 197 of 197 named staves with it and 0 of
  899 without carry `print-object="no"` in NotePad's `<part-name>`. We write the attribute (and on an
  unnamed staff's empty name); MuseScore ignores it, so a hidden name still shows there.
- **First-measure width.** A system's first measure leaves room for the widest key signature of any staff
  (piece 223: top staff no key, trumpets two sharps, NotePad 330 tenths). Widths agree in 19 more files
  (small) and 17 more (big). One file falls: piece 5872 (0.79 -> 0.62): its other staves
  have two flats and NotePad does not widen for them; why is not known.
- **Not done.** The part abbreviation of a merged piano in `Partitur_2` (NotePad "Klv.", we "Klavier"); NotePad's placeholder
  text "MusicXML Part" is deliberately not copied.

---

## 2026-12-19 — OPEN: the five NotePad group leftovers, big-endian files, piece 5872 (round 7, evidence only, no code change)

- **Big-endian files:** none to check. All 7,397 `.mus` files on the share read as little-endian (`read_mus_pools`),
  so none of the 601 NotePad exports is big-endian; `_rows_groups` returning `[]` for big-endian files loses nothing here.
- **piece 3058:** the same records in piece 3057 (flags 0x8440 on the two groups over staves
  1-2 and 1-4) are all written by NotePad; in the full score they carry 0x0440 (name not hidden) and NotePad writes neither.
  The staves' name text blocks (34, 35) are missing from the full score (staff 1's exists in 003G). Of the 4 files with a
  missing staff name block, `002G Piano` (hidden-name bit set) writes its group. No rule that spares the other 600 files
  was found: 57 groups over two unnamed staves are written as we write them.
- **piece 1419:** staff list 2, 13, 1, ...; the records over staves 1-2 and 2-1 (numbers) sit
  at list positions 2 and 0, with staff 13 between. NotePad writes one-staff groups at the start staff of each (bracket at
  part 0, barline-only at part 2); we write one bracket over parts 0-2. Seen once, so not coded.
- **piece 2427:** a bracket over staves 1-2 (flags 0x9440) is written over staff 1 only, and the one-staff record of staff 2
  ("T. B.") is written as a barline-only group with its abbreviation; seen once.
- **piece 3419:** NotePad writes the bracket over staves 5-6 twice; only the list-1 copy of that record has the
  word at +18 set (list 0's does not). `Partitur_2`: NotePad writes a barline-only group over the merged piano part and
  takes "Klv." from the piano group copies of lists 1-7 (list 0's group says "Klavier" in both names); identical
  piano records elsewhere (piece 5333, `Partitur - 008 Klavier`) get neither.
- **piece 5872:** measured on the three sets, NotePad's system-start width implies 0 accidentals in this file
  and in piece 3632 (129 measures) although the staves show two flats / one sharp; in 450 of 493 files with a key the
  widest-key rule fits. Cause not found (not IS flags, not the transposition of staff 1).

---
## 2026-12-18 — DECIDED: a 2001-2005 file without `NG` records keeps its staff groups in the instrument list

Evidence: every little-endian 2001-2005 `.mus` in the corpus (571) paired with the 577 NotePad exports' `<part-group>` elements.

- **Where.** 91 files have no `NG` detail at all; in each of them the second word of an `IU(0)` slot
  (`^IU(0) staff  group  0 0  offset`, 12 bytes) is a group number (0 = none), and the `others` record
  `GS(number)` carries the bracket type in its first word (1 thick line, 2 bracket, 3 piano brace, 6
  section bracket) and the bracket offset (-20) in its second. No file has both a non-zero slot word and
  an `NG`. A group is a run of neighbouring slots with the same number; a number with no `GS` draws
  nothing (piece 2501: group 10, its slot is the unbracketed accordion). Types agree with NotePad's symbols
  (piece 2501: 2 -> bracket, 1 -> line, 3 -> merged piano), and one-slot groups are written by NotePad too
  (bracket around a single part: 24 of 24).
- **Barline.** No field was found for "barlines join the group". Against NotePad `<group-barline>`: yes for
  every group except a plain bracket over exactly two staves (26 of 27 of those say no; 61 of 61 others
  say yes), so the rule is that, until the field turns up.
- **Pianos.** The five files piece 3850, piece 4226, `ade`, piece 3205, piece 2501 have a piano brace (type 3) over
  two unnamed staves, so the existing `one_part` rule merges them as NotePad does.
- **Symbol 1.** `groups.BRACKET_SYMBOLS` maps bracket id 1 to `line`, as NotePad writes it for these groups.
- **Not covered.** Group names (no text block is reachable from `GS`); big-endian files (not checked).

---
## 2026-12-17 — DECIDED: a two-staff piano brace whose second staff is unnamed is one part with two staves

Evidence: 577 NotePad exports (140 + 68 + 400 big) paired with the groups our reader finds.

- **Rule.** `staffGroup` bracket id 3 (piano brace, always two staves) becomes one `<part>` with
  `<staves>2</staves>` when the **second staff has no name** (no full or abbreviated name in
  `staffSpec`); when both staves are named it stays two parts under a brace. 63 brace pairs in
  the sets: 55 are merged by NotePad, all with an unnamed second staff (the first is named
  "Klavier"/"Piano" or unnamed, the group's own name usually "Klavier"/"Piano"); the 8 that are
  not are all both-named pairs: "Sopran/Alt" + "Tenor/Baß" (6), piece 2727 + "Kontrabass" or
  "Violine I" (2). Brace alone, a group name or the same instrument are not the criterion (the
  SA/TB braces carry no group name, as do some merged ones). Part name: the first staff's, else
  the group's name, else none (a "Staff N" placeholder prints nothing).
- **IR.** Parts stay one per staff (what Finale has); `PartGroup.one_part` marks the pair.
  The exporter merges the two neighbouring parts (same measure count and transposition, else it
  keeps the brace and two parts): `<staves>` and numbered `<clef>`s in the first measure's
  attributes, `<staff>` on notes, directions and harmony, a `<backup>` of the upper staff's last
  voice between the staves, lower voices numbered +4, lower slurs from 9 and lower wedges +8 so
  no number is shared. Bar-level marks (repeats, barlines, text jumps, tempo, layout) come from
  the upper staff; the lower staff's key or time is written numbered only if it differs.
  `to_musicxml(..., grand_staff=False)` keeps every staff a part. Single-staff output is unchanged.
- **Not covered.** The five 2001-2005 files whose NotePad part has two staves (piece 3850, piece 4226,
  `ade`, piece 3205, piece 2501) kept no `NG` records, so they stayed split until 2026-12-18 (see the entry above). Whether NotePad also merges a pair with the second staff named but the first not is
  not in the sample.

---
## 2026-12-17 — DECIDED: a score expression's flag word names a staff list (`DC`), and a text repeat may sit on the top part only

Evidence: NotePad 2012 exports (140 + 68 + 400 files); words and dynamics are scored as a multiset per file.

- **`DY` flag word.** Its low byte was read as a staff number. It is one only when bit 0x10 of the
  high byte is set (`0x1404` = staff 4; own-staff match in 70 + 46 + 22 of the cases that decide
  it). Otherwise it is the number of a **staff list**, record `DC` (cmper = list number, up to six
  or twelve `uint16` staff numbers, zero-filled; a first word of `0xFFFF` is "all staves", a
  later one ends the list). file 3576: `DC` 1 = (4, 5),
  `DC` 2 = (1, 2, 3), `DC` 3 = (7, 8, 9, 10), and NotePad puts the marks "of staff 1" on the two
  mandolins (parts 4, 5), those of "staff 2" on flute and oboe, those of "staff 3" on the four
  strings: the dynamics were attached to the wrong parts (831 missing dynamics in the big set,
  `f` 252, `mf` 216, `p` 176). With the list read, the list-reading prediction equals the exported
  part set in 244 marks against 121 with the other bits (`mus_document._staff_list_targets`).
  Without a `DC` the low byte stays a staff number, 0 stays "every staff".
- **All-staves list (`DC` first word `0xFFFF`) with a nonzero low byte** is printed once, on the top
  part: file 1002 (`Andante`, `rit.`, `Tempo 1`, `Fine` once in part 1 -- this is the file
  that lost its words when the parts started to follow the staff list: the marks sit on staff 1,
  which is no longer a part, and the old rule only lifted them off a silent top staff), file 4375,
  file 118. 22 of 31 such marks are in one part (21 of them the first), 9 in every part
  (file 4218: not explained; bit 0x04 of the flag high byte, set on every mark
  of piece 1002, always means once, 43 of 44). Low byte 0 stays on every staff.
- **Text repeats (`RU`).** Flag word at +10: `0x0000` or high byte bit 0x04 with a zero low byte
  puts the `D.S.`/`Fine` on the top part only (file 2860 1 of 5 parts, file 34
   1 of 2); every other value (`0x0001`, `0x0011`, `0x3c40`, `0x3000`) shows it on every part.
  Only eight multi-part files have such a repeat: thin, flagged.
- **Not explained.** file 7014: NotePad puts the `Vorspiel`/`Vers`/`Coda` marks (low
  byte 0, no `DC` record) on 8 of 12 parts, the staves 11, 3, 6, 10 excluded; no staff byte
  separates them (checked `IS`, `PL`, `RS`). piece 748 `D.C.` has no `RU` here.
  Single non-letter glyphs in text fonts (`u`, `þ`, `9`, `ã`: 54 + 25 + ... extra words in the
  big set) are still written as words.
## 2026-12-18 — DECIDED: layout round 5 (credits: 3.x page text, header File Info, page runs; last system's reduction)

Evidence: NotePad 2012 exports, 140 + 68 + 400 files; credits 0.49 / 0.09 / 0.49 before.

- **3.x page text** was not read at all (19 of 133 files had no `<credit>`). `HS` n holds 12-byte
  slots (x, y words; font byte; point size; four zero bytes; flag byte; second flag byte) and `HT` n
  the words, 48 bytes a block, NUL-padded, `#` for the page number. `HS` 1 is page 1; `HS` 0
  is the other pages, its second flag 0x40 meaning "not on the first page" (0x00: every page,
  `Seite 1`). Flag bit 0x80 is set from the top margin, else from the bottom; the low bits 0/1/2 are
  left/right/centre. Placement (217 blocks of 105 exports, all within a tenth): x counts from the
  `PO` left, centre or right margin (the *`PO`* ones, not the exported half inch), y *down* from `PO`
  top and gives the **baseline**; NotePad's `default-y` is that plus 0.91 em of the (reduced) font size
  (0.86 from the bottom: 0.89-0.93 over 198 blocks). Cyrillic fonts go through `remap_cyrillic_fonts`.
- **File Info from the header** (rows-era files, 3.5 and 2006): title is 64 bytes at 0xD8, composer 32
  bytes at 0x118. A header title is present exactly when NotePad writes `<movement-title>` (143 of 143
  files, none otherwise) and a composer exactly when it writes `<creator type="composer">` (60 of 60),
  with the words as stored (`Arr.: E.Probe`). A header composer replaces the creators read off labelled
  page lines (NotePad writes one composer, label included). Inserts in page blocks (`^title()`, `^composer()`
  and the numeric `^™` (0x99) and `^Š` (0x8A)) are filled from it; `^Š` is read off the layout (a right-aligned 12-point
  block), `^‹` (0x8B, a centred 10-point block) is not understood and left empty.
- **Titles NotePad would not write.** A title read off page 1 (no File Info) used to be written as
  `<work-title>` as well as shown; NotePad writes none then, and the words are on the page. It is now
  left out when a credit shows the same words (`Score.title_derived`). It had hidden missing running
  heads (a duplicated title matched them); big set credits 0.49 -> 0.79 with 16 files down, mostly
  from other causes below.
- **Page runs.** A `pT` block has first and last page (0 or 0xFFFF: the last) and any `pT` number can hold one:
  page 2 only (`Vers 3`), pages 1 to 2 (a title shown again), pages 1 to the end (a page number, `Seite 1`).
  Flag bits 0/1 say odd/even pages only (file 6954: a page number set left (flags 2, from page 1) and right
  (0x15, from page 2): NotePad writes page 2's number once, at the left). Not seen with both bits.
- **Words over the music are not exported** (`Solo`, `tutti`, `Fine`, `cresc.`, `Chor`: 13 of 13 blocks set
  from the top deeper than 497 EVPU of paper, none of the 100 above 277), except in the last fifth of the
  text area (copyrights, footnotes: 2866 and 2946 EVPU, kept). The 400 and 0.8 are read off 113 blocks and are
  thin; the rule that would explain them (the first staff's top) was not found.
- **Bottom text of a file whose bottom margin is stored negative** (piece 3125: bottom -288; page numbers
  y 364 exported 32 tenths = 76 EVPU above the paper) counts from -288 on, not +288.
- **Staff scale takes the reduction of the last system whose start the file fixes** as well as the last page's
  (file 4465: systems at 85, the last at 100, exported at 100; file 7189:
  85 ... 85, then a trailing record with no first measure at 100, exported at 85). First system 572
  of 575 files, last placed one 573 (file 3367: 90 ... 90 and a trailing 100, exported at the page's 85
  alone, and file 3632 fit neither; the last record of any kind would break piece 7189).
- **Deep top-anchored blocks are dropped only when short and below the first system** (fix after the
  first round-5 build wrote no credits for file 5973, file 82,
  file 2334). The first rule dropped every block deeper than 400 EVPU; the
  NotePad exports of those files keep titles and credits at 1165-2100 (the system is pushed below
  them: `top-system-distance` 661 tenths). Over the 27 short blocks (at most 11 letters and two
  words) from 461 EVPU down, 21 are not exported (`Solo`, `tutti`, `Fine`, `cresc.`, `Anna Br.`),
  6 are (`Baßschlüssel`, five `Dis1 1/8`-style note labels). The rule now drops short blocks that lie
  deeper than 400 EVPU *and* below page 1's first system, except note-name labels. The six big-set
  falls: four restored; file 2243 (NotePad leaves out a Cyrillic line we decode correctly) and
  piece 6912 (we add `Seite 2` set 2985 EVPU down, below
  the text area; NotePad omits it, while file 2988 at 2912 of 2792 is kept: not resolved) stay.
- **Not explained, not done.** file 3632 (pages 65, 82 percent, exported 100). The top margin of 30
  files (stored 340, 227, 204 exported as stored; 113 stored exported 171 = the right margin; 408 -> 145): not a function of
  the stored margins alone, the five named last round are among them. Off-by-one system ends: the fill
  rule picks the true end for 274 of 278 systems whose end the file leaves open (a greedy "fill to 1.0" 271,
  nearest to 0.95 268); piece 5205 and piece 3066 store ends that NotePad does not
  keep (stored 11, exported 12), piece 1864 and piece 5307 are the rule's own misses. one score
  (r2, new-page only) not looked at. First measures per system in piece 1417 32 tenths too wide:
  the other measures are not simply stored widths plus one amount there (m6, m7 are 30 and 49 tenths wider in
  NotePad), so the clef/key lead is not the whole story. piece 1939, piece 4064 not done.
- **Layout off**: `to_musicxml(layout=False)` is byte-identical for 40 files except `<work>` and
  `<identification>`, which now carry the header's title and composer (the same reader change, not layout).

## 2026-12-18 — DECIDED: layout round 4 (last page's reduction, exported top margin, 3.x `PO`, justified unstretched systems)

Evidence: NotePad 2012 exports, 140 + 68 + 400 files (the 400 were not used to tune anything).

- **Reduction.** The staff scale is the *last* page's percent, not the first's. All 7 files whose
  pages differ agree (piece 2311 75, 75, 44 -> 3.73 mm; piece 2474, piece 3419,
  `Chor`, ...); no file fits the first page. Unexplained, left alone: file 3367 and
  file 4465 ignore the system percent (90 / 85) that 114 other
  files use; file 3632 shows 1.0 for pages of 65 ... 82.
- **Exported top margin** (`PageGeometry.shown_top`; the stored margins stay as read, the page fit
  uses them): a top above half an inch is exported as half an inch or the right margin if that is
  wider, a top within half an inch as stored, and a file whose bottom is stored negative keeps its
  top. 444 of 473 files (stored top alone: 342). NotePad also writes a negative bottom margin for
  those files; not copied (a negative margin is not one). Not explained: identical stored margins
  export 213 left in one file and 144 in another (file 6866 / file 7262), 22 files.
- **3.x `PO`** holds top, left, bottom, right margins (words 0-3). The staves are laid out
  between them (`PageGeometry.line`, which the line width uses), but NotePad exports them only
  when the right margin is 68 (5 files, 0 of 7 others) and half an inch otherwise. piece 3243
   (91 all round) exports 144.
- **Widths of a system with no stretch** (every 3.x file; `horzPercent` 10000 elsewhere): NotePad
  fills the line by adding the *same* amount to each measure's stored width, not by scaling them
  (file 1436: stored 75, 75, 75, 106 -> 247, 247, 247, 326; the system sums to the text area,
  1066 tenths, with the first measure's 75 for clef and key counted at `_LINE_START`). Widths
  0.713 -> 0.750 / 0.381 -> 0.552 / 0.786 -> 0.815. Only 3.x (stretch absent) justified gave 0.744 / 0.537.
- **Not done.** file 1939, file 4064 (3.5 files with no `PS`/`SS` at all; NotePad lays
  out its own page, one landscape, one portrait, scale 0.82): no page, no breaks. A system whose end
  Finale leaves open is still found by the 0.92 fill rule, which is a measure short on some part
  files (piece 5205).

## 2026-12-17 — DECIDED: the score's instrument list decides the parts; 8-below clefs; no grand-staff merge yet

Evidence: NotePad 2012 exports (140 + 68 files).

- **Parts.** A 2001-2005 file keeps the score's instrument list as `Iu` list 0 (24-byte slots,
  staff in word 0); only the 12-byte `IU` was read, so those files fell back to every staff with
  music. `_ordered_staves` now takes the list when there is one: a listed staff is a part even
  with no music (file 2691 "Viol II"), an unlisted one with music is not (file 6954: staves
  5-10 are in no list 0, NotePad writes 3 parts, we wrote 8). Parts mean 0.952 -> 0.973 (14 files up),
  0.963 -> 0.993 on the second set; part order now follows NotePad too. The earlier rule "keep a
  staff with music but no slot" is reversed: the reference never exports one.
- **8-below clef** (Maestro character 86, `clef-octave-change` -1): read and exported. *(Superseded 2026-12-26: the
  pitch rule below was wrong on 17 of 18 staves; see the round 10 pitch entry.)* On a
  staff with no transposition and the second clef byte `IS+13` set, written pitch is an octave
  lower and the part gets `<transpose>` octave +1, as NotePad writes file 5467 (pitch 0.52 ->
  1.00). Transposing staves (file 407) and a mandola staff with `IS+13` clear
  (file 5181) keep their stored pitch under the same clef.
  What `IS+13` means is not known: two samples, flagged.
- **file 407 p5/p8, file 678 p5** from the entry above are already right (pitch 1.000).
- **Grand staff** (NotePad writes brace pairs as one part with `<staves>2</staves>`: 15 files,
  file 7262 11 parts -> 1, one file 10 -> 1, piece 3742
  2 -> 1, ...): not done. It needs a staves dimension in the IR and exporter; the pitch
  leftovers of piece 5333, one score, piece 3205, piece 3742,
  piece 2076 are this, not wrong notes (every unmatched part is one NotePad part split in two).
- Exposed, not fixed: a listed staff whose music the reader does not find now shows as an empty
  part (file 6726 staff 2: 3.x frame word is not at the offset read;
  file 2691 Viol II).

## 2026-12-15 — DECIDED: the written octave follows the concert tonic, not the interval alone

`written_octave_correction(interval, concert_key)` now returns `7 * ((tonic + interval) // 7)` for a
downward transposition (`tonic` = concert tonic letter, C=0..B=6), and the whole octaves of the
interval (`-7 * (-interval // 7)`) for an upward one. It replaces `interval + residue`.

Reason: whole parts came out an octave off NotePad 2012's own MusicXML export (+12: Kornett Bb,
-12: Althorn, piece 3832). `harm_lev` 0 is the *concert* tonic in the middle-C octave
(`etfspec.pdf`), so the written tonic lands in octave `(tonic + interval) // 7`; `spell_pitch`
puts the written tonic in the middle-C octave, right only when that quotient is 0. The old rule
ignored the key. Class: transposing staves whose concert tonic carries the written tonic across
a C (B-flat instruments in concert B-flat major, tonic B: 6 + 1 = 7), plus the alto
horn/sax in concert D-flat (1 + 5 = 6: no octave, the old rule added one) and two upward -7 staves.

Evidence (140 NotePad exports, parts compared note for note, needed correction tabulated against
interval and written key; `parts.py`-style script, not in the repo): B-flat trumpet (interval 1) needs
+7 in concert B-flat major and 0 in concert G minor (same written key C, same instrument; the
mode, not the key signature, separates them) and 0 in every concert key whose tonic is not B; tenor
sax (8) 7, or 14 when the tonic is B; alto (5) 7 from concert E-flat, 0 in D-flat; F horn (4) 7 for
tonic F or above; interval -7 needs -7 (piece 3832, piece 4760, both confirmed).

Result on the 133 comparable files: mean pitch 0.886 -> 0.960, pclass 0.935 -> 0.962, exact
0.854 -> 0.931; no file's pitch fell; 21 files rose, among them the three named (0.10, 0.00, 0.07
-> 1.00). Every other per-feature mean is unchanged.

Open, flagged not decided:
- Upward intervals smaller than an octave (Eb clarinet, -2) get no key-dependent wrap: two NotePad
  samples, one of which contradicts a wrap. Revisit with more evidence.
- The 2026-era claim that the xylophone (-7) needs no correction rested on `.musx` ranges; NotePad
  shows `.mus` staves with -7 reading an octave below `harm_lev`. Whether a `.musx` shares this is
  untested here (no NotePad reference for `.musx`).
- Residual octave errors seen in NotePad but outside this rule: a tenor-clef staff (clef character
  86, G with 8vb; file 5467, pitch 0.52) -- NotePad writes E3 with a `<transpose>` octave +1, we
  write E4 and drop the clef; file 407 p5/p8 and file 678 p5 on bass-clef staves. These are
  clef-octave cases, not transposition.

## 2026-08-20 — DECIDED: PDF export goes through svglib, behind an optional extra

`finale-parser convert --format pdf` writes an engraved score as PDF. The route is
`Score` -> MusicXML -> Verovio SVG -> svglib/reportlab -> PDF, and the last step is an optional
install extra: `pip install finale-file-parser[pdf]`. Without it the command exits with a message
naming the extra.

Reason: **Verovio cannot write PDF.** Its toolkit renders SVG, MIDI, PAE and a timemap and nothing
else, so a converter is unavoidable. Writing one here was considered and rejected on evidence: one
page of a corpus score carries 70 `<use>` elements resolving into `<defs>`, `<text>` with a
`font-family`, a `<style>` block and eight `<ellipse>`s, so a faithful converter means implementing
`use` resolution, CSS and font embedding.

The three candidates were measured rather than compared on their documentation, and the measurement
reversed the expected order. CairoSVG needs a native `libcairo`; WeasyPrint is *not* pure Python as
its reputation suggests — it dropped cairo but still needs Pango, HarfBuzz and fontconfig through
cffi. Both fail to import on a stock arm64 macOS with no system packages. svglib + reportlab, the
candidate expected to be weakest on `<use>` and CSS, renders the notation faithfully with no
warnings and no system libraries.

**Licence.** svglib is **LGPL-3.0** and reportlab is BSD. This adds no new *class* of obligation:
the project already depends on Verovio under LGPL-3.0 and documents the boundary the same way in
`THIRD-PARTY-NOTICES.md`. Neither is vendored; both are ordinary imported packages. Making it an
extra keeps the obligation off anyone who never asks for a PDF.

Consequence: `export/pdf.py` sets its own engraving options rather than reusing the report's. The
report crops each page to its content (`adjustPageHeight`), which turns a one-system score into an
8.8 x 3.0 inch strip; print sets a real page size, which also makes every page share one viewBox so
a multi-page score prints at a single scale. Verovio's default footer is suppressed, as the report
already suppresses it.

## 2026-07-22 — DECIDED: cipher parameters taken as facts from MIT-licensed source

The `score.dat` cipher — seed `0x28006D45`, the BSD `rand()` LCG, the
`(upper + upper // 255)` output function, and the 128 KiB keystream reset — was read from
denigma's source (MIT), which credits Deguerre for the discovery. The implementation here is
written independently; the parameters are not.

Reason: the earlier decision was to use published *documentation* as reference and write
implementations independently. That proved insufficient — the transform is documented nowhere in
prose, only in code. An algorithm choice and a seed value are facts rather than creative
expression, and MIT would permit outright porting with attribution in any case.

Consequence: attribution to both denigma and Deguerre is required in `docs/REFERENCES.md` and in
`enigma/crypt.py`. `docs/formats/score-dat.md` records precisely what this project derived from the
corpus and what it did not.

## 2026-07-22 — DECIDED: one provenance type for both formats

`ProvenanceStamp` (renamed from `MusStamp`) carries date, application, and platform for both `.mus`
and `.musx`, plus `modified_by` and `app_version` which only `.musx` fills. `MusxDetail.platform`
was removed — platform now lives on each stamp, matching `.mus`'s rule that both stamps must not be
assumed to agree.

Reason: the formats recorded the same facts and the code modelled them twice, one module apart —
`.musx` discarded its dates entirely and collapsed two platforms into one field. Breaking the
published type was cheap at 0.0.1 and would only get more expensive.

`appRegion` is deliberately not modelled: `US` in all 802 corpus blocks, so it carries no
information yet.

## 2026-07-22 — DECIDED: both `.mus` and `.musx` are in scope

Settled by what shipped: `detect_version` handles both, `.mus` banner parsing and provenance stamps
are done, and `.musx` has a full container reader. Reason: the corpus is 238 `.mus` and 401 `.musx`
— dropping either would abandon a third of real files.

## 2026-07-22 — DECIDED: use community reverse-engineering as reference, not as source

Published community documentation (e.g. the MIT-licensed EnigmaXML documentation) may be read as a
reference for what the format is; implementations are written independently rather than ported.
Reason: keeps provenance simple while not re-deriving what is already public. Licenses of known
sources are recorded in `docs/REFERENCES.md`.

## 2026-07-21 — DECIDED: one module owns archive access

`container/` owns opening, validating, and reading `.musx` archives. `version/musx.py` is a client.
Reason: the two had parallel implementations of the same zip-safety logic, which can drift; a
single owner means one place to harden.

## 2026-07-21 — DECIDED: reject unsafe member names, allow unknown ones

The container reader raises only on genuinely dangerous names (absolute, `..` segments,
backslashes, control characters). A merely *unfamiliar* name is surfaced as data. Reason: rejecting
unrecognised archives would contradict the principle that unknown variants stay inspectable, and
would make a new Finale member name break version detection outright. The fixture generator keeps a
strict allowlist, because we control what gets committed.

## 2026-07-21 — DECIDED: container fixtures carry structure only

Committed `.musx` fixtures harvest member names, order, compression method and declared lengths
from the corpus, and regenerate every payload. Reason: `score.dat` is the musical work and the
corpus also embeds `graphics/*.jpg` which may be licensed artwork. Payload bytes never leave the
gitignored corpus.

## 2026-07-21 — DECIDED: version detection precedes record parsing

Version is detected from headers/metadata before any record parsing, and both formats are covered.
Whether each version needs *distinct record-parsing logic* remains unknown — that question opens
once record parsing begins.

## 2026-07-21 — DECIDED: defusedxml for all XML parsing

`.musx` metadata is attacker-controlled XML, and stdlib `ElementTree` is vulnerable to
entity-expansion and external-entity attacks. All XML parsing uses **`defusedxml`** — the project's
first runtime dependency. Reason: hand-hardening the stdlib parser is easy to get subtly wrong and
easy to regress.

## 2026-07-20 — DECIDED: output data model — internal IR, MusicXML as the first exporter

Parsing produces a project-internal **intermediate representation (IR)**; output formats are
exporters layered on top, with **MusicXML** as the first. Every supported input converges on the
same IR (`.mus` directly; `.musx` via EnigmaXML), so format-specific quirks stay in the readers and
never leak into the exporters. Reason: multiple inputs and a likely-growing set of outputs make a
hub-and-spoke shape cheaper than coupling any reader to any writer.

Consequence: MusicXML's expressive limits must not constrain the IR. If Finale represents something
MusicXML cannot, the IR keeps it and the exporter drops it — the loss happens at the edge, on the
way out, and is documented there.

## 2026-07-20 — DECIDED: scope includes a desktop frontend

Beyond the parser library, the project will ship a **desktop application** providing (a) a hex
viewer that decodes binary entries and displays their structure values, and (b) a rendering of the
corresponding notation. Reason: reverse-engineering an undocumented format is far faster when you
can see bytes and the notation they produce side by side — the viewer is a research instrument, not
just a deliverable.

Consequence: the library must stay independently usable and must not take a GUI dependency. See the
open question on GUI framework and repo layout.

**Update, 2026-08-04:** (a), the hex viewer, shipped — not as part of a desktop application, as an
HTML report instead. See the 2026-08-04 entry below for why, and `docs/ARCHITECTURE.md`'s overview
for the current shape.

**Update, 2026-08-15:** (b), notation rendering, also shipped in that report. Verovio engraves the
shared `Score` in the Music tab; see the 2026-08-15 entry below. No GUI framework, separate package,
or repository split was needed.

## 2026-07-20 — DECIDED: third-party reference documents are vendored into `docs/` under fair use

Four out-of-print reference documents are committed to `docs/` (the ETF specification, the 1996
Enigma Entry Pool document, the Cahill thesis, and the LilyPond ETF notes). All are cited with
author, original URL, and archive URL in `docs/REFERENCES.md`.

Owner's determination: these works are **no longer accessible through their original channels**,
are of value to other researchers, and are reproduced here for **research and scholarship** under
fair use. All works are properly attributed. **The project will comply promptly with any takedown
request** from a rights holder.

Consequence for future sessions: do not remove these files as a "licensing cleanup" — this is a
settled decision, not an oversight. Any *new* vendored document must meet the same bar: out of
print, properly cited with original and archive URLs, and added to `REFERENCES.md` at the same time
as the file.

## 2026-07-20 — DECIDED: toolchain

Python managed with **uv**; **ruff** for lint + format; **mypy --strict** for types; **pytest** for
tests. One toolchain, declared in the project manifest and `CLAUDE.md`, run through `make`. Reason:
a single enforced toolchain removes a class of back-and-forth and keeps every session consistent.

## 2026-07-20 — DECIDED: license posture

**MIT** — confirmed by the owner, matching the `LICENSE` file already in the repo. Reason: a
permissive license suits a format-interoperability library that other tools need to embed freely.

## Open questions

<!-- Add architectural forks here as they arise, each with a recommended default and "owner to
     confirm". Move to a DECIDED entry above once resolved. -->
- **OPEN — does each detected version need distinct record-parsing logic?** Version detection
  itself is DECIDED (see above) and covers both `.mus` and `.musx`. What remains unknown is whether
  the record layouts inside a given version differ enough to require separate parsing paths per
  version, or whether one parser can cover the range. Opens once record parsing begins.
- **OPEN — `.musx` major-version-to-year mapping.** The `major` field (15/16/17/18) has no
  established mapping to Finale's marketing years (2009/2011/2012/2014...), and nothing in the
  corpus bridges the two schemes. See `docs/ARCHITECTURE.md`.

## 2026-07-24 — DECIDED: port zlib's `contrib/blast` for legacy `.mus` payloads

**Context.** `.mus` files from Finale 2001-2005 (139 of the 238 corpus files) store their payload as a
PKWARE DCL ("implode") stream. No Python stdlib module reads this format, and no maintained pure-Python
implementation was found.

**Decision.** Port Mark Adler's `blast.c` (zlib `contrib/blast`) to Python as
`enigma/blast.py`, rather than shelling out to a tool or adding a dependency.

**Licensing.** `contrib/blast` is under the **zlib License**, which permits use and modification
provided the origin is not misrepresented and altered versions are marked as such. The module docstring
states plainly that it is a port of Adler's work, and `docs/REFERENCES.md` records the attribution —
the same treatment already given to denigma/Deguerre for the `score.dat` cipher.

**Why not a dependency.** The format is small and stable (the tables are fixed constants), the port is
~150 lines, and it must enforce this project's own allocation caps on untrusted input, which a
third-party library would not.

**Consequence.** `read_mus_payload()` decodes 238 of 238 corpus files. Correctness rests on the
upstream test vector rather than on our own reimplementation being self-consistent.


## 2026-07-27 — DECIDED: parts follow the instrument list, not the staff number

**Context.** `build_score` ordered parts by staff number. A `.musx` records the score's real staff
layout in `instUsed`, one record per slot, and that order is **not** always ascending: 10 of 401
corpus documents list staves in an order their numbers do not follow. Those scores exported with
their parts down the page in the wrong places — silently, since every part was still present. It
also forced 8 staff groups to be dropped as non-contiguous.

**Decision.** Order parts by `staff_order(document)`. A staff carrying music but holding no slot in
the list keeps a place after the listed ones rather than being dropped.

**Consequence.** 10 documents change part order; 388 do not. All 79 same-content pairs keep identical
part order across containers, because a `.mus` has no instrument-list record and falls back to
numeric order, and no paired document is one of the 10. Staff groups rise from 201 to 209 — every
group previously dropped for non-contiguity now survives.

- **RESOLVED 2026-07-27 — staff 32767 is not a part.** See the entry below.


## 2026-07-27 — DECIDED: staff 32767 is a reserved staff and is not exported

**Context.** Every one of the 401 corpus documents declares a staff numbered 32767 — 0x7FFF, the same
sentinel the format uses for "to the end" in `staffGroup.endMeas`. It has its own `staffSpec`, a
`gfhold` per measure, and real entries, so it is not a phantom of our reading, and it was exported as
a part named "Staff 32767" in every file this project produced.

**Evidence that it is not part of the score.** Each of these was measured over the whole corpus:

- it is **never** in the score's instrument list (0 of 401) — and `instUsed` is precisely the layout
  of the staves a score shows;
- it is **never** named by a staff group (0 of 401);
- its `staffSpec` is a template, not a description of a part: 401 documents hold only **two** distinct
  bodies, all with the same fixed `instUuid`, a one-line `customStaff`, and clefs, key signatures,
  measure numbers, repeats and repeat barlines all hidden;
- 376 of 398 give it a single repeated pitch, always in layer 1, and none carries a lyric;
- its entries are **disjoint** from every real staff in all 401 documents, so it is not an alias or a
  wildcard for one;
- it is the **only** staff in the corpus absent from the instrument list, so excluding it excludes
  nothing else.

**Decision.** `build_score` does not make a part for it. The exclusion is by staff id rather than by
"absent from the instrument list", because a `.mus` has no instrument-list record — excluding it only
where a list exists would drop the staff from `.musx` and keep it in `.mus`, and the two containers
would then disagree on every score. All 93 buildable `.mus` documents carry the same staff.

**What is deliberately not claimed.** What Finale uses it for. A hidden one-line staff of repeated
quarter notes fits a click track, a rhythmic-notation staff, or a chord-symbol carrier, and the
corpus does not decide between them. The decision rests only on it not being part of the score.

**Consequence.** No `Score` loses all its parts. Beams fall 84,620 → 84,593 (27 of them were on this
staff); articulations, lyrics and staff groups are unchanged.

- **RESOLVED 2026-07-27 — parts have gaps where a staff is empty.** Fixed; see the entry below. Was: `build_score` makes a measure only where a staff
  has entries, so a staff silent through a measure gets no `Measure` at all and its part's measure
  list skips a number. The reserved staff was hiding how much of this there is: it covered 1,375
  measures across 162 documents that no real staff occupies — typically measures 1 and 2 of a score
  whose real staves start at 3. Four of those carry a repeat barline that now has no part to be drawn
  on, which is why the repeat sweep counts 107 forward and 119 backward against a pool holding 109
  and 121. The fix is to emit a full-measure rest where a part is silent, which is its own slice.


## 2026-07-27 — DECIDED: every part gets every measure, silent bars included

**Context.** `build_score` made a `Measure` only where a staff had entries, so a part silent through
a bar skipped it and its measure numbering jumped. **6,362 measures were missing across 420 of 731
corpus parts** — 57% of parts. The output stayed well-formed, which is why it went unnoticed: a
reader meeting a gap in the numbering cannot tell a silent bar from a lost one.

**Decision.** A part covers every measure of the score, and a bar it rests through carries one
full-measure rest.

Three pieces make that work:

- **The measure list comes from `measSpec`**, not from where the music is. It runs 1..N with no gaps
  in all 398 buildable corpus documents and nothing sounds outside it. Using the measures that hold
  entries loses every bar in which the whole ensemble rests.
- **The key comes from the measure** (`effective_keys`, promoted to public), not from the staff's
  notes — so a part silent through the opening bars is not reported as being in C major there.
- **Clefs carry forward.** `clefs_by_measure` reads `gfhold`, and a measure a staff rests through has
  no `gfhold` at all; without carrying the last one forward a part loses its clef the moment it falls
  silent and re-announces it on returning. Before the first `gfhold`, the staff's `defaultClef`
  applies.

**Why a measure rest is its own thing.** `Event.is_measure_rest` is not "a rest that happens to last
a whole note": it is written as one symbol centred in the bar and its length follows the time
signature, so a 3/4 measure rest lasts 3/4 and has **no note value at all**. MusicXML spells that
`<rest measure="yes"/>` with a duration and no `<type>` — and asking `_note_type` for the type of a
3/4 event raises, which is the check that the two stay in step.

**Consequence.** All 398 documents now give every part the same contiguous 1..N measure list, with
6,362 measure rests. This also restores the 4 repeat barlines that reached no part after the
reserved-staff exclusion, so the repeat sweep matches the pool exactly again.

Carrying clefs forward cut the `.mus`/`.musx` clef disagreement from 22 measures to **10**, without
touching the clef reading itself: half of those 22 were one container having a `gfhold` where the
other did not, rather than the two disagreeing about a clef.


## 2026-07-28 — RESOLVED: the transposition octave is not missing from a `.mus`

**Context.** The project recorded that a `.mus` cannot supply a transposing staff's octave, and that
2,491 written pitches were therefore an octave wrong. The first half is now proven exhaustively; the
second was the wrong conclusion drawn from it.

**Finding.** The octave is **baked into every note's `harm_lev`**. Finale folds the octaves out of a
transposition into a residue in −4..+2 and folds the same octaves into `harm_lev`; the two are a
matched pair. A `.mus` stores the residue with an unshifted `harm_lev`, a `.musx` the full interval
with a `harm_lev` shifted to match. Measured across 30,000+ notes, the delta is exactly seven
diatonic steps per octave, with no exceptions. **Neither container needs an octave field**, which is
how Finale displays a `.mus` correctly.

Undoing the fold on the `.musx` side takes the containers from 27,931 identical / 2,493 octave-only
to **30,423 identical / 1 octave-only**.

**Decision.** Document it; change no code yet. Reconciling the two containers does not say which
frame is the true written pitch, and the obvious external check — where notes land on the staff —
cannot adjudicate: four candidate models each fit some intervals and none fits all, and a
transposing instrument has its own tessitura, so the non-transposing baseline is not a fair
comparison for the staves in question. Changing it would move the octave of every transposing staff
in the output.

See `docs/formats/transposition-octave.md` for the full evidence and for what would settle it.

- **RESOLVED 2026-07-28 — which octave frame is the true written pitch?** Both, depending on the
  residue. The independent witness turned out not to need a new file: the interval values identify
  the instruments (B♭ trumpet, F horn, E♭ alto/tenor/baritone sax, double bass, xylophone), and each
  has a published written range that owes nothing to Finale. `spell_note` undoes the fold for every
  **downward** transposition; an upward one shows no fold. Measuring each instrument against **its
  own** published range — not a compromise range shared by two instruments, which hid an error for
  a while — notes inside range go **82.0% → 94.4%**: baritone sax 7.3% → 100%, double bass
  69.8% → 99.7%, guitar 82.1% → 99.7%. Container octave-only differences **2,491 → 1**, and that
  one is a content difference between the files. The octave was never missing from a `.mus`.

## 2026-07-29 — CORRECTED: a 2001–2005 `.mus` payload is four labelled pools, not one stream

**What was recorded.** That the DCL era "packs every pool into one stream with no known
delimiters", so `read_mus_others`, `read_mus_details` and `read_mus_entries` raised for those files
by design. It appeared in three module docstrings, `docs/ARCHITECTURE.md` and the roadmap.

**What is true.** The payload is a chain of four DCL records from `0x200` to the last byte of the
file, each `[u16 kind][u32 length, header included][u32 checksum][DCL stream]`, with `kind` naming
the pool — 15 others, 16 details, 17 entries, 18 text. All 139 corpus documents tile exactly. The
DCL era **labels its pools**, which the zlib era does not.

The old fixed offset `0x20A` is `0x200` plus one ten-byte header, which is why decoding there always
worked. It returned the first pool of four — the `others` pool, about a quarter of the file — and
reported success, so the payload sweep counted 139/139 as decoding while three quarters of every one
of those files, including every note, went unread.

**Two things this changes about the public API.**

- `read_mus_payload` now returns the whole payload for a DCL-era file rather than its first pool. It
  is the same function doing what its name always claimed; the number it returns is roughly 4× larger.
- `read_mus_pools` is added and `read_mus_streams` kept as `[pool.data for pool in ...]`. A `MusPool`
  carries the container's own `kind` and the document's `byte_order`, because both are facts the file
  states and neither should be re-derived by guessing. `kind` is `None` for the zlib era, where the
  container genuinely says nothing and a reader must walk a pool to know what it is.

**Byte order is per document** — 102 little-endian (Windows), 37 big-endian (Mac) — and governs every
field in every pool. It is read off the first record's kind, which is 15 exactly one way round, so
the byte-order test and the "is there a container here" test are the same test.

**What this does not do.** These files still do not build a `Score`. The `others`/`details` pools are
a different record encoding from the 2011 era's — fixed 16-byte rows carrying ETF's two-character
tags — and decoding the fields inside those rows is unstarted. Both walks are pinned as accepting
0 of 139 so that a future change cannot start half-reading them silently. See
`docs/formats/mus-dcl-container.md`.

**The process lesson, and it is the same one as the codec false negatives.** "139/139 decode" was
measured on the thing that was implemented, not on the thing that exists. A decoder that returns
*something* for every file is not evidence that it returns *everything*; nothing checked the decoded
size against the file, and a 4× shortfall went unnoticed for a week.

## 2026-07-29 — DECIDED: an entry no frame reaches is dead pool space, and is discarded

**The `.mus` entry pool is a live database, not a list of the music.** A `.mus` is written in place,
so an entry deleted in Finale keeps its 38-byte slot until the file is compacted. The pool therefore
holds the current music *and* whatever earlier music has not yet been overwritten. The frames say
which is which. The 2001–2005 reader now emits only the entries some frame reaches, and 5,302
unreached entries across 16 documents are dropped at the container edge.

**Why this is not a convenient reading of an inconvenient failure.** 4,675 of the 5,302 (88%) are
exact duplicates of passages the frames *do* reach, matched as whole `next`-chains rather than
entry-by-entry — sequence identity, which coincidence in tonal music does not produce. One document
keeps entries 1–858 as a stale copy of the live 859–1717, 824 identical field for field. The other
12% are in three documents whose frames reach nothing at all.

**What it buys**: 118 → 129 of 139 documents build, 55,463 → 66,847 pitches (+20%), and the
malformed count falls 16 → 2. The two that remain are a genuinely double-claimed entry and a gfhold
placing entries in a measure that defines no key.

**What it costs, and how that is paid for.** The orphan check in `locate_entries` is what caught the
four-layer frame bug the day before; pruning would silence it for this era. So it is left untouched —
it still fires for `.musx` and for 2011 `.mus` — and the discard is pinned instead. The sweep asserts
that the reader discards exactly 4,946 entries, a number that **may only fall**. A reader that
stopped reaching music would discard *more*: reverting `_FRAME_LAYERS` from 4 to 2 pushes it to
6,004 and fails the pin, where the build counts alone would only have got quieter. The detector moved
from a per-document exception to a corpus-level quantity; it did not go away.

**A document whose frames reach no entry at all is refused, not pruned to nothing.** Three files are
like this. Pruning turned them from "rejected for orphans" into "builds a `Score` with no parts", and
every aggregate total stayed green, because a document contributing nothing changes no sum. The
per-document assertion caught it — the same trap as the blank scores three days ago, in a third
costume. The rule that keeps catching it: **a sweep that only adds things up cannot see a document
that adds up to nothing.**

## 2026-07-29 — RESOLVED: a 2011 `.mus` staff layout order is others tag 159

A `.musx` lists its staves in the order the score lays them out, which is not always ascending.
`enigma.groups.staff_order` reads that from `instUsed`; the `.mus` reader had no equivalent and fell
back to numeric order. Both this file's predecessor entries and the code itself recorded the reason as
**unidentifiable**: "every paired document numbers its slots and staves alike, so no pair
distinguishes a right guess from a wrong one."

That was false, and worth understanding why it was believed. Two paired documents *do* lay five
staves out as 1 2 5 3 4 and 5 1 2 3 4. They were reaching no paired sweep, because pairing chose a
`.musx` for a stem by directory-walk order and the candidate it happened to pick for those two
failed the same-music filter. **The corpus had the evidence the whole time; the test harness was
discarding it.** Fixing the pairing rule surfaced it, and identifying the record took one afternoon
after that.

**The record**: others tag 159, keyed by instrument list (`cmper` 0 is the score's, exactly as a
`.musx` keys its own). The payload is an array of **24-byte slots, one per staff**, each opening with
the staff number as a u16.

**Why 24 and not a coincidence.** In all **95** paired documents the record's length is exactly
`24 x` the staff count, and the u16 at each slot start reproduces the `.musx` layout order in all 95
— including both permuted documents. Length agreeing with staff count in every document is the part
a wrong tag would not survive; a five-element sequence that merely fits is easy to find, and looking
for one first produced a page of coincidences. The other 22 bytes of a slot are not decoded, because
the layout order does not need them.

**Confirmation from the other direction**: once the order is read, those two documents agree with
their `.musx` on structure, measure attributes, rhythm and tuplets exactly, having previously
differed only in part sequence.

**Not extended to 2001–2005.** That era carries an ETF `^Iu` row which is very likely the same
record, but the whole DCL cohort has no paired `.musx` anywhere, so there is nothing to check a slot
layout against. It keeps the numeric fallback, and `UNTRANSLATED` says so.

**The process lesson, and it is a new one.** A gap can be documented as unresolvable when what is
actually true is that the test harness cannot see the evidence. The claim "no pair distinguishes a
right guess" was a statement about the corpus, but it was only ever measured through the pairing
code — and that code was silently dropping the distinguishing pairs. **Before recording that
evidence does not exist, check that the thing which looked for it could have found it.**

## 2026-07-29 — RETRACTED: "the `.mus` staff-name id is not arithmetic"

`docs/formats/mus-staff-names.md` recorded that the id at `staffSpec` +30 cannot reach a text block
by arithmetic. That is withdrawn. Both grounds for it were artefacts of how the corpus was being
read.

The first was "only one document resolves two names, so within-document constancy is vacuous — and
that one document's delta varies." Five documents resolve two or three names. They were reaching no
paired sweep because pairing chose a `.musx` per filename stem by directory-walk order and picked, for
those five, a candidate that failed the same-music filter. In all five the delta is constant
(70, 71, 71, 71, 69), and the blocks it selects hold the right names in the right order —
`1st/2nd/3rd Violin`, `Oboe / English Horn / Clarinet in B♭` — which arithmetic alone would not give.

The second was "across documents the delta ranges 63–87." That was computed across two different id
spaces. The `.mus` id and the `.musx` `textBlock` cmper agree for only 25 of 83 named staves: a
re-saved `.musx` renumbers its text blocks, so it says `fullName` 2 where the `.mus` says 93.

**What remains is one unknown, not a missing record**: the per-document base. One anchor per document
would resolve every name in it. Also confirmed on the way: the `.musx`'s `textID` *is* the `.mus`
stream-3 block number, so the containers agree on block numbering even where they disagree on ids.

**This is the second gap in two days that turned out to be a harness artefact**, after the staff
layout order (tag 159) the same day. Both were recorded as "the corpus cannot distinguish this", and
in both cases the corpus could — the code that looked was dropping the evidence. The count of
documents able to test the relation is now itself pinned, so the same silence cannot recur unnoticed.

The gap is still open: a `.mus` still exports positional part names. What changed is that the reason
written down for it is no longer false.

## 2026-07-30 — FIXED: a breve and a dotted whole are note values

`duration_from_edu` refused any duration over 4096 EDU, which cost two corpus documents. Two
distinct defects hid behind one symptom.

**The range check tested the total, not the base.** A dotted whole is 6144 EDU, and it was rejected
for being "larger than a whole note" — but *every* dotted note exceeds its own base, so the limit was
never the right thing to test the total against. The check now bounds the base value.

**A breve was not in the model.** 8192 EDU, two whole notes, and ordinary notation in early music —
the corpus document that needed it is a Renaissance motet. `NoteValue` gained it, and the MusicXML
exporter with it: its note-type table is keyed by the denominator of the written value as a fraction
of a whole note, which quietly assumes every note value is a whole note or shorter. A breve is 2/1,
the one exception, so it is handled explicitly rather than by extending the table.

Nothing longer is added. A longa would be next and no corpus document carries one, so there is
nothing to check a guess at it against — the same rule that keeps `final` barlines unread.

**Effect**: 129 → 131 of 139 DCL documents build, 66,847 → 68,530 pitches, and the `.mus` export
audit rises 222 → 224 with every invariant unchanged. The DCL entry-pool sweep now reads all 139
pools rather than 137.

**Worth noting about the pin that caught it.** `EXPECTED_DURATION_FAILURES` was set to 2 with the
docstring "pinned here so that fixing it shows up as this number falling to 0". It did exactly that.
A known gap recorded as a number, rather than as a comment, is what makes closing it visible.

## 2026-08-04 — DECIDED: the hex-viewer half of the desktop frontend ships as an HTML report, not a GUI

The 2026-07-20 entry above scoped a **desktop application** with a hex viewer and a notation
renderer. The hex viewer half is now built, and it is not a desktop application: `finale-parser
inspect --report` writes one self-contained HTML file (`src/finale_file_parser/report/`) showing the
stage ladder, the score and document summaries, every decoded record, and the raw bytes. Full design:
`docs/superpowers/specs/2026-08-04-diagnostic-frontend-design.md`.

**Why an HTML report over a GUI, now that the choice is real rather than deferred:**

- **No GUI or web dependency.** At the time, the library depended on `defusedxml` alone; a GUI
  toolkit or web framework would have been a dependency taken on for one read-only viewer. Verovio
  later became the second runtime dependency for notation engraving, without changing this choice of
  HTML over a GUI.
- **Works offline.** No server, no port, nothing to run beside opening a file.
- **Archivable beside the converted output.** One file, the same way `score.musicxml` is one file —
  it can sit next to a conversion in the same archive rather than needing an application installed to
  reopen it.
- **Crosses a legal boundary a `.mus`/`.musx` file cannot.** A user who cannot legally send this
  project their score — it may be copyrighted, or under a license that forbids redistribution — can
  still send the report: it is generated *from* the file, not the file itself, and is useful for
  diagnosing a parser failure without transmitting the protected work.

Consequence: the 2026-07-20 entry's "must not take a GUI dependency" constraint is satisfied by
construction, not by discipline — there is no GUI toolkit anywhere in the dependency graph. This
initially left notation rendering open; the 2026-08-15 Verovio decision below resolved it inside the
same report.

## Mirror direction is not inferred

**Decided 2026-08-10.** A Finale mirror stores one entry span, two `frameSpec`
records naming it, and two `gfhold` records naming those frames. Nothing marks
either placement as the original and the other as the copy.

`locate_entries` therefore returns the placements as **peers**, in frame-walk
order, and the order carries no meaning. Direction could only be inferred — from
the lower frame `cmper`, or from `gfhold` order — and neither is evidence.

This costs nothing: a mirrored passage stays identifiable as an entry whose
location tuple holds more than one member, so "is this staff independent music
or a duplicate?" remains answerable without inventing an answer to "which came
first?".

**Reopen if** a field carrying mirror direction or a per-mirror transposition is
identified, at which point the offset in `UNTRANSLATED` closes too.

## A record's own text is evidence, and its own tier

**Decided 2026-08-14.** The tag catalogue kept three tiers apart because
conflating them is how a lead becomes a fact: `decoded` (payload read and
checked against a paired `.musx`), `documented` (the vendor named it), and
`matched` (its key sequence matches a named record's, which establishes shape
and not meaning).

None of the three fits a record whose payload contains the words
`D.C. al Fine`. That is not a pairing, not a vendor document, and not an
inference — the file says what the record is for, and the only judgement is
reading it. Such names now carry a fourth tier, `labelled`, quoting the text
found and counting the documents carrying it.

Two reasons it earns its own tier rather than being folded into an existing one:

- **It is stronger than `matched` and differently sourced from `documented`.**
  Recording `^FN` as "matched" would understate it; as "documented" would claim
  a source that does not exist.
- **It establishes what a record *holds*, and nothing about where its fields
  sit.** A `labelled` name must never imply a payload layout. `layout_for` still
  returns nothing for all seven, and a test pins that.

This matters most for the 2001–2005 era, which has **no paired `.musx` anywhere
in this corpus**, so `decoded` is unreachable there by the method that earned it
elsewhere. Reading payload text is the strongest evidence that cohort can offer.

Consequence: the `UNTRANSLATED` entry claiming the corpus held no evidence for
the text-repeat tag was wrong, and is corrected. It had reasoned only about
paired documents and never searched the DCL cohort, where 1,253 `^RT` records
across 137 documents carry the text verbatim. The earlier 411/38 measurement
was another incomplete cohort: a lowercase-only glob omitted 101 `.MUS` files.

**Reopen if** a `labelled` name is ever contradicted by a decoded payload, which
would mean the words in a record describe something other than the record.

## 2026-08-15 — DECIDED: Verovio engraves the score, as a runtime dependency

**Owner's decision**, chosen over a hand-drawn SVG renderer that would have taken no dependency.

The report's Music tab showed a tree of parts, measures and events. That is what the parser
*found*; it is not the form in which "did this file read correctly?" is actually asked. A wrong
clef, a passage a step sharp, or a rhythm that does not add up is obvious at a glance on a staff
and invisible in a list of pitch names. The tab now shows the engraved score above the tree.

**Why not hand-drawn.** This project draws its own staves in `scripts/format_spec/`, so the
precedent existed and the option was real. It was rejected because notation that is subtly wrong
because the *renderer* is wrong is worse than no notation at all: a reader cannot tell which half
to distrust, and the entire value of this pane is trusting what it shows.

**What it costs.**

- **A runtime dependency, where there was one.** `dependencies` was `defusedxml` alone; it is now
  `defusedxml` and `verovio`.
- **LGPL-3.0, where this project is MIT.** Verovio is imported as a separate package and never
  vendored or statically linked, so this project's own licence is unchanged and MIT code may depend
  on an LGPL library. A redistributor bundling both into one artifact does take on the LGPL's
  obligations for the Verovio part. `THIRD-PARTY-NOTICES.md` states this.
- **Report size.** A page is 208 KB of SVG at the corpus median and the largest scores reach 5.2 MB
  across twenty pages. Pages are taken in order up to `MAX_NOTATION_BYTES` (2 MB) and the number
  omitted is stated on the page, following the same measured-and-reported pattern as the JSON
  budget.
- **Time.** Median 0.04 s per document, worst observed 0.18 s: about 35 seconds across the corpus
  sweep, which the split gate absorbs.

**What it does not cost.** The report is still one self-contained file that works offline. Verovio
draws every glyph as a path and references no external font, image or stylesheet — verified on the
corpus, not assumed.

**The library still parses without it in every sense that matters**: engraving is a ladder stage
run with `halt=False`, so a document Verovio cannot lay out still produces a report with its music
tree, its records and its ladder, and the stage says what happened.

**Reopen if** the dependency becomes a problem for a consumer who wants the parser without it, at
which point the answer is an optional extra and a fallback message rather than a different engraver.

## 2026-08-17 — DECIDED: two functions form the stable reader facade

**Context.** Both containers already converge on `EnigmaDocument`, but an application caller had
to know the format-specific composition: `score_xml` then `parse_enigma` for `.musx`, or
`read_mus_document` for `.mus`, followed by `build_score`. The CLI duplicated that dispatch and
chose from the filename suffix even though version detection already identifies the family from
the file contents.

**Decision.** `read_document(path)` detects the family from content and returns the shared
`EnigmaDocument`; `read_score(path)` adds `build_score` and returns the IR. These two package-root
functions are the small application-facing facade. They preserve existing exceptions rather than
wrapping them, and the lower-level readers remain public for format research and record-level use.

**Consequence.** Ordinary callers and the CLI no longer know which parser branch a file needs, and
a valid file with a misleading suffix still reaches the correct reader. The facade deliberately
does not include export or file-writing policy: `to_musicxml` remains a separate edge operation.

## 2026-12-14 — DECIDED: row-era failures read leniently only after the strict reading fails

**Context.** Of the 7,397 row-era `.mus` files in the user's collection, 25 were refused for three
reasons that turned out to be leftovers of in-place editing or unusual encodings, not damage:

- **Entry pools that do not tile (14 files).** Removing notes from an entry leaves its last
  continuation slot behind with the entry number and slot index kept and the notes cleared (5
  pools); deleting an entry sometimes keeps a link, a duration or an extended flag while clearing
  SETBIT and the note count (9 pools, 102 slots).
- **"division of N EDU is not a notatable note value" (8 files).** Bit 0x40 of the `MS` word at
  +8 marks a composite time signature: `divbeat` is then the number of a `TL` record (up to three
  `(edu, 1)` pairs), with an optional `TU` of the same number giving `(beats, 0, 1)` per group.
  All 22 measures with the bit have that `TL`; none of 1,956 measures without it does.
- **"transposed key out of range" (3 files).** Word 0x00F9 (interval 3, alteration -7). A rule
  "`4 * alteration = interval (mod 7)` or no transposition" was tried and rejected: it changed 16
  files that already converted, trumpet parts among them.

**Decision.** The entry walk tries the strict reading first and, only for a pool the container
labels as entries, falls back to one that skips stale count-0 slots and orphaned zero-note
continuation slots. A composite signature is summed into one meter of the groups' common unit
(3/4 + 4/4 becomes 7/4); the grouping is lost, the measure length is kept. A transposition of
seven accidentals or more is read as none.

**Consequence.** All 25 files convert; output for files that already converted is unchanged
(strict-first). **Unverified:** no reference exists for these files, so whether the lenient walk
keeps exactly the notes Finale shows rests on the slot bytes alone. Composite grouping could be
exported later as MusicXML `<beats>3+4</beats>`.

## 2026-12-14 — DECIDED: frame holds and chains are repaired only where a file would be refused

**Context.** 33 row-era files failed on frame links: "no frame reaches any of them" (13, Finale
3.5/3.7), "chain references missing entry" (10), "has no matching frameSpec" (2), one 3.7 file
with 87 bytes of stray text before its first pool record, and 7 blank templates.

**Decision.**
- A 3.x file whose `GF` holds all carry frame 0, on one staff, with exactly one `FR` per hold,
  takes frame k as the k-th hold's measure. Evidence: the frame's duration equals the measure
  length in 415 of 428 pairs (the rest are pickup and complement). Used only when the file would
  otherwise be refused.
- A chain stopped by a single zeroed `next` is mended when exactly one entry names the stopped
  one in `prev` and the walk then reaches the frame's end entry.
- A frame may begin on the entry its neighbour ends on; the walk goes through reached entries.
- A hold naming a frame that has no `FR` row is dropped (no entry is reachable through it).
- Up to 1 KB of stray bytes after 0x200 is skipped when, and only when, every existing reader
  has failed and the rest of the file tiles as a 3.x pool chain.

**Consequence.** 25 of the 33 convert; piece 3863 (22 holds, 24 frames) stays refused as
ambiguous, the 7 blank templates stay refused as correct. **Unverified:** none of these files has
a reference, so the measure order of unnamed frames rests on the duration evidence alone.

## 2026-12-14 — DECIDED: credits only from labelled page-1 lines; titles skip part names

**Context.** Row-era files store no File Info; title and credits exist only as page-1 text
blocks. The title heuristic (largest block) picked a staff name in 8 of 147 sampled files and a
number (`Nr. 6`, `V 7`) in 3.

**Decision.** Page text alignment (flags & 0x3C: 0x00 left, 0x14 right, 0x28 centre; 107 files,
no other value) and the numeric-markup size (`^`0x86 + four hex digits, each plus one; one file
checked against its Finale export) feed the title choice: right-aligned blocks, left-aligned
blocks equal to a staff name, and left blocks beyond x = 1500 are skipped. Composer, lyricist and
arranger are read **only** from a line that labels them (`Text:`, `Musik:`, `Melodie:`, `Satz:`,
`Arr.` ...), never from a bare name; "unbekannt", Latin-1 gibberish and blocks with two fonts are
rejected.

**Consequence.** 23 of 23 credit values in the sample read the labelled line correctly; no
reference carries `<creator>`, so the person named is a transcription, not a verified fact.
Bare right-aligned names stay unassigned.

## 2026-12-14 — DECIDED: hairpins from `Sx` types 3 and 2, on every staff that has one, snapped to notes

**Context.** Row-era hairpins are smart shapes `Sx` of type 3 (crescendo) and 2 (diminuendo):
each end is a staff (+6 / +36), a measure (+8 / +38) and an EDU position (u32 at +10 / +40). No
entry is named and no `Ex` attaches them. Against MuseScore re-entries of the same pieces, three
files agree (6/6, 6/6, 10/11 by staff, start and stop measure, kind); two disagree, either
because a record is stale or because the re-entry was edited.

**Decision.** Every type 2/3 record whose ends are on one staff and in order becomes a `<wedge>`
pair. Positions fall between notes in the file and on notes in the references, so the exporter
snaps a start back to the last note start and a stop forward to the next note start (else the
measure's end). A start never moves before a stop that precedes it in the source, unless that
would push it to the measure's end. Hairpins meeting inside one measure get different numbers,
so their ends stay paired after snapping.

**Consequence.** o05, o06 and o13 match their references in measure and kind; MuseScore 4.7.5
reads every wedge back at the same position. **Unverified:** stale records cannot be told apart,
and a file may print a hairpin on only one of the staves that carry it (o13: 9 staves in the
file, 1 in the reference).

## 2026-12-14 — DECIDED: tempo and rehearsal marks on a silent top staff are score-wide

**Context.** Band templates keep empty woodwind staves; the top one carries the tempo words
(file 1002: Andante, Tempo 1 on an empty flute staff), is not exported, and the words were
lost. A `DY` staff number is otherwise right: in a score and its Finale-extracted parts, each
staff's marks are identical (19/19 on the Kornett staff), and marks on other instruments'
staves are correctly not printed in a part.

**Decision.** When the top staff has no music, its marks whose `DT` byte +11 is 0x10 (tempo) or
0x08 (rehearsal) become score-wide, which is what Finale's part extraction does: in the two
folders with really extracted parts, 201 of 201 such marks moved to staff 0 and none of the
2,600 dynamics or other texts did. A top staff with music keeps its marks.

**Consequence.** o07 gains its tempo words in every part (30 words against the reference's 36;
`rit.`, kind 0x20, stays on the silent staff as Finale's extraction leaves it). **Unverified:**
only two extracted folders; the `DY` high byte (0x08/0x14 on moved marks) is confounded with the
staff and is not used.

## 2026-12-14 — DECIDED: composite meters print their grouping when the groups share a beat type

**Context.** Row-era composite signatures (`MS` +8 bit 0x40 → `TL`/`TU`) were summed into one
meter, so 3/4 + 4/4 printed as 7/4.

**Decision.** The groups travel with the signature (`measSpec.compositeGroups`, then
`TimeSignature.groups` in the enigma and IR models). When every group has the same undotted
beat type the export writes an additive numerator, `<beats>3+4</beats>` over 4; MuseScore 4.7.5
reads it back unchanged (checked by re-exporting piece 5499 from MuseScore).
Groups of different beat types (2/4 + 1/8) keep the summed 5/8: written as two beats/beat-type
pairs, MuseScore kept the notes but showed a 1/8 signature.

**Consequence.** Measure lengths are unchanged; only the printed signature differs. In the
140-file set, 7 files change.

## 2026-12-14 — DECIDED: the right-edge `Nr. N` block is the work number, shown as subtitle

**Context.** Song and hymn files carry their book number (`Nr. 7`) right-aligned on page 1; the
title rule skips it.

**Decision.** A literal right-aligned (or far-right left-aligned) block that is exactly `Nr.`/`No.`
plus digits becomes `Score.work_number`, exported as `<work-number>`. MuseScore 4.7.5 shows it as
the subtitle (checked by re-export: `<credit-type>subtitle`). Other right-edge blocks (`Lb. 21`,
`V 7`) stay unread.

**Consequence.** Of the 22 reference pairs, 9 files yield a number and all 9 equal the reference's
subtitle; one more (o10) yields `Nr. 113` where the reference has none; the 7 references whose
subtitle we miss have no such block in the `.MUS`.

## 2026-12-14 — DECIDED: the cp1251 test ignores markup commands

**Context.** `_cyrillic_if_that_reads_better` counted every letter of a text section, including
the ASCII of its markup (`^font(Times New Roman,8192)^size(24)^efx(plain)`). A short Russian title
was outvoted by its font name and stayed `Æåëàåì ñ÷àñòüÿ`.

**Decision.** Commands are removed before counting; the thresholds are unchanged.

**Consequence.** In the 140-file set, 11 files change and every change is a title or verse that now
reads as Russian (reference pairs o18, o19, o22 match their references' titles). Keyboard-mapped
Cyrillic fonts named by number (2001+ numeric markup) are a separate problem.

## 2026-12-14 — DECIDED: keyboard-mapped Cyrillic also in `Cyrillic`, `Cyrillic-Normal` and `VremyaFLF`, and through numeric font commands

**Context.** Russian titles in 2001+ files read as `J ckjdf!` (`О слова!`): their font is named by
number (`^<0x85>` + four digit bytes) and is `Cyrillic`/`Cyrillic-Normal`, not `MurmanskFLF`.

**Decision.** The numeric command resolves through the `FN` rows (name NUL-padded from byte 12;
25 of 25 sampled files resolve), and the keyboard map applies to fonts starting `murmansk`,
`cyrillic` or `vremya`. `CyrilloSSK` (no match) and `AGOptimaCyr` (cp1251 bytes) are left alone.

**Consequence.** 7 reference titles now equal their references' words (punctuation and the
references' own numbering aside); in the 140-file set 8 files change, all titles. Open: `/` in
`оставл/` is probably `ю` in the `Cyrillic` font (one word; not mapped), and `RussianRome-*`
fonts hold transliteration, which stays as it is.

## 2026-12-14 — DECIDED: a frameless 3.x hold takes frame = measure when its staff follows that pattern

**Context.** A new survey metric (notes in the entry pool vs notes exported) found Finale 3.x files
that convert but lose music. Most of the gap is correct: stale copies (`_live_entries`) and the
reserved staff 32767. file 3932 is real loss: holds 17-48 carry frame 0 while frames 17-48
exist unclaimed, and 32 measures came out empty.

**Decision.** See `_FRAME_IS_MEASURE`: only on a staff whose named holds all read frame m in
measure m, only an unclaimed frame, and only when its entries sum to the measure's length.

**Consequence.** In the 140-file set, 2 files change: file 3932 keeps 154 of 154 notes (was
52) and file 4366 gains a bass line in measures 57-65 that was empty. **Unverified:** no
reference pair. file 3202 and piece 5404 lose music by other layouts, still open.

## 2026-12-14 — DECIDED: the user can choose how a font's text is read; the heuristic stays the default

**Context.** Which code page or keyboard map a font's text needs is guessed: by font name
(keyboard-mapped Cyrillic fonts) and by a letter test (cp1251). Unknown fonts and short texts
defeat both, and only a person who can read the result knows.

**Decision.** `text_fonts.font_readings({font: reading})` (`latin`, `keyboard`, `cp1251`) makes
the reader decode each run of a chosen font that way; fonts not named keep the heuristic, and
with nothing chosen the output is byte-for-byte unchanged. `mus_document.text_font_uses(path)`
lists the fonts that set words, with a preview per reading, the default, and `doubtful`: read
as stored but either looking like Russian typed on a Latin keyboard (few vowels in its words,
abbreviations aside) or holding two or more letters outside German and French. Music-symbol fonts and
`Font0` are left out. Over the whole collection, 14 of 7,397 files have a doubtful font after the fixes below, and all 14 are real (Windows-1251 mixed with Latin, `CyrilloSSK`, short Russian titles)


Heuristic fixes from that check: fonts with `FLF` at the end of a word of their name are keyboard-mapped (`GlasnostFLF-Demibold` too)
(`SvobodaFLF`, `VremyaFLF`, `MurmanskFLF`), and text of five or more letters, none of them
ASCII, is tested as cp1251 even when its letters look French (`Î ïðèìåðå` = `О примере`).

## 2026-12-15 — DECIDED: frameless 3.x holds take frames in creation order (`_CREATION_ORDER`)

**Context.** Some 3.x files hold frames no hold names: word 0 of the `GF` is 0 although word 3
(byte 6) carries a number. file 3202 (holds on 1 staff of 4), piece 5404
 (bass staff, second layers) and file 3863 (refused: no frame reaches any entry).
The measure-number rule (`_FRAME_IS_MEASURE`) does not apply to them.

**Evidence.** Word 3 rises with the order the holds were made. Sorted by it, the holds between two
anchors (holds that do name a frame) take the frames just below the next anchor, one each, and an
anchor's layer-2 frame is the one after it: 1-91 and 1-68 are used up exactly, no gap, no overlap
(file 116, file 2992, file 3202). A file where no hold names a frame at all (only
when it would be refused) takes frame k for the k-th hold. Every frame is also checked: it exists,
no hold has it, and its entries sum to the measure's length.

**Decision.** `_holds_by_creation_order`, 3.x only, run after the measure-number rule.

**Consequence.** Notes exported / in pool: file 3202 140/214 (was 60), piece 5404
 96/189 (was 62), file 3863 154/160 (was refused). Of the 140-file set, 11 files
change, every one gaining notes only (+1 to +129). **Unverified:** no reference pair covers
them; the check is the exact use of the frame range and the length fit. Still open: piece 5404
 staff 4 (2 holds with word 3 0) and frames 9-16, 36-53 unreached; file 3202
frames 1-7 and 47 unreached (possibly stale). **Resolved for piece 5404** by the entry below
(those frames are later layers; the two staff 4 holds are empty). **Checked against NotePad
2012 (2026-12-15)**: of the 10 small-set files this rule changes, notes rise towards NotePad's
count in all (e.g. 1866 -> 1904 of 1978, 2310 -> 2495 of 2561, 154 of 160 where it was refused)
and exact-event agreement rises or holds in 9; file 4493 pitch ratio falls 0.823 -> 0.799 while
exact rises 0.697 -> 0.760, file 7262 is a part-count mismatch (NotePad 293
notes, ours 877) the rule neither fixes nor worsens. No placement is wrong enough to narrow it.

## 2026-12-15 — DECIDED: chord symbols are read from `.mus` `CH`, named by playback, exported as `<harmony>`

**Context.** `CH` entry details place a chord on an entry (`root`, `bass`, `suffix` words); the
suffix's printed characters (`IV`) are drawn in a font the file does not let us resolve.

**Decision.** `enigma.chords` reads shown chords only. The root word is a scale degree of the
key at that measure plus an alteration nibble (see its docstring); the quality comes from the
suffix's `IK` playback intervals mapped to a MusicXML `kind`, not from the letters. Text is kept
as `kind@text` only if plain ASCII, and dropped for plain major (piece 6499 draws `n`, a glyph). A chord
with unexplained flag bits, a missing suffix or no playback is skipped, not guessed.

**Evidence.** ETF spec (`^CH(0,1) 97 99 1 0 10`, shown/played bits). Real files: file 7309
 (D major) reads D A D Bm E A D, and file 6499 (E major) E A B F# -- the
progressions of the songs; MuseScore imports and prints them. **Unverified:** no paired `.musx` or
oracle; the `E` in D major reads as a major triad (it may be E7 in the print).
**Consequence.** 15 of the 140 small-set files change, every one of them gains `<harmony>`; OK
unchanged. Left out and not attempted: `mt`, `ED`, `CN`, `Sx` type 14, slur direction, `AC`
(no evidence checked this session).
## 2026-12-15 — DECIDED: page layout is read from `PS`, `SS`, `Iu`, `MS` and page text, and exported with `layout=True`

**Context.** A MusicXML without `<defaults>` prints in MuseScore with the reader's own paper,
staff size and breaks. The row-era `.mus` records the author's layout; the byte offsets were
unverified guesses.

**Evidence.** Three ETF text exports (the spec's field names, `docs/etfspec.pdf`) compared with
what the decoder reads from the `.mus` beside each:

| file | matched |
|---|---|
| piece 2776 | `PS` 1 and 2: height 3367, width 2381, margins -186/217/30/-117 and -186/217/144/-144, percent 50, first system 1; `SS` 1-7: first measure, `mend`, margins, system percent 100, `above` (-227, -340); `pT(1)`: x, y, alignment of all three blocks (flags 40 centre, 20 right, 0 left); `Iu(0)` tops 0, 194, 436, 655, 880, 1158; `MS` widths 638, 638, 638, 640 ... |
| piece 6663 | `PS` 1-5 (3368 x 2381, margins -144/144/144/-144, percent 82, first systems 1, 7, 11, 15, 21); `SS` 1-10 (top -80, bottom -193 or -96, first measure, `mend`, `above` -170/-57/-113); `pT` x, y, flags; `MS` widths 572, 370, 606, 360, 630 |
| piece 3846 | `PS` (3366 x 2380, -144/227/144/-144, percent 165); `SS(1)`: top 0, left 140, right -43, bottom -346, `above` -246, system percent 49; `pT` x, y and the two flag values. The `.mus` of this file has 2 measures and the ETF 66, so `mend`, stretch and widths cannot be compared; the full file 886 is a different edit |

Every offset agreed; none was changed. Two differences are not decoder errors: the horizontal
stretch in the `.mus` is 2-3 hundredths higher than the ETF's (8563 against 8561, 10362 against
10360), the ETF having been exported after Finale re-laid the page; and that file's page 2 has
first system 5 in the `.mus` but 0 ("Finale decides") in the ETF. The `Iu` slot distance and
the median-step gap, and `above` as a distance added to `top`, are consistent with the ETF
values but the ETF does not name them (`Iu` is not documented in the spec), so they are
inferences from the values.

**Decision.** `Layout` (paper, margins, per-system margins/stretch/percent, system and page starts,
staff gap, page 1 text) and `Measure.new_system/new_page/width` go into the IR; the exporter
writes `<defaults>` (staff size = page percent x first system percent, paper and margins in
tenths), `<credit>` for page 1 text, `<print new-system/new-page>` and measure `width`.
`to_musicxml(score, layout=False)` omits all of it and is byte-identical to the export before
this work.

**Deliberately omitted.** A system's measure widths when their total (stored width x stretch x
scale) is wider than the page's text area: in file 886 that makes MuseScore split the
system, and it shows the staff scale is not always page x system percent (a resized staff).
Breaks for pages and systems the file leaves to Finale (first measure 0). Per-system staff
hiding (Finale's "optimize staves": piece 6663 shows empty staves in MuseScore on pages
that Finale fills with six systems), staff resize, page text on pages after the first.
In MuseScore the page and system breaks land where the file puts them; the number of systems
per page differs from Finale's where Finale hides empty staves or MuseScore spaces more widely.

## 2026-12-15 — DECIDED: tempo (`AC`) is read as absolute bpm and exported as a hidden metronome plus `<sound tempo>`

**Context.** `AC` (ETF "Tempo") records the playback tempo changes of the Tempo Tool, per measure,
12 bytes each. The spec lists no field layout. The oracles (Finale's own MusicXML) put `<sound
tempo>` in measure 1 whether or not an `AC` exists (their default 100 or 96), so they cannot
calibrate it.

**Decision.** `enigma.tempo` reads `[edu u32][ratio u32][unit u16][flags u16]`. With flag bit 0
clear, `ratio` is 16.16 fixed point EDU per millisecond and `bpm = ratio/65536*1000/unit*60/1024
*1000` (quarter beat assumed, as the record names none). With bit 0 set it is a percentage
(750 = 75%) and is not read. The mark goes on the top part only, as `<direction>` with a
`<metronome print-object="no">` and `<sound tempo>`, not as a visible `q = N`: Finale's `AC` is
playback, and the printed tempo is a text expression already exported as `<words>` (so nothing is
duplicated). A change to the tempo already in force is dropped.

**Evidence.** file 7045: 67108 gives 60.0 bpm at measure 1 and again at the
"a tempo" of measure 16, after the "rit." of measures 13-16 whose 11 steps fall 57.9 ... 41.5 (the
`DY` of measure 13 holds the "rit." expression at the same 1841 EDU as the first `AC`).
file 7189: 89456 gives 80.0 and then steps of exactly 0.5 bpm every 256 EDU.
file 7128: flag 1, ratios 750/2000/666 at 0/512/1023 EDU, a
swing feel as percentages. MuseScore re-imports the piece 7014 output with hidden tempo 1.0
(60 bpm) and shows nothing on the page. **Unverified:** flag bit 0x8000 (set throughout piece 7189,
ignored), the beat unit in compound meters, and 2011-era tempo records (none read).

**Consequence.** Of the 140-file set, 1 file changes (file 7189: `<sound tempo>`
added); OK unchanged. piece 7014 is not in the set.

## 2026-12-15 — DECIDED: staff expressions (`ED`) are read as expressions on an entry

**Context.** ETF `ED` is "an incidence for each staff expression attached to an entry" with no
field list; That file's ETF shows `^ED(0,1460) 4 -3 -171 0 -32768`.

**Decision.** Five words: expression id (the id of `DT`/textExprDef and its `^expression(N)` text,
as in a `DY`), x, y, 0, flags. `staff_expressions_by_entry` resolves the id exactly as a score
expression and `Event.expressions` writes it as a `<direction>` before that entry's note. The
offsets are not used. The flag word is `0x8000` in 293 incidences and 0 in 3 (file 6954); both
are exported, as nothing shows what it does. A rehearsal mark is skipped.

**Evidence.** That file's `.MUS` holds `ED(0,2407) 23` and expression 23 prints `a2`, the word its
Finale-made `.musicxml` carries at that part's first note (the ETF predates the `.MUS`, so only
this word and its position are shared). Against Finale-made MusicXML, adding `ED` moves the
dynamics count toward the reference in piece 1029 (0 -> 4, reference 5) and
piece 858 (23 -> 27, reference 29); it adds none where the reference has none to compare
(file 407: +34, reference file carries 0 dynamics at all, so it says nothing).
**Unverified:** where the rest of the reference's dynamics come from; the meaning of the flag word.

**Consequence.** Of the 140-file set, 25 files change (35 hold an `ED`; the rest place none or resolve to no text), all by gaining `<direction>`s; the failures are the same 7 as before.

## 2026-12-15 — DECIDED: measure text (`mt`) is exported as words on its staff

**Context.** ETF `mt` (details, cmper1 = instrument, cmper2 = measure) attaches a text block to a
measure; the spec's example `^mt(1,1) 1 224 -236 0 0` reads block 1 at offset (224, -236).

**Decision.** Five words, the first a `TX` cmper, resolved through `enigma.text.text_block` as a
staff name is, then `plain_text`. The result is an `Expression` (category `measureText`) in the
staff's measure, so it prints as `<words>` above the staff. Offsets and fonts are not used; a
block of only inserts is skipped.

**Evidence.** In file 2139 staff 8 carries `Vers 1`, `Refrain 1`, `Vers 2+3`,
`Refrain 2+3`, `Vers 3` at measures 9, 18, 26, 34, 50; file 1989 carries
`Vorspiel`/`Vers`/`Coda` at measures 1, 6, 17 on every staff -- the places those labels belong. MuseScore
renders `Vers 1` above measure 9 of staff 8. **Unverified:** no Finale-made reference has an `mt`
on a staff with music (that ETF's `mt(10,9)` is `a2` on a staff the file holds no music for),
and the offset's use.

**Consequence.** Of the 140-file set, 8 files change (words added only); failures unchanged.

## 2026-12-15 — DECIDED: `Sx` type 14 is a trill, exported as `<trill-mark>` only

**Context.** Smart-shape type 14 (117 shapes in the 140-file set, 8 files with a reference) was
untranslated. It is laid out like a hairpin: staff (+6), measure (+8), EDU position (+10) at the
start, the end at +36/+38/+40; no entry is named.

**Decision.** Read as a trill; the mark goes on the note whose onset is nearest the start position
(`enigma.trills`, `to_ir._apply_trills`), written as `<notations><ornaments><trill-mark/>`. The
extension line is not exported.

**Evidence.** Finale-made MusicXML of the same pieces, trill marks ours/reference: piece 858
8/8 (shapes at measures 7, 10-15, 21; reference 6, 9-14, 20, pickup = measure 0), piece 1029
3/3 (3, 9, 11), piece 5333 1/1 (measure 4), and in the last the type-5 shape is the
octave shift (measure 94). The reference's `<wavy-line>` is present for the first and third file
and absent for the second, with no word of the shape separating them (end positions 1355-3840
with wavy, 601-1813 without, but a dotted half with 2231 has one), so it is not read. The
piece 871 reference is an 19-measure excerpt and one file/`piece 677 do not
match (their shapes sit in staves the reference lacks), so they say nothing. **Unverified:** the
end position and where the nearest-note rule fails (a note beside another within a few EDU).

**Consequence.** Of the 140-file set, 8 files change, all by gaining `<trill-mark>`.

## 2026-12-15 — LEFT OUT: slur direction (`Sx` type 15), notehead changes (`CN`)

**Replaced for slurs on 2026-12-31 (lines 3):** other types than 15 carry a fixed side.

**Slur direction.** Only piece 5333 carries explicit placements (52 slurs, 14 in
checkable staves). Stored slurs differ in the last word of each endpoint (0x4100 vs 0x4200) and in
the sign of the y offset. Those agree with the reference's above/below for 12 of 14, but the stem
rule (slur against the stem of its first note) gets 21 of 23 on the same file, and the two
slurs the stored words get wrong are the same two the stem rule gets wrong -- so the words follow the stems and say
nothing a user chose. In the other file with placements (piece 871) every slur has zero offsets and no direction
word, and the reference places them below, with stems up. No separate direction field was found.
MuseScore places an unplaced slur by stems already. Not exported.

**Notehead changes (`CN`).** The ETF example `^CN(0,1) 1 50 0 0 0` is a size reduction of note 1 to
50%; the two shapes in the set (file 3205, `1 85 0 0 0` on entries 368 and 375) are the same
record with 85. MusicXML sizes are `cue`/`grace-cue`/`large`, not percentages, and no reference
carries one. Not exported.

## 2026-12-15 — LEFT REFUSED: seven blank scores ("has no frame holds")

Seven corpus files raise `CorruptScoreError: has no frame holds`. Finale NotePad 2012 opens them,
so they were examined to see whether music hides in a container or record we skip.

**NotePad's export.** Every note in every export is `<rest measure="yes"/>`: 21, 168, 42, 550, 41,
264 and 35 measures, one rest each, no pitched or unpitched note anywhere. Part counts 1, 7, 2, 10,
1, 11, 1. NotePad shows empty measures as whole-measure rests, so this is a blank score, not music
the converter loses.

**The files.** `read_mus_rows` and `read_mus_entry_records` give, for all seven, **0 entry records**
and no `GF` (frame hold) record. They still carry staff, measure and page-layout rows (`DF`, `DN`,
`GT`, `CL`, ...), which is what NotePad draws the empty staves from. With no entries there is no
note in any layer for a different hold record to point at; the entry pool is the one place notes
live in the 2001-2006 layout (`docs/formats/mus-3x-container.md`).

**Decision.** Left refused, as for the three earlier blank scores. The empty-pool check in
`_rows_document` already covers them. Emitting a MusicXML of whole-measure rests would be valid but
carries no music, and the owner has not asked for blank scores to convert.
## 2026-12-15 — DECIDED: unnamed frames of a 3.x file are later layers, taken in order (`_LATER_LAYERS`)

**Context.** file 5373 exported 537 notes against NotePad's 1095, piece 5404
 96 against 186. NotePad shows a voice 2 (and 3) we dropped. Per-(part, measure, voice)
note counts against NotePad's export put every missing note in a later layer of a measure we
already export.

**Evidence.** A 3.x `GF` hold names layer 1 only (word 0); layer 2/3 frames exist in the frame
table with no hold naming them. file 5373: 446 frames, 221 named; the 225 others, in number
order, are layer 2 of staff 1's 107 holds (measure order), then of staff 2's 116, then 2 more
(NotePad's voice 3, measures 66-67); every one fills the measure it takes (the pickup frame
1024 EDU fits the pickup's layer-1 frame). piece 5404: staff 1 layer 2 = frames 19-26, 36-44
(17 measures); staff 2 holds with word 0 = 0 take frames 9-18 by creation order (NotePad: voice
2) and layer 3 = 45-53 for measures 9-17 only (NotePad: 9 measures; the layer starts at measure
9, so with fewer frames left than holds the last staff's last holds take them). Staff 4's two
holds (word 3 = 0) are empty. A hold with no layer-1 frame but a word 3 (piece 5373 staff 1,
measures 36, 42) takes its first unnamed frame in layer 2.

**Decision.** `_later_layers_in_order`, 3.x only, after the creation-order rule: with a cursor over
the unnamed frames, holds in (staff, measure) order take the next frame when its length equals
the hold's layer-1 frame (the measure's, if none); else they are skipped. **Only when the unnamed
frames are 0.85-1.15 times the number of holds** (every measure has a second layer). Without that
guard 16 of 18 further files changed and lost pitch agreement with NotePad: a handful of unnamed
frames among hundreds of holds cannot be placed by order (stale frames, or one voice in a few
measures).

**Consequence.** Notes / NotePad: file 5373 537 -> 1093 / 1095 (pitch 0.544 -> 0.920, exact
0.490 -> 0.907); piece 5404 96 -> 189 / 186 (pitch 0.652 -> 0.992). Of the 140-file set only
these two change; no feature mean falls (notes 0.969 -> 0.976, pitch 0.886 -> 0.891, exact
0.854 -> 0.860). **Unverified / open:** (1) piece 5373 staff 2: the two voice-3 frames sit among
the layer-2 frames in the file, not at the end, so layer 2 from measure 68 on is 2 measures
off (31 measures, 1029 -> 1093 notes still agree in count) -- no signal in the file tells where;
(2) voice numbers differ from NotePad's where layer 1 is empty (ours 1, 2; NotePad 2, 3);
(3) files with a few unnamed frames (16 files, e.g. file 107 91, piece 4698 86
unreached) stay as before; (4) the guard's bounds are fitted on these two files.

## 2026-12-17 — DECIDED: later layers follow word 3 within a staff, staves by their first frame (`_LATER_LAYERS`, second round)

**Context.** The first rule took unnamed frames in (staff, measure) order. On the second NotePad
set (`Example2/notepad_r2`, 68 files) it matched note counts but put notes in the wrong measures
or staves: file 6493 pitch 0.64 -> 0.31, file 5500 0.60 -> 0.43,
file 5504 0.61 -> 0.55 (135 of 135 notes), file 5589 0.67 -> 0.60.

**Evidence.** Per-(part, measure, voice) note counts against NotePad's export, and the holds' word 3
(creation number) against the frame table. file 6493: layer-1 frames 1-17 are in measure order,
the 17 unnamed frames are in word-3 order (word 3 = 1-5 on measures 13-17, 6-17 on measures 1-12);
frame 22 (3072 EDU) belongs to measure 17 (word 3 = 5), frame 23 (1024) to the pickup (word 3 =
6): every length fits only in word-3 order. piece 5504: staff 2 has layer-1 frames 1-12 and word
3 = 1-12, staff 1 frames 25-36 and word 3 = 13-23; the unnamed frames 13-24 are staff 2's layer 2
and 37-47 staff 1's -- the staff whose frames come first comes first, not staff 1.
file 4148 is the counter-case: word 3 says staff 2 was made first, but
staff 1 owns frames 1-17 and its layer 2 comes first (pitch 1.0 with frame order, 0.5 with word
3 across staves). Length alone cannot tell the orders apart (every 4096-EDU frame fits every
4096-EDU measure).

**Decision.** `_later_layers_in_order` tries two orders and keeps the one under which more holds
find a frame of their length; on a tie where both use every unnamed frame it takes the new one:
staves sorted by their lowest layer-1 frame, holds within a staff by word 3 (a hold with none
first); else measure order. Otherwise unchanged (0.85-1.15 guard, last-staff tail).

**Consequence.** Second set (68 files): notes 0.905 -> 0.917, pitch 0.875 -> 0.914, exact 0.827 ->
0.867; 140-file set unchanged (no file changes). piece 6493, piece 5504, piece 6459, piece 6469: pitch
1.000; piece 7 notes 0.75 -> 1.0; piece 7301 notes 0.78 ->
0.98; piece 1437 pitch 0.64 -> 0.89. Slightly lower: file 7028 pitch 0.920 -> 0.902 (exact up
0.232 -> 0.259), file 7298 pitch 0.991 -> 0.977 (notes up). **Not solved:** file 5500
 (4 staves; 40 of 153 unnamed frames placed, pitch 0.434), file 5589
(36 of 62; layer-1 frames out of order, frame2 anchors from the creation-order rule), file 2705:
the cursor stalls on a frame no later hold takes. A coverage guard (skip when under a quarter of
the frames are placed) helps these three but costs file 6466 and others; a stale-frame skip
raised piece 5500 notes 633 -> 815 but pitch fell to 0.335. file 2175 (4 parts vs 2) and
one file (10 vs 1) are not over-counts: our matched parts have NotePad's note
counts (172/173 vs 170/171); NotePad exports fewer staves. piece 5373 staff 2 measure 68 offset
is untouched.

## 2026-12-15 — DECIDED: layout scale, margins, system ends, page fit and first widths follow NotePad 2012's export

**Context.** NotePad 2012's MusicXML of 140 sample files (`Example2/notepad/out/`, scored per feature
by `tools/compare_notepad.py`) is the reference for the layout export. Baseline means over those
files: scaling 0.47, sysbreaks 0.82, widths 0.37.

**Evidence and decisions.**

1. **Staff height.** NotePad's `<scaling>` is `staff height in EVPU x page% x system% x 25.4 / 288` mm
   per 40 tenths. The page size in millimetres always equals the `.mus` paper (checked on all 126
   files), so only the scale was wrong. The staff height is not always 96: the last word of the first
   `SS` incidence holds it in sixteenths of an EVPU (1312 -> 82, 1290 -> 81, 1536 or 0 -> 96).
   A search over every byte of every record in the 91 files whose ratio is 0.854 (29, staff 82) or
   1.0 (62) found this word (`SS(1)` offset 22) the one that separates them with no exception; 1290/16 = 80.6 is rounded to 81 as NotePad shows. Staff-height 0 means 96.
   A 3.x file keeps its reductions apart: `PP(page)` and `SP(system)` first word (both `PS`/`SS`
   hold no percent there): 11 files whose NotePad scale was 0.56, 0.58, 0.62, ..., 9.99 (999 %)
   now read right. Scaling 0.47 -> 0.86 (97 of 133 files fully equal, none worse).
2. **Page margins** are those of the **second** page when the file has one (23 files whose first
   page differs from the later pages: NotePad shows the later ones, e.g. 227 EVPU against 143 on
   page 1), written as `type="both"` always (zeros too: piece 3058 has margins 0 and
   NotePad writes `0`). A 3.x page spec stores none: NotePad shows 144 EVPU each. Not matched:
   about 22 files where NotePad shows 144 for margins the file stores as 213-316 or 54-192
   (no common rule found: files from 2000-2006 with the same stored values disagree).
3. **Measure widths.** NotePad's width of a measure is `stored space x system stretch x 40/96`
   tenths **whatever the staff height** (an 82 EVPU staff gives widths 0.854 of 40/82), plus, on
   the first measure of a system, the clef, key and (piece's first measure) time signature:
   41 + 17 per accidental, +30 for the time signature, tenths, medians over all measures that open
   a system. A measure left at the default space 360 is **kept**: in 3.x files NotePad's own
   widths are near constant (160-165 tenths, ours 150), within the 10 % the comparison allows;
   omitting them lowered 23 files. A system whose widths overflow its line is still left out
   (now measured with the staff height and the line less the system margins, 5 % slack): that
   guard had dropped every width of the 2005-2006 files with a smaller staff.
   Widths 0.37 -> 0.71. Not done: the exact clef/key/time widths, widths of unspaced systems
   (3.x files store no start for them), file 7351 (999 %, NotePad 84 tenths).
4. **System ends.** A system the file leaves to Finale (`mend` 0) but justifies (stretch not
   100 %) ends where `stored widths x stretch x page% x system% x height/96` fill the line,
   at 0.92 of the text area less the system margins (the clef and key it opens with are not in
   the stored widths): this names the true last measure of 517 of 560 systems whose end the file
   fixes. The last system, not justified, is not inferred.
5. **Page starts.** A page whose first system the file leaves to Finale (0) begins where the
   previous page ran out: systems fill it while `stack + top + above` (the staves' height from
   the instrument list, then `SS` spacing, all in staff EVPU) stay within `(page height - top -
   bottom) / scale`, plus 1 %. That gives the true system count on 78 of 105 pages the file
   fixes. Sysbreaks 0.82 -> 0.94; three files lost (piece 7014 -0.18: the page that
   starts at its last measure; piece 6638 -0.07; one -0.01).

**Not done, with the evidence.** `system-distance` and `top-system-distance`: NotePad's values do
not follow from `top`, `above` and `bottom` (the three files piece 1002, piece 1029, piece 688 give
257/157 whatever their `above` (110, 68, 73) and piece 131 gives 229 for a `top` of
61 against 48); a least-squares fit over the files with two systems explained under 26 % of them to 5 %. MuseScore therefore still
spaces the staves more widely than Finale: piece 2776 renders on 3 pages and
piece 6663 on 8, the page counts of the previous round, although the breaks now
agree with the file (new-page at the first measure of each of the file's pages). Credits. Per-system
`<system-layout>` inside `<print>`. The ETF text exports do not name the staff-height word
(the spec's `AAAA`, `BBBB` padding), so it is an inference from NotePad's numbers.


## Words and dynamics against NotePad 2012 (round 3)

Scored as `tools/compare_notepad.py` does: the multiset of normalised `<words>` texts and of
dynamics/wedge/metronome elements per file, with no measure or part. Words 0.503 -> 0.588 (small
set, 99 -> 97 files scored), 0.855 -> 0.868 (r2); dynamics 0.690 -> 0.713 (small), 0.867 (r2)
unchanged. Notes, pitch, lyrics unchanged.

1. **Rehearsal marks of a `.mus`.** NotePad exports a lone letter or a one- or two-digit number on
   a `DT` definition whose kind byte (`u16` at +10, high byte) has bit 0x08 as `<rehearsal>`
   (A-I, 1-10; 68 marks in the 140 exports) and never as `<words>`. We wrote `<words>` (and
   `F` became a forte). Now `<rehearsal>` with the upper-cased letter. Other kind-8 texts (`a2`,
   `Solo`, `loco`) stay words, as NotePad has them.
2. **Text repeats of a `.mus`.** `RU`/`RT` read (see `mus_document._text_repeats`); `Fine`,
   `D.C./D.S. al Fine` now appear in the three parts, 8/8, 9/9, 14/14 parts of NotePad where it
   was checked. Cost: piece 2860 0.500 -> 0.429 (NotePad shows its `D.S.` on 1 of 5
   parts; we print it on all). The staff selection is in bytes of the `RU` incidence not decoded.
3. **`U`/`u` on a kind-0xC0 definition** (the Maestro fermata) is no longer written as words
   (31 marks; NotePad exports none).

**Not done, with the evidence.** (a) NotePad repeats one staff's section words and dynamics
(`Vorspiel`, `Vers 1`, `Refrain`, `mf`, `p`) on every part in at least piece 4956,
piece 4218, piece 4624, piece 1563 (staff 1 or 2 of the file);
neither the DY flag, the DT kind nor the staff number tells which staff, so no rule is
implemented (about 12 files, most of the remaining missing words). (b) `Bn` (Arial, centred;
44 missing) is not identified. (c) `D.C. al Fine` in piece 748 has no `RU`
record. (d) NotePad exports `Mäßig.` as `Mässig.`. (e) Ours and NotePad order and number the
parts differently (piece 871: 11 against 10), so per-part dynamics cannot be compared yet.
## 2026-12-17 — DECIDED: later-page text, per-system staff stacks and a tighter page fit; MuseScore ignores the spacing we write

**Context.** Round 3 of the layout export against NotePad 2012's MusicXML (Example2/notepad, notepad_r2).
Baseline: scaling 0.857, sysbreaks 0.937, widths 0.714, credits 0.339.

**Evidence and decisions.**

1. **Page text after page 1 (`pT(0)`).** Blocks of `pT(0)` with first page >= 2 and last page 0 (to the
   end) are the running head and the page number: 42 of 82 multi-page NotePad exports write
   `- N -` at the bottom (flag 0x100 = set from the bottom margin up) and, where the file has one, the
   title as a head on every later page. The positions agree with NotePad to the tenth (piece 777:
   786.46/85.61 against 786/86). The page insert is `^page(n)` or, in the numeric dialect, `^<0x95>` and
   eight digits. Written for every page the score has (counted from `new-page`). Credits 0.339 -> 0.490
   (49 files better, none worse). The rest are Cyrillic titles NotePad leaves in their font-mapped
   Latin letters; ours are decoded, so they cannot agree.
2. **Per-system staff stacks (`Iu(n)`).** `^Iu(n)` for n = 1.. is the list of staves system n shows, with
   their tops (Finale's "optimize staves" removes empty ones), `Iu(0)` the score's. piece 6663 has 3
   staves in `Iu(0)` but a single one in `Iu(1)` (the first system). Read into `SystemGeometry.stack`
   and used by the page fit. Alone it changes nothing measurable (88 against 89 of 116 named pages), but
   it is the only record of which staves Finale shows.
3. **Page fit.** The slack on the page's height fell from 1.01 to 0.96: 105 of 116 pages whose system count
   the file names, up from 89 (plateau 0.94-0.96, 0.95 best). Sysbreaks 0.937 -> 0.942: piece 7014
   0.60 -> 1.0, piece 6685 0.60 -> 1.0; piece 1417 1.0 -> 0.88.
4. **MuseScore ignores the spacing.** MuseScore 4.7.5 reads `<system-distance>`, `<top-system-distance>`,
   `<staff-distance>` and the per-`<print>` `<system-layout>`/`<staff-layout>` and does nothing with them:
   PDFs are identical for values 0, 20 and 600 tenths, in `<defaults>` and in `<print>`, on a one-staff
   test score too. With the style `enableVerticalSpread` off (`-S` style file) the `<defaults>` values
   do apply (staff step 9.4 sp = 5.4 + 4, system gap 15 sp) but the per-`<print>` ones still do not.
   So page counts cannot be changed from the MusicXML; a plugin would have to set the style. `<print
   new-page>` and `new-system` are honoured. The page count of piece 2776 (3 against
   Finale's 2) is that file showing 7 staves where Finale's `Iu(0)` lists 6 (staff 1 is not in the
   score) and MuseScore fitting three systems per page at any spacing.

**Not done, with the evidence.**
- Negative page margins. NotePad writes the bottom margin with the file's sign (stored -288 gives -120
  tenths; 10 files). MuseScore then lets systems run past the paper (rendered piece 4884), so the margin
  stays positive.
- The rule for the ~22 files where NotePad shows 144 where the file stores 54-316: top/bottom/right are
  mostly the stored values and 144 for others (-219, -192, -126, -90, 63, 87 give 144 or 204; -408 gives
  261), left is capped at 226 in four 85 % files, and 213 is kept at 80 % but cut to 144 at 65-75 % and
  110-150 %. No single rule fits; the pages' other records (`SS`, `PP`) show no separating value.
- Hiding the staves a system does not show, and leaving out staves not in `Iu(0)` (NotePad lists fewer
  parts than we do in about 25 of 133 files).


## 2026-12-17 — DECIDED: more 3.x frames placed by creation order and as later layers (round 4, notes not read)

Cases from the NotePad comparison where a staff's music was not read or sat in the wrong measure.
Every rule below is read from Finale NotePad 2012's export of the same file; none was tuned on the
400-file random set, which is the check.

1. **A pickup fits its measure (`_CREATION_ORDER`).** `fits` compared a frame's length with the whole
   measure, so the first measure of a piece with a pickup (frame 1 of 1024 in 4096; start time 3072)
   never fitted and the run it began was refused. A frame now also fits when start time plus length is
   the measure, and the last measure of the piece fits a frame of at least three quarters of it
   (file 4232: 80 frames, the last 3072 in 4096). file 4232 notes 0.25 -> 1.00, file 2647
   0.34 -> 1.00 (62 -> 181 notes), file 6726 94 -> 142 of 143.
2. **A run after the last anchor.** The holds of a staff after its last named hold take the frames after
   it: past one more (layer 2) only if the last two anchors are in neighbouring measures two frames apart
   (file 4232: anchors 13, 15 ... 29 for measures 13-21, then 31-80 for 22-71, not 30-79;
   file 7028: measures 38, 39 name 38, 40; measure 40 is 42, and 41 is measure 39's layer 2). Only
   for the staff of that anchor: in piece 6726 the staff after staff 1's anchors holds the bass,
   which sits after staff 1's *second* layer, so the same step would be wrong there.
3. **An anchor with no word 3.** It was left out of the creation sequence, so the run before it ran on
   into the next staff's anchor and took frames one too low (file 7028: measure 18 names frame 18,
   no number; measures 1-17 take 1-17, not 2-18; exact 0.26 -> 1.00). It is tried at its staff's last
   number and kept only when that places more holds than leaving it out (without that test 4 other
   files fell: piece 4167, piece 3205, piece 2688, anchors made much later than their
   neighbours).
4. **A run mixed with another staff's.** When the whole run of holds before an anchor has no frames
   fitting just below it, its last staff's part is tried alone (file 2691: 20 holds of staff 16
   then 17 of staff 2; measures 11-27 are 737-753, measure 28 names 754). And a run between two
   anchors of the same staff more than twice its length apart is skipped, not guessed (staff 3,
   measures 2-10 between frames 688 and 713: the frames just below 713 are not its own: 704-712 have
   4,4,4,1,4,4,4,1,4 notes against NotePad's 6,4,4,4,2,2,2,3,2, which sit in frames 639-647 of staff 15,
   a copy). A word 0 naming a frame the file does not have (95, 104, ... 320 in file 2691) is a
   stale word, not a wall.
5. **Later layers.** (a) A hold with no layer-1 frame takes a pickup frame too. (b) About one free frame
   per hold of the staves that have no frame at all is enough (piece 6726: 17 free, staff 2 has 17
   frameless holds and staff 1 17 framed): before, 34 free against 35 holds passed but then 17 against 35
   did not. (c) A single staff of four or more framed holds with between half and all as many free frames
   takes them in its last holds (file 5555: 8 holds, 4 free, the second layer of
   measures 5-8).
6. **Clefs 1 and 6 of a 3.x file.** Alto (C on line 3) and bass with an 8 below (F4, octave -1). Index 1
   and 6 had no definition and so no clef; in the 59 + 3 + 11 + 4 single-staff, single-clef 3.x files of
   the three sets NotePad exports G2 for 0, C3 for 1, F4 for 3 and F4 with `clef-octave-change -1` for 6.
   The 8-below bass has a private character (1000) because its Maestro character is not known here.
   file 4499 still disagrees (pitches a fourth off, notes and clef now right): not a placement or
   clef problem, left.

**Not fixed, with the evidence.**
- file 2691 (2489 -> 2570 of 2954 notes): staff 2 ("Man I") is read in measures 11-28, but its
  measures 29-34 (frames 755-760, right after measure 28's 754) are not; staff 3 ("Man II", 106 of 186)
  and staff 6 ("Viol II", 0 of 286): their frames are among the 127 unnamed ones with no order that word 3 gives (staff
  6 numbers 5-24 are below every anchor's). Staves 2, 3, 12, 14 and 15 are copies of each other's music
  (frames of equal notes counts in equal order), which cannot tell which frame is whose.
- file 6681 (1194 notes in NotePad, 606 ours): the 220 free frames are the later
  layers of the two 109-hold staves (five other staves have 9 holds), but the count test sums all holds
  (272). Counting only the long staves reached 636 notes and 0.28 pitch, no more; not kept.
- piece 5589, piece 5500, piece 5373 staff 2: none of the causes above covers them;
  letting the later layers take pickup frames made all of them place more notes and agree less
  (pitch 0.60 -> 0.43, 0.43 -> 0.32), so the pickup rule is for holds with no layer-1 frame only.
- file 494: NotePad exports no notes at all (ours 52); not a loss. file 6761
  is not a 3.x file and reads all notes and pitches; its durations disagree (pitchdur 0.32).

**Result against NotePad (small / r2 / big sets; baseline -> now).** Notes 0.989 -> 0.992, 0.937 -> 0.943,
0.982 -> 0.988; pitch 0.969 -> 0.971, 0.909 -> 0.917, 0.969 -> 0.973; exact 0.942 -> 0.945, 0.862 -> 0.894,
0.939 -> 0.945; 6, 5 and 16 files changed. Worse: file 5515 pitch 0.832 -> 0.828 (two more notes
placed, 205 -> 207 of 247); file 4322 dynamics 1.00 -> 0.50 (its notes 0.84 -> 1.00, pitch
0.91 -> 1.00: measure 17 is now read and carries an `mp` NotePad does not export), which takes the big
set's dynamics mean from 0.651 to 0.648.

## 2026-12-18 — DECIDED: words and dynamics of a `.mus` (round 5: shifted pools, symbol-font glyphs, marks on shown staves)

Evidence: NotePad 2012 exports of 140 + 68 + 400 files (the 400 not used to tune). Stability first:
the big set converted twice into separate directories gave byte-identical MusicXML (400 files), and
`compare.tsv` equal to the baseline's, so nothing in the converter is order- or time-dependent; the
0.796 against 0.793 of yesterday was not nondeterminism (not found, not reproducible).

1. **A pool that starts three texts early.** A definition (`DT` cmper n) prints the pool text of the
   same number in 385 of 389 files whose dynamics can be told apart (level 88 -> `f` ...). In the
   band-template family (numeric `^<0x85>` markup; file 1141,
   `Kornett (Bb) 1`, `Althorn`, piece 838, `Tenorhorn`, piece 133) it is
   number + 3: definitions 1-7 (levels 88 ... 10) print texts 4-10, definition 14 (level 100, tempo)
   is text 17 `Moderato`, definition 20 is text 23 `a2` (NotePad: `Moderato` once, `a2` twice, where we
   wrote `9`, `Ã`). `_shift_expression_texts` finds the offset from the dynamics (at least three
   agree and four times as many as at offset 0) and renumbers the pool. These were the `9`, `ã`, `5`
   extras of item 1; their `Ã`/`ò`/`×` are Maestro tempo-change signs (below).
2. **A lone glyph in a symbol font is a sign.** `u`/`U` (fermata), `ò`, `Ã`, `×`, and the shipped accent
   glyphs we do not name (`S`, `§`) were written as words. The font is the first font command of the
   text (numeric: one-based, 1 = font 0; or `^font(name`) or, for a text with none, font 0 when the
   definition's first word has low byte 0 (piece 4655: 6144 = size 24, font 0).
   Only font 0 is trusted for inline texts (in piece 146 the low byte differs per
   definition). A glyph in `Maestro`/`Petrucci` that names no dynamic is dropped (score and staff
   expressions); in a text font a lone `S` stays a word (file 6466: NotePad writes `S` 46 times in
   `notepad_r2`). Single `u` extras 80 -> 2 in the big set.
3. **The coda is a glyph.** `RT` text `\xde` (`Þ`, Maestro's coda) counted as letters, so `D.S. al Coda`
   rows wrote `Þ` as words (15 in file 2474); a single Latin-1 high byte in a repeat text is a glyph.
4. **Marks on every staff skip staves flagged in `IS` byte 23.** Bits 0x02 and 0x08 both set: in the 14
   staves of two files whose NotePad parts lack the marks ours has (file 7014 staves 3, 6,
   11 at 0x0e; piece 4698) and none of 343 staves of 41 other files with
   the marks on every part (byte 23 there 0x00, 0x01, 0x04-0x06, 0x08). piece 7014 words 0.722 ->
   0.912. (Corrected 2026-12-31: bit 0x08 alone decides, see "place and wording of words".) The bits' meaning is
   not known.
5. **Once-marks go to the top staff the system shows.** `Iu(n)` lists the staves system n shows;
   file 118 shows only staff 9 on every system, and NotePad writes `Vorspiel`, `Fine`,
   `D.C. al Fine` on that part (the second), not the first. A mark on a staff number that is no staff
   (a list no `DC` defines, 41) no longer counts as the mark's staff copy, which hid `Vers I` there.

**Not explained.** A piano's pair of staves: NotePad writes an every-staff mark on both staves in file 7178 and file 3742 and on one in file 7014 (writing it once for every pair made 8 files' words fall, so each staff still gets a copy); not by the definition's kind (0xC0: 20 pairs both, 47 one). file 4218 (all-staves list `DC 2`, flags 0x0002): NotePad has the
marks on 9 of 10 parts, all but `Trompete` (staff 11); of 40 such marks in 39 other files 36 are once,
this is the one that is not, and no `IS`, `DC`, `Dc` or `Iu` byte differs for staff 11. `Bn` (Arial, centred;
44 missing) and `f`/`p` NotePad writes as words in piece 6912 are not
identified.
## 2026-12-18 — DECIDED: 3.x frames by layout order, hidden staves, short layer frames, mirrored copies; `instflag` bit 0 = no key (round 5)

**Context.** Four losses against NotePad 2012: file 2691 (Viol II 0 of 286, Man II 106 of 186,
Man I m. 29-34), file 6681 (606 of 1194), piece 5589 / piece 5500 /
piece 5373, and piece 4499 (pitches a fourth off).

**Decided, with the evidence.**
1. *Layout order* (`_holds_by_layout_order`). In file 2691 frames 1-483 are written measure by
   measure, staff by staff, with holes. Named frames form a long rising run (longest rising run of word 0
   over holds, measure-major or staff-major, the longer wins; at least 20 holds); frameless holds between
   two run anchors take the free frames between them when they are exactly as many and each fits its
   measure by EDU (a pickup fits by start + length). A hold off the run followed by frameless holds of its
   staff takes the free frames after it on the same terms (Man I m. 29-34 = 755-760). piece 2691 notes
   2570 -> 2953 of 2954, pitch 0.883 -> 1.000, exact 0.870 -> 1.000. Left: Man II m. 1 layer 2 (frame 2,
   1536 EDU, fits no measure).
2. *Hidden staves*. Holds of staves the score's `IU` 0 list does not show are left out of the later
   layers (file 6954 has staves 1-5, 14 unlisted that took frames); if the free frames then do not add
   up but do with every staff counted, every staff is counted again (file 2175, file 1437
   lost 0.99 -> 0.50 without this fallback).
3. *Short layer frames* (`look`). A layer frame shorter than the measure (2048 of 4096) stalled the
   cursor. Tried only when the plain reading (the two per-staff orders) placed under 0.7 of the free
   frames, the free frames are at least 0.9 of the holds, and the result adds a fifth or more; then a
   short frame is taken by the current hold when the next free frame fits the next hold, and the made
   order (4) is tried. Gating found by switching rules off per file: always on, piece 6697
   (79 frames, 90 holds) 0.79 -> 0.57, piece 7301 (59 -> 63 of 66) 0.81 -> 0.62, piece 5515
   (+1 frame) 0.83 -> 0.72, piece 6720 notes 0.98 -> 0.88, one piano file
   0.97 -> 0.63. file 6954 11 -> 216, `Jesus` 14 -> 31, piece 6466 1 -> 16, piece 5589 33 -> 62 pass.
   file 6466 pitch 0.70 -> 0.63 is the similarity ratio, not a loss: baseline had 0.55 of the notes,
   all right (2*0.55/1.55 = 0.71); now every note is placed and 0.63 of the reference's notes agree
   against 0.54. piece 5589 pitch 0.603 -> 0.59 (exact 0.62 -> 0.68, notes 0.81 -> 1.00).
4. *Global made order* (`_made_order`). Frames are created in word-3 order over all staves at once; one
   cursor over all holds is tried after the per-staff orders and kept only if it places strictly more
   (a tie broke piece 6469, piece 6587). file 6954 297 -> 597 of 599 notes.
5. *Staves filling* (`_staves_filling`). When the holds of exactly one subset of staves equal the free
   frames, only they get later layers (piece 5500: staves 1+2 = 76+77 = 153 free; staff 3 has none).
6. *Mirrored copies* (`_layers_by_shift`). Later layers are blocks copied at a fixed distance from the
   layer-1 frames, the sign flipping (piece 5500 d=42, piece 5589 d=34). Used only when the plain
   or short-frame reading does not place every free frame, the copies account for every free frame, and at least 10%
   lie on each side of their first frame (otherwise plain sequential blocks fit any alignment:
   piece 6493, piece 6459, piece 5373, piece 5504, piece 5404, piece 5510 all fell 0.1-0.5 pitch).
7. *`instflag` bit 0 (IS +22) = the staff ignores the key* (legacy 3.x only). NotePad prints a hidden
   key of 0 for such staves; we read harmony levels from C. Only piece 4499, piece 4501, `082_` (piece 4493)
   of 1426 3.x files carry it. piece 4499 pitch 0.203 -> 1.000, exact 0.000 -> 0.941;
   `082_` pitch 0.799 -> 0.894. Non-3.x files not scanned.

**Not fixed.** piece 5373 staff 2 m. 68: two layer-3 frames (4096 EDU) look like layer-2 frames. piece 5500 staff 2
m. 1 is ambiguous (115 / 117), pitch 0.43 -> 0.67 only. piece 5589: a mirrored reading (61 of 62
frames) gave pitch 0.71 but is indistinguishable from file 6954's (215 of 216), where it costs 0.4, so it
is not used. Big set words file 6954 1.00 -> 0.94 (the 597 notes now carry lyrics NotePad exports
differently) and widths piece 4499 0.45 -> 0.43 are not read causes of the placement.


## 2026-12-19 — DECIDED: layout round 6 (3.x pages by staff tops, bottom credits count up, off-paper blocks, `^‹` is the copyright)

**Context.** MuseScore, with the plugin's style (hide empty staves, spreads 0, density 1.2), gave a page
count different from Finale's on 7 of 24 files. Evidence: NotePad 2012 exports (140 + 68 + 400), the
24-file page script (`work/spacing/pages.sh`, column `d12`), `work/layout6/tools/`.

**Page counts, cause per file.**
- piece 2090 (1 against 2): our MusicXML had no `new-page`. A 3.x file stores one page spec only and
  Finale adds the pages its systems need; NotePad writes `new-page` at m. 65 (the 12th system). Fixed (rule
  1). Now 2 pages.
- piece 6599 (7 against 4), piece 64 (4 against 2), one part file (4 against 2), piece 1980 (3 against 2): our breaks equal NotePad's (same
  `new-system`/`new-page` measures, same parts). MuseScore's system is about a quarter taller than
  Finale's with two staves and lyrics, so a Finale page of five systems holds four, and each forced
  `new-page` then leaves a short page. Switching the styles `staffUpperBorder`/`staffLowerBorder`,
  `staffDistance`, `akkoladeDistance`, `lyricsMinTopDistance`, `minSystemDistance`, `maxSystemSpread`
  and `enableVerticalSpread` on the imported score changes nothing (`work/layout6/tools/variant.sh`). Not
  fixable from the MusicXML; open.
- piece 677 (6 against 5): one system per page, breaks equal NotePad's. MuseScore fits 8 measures
  on the last page's system where Finale fits 9 (stretch 0.925), so measure 41 moves to a line of its own.
  Measure `width` is ignored (thirds of ours: same page count); `spacingDensity` 1.5, `measureSpacing`,
  `minNoteDistance`, `minMeasureWidth` do not help. Open.
- piece 2691 (12 against 2): thirteen staves, 75 %. The file's own instrument list puts the staves 262 EVPU
  apart (one system is 3240 EVPU of 4107), so one system per page is what the file says; NotePad shows six
  systems on page 1 (new-page at m. 36), which its own spacing cannot hold either. No rule found; open.

**Rules.**
1. *3.x pages from staff tops* (`layout._systems_per_page`, `legacy`). The `IU` list of a 3.x file keeps each
   staff's top in the word at +8 of its 12-byte slot (piece 2691: -342, -604, ... a step of 262). A
   one-staff file's system takes `top + stack + bottom + above` of `SS`, all times page % x system %, with
   `stack` the staff's top (not +96): over 61 pages of 1-staff 3.x files the ones that held their systems
   sum to at most 0.99 of the text height, those that did not to 1.03 or more (one exception, piece 4232
   1.15), slack 1.01. With two or more staves the same sum does not separate (0.9-1.2 on both sides of 53
   pages), so no pages are inferred there; nor where one system is taller than the page (17 staves,
   piece 3632, piece 5354, piece 5373: Finale hides staves per system). After the last page spec pages are added
   until the systems run out. Sysbreaks small 0.947 -> 0.949, r2 and big unchanged; piece 4231,
   piece 4366 gain their page 2 (piece 4231 credits 0.33 -> 0.25: NotePad's page-2 text is the page number
   alone, ours the title with it).
2. *Bottom-anchored 3.x credits count up.* A block set from the bottom has its stored y *above* the bottom margin
   (`HS` 75 = `Seite` 75 EVPU above it); `default-y` is the foot of the box, 0.27 em below the baseline. 9
   of 9 blocks of 7 files (stored 27 to 150, 62 to 100 %) agree to a tenth after the change; before, only
   y = 27 did (144 - 27 + 0.86 em = 144 + 27 - 0.27 em at 12 pt). piece 2087 `Seite` -10 -> 92 (NotePad 92),
   piece 2090 59 -> 99, piece 4424, piece 3243, piece 2705.
3. *Blocks off the paper are not credits* (`default-y` above the page or below 0): a title stored 7680 EVPU above
   the top beside the real one (piece 6195 and 8 more; NotePad has one), `Seite 2` 13 tenths
   below the paper in piece 6912, piece 3491. Credits 0.806 -> 0.818 (big).
4. *`^‹` (0x8B) is the copyright insert* of File Info: 22 files carry it in a centred 10-point foot block
   (`^…` `^†` `^„` set the font, then the insert). The header holds the copyright, 64 bytes from 0x138 (14 of
   14 NotePad `<rights>` found there; piece 2691 `© `). An empty one expands to nothing and the rest of the
   block stays: `Partitur III` read `lag Musterton` (the insert ate three letters), NotePad writes
   ` Verlag  Musterton`. 21 of 22 blocks have no other words and no `<rights>` and stay unwritten. `<rights>`
   itself is not written (not asked, MuseScore shows no copyright from it).

**Credit positions** (`work/layout6/tools/credit_pos.py`: NotePad credits matched by page and normalised text,
`halign` or `justify` counted as alignment, 6 tenths tolerance). Before -> after, matched credits x / y / alignment:
small 483, 489, 488 of 495 -> 500, 506, 505 of 511; r2 177, 178, 183 of 183 -> 177, 183, 183 of 183; big 1263,
1272, 1300 of 1315 -> 1281, 1293, 1318 of 1328. Unmatched ones are text differences.

**Not done.** Page counts above marked open; piece 3632 (22 credits, scale) and piece 3367; sysbreaks of
piece 5205, piece 3066, piece 1864, piece 5307, `Partitur`
(files with a pickup: NotePad's break sits one measure after the file's `first_measure`; not looked at);
the 3.5 % of credits whose x differs.
## 2026-12-19 — DECIDED: words, dynamics and tempo of a `.mus` (round 6: lists, part files, sf/sfz, text-font letters, chord words)

Evidence: NotePad 2012 exports of 140 + 68 + 400 files, multiset of words and dynamics per file
(missing / extra by text), the converter's output of the same files before and after. Small / r2 /
big words 0.831 / 0.879 / 0.840 -> 0.887 / 0.930 / 0.892, dynamics 0.896 / 0.878 / 0.860 -> 0.931 /
0.880 / 0.955. Missing words 261 / 38 / 306 -> 210 / 20 / 144, missing dynamics 55 / 2 / 222 -> 4 / 2
/ 23. `rit.` 36 -> 10, `accel.` 19 -> 3, `decresc.` 21 -> 0, `cresc.` 15 -> 0, `a tempo` 12 -> 2,
`dim.` 8 -> 0, `Bn` 61 -> 15 (all three sets), `p` 12 -> 0, `f` 5 -> 0 (big).

1. **A list of named staves shows on every staff it names.** `_staff_list_targets` cut a list to its
   first staff when the high byte had bit 0x04. In a part file (one staff of a score's staff lists)
   that staff is usually not the first: file 4680 (staff 11, `DC`
   2 = staves 9-14, flags `0x0c02`) lost every `rit.`, `a tempo`, `dim.` and `mp` of the list; the five
   parts 9-13 of its score lost them too (NotePad prints `rit.` on each). All-staves lists
   (`0xFFFF` first) stay once on the top staff. This was the cause of nearly every missing `rit.`,
   `accel.`, `cresc.`, `decresc.` and the sf-less dynamics: they are text expressions on a staff list,
   not shape expressions (shape assignments, flag 0x20, are still not read: none of the missing words
   lives in one).
2. **A 0x04nn flag whose number names no `DC` shows nowhere.** file 677 (`0x0402`, `0x040b`,
   `0x0414` ... for 9 incidences of `Tempo di marcia`) and file 1141 (`Tutti`
   on staves 11 and 21 at measure 0, 7 incidences `0x04nn`) are copies for staves the file has no list
   for; NotePad has none of them. The first reading (low byte = staff number) put `Tutti` on two
   parts. Without bit 0x04 the low byte stays a staff number (the old rule).
3. **A score-wide copy is redundant only if the staff copy has a part.** piece 1141 assigns
   `Moderato` to staff 1 (`0x1401`) and to every staff (`DC` 10, all staves); the part file holds only
   staff 21, so the dedupe removed the one copy that shows. `expressions_by_measure` now gets the staves
   that become parts. `Moderato` appears once, `Tutti` not at all.
4. **Inline dynamic letters in a text font are words.** A lone `f`/`p`/`S` is a Maestro glyph unless the
   text opens with a font command naming a text font (`^font(Name,` that is not a `FontN`
   placeholder, or the numeric `^<0x85>nnnn` of a font that is not a symbol font), or, for text
   stored in the `DT` record, the low byte of its first word names one (the part files of
   one score: byte 2 = Times New Roman, NotePad writes `f`, `p` as words, 8 of 8). file 7189
    (`S` of S/A/T/B, font 4 = Lucida Casual) is a word too. Big dynamics 0.931 ->
   0.946 with this rule.
5. **`S` is `sf`, `§` is `sfz`.** The file cannot say (`§` and `\x8d` both read `sforzato`), NotePad can:
   `§` -> `sfz` in file 5149 7 of 7, file 4077 and file 4079 4
   of 4 each, file 4663 1; `S` -> `sf` in file 6728
    7 of 7, file 4640 1. `\x8d` has no case and stays
   unnamed. 24 missing `sf`/`sfz` -> 0.
6. **A chord suffix with text and no playback is words.** file 103 (and the piece 118 family):
   suffix `n` has no `IK` record, so no quality; NotePad writes `<words>Bn</words>` (Arial, centred)
   at the chord's place, root letter then text. `Bn` 61 -> 15 (the rest is `Bn÷`-like suffixes
   in piece 2501, piece 2235 that carry non-ASCII).
7. **Steps of a gradual tempo change are not tempo marks.** `AC` incidences within 512 EDU of the
   previous one in a measure (piece 7189: 80.0, then 79.5, 79.0 ... every 256 EDU;
   piece 7047: 11 steps 57.9 -> 41.5) are dropped: NotePad exports `<sound tempo="80"/>` and
   no other (3 `<sound tempo="60">`, one per part, and `rit.` as words). Hidden-metronome marks in
   piece 7189: 33 -> 1.
8. **A once-only mark repeats on a piano pair's second staff.** file 3850 (one part of two staves):
   NotePad writes every `rit.`, `accel.`, `56` twice, ours once. `Expression.top_only` marks the single
   copy `_place_score_wide` makes; the exporter repeats it on the lower staff of a merged grand staff.
   Words 0.882 -> 0.887 small, 0.887 -> 0.889 big (one file each: thin evidence).
   (Withdrawn 2026-12-31, see "place and wording of words".)

**Falls.** file 1082 words 0.43 -> 0.30 (big; no other file falls on words,
dynamics or lyrics, and none drops to 0 that had some). The marks of its list now reach the part and
carry the wrong text: its definitions 36-53 have keys (`DT` +0) 268-406 that skip around the pool and
`texts[cmper]` is wrong there (NotePad prints `4`...`12` for definitions 45-53, which exist in no pool
text); before, those marks were on staves the file does not have. The `DT` key reading was tried: it
agrees with the dynamics in fewer files than `cmper` (0 better, 68 worse) so it is not used.

**Not explained / open.** file 747 (`Fine` and `D.C. al Fine` where we write
`p`: `DT` keys 75-77 point beyond the pool, 19 `p` extras and 18 words missing); file 4218
 (marks of an all-staves list `0x0002` on 9 of 10 parts in NotePad, once in ours: making every
all-staves list without bit 0x04 an every-staff mark lowered words 0.882 -> 0.876 small and 0.891 ->
0.885 big, four files fell, so not used); file 5251 chords as `Fis7` words
(no `CH` records read at all); triplet `3` as words in file 6761 (20); the
`tutti`/`a2` missing in the band-template family; file 223 tempo words (`ò112`) and wedges.
`<sound tempo>` of tempo words (NotePad writes 418, we write 53 for `AC` only) is not written.

## 2026-12-21 — DECIDED: lyrics (round 7: symbol-font verses, number words, doubled hyphens)

Evidence: NotePad 2012 exports of the 140 + 68 + 400 files; per file the syllable indices the notes
carry (`lyrDataVerse` `syll`) against the tokens of the verse text.

1. **A verse in a music-symbol font is written.** file 6746 sets
   verses 1-4 in `New_1` (letters such as `t`, number notation) and assigns them to every note;
   NotePad writes all 338 of them, with `font-family="New_1"`. The reader dropped such texts as
   junk (round 5). They are now kept and the lyric carries the font, written as `font-family` on
   `<text>`: with the font installed they read as the score does, without it they show as letters,
   as in NotePad. Judgement call: a viewer without `New_1` sees `tp` under the notes. Chorus and
   section lines, numbered apart from the verses in Enigma, move above the verses in a document
   where a note would carry two lyrics of one number (verse 1 and chorus 1 on 27 notes there).
2. **A verse number is not a syllable of its own.** `1. Mus-ter` (ordinary space): the notes take
   syllables 1 and 3, never 2 (30 of 30 verses in 7 files); NotePad writes `Bit` on the first note
   and no `1.`. Likewise the range `1.-4.<NBSP>Ei-ne`, also in the middle of a text (piece 6726:
   indices 1, 3 and 11, 13). The number's index now sings the next word.
   The verse number is lost on those notes, as in NotePad (with a non-breaking space it stays).
   Corrected in "lines 6": only where no note takes the word itself.
3. **A hyphen that opens a word, or doubles, is no syllable.** `Zei - le`, `im <NBSP> -mer-zu`,
   `ge--we-sen`: the empty part took an index and shifted every later syllable by one (85 syllables
   of piece 7288 read as empty text, the last index of 12 verses never assigned). Now
   the hyphen only marks the syllable before as continuing; the token count equals the highest
   index assigned in the verses checked (piece 4401, piece 7189, piece 6286,
   piece 6681, piece 6261, piece 4912).
4. **Not changed: the zero-width-space lyric.** The U+200B lyrics of piece 6720
   and nine other files are not read from the file: they are the hidden placeholder `_with_extension_roles`
   writes on the note that ends a melisma, so MuseScore stops the line there (checked by rendering
   in round 5). Removing it would run the lines on to the next syllable; the comparison counts them as extras.

## Round 7: page text (credits)

1. **Windows-1251 words among Latin ones.** `_decode` tested the whole text, so `Nr.5 <cp1251 О примере>`,
   `nr. 111 <cp1251>` and `<cp1251>: memorando` stayed cp1252 mojibake (7 files: piece 98, piece 107,
   piece 103, piece 3846, piece 3850, piece 5505, piece 5515; font `NimbuSanLCY`, a
   Cyrillic font with cp1251 bytes). The words with no ASCII letter are now tested as a group and read
   as cp1251 if that is Cyrillic; Latin words next to them stay.
2. **A trailing `^lyrics` is no text.** Page blocks `Seite 1^lyrics`, `31.  ...^lyrics`,
   `Melodie: ...^lyrics` kept a caret in the body and were dropped (piece 2988, `31 O ich`, piece 4167,
   piece 4698). A bare command at the end of a page block is removed, as for staff names.
3. **`^flat()` in a page block is ♭**, as the numeric dialect's `^’` already was (`Tenorhorn (B^flat()) 1`
   lost its flat; 12 of the 12 blocks with the insert).
4. **A 3.x file with no `PS` gets its page from rows 14, 15, 16 of list 65534** (height, width,
   margins) at 82 % (NotePad's `<millimeters>` 6.9427 in both files). piece 1939 and piece 4064: page
   size and margins equal NotePad's to the unit, credit positions to a tenth. Orientation and margins
   come from the rows, not guessed.
5. **A credit past the paper's right edge is not exported** (4 of 4 in the three sets: the two letters of
   piece 7047, a date in piece 2612, `nr. 2` in piece 4584), as with a y off the paper.

**Not changed (NotePad's limit, text is real):** verse and chord blocks between the systems of piece 42
(NotePad drops the long blocks inside its own music band as it drops short ones), piece 599
(three blocks 58 to 118 tenths above the margin), file 3425, piece 4481 `Seite 1`, `mandola`
in piece 3955; `q`/`v` and the title of piece 4385 are in a font (`RussianRome`) NotePad
cannot map, it writes the credit with empty text. **Page numbers on pages 2+** follow the page count: our
pagination (not the credits) differs from NotePad's in every file of that list (e.g. piece 5354 19 pages
in NotePad, none found by us: the system is taller than the page); a header is written on every
page we have. piece 98's header is one `HT` string (`-Nr.5 ... -#-`); one credit is what Finale prints.

## 2026-12-19 — DECIDED: layout round 7 (page fit with system gaps, alternating page numbers)

Evidence: NotePad 2012 exports of 140 + 68 + 400 files; the fit was measured on the 324 pages (not the last)
whose first system the file fixes and whose next page's first system it also fixes (`n` systems known).

1. **Page fit gap.** A page takes systems while `sum(stack + above + max(top, bottom of the system above))`
   stays within `(height - top - bottom) / scale`, with the later pages' margins (only pages after the first
   are fitted) and slack 1.0. Right on 293 of 324 pages; the old `stack + top + above` at 0.96 on 259
   (pages 2 and on: 195 of 202 against 185). Slack plateau 0.97-1.01. Alternatives measured: `top + 0.5 * bottom`
   291, `max(top, bottom of the same system)` 294 at 1.02 (less stable). Sysbreaks small 0.949 -> 0.957,
   r2 0.985 unchanged, big 0.954 -> 0.962 (14 files up, 1 down). piece 1864's and piece 5307's page break
   (now at 23 and 48), piece 6427, piece 6750, piece 6638 are right.
   Falls: file 2465 1.00 -> 0.50 (four systems on one page in NotePad; the `stack` 664 we take from the
   instrument list is the full list, NotePad hides empty staves per system; the gaps (96, 200) push the sum
   over the page). No other file falls.
2. **Page-number blocks with align bits 0x10** (31 blocks in 14 files, all page numbers from page 2 on, flags
   0x810 / 0xd50) are NotePad's "left on even pages, right on odd pages": `align="alternate"`. Odd: right
   edge of the text area whatever x; even: x from the paper's edge (328 EVPU -> 178 tenths in piece 838,
   piece 1141) but not inside the margin (x 0 -> the margin: piece 811 page 2).
   The odd right edge is within 3 tenths of NotePad's (1209 against our 1212 and 1352 against 1346 in the two
   files whose x is 328; the cause of the 3 and 6 is not known). Matched credits with x right: small
   500 -> 509 of 511, big 1281 -> 1293 of 1328 (1330 matched), r2 177 of 183 unchanged. y unchanged.

**Causes found, not coded.**

- **Systems NotePad re-fits** (piece 5205/`009`, piece 3066): NotePad's system holds one measure
  more than the stored `nextMeasure` says, and every later system starts one measure later with the file's own
  count. In piece 3065, system 2 (stored 11..14, stretch 130.14 %): the five unstretched measures sum to
  2202 space units and the four stored ones times the stretch to 2202.07; NotePad exports the five at stretch
  1.007, so it admits a system that fills the line to the unit where Finale stopped at four. `005`: 11 measures
  at stretch 1.025 where the file has 10 at 114 %. 359 of 360 systems of a 60-file sample keep the stored end,
  so the stored end is the right default; a greedy refit with our width model (41 + 17 per accidental + 30)
  names the stored end for only 215 of 361, and the ratio "unstretched widths with the next measure / line"
  is under 1.0 for 800 systems that NotePad does not extend, so no rule separates the 5 systems that grow.
  The measure numbers also differ in `005`: we write 0, 2, 3 ... (pickup, then the file's number), NotePad
  0, 1, 2 ... (the pickup does not count). That is harmless in MuseScore, which numbers by position.
- **one score (piece 2388), piece 5307 after measure 52, piece 1864 page 2 at 23:**
  `Partitur` has new-page breaks only (ours 5, 9, 15, 21, 27 and NotePad 6, 13, 18, 24: the page fit is off by
  one to two systems with the stack from the instrument list; a pickup file with 3.x-sized systems); piece 5307:
  NotePad packs the pages' systems with 7 measures where the fit gives 5; piece 1864: page 1 holds 9 systems
  in NotePad, the fit says 10 (3610 against the room of 3793 and 3249 for nine; the bottom margin stored 0).
- **Scale.** piece 3367: page 85, systems 90 (six placed) and a trailing empty record at 100; NotePad exports
  0.85, neither page x system (0.765) nor the page alone for piece 7189 (page 100, systems 85, trailing 100
  with a stretch: 0.85 = the placed system). Of 20 other files with both under 100 the product is right in 20.
  piece 3632: a 3.5 file, pages 65 (five) then 82, every system 100; exported 1.0 (8.4667 mm). The reduction of
  every other file agrees. Both stay open; the 22 piece 3632 page titles at x differ by the same 113 tenths
  (our page reduction in the credit x).
- **Remaining credit x** (after the change, 2 + 0 + 38 of 2024 matched): piece 3632 (22, the scale above),
  piece 3367 title (-67, the scale), 14 centred page numbers on odd pages 36-83 tenths right of ours
  (`1DAD_1`, piece 1034, `2857_1`: even pages agree; the shift is not the margin difference
  nor half of it), piece 3419 (13-25), `Partitur` page 4 x -48, piece 2474 (-7, -57).
- **MuseScore page counts** (item 4): piece 64 renders on 4 pages in MuseScore with the plugin's
  `d12` style and NotePad's export has 3 pages (2 `new-page`) as our file does. Lyric spacing styles
  (`lyricsMinTopDistance` 0, `lyricsMinBottomDistance` 0.5, `lyricsLineHeight` 0.8) and `maxPageFillSpread` 0 /
  `maxSystemDistance` 5 gave 4 pages as well: the page count there is not the lyric distance.

## 2026-12-21 — DECIDED: later layers are named by `LL` rows (`_layers_by_links`); order readings are the fallback

**Context.** The unfinished `_layers_by_marks` (57596a8) chained free frames and gave the chains to the staves
by rhythm, then by whose first layer comes first in the file. Files whose staves share a rhythm fell:
file 6679 (pitch 0.99 -> 0.45: staff 1 and 2 got each other's layer 2), file 5410
 (0.94 -> 0.48), file 1437 (0.89 -> 0.47), file 5409,
file 1758 (exact 1.00 -> 0.10; the alignment dropped the last, shorter frame and shifted the
rest by one hold: a tie that skips the earlier hold).

**Evidence.** The file says which frame is whose. Details rows `LL` (68 in the 34-hold piece 6679)
are keyed `(n, k)` with `n` the creation number of a hold (`GF` word 3) and `k` a layer index; word 0 is the
frame, word 3 repeats `n`. LL(1..17, 1) = frames 18-34 and LL(18..34, 1) = 52-68 there: staff 1 owns the
first chain although its rhythm repeats staff 2's layer 1 slightly better (12 of 17 against 10), and a
register tie-break was not needed. piece 1758: LL(89, 1) = frame 2 for its measure-6 hold.
Over the three sets: 164 of 606 files, 11,965 rows with a frame, word 3 = `n` in every one. The same
reading, tried first, over the three sets against the r7lc baseline (notes/pitch/exact means):
r2 0.981/0.968/0.952 -> 0.999/0.999/0.991 (no file down); small 0.993/0.992/0.970 -> 1.000/0.997/0.977;
big 0.989/0.990/0.968 -> 0.996/0.995/0.975.

**Decision.**
1. A hold takes the frames of its `LL(n, 1..3)` rows into its first free `frame2`..`frame4` slots, when `n`
   is unique among the holds, the frame exists, no hold names it and no other hold claims it. If any hold
   gets one, that is the reading; no gate on the number of free frames applies.
2. Not touched: `_layers_by_marks`, the gated readings (fallback for holds with no row, files without `LL`),
   and the `whole_only` rule of `_layer_fit` (a hold without a first frame takes no shorter frame; it is
   what a synthetic test keeps, and with `LL` the one real case of it, `Partitur - 008`, no longer needs
   it).
3. Judgement: a file with `LL` rows for some holds and later layers for others (not seen) would lose the
   others' layers; no file of the three sets does.

**Falls that stay (checked).** piece 1034 notes 0.95 -> 0.94 is not a later layer:
it is the positioned rests of 57596a8 (13 entries become rests; in all 11 measures where our count changed
it now equals NotePad's, the ratio falls only because ours was already 106 notes short of 2031).
file 3863 pitchdur 0.866 -> 0.863 with notes 0.963 -> 1.000, pitch and exact up: the new measure-23 notes
equal NotePad's; the sequence match is cut by a block of 4 chords NotePad has in measure 19 and we in
measure 10 in both versions (not a layer). file 3632 dynamics 0.955 -> 0.944: dynamics 89 -> 90 against
NotePad's 85, with 195 notes now present (notes 0.968 -> 1.000, pitch 0.938 -> 0.967).

## 2026-12-21 — DECIDED: Finale 97 files take the 3.x paths (`_is_3x`)

`mus_document._is_3x` is true for every release the header names except `98`: Finale 3.5, 3.7 and 97
share the one-record `GF` layout (frame in word 0, clef in word 1, creation number in word 3) and
the raw pool kinds, so everything documented as "3.x" in the code and in
`docs/formats/mus-3x-container.md` applies to Finale 97 as well. Finale 98 names its release the
same way but belongs with 2000-2003 (`_frame_base`). In the full survey all 491 Finale 97 files
convert.

## 2026-12-26 — DECIDED: words drawn by articulation shapes, and Cyrillic-charset text (round 8, brass band)

**Evidence.** NotePad 2012 exports of the brass-band folder (1,123 files). `a2` (957 missing) is in no pool of
the file as text: `IM` (articulation, entry detail) names an `IX` whose word at +32 is a shape (`SD`); the
shape's `SL` list is `os fs cd cd ts` and its `SB` data holds the font number and the characters (`a`, `2`).
NotePad exports each such use as `<words>` on the entry (3 of 3 `a2` in file 188 at the `IM` entries;
`Solo`, `Tutti`, `.` the same). Shapes of other instructions (lines, curves) and shapes in a symbol font
(`Maestro`: `Ùi`) stay articulations.

**Decision.** `_text_shape_articulations` reads text-only shapes in a non-symbol font; their `IM` incidences become
staff expressions of made-up numbers (20000+IX). An `FN` row's first byte is the Windows charset: 0xCC (204) means
Cyrillic, and an expression's inline text in such a font is read as cp1251 (`\xe02` -> `а2` in 8 of 8 files; charset 0 files
keep `à2`). In a *shape* of such a font NotePad writes a character above 0x7F as `0` (`02` in 3 of 3 files).

**Result.** Words in the folder 0.695 -> 0.771, 110 files up, none down.

**Open.** `rit.` (228, 36 files), `fine`, `tempo 1`, `moderato`: band-template files whose `DY` ids exceed the
shipped library (piece 643: ids 46-58 are per-staff copies with flags 0x04nn; NotePad shows
one copy per mark, we none and the pool numbering of ids > 45 matches neither cmper nor key). `a2` in
piece 720 (an Arial 6 text block, no record found that places it). Extras `cresc.`, `refrain`
not examined.

## 2026-12-26 — DECIDED: `TP` tuplet details of 3.x and 2000-2006 files, and tuplets end at their frame (round 9, exact events)

**Context.** `exact` (share of (measure, onset, pitch, duration) events found in both files) was 0.974 over
the 7,375 comparable files, 542 of them under 0.9. In **389 of the 542** our export had no `<time-modification>`
at all while NotePad's had up to 250; a 3:2 triplet sounded for its written length and every later onset of its
measure moved (file 6473: ours `1 + 1/2`, NotePad `2/3 + 1/3`).

**Evidence.** `_rows_details` (the 3.x and 2001-2006 reader) made no `tupletDef`: only the 2011 reader decoded
tag 1072. The old files carry the same record as a `TP` detail, keyed `(0, entry number)` (file 6473: 14 of 14
keys are entries that start a run of 1/3-length notes), three 10-byte incidences. Its first four words are
`symbolicNum symbolicDur refNum refDur` as in the 2011 record (`03 00 | 00 02 | 02 00 | 00 02` = 3 x 512 in the
time of 2 x 512 in every sample; the remaining 22 bytes are position and bracket data, not read). `_rows_tuplets` makes
them `tupletDef` records; the shared `tuplets_by_entry` and `sounded_durations` then work unchanged.

A second cause turned up on the way (file 811, measure 2, layer 2): `.mus` entries are one
doubly linked list for the document, so a measure's last tuplet that is shorter than its span (two eighths of a
3:2 before the barline) went on scaling the first rest of the next frame. NotePad leaves that rest alone, as a
tuplet cannot cross a barline. `sounded_durations` takes the optional `frames` map (entry -> (staff, measure,
layer)) and drops the running tuplets when the frame changes; `build_score` passes it. Without `frames` the old
behaviour stays (public API unchanged).

**Result.** On the 542 files under 0.9 (baseline e794cc5): 371 are now exact (0 differing events), see the round 9
report for the all-file means. Tests: `tests/enigma/test_mus_row_tuplets.py`, `test_tuplet.py`.

**Open (groups of the 171 files still under exact 1.0 among the 542; examples, counts of files).**
- 56 octave/pitch: transposing staves and 8-below clefs (file 1418 staff 4, from measure 6, every
  note 12 semitones off). Not a rhythm cause; belongs to the transposition work.
- 52 NotePad expands a trill or tremolo into repeated short notes of durations like 61/512 and 163/512
  (file 455 measure 3: 15 notes of pitch 81 against none of ours). Playback data, not notation; no change.
- 14 voice 2: an entry with flag 0x20000000 (`CNTLRBIT`, "V2 launch") followed by entries with 0x10000000
  (`CNTLBIT`) is a second voice that runs over the launcher (file 5506 m16: entry 195 is a rest of 1536 EDU, entries
  192-194 are three eighths; NotePad writes the eighths in voice 3 from onset 3/2). The pool is one list, so we play
  them after the launcher and the measure overflows. Not built: it needs per-event onsets in the IR (14 of 171).
- 13 NotePad splits one of our parts into two or merges two (file 1445 1 vs 2 parts), same notes in total.
- 10 ours has notes NotePad lacks (percussion staves and single-line staves, file 764),
  7 where NotePad has no notes at all (those are NotePad's gap), 6 other pitch differences, 13 mixed.

## 2026-12-26 — DECIDED: an inline expression text in any symbol font of the file is a symbol (round 9, extra words)

**Evidence.** Round 8's extra words (ours has them, NotePad's export does not: 2,832 over 623 files, all files) were
split by cause. The biggest single group is `u` (255, 31 files): the fermata, a Maestro/Petrucci glyph. file 3742
sets it in `Petrucci` (font 6: the low byte of the `DT` definition's first word, `0x1C06`) and the old rule trusted that
byte only when it was 0 (Maestro). NotePad writes none of them as words. In the 89 files with a one-letter word in the
list, 31 words scores rise and none falls.

**Decision.** `_in_symbol_font`: an inline text takes the low byte of its definition's first word as its font number and
is a symbol when the *file's own font of that number* is a symbol font. A byte that names no font, or a text font, does
not count (the caution that made the rule font-0-only: piece 154 differs per
definition).

**Tried and dropped.** Piecewise key-to-pool offsets (the offset steps up with the keys, fixed by the dynamics along
the way, so that piece 4836 reads `decresc.`, `ritenuto`, `tutti`, `a2` as NotePad does): right in that
file, but on the 1,175 files that have an expression pool 2 rose and 17 fell (piece 828 1.00 ->
0.25, piece 625 0.67 -> 0.00), because a long run of equal copies in the pool makes the offset
ambiguous. Not merged.

**Open.** What marks the rest of the expressions NotePad does not draw: no byte tested separates them (DT kind, flavour,
level, key bytes, DY flag bits, ED flag word, staff byte `IS+23`, text-repeat flags: the most frequent classes below).
So `read_score` has no `extra_words` option yet: an option needs a mark.

## 2026-12-26 — DECIDED: multi-measure rests (`XI`), scaled justification, justified last system (round 9, widths)

**Evidence.** Baseline widths 0.790 (3,399 of 7,281 files under 0.9). Of the 66k measures that disagreed, 27.6k
were measures NotePad exports with `width="0"` (2,262 files): the bars folded into a multi-measure rest
(`<multiple-rest>` on the first bar). 26k more were measures we left without a width: systems whose stored
widths "overflowed" the line because the folded bars' stored space was counted (124 of 150 sampled files).
The folds are stored: row `XI` (cmper = first bar, word +2 = first bar after the rest, +0 = the rest's width,
equal to that bar's `MS` width in 234 of 277). The bars `cmper+1 .. +2-1` equal NotePad's zero-width bars in
500 of 500 sampled files, Finale 97 to 2006. (A guess from "every staff silent" fell over: whether a file folds is
a per-file fact, 59 of 390 files in one folder have rests but no `XI`, and NotePad folds none there.)

**Decision.**
1. `XI` rows become `multiMeasRest` records; `folded_bars` gives the bars; they export `width="0"` and take no
   space in `_measure_spaces` (this also corrects the fill rule that finds a system's end).
2. A system with no stored stretch is *scaled* by one factor to fill the line, not grown by an equal amount
   (`DERRUF*` 0.785 -> 1.000, piece 164 0.933 -> 0.961, none worse). This replaces the "same amount" rule of
   round 4, whose one example is also within 10 % either way.
3. The last system (no stored end, no stretch) runs to the last measure and fills the line like the others: in 45
   of 60 sampled files the exported widths of it sum to exactly the line.

**Left alone (NotePad recomputes a layout the file does not store).** Files with no system records, or one record
for a whole piece (file 2631, file 1397: NotePad re-flows and its widths include
spacing the file does not hold); systems whose end the fill rule gets wrong (file 1376:
3 bars per system, ours 4).

## 2026-12-26 — DECIDED: `<multiple-rest>` is written, first part only, and belongs to the layout option (round 9)

**Evidence.** NotePad writes `<attributes><measure-style><multiple-rest>N</multiple-rest></measure-style></attributes>` on
the first bar of each multi-measure rest in 2,328 files, N = the bar count (`XI` word +2 minus the bar). In the 157
exports with two or more parts it is in part 1 only (0 in the others, 157 of 157); it never writes a closing
`<measure-style>`; it sits after `clef`/`transpose` (schema order). MuseScore 4.4's importer (`importmxmlpass2.cpp`,
`measureStyle`) accepts a count above 1, switches on the score-wide style `createMultiMeasureRests`, and breaks the
rest at that bar and at the bar after the count; with notes in the folded bars it still sets the style and the break.
Not run in MuseScore here.

**Decision.**
1. `Measure.multi_rest` (first bar of the first part) is set from `XI` rows and written as NotePad does; bars
   of the rest stay in the output with their rests and `width="0"`.
2. It belongs to the **layout option**: in Finale the folding is a display setting of the score or part, and in
   MuseScore it flips a score-wide style that changes every page. `--layout no` writes neither the widths nor the
   `<multiple-rest>`, leaving the bars as plain measure rests.
3. Where an `XI` row sits over bars that hold notes (file 4331: the first part plays bars
   10-17, the second part rests), NotePad still writes it; so do we.

## 2026-12-26 — DECIDED: extra words fixed as bugs, no option (round 9, words9)

**Evidence.** Round 8's extra words (ours has them, NotePad's export does not) are not marked by any flag, so the user decided
they are bugs, not a checkbox. Causes found in the bytes, in order of size:

- **Tempo marks set in a music font** (`qИББЄ`, `ò112`, ...) are `<metronome>` in NotePad's export (126 files, 216 marks), never words.
  `enigma.metronome` reads the bytes (digit codes, dot, `q. = q`, parentheses; `docs/formats/expressions-and-dynamics.md`). The
  mark is printed (no `print-object="no"`), a dot set apart by two spaces is not read (`q = q  k`, file 2216, exported as nothing; `q = qk` is a metronome with the dot on the second unit), `<sound tempo>` is the playback word times the first unit in quarters, and the hidden
  metronome of the Tempo tool is not repeated where a mark carries the same tempo. Units other than the quarter (`w h e x`) are
  untested: no mark in the corpus uses one.
- **Entry expressions with bit 15 of the `ED` flag word clear** are not drawn (see the formats file): this is what put the extra rehearsal
  letters `a`-`e` in piece 1999 and its family. Entry expressions of kind 0x08 with a lone letter/number are now
  `<rehearsal>` as the measure ones are (they were words, in any case).
- **`sp` / `fsp`** Maestro letter runs: `sp` -> `<p/>`, `fsp` -> nothing.

**Not solved (left as it is, with the evidence).**
- *Per-part copies of "every staff" marks* (piece 3630: 5 marks x 15 parts, NotePad prints them on part 1 only; the
  single-part `Orgel` file prints none). Across 570 files the low byte 0 / flag 0 means "all parts" (1,982 marks against 42 'one'
  and 47 'some' in 26 files); no byte tested (DT kind and key, `DC` lists, `IS` staff bytes) separates the exceptions.
- *Text repeats not drawn (piece 2167, `RU` flags 0x3C41 and 0x3801)*: the flag word is not predictive (0x3C41 shown 12, not shown 15;
  0x0001 238/330), so no rule was added.
- *Wrong pool text for a definition* (piece 1095, `Waldhorn (F)`: `cresc.` for `animato`, `refrain` for `vers`;
  ~600 of the remaining extras): the pool holds runs of copies and the key gaps do not line up; no rule that holds in the bytes was
  found, the piecewise fit stays dropped.
- *Metronome on a grand staff* is repeated on the second staff like every other score-wide mark: NotePad writes it twice (both `<staff>1`) in
  piece 4360, piece 5427, piece 5462. One exception seen, piece 2474/`one file/`piece 2473 (DY flag word 1): once; dynamics 0.94 -> 0.89 etc. in those 3 files.

## 2026-12-26 — DECIDED: 8va/8vb lines (`Sx` 5 and 4), the written octave of upward transpositions, tenor staves, 8-below clefs (round 10, pitch)

**Context.** 224 of 7,395 files had `pitch < 0.99` or `notes < 0.9`. Grouped by what differs from NotePad's
export at the same measure and onset: 83 files octave-only (+12/-12 on some or all notes), 5 other pitch
shifts, ~100 with notes we lack or have extra (second voices, part order, NotePad writing no notes:
`voice10`/`pages10`'s ground, not pitch). The octave group splits by cause, all in the bytes:

1. **8va and 8vb lines (75 files).** `Sx` type 5 and type 4 are laid out like a hairpin (staff +6, measure +8,
   EDU u32 +10; the end's measure +38, EDU +40). The number of type-5 shapes equals the number of
   `<octave-shift type="down">` in NotePad's export (type 4: `up`) in 7,331 of 7,395 files; the 64 others
   have the shape on a staff the export does not show. In file 3632 the shapes' measures (31-39, 265-273,
   304-312, 343-351 on staves 6-8) are exactly the measures where our pitch is 12 below NotePad's. NotePad
   writes the notes under a line at their **sounding** pitch (8va +12, 8vb -12) and the line as `<octave-shift
   size="8">`. **Decision:** read both types (`octave_shifts.py`), move the notes whose onset lies from the
   line's start to its end (both included) by an octave, and write `<octave-shift>` start and stop. Result
   on the 172 files with a shape: pitch 1.00 on file 3632 (0.967), piece 2367 (0.960), file 1854
    (0.354) and 154 more; pitch falls in file 6666 (1.000 -> 0.997): its two shapes on a shown
   staff (measures 4 and 8) are not in NotePad's export, no byte of them differs from exported ones.
   **Unverified:** whether the end bound is inclusive (no case at the boundary in the sample), and sizes other
   than 8 (all 113 exports with a line use 8; types 6 and 7 of `Sx` were not identified).
2. **Upward transposition by less than an octave (E-flat clarinet, interval -2; 29 parts, 15 files).** The
   2026-12-15 rule gave upward intervals only their whole octaves and flagged the E-flat clarinet as open.
   With the corpus: concert tonic C or D needs -7 (ours was +12 above NotePad, 16 parts), tonic E and up
   needs 0 (46 parts correct): the same `7 * ((tonic + interval) // 7)` as for downward intervals.
   **Decision:** one rule for all intervals. Fall: file 3865 (1.000 -> 0.18): the word 0x0F02 reads as
   interval -4 / alteration +2 (4 steps for 10 semitones, inconsistent) and NotePad ignores it altogether
   (no `<transpose>`), so the old rule happened to match; **left open:** reading inconsistent words as none
   (the 2026-12-15 consistency rule was rejected on 16 other files).
3. **Tenor staves, word 0x?0F9 at `IS+20` (3 files).** Read as interval 3 / alteration -7 it was dropped
   (`_MAX_ALTERATION`). NotePad exports file 5467 (0xA0F9) and piece 1417 (0x20F9, 2 files) with an
   octave `<transpose>` and the pitch an octave below the stored one, as for the octave word 0x0E40. **Decision:**
   low 12 bits 0x0F9 = interval -7. Pitch 0.52 -> 1.00 and 0.85 -> 1.00 (x2).
4. **8-below clefs, Maestro character 86.** The 2026-12-17 rule (clef byte `IS+13` set: write the octave
   below and add `<transpose>` +1) matched NotePad on one staff (file 5467, which is case 3) and was wrong on
   17 of 18 staves with the byte set (piece 1501, piece 4841, piece 2246, piece 5460, piece 2180,
   ...: NotePad writes the pitch as stored). **Decision:** pitches under an 8-below clef stay as stored, the clef
   only gains its octave sign, and character 86 is a G clef (it had no sign, so no clef was written at all for
   the staff). Pitch 0.954 -> 1.000 (piece 4841), 0.929 -> 1.000 (piece 1501), and so on.

**Left open.** file 2815 / file 2809 (staff 4 with `IS+23` = 0x80: NotePad 8-9 semitones below the stored
pitch; 0x80 sits on 270 staves, most without a fault); file 3513 (NotePad exports a
B-flat clarinet for a staff that stores no transposition word); clef signs (about 380 parts have no clef
written where NotePad has one, 100 parts get a G clef where NotePad has F or C: the clef table and the 3.x
fixed clefs, not scored); file 629, piece 125 (parts matched in another order).

## 2026-12-26 — DECIDED: a second voice (V2 launch) is a `Voice` with an offset (round 10)

**Evidence.** Scan of all 7,398 index files' entry pools: 111 files carry entries flagged 0x10000000 (`CNTLBIT`, 3,236
entries) and 0x20000000 (`CNTLRBIT`, "V2 launch", 1,295 entries); round 9 had counted 14 of them under exact < 0.9 only.
Frames show the pattern `launcher, voice-2 run, ...first voice again` (file 5506 staff 4 m15: entries 180, 181 (two
chords), 182 = launcher (a note of 1024 EDU), 184-185 = voice 2 (512 each), 183 = first voice). NotePad writes the
voice-2 run **from the launcher's onset** (`<backup>` to it), with its own voice number, and the first voice goes on at
the launcher's end (after the run, in chain order: `11111 backup 22 11`). The launcher keeps its own duration in
the first voice (a rest of 1536 in m16). Voice number: after every layer the staff uses (voice 2 on a staff with layer 1
only, 3 where layer 2 exists: file 5506 P1 voice 3 / P2 voice 2).

**Decision.** The IR gains one field, `Voice.offset` (fraction of a whole note from the measure start, default 0). A
measure may hold several voices of one number. `to_ir` splits a layer at each V2 run into pieces (the first voice
before and including the launcher, the run, the first voice after it), each its own `Voice` in chain order with its
offset; the exporter writes `<forward>`/`<backup>` to each voice's offset. Smaller than per-event onsets: onsets are
only ever needed at the start of a run, and everything else (beams, slurs, lyrics streams by voice number, tuplets)
stays per piece. The entry reader surfaces the two bits as `v2Launch` / `voice2` fields. A `voice2` entry with no launcher
before it stays an ordinary entry of its layer (not seen in the corpus).

**Open.** More than one V2 launch per measure each becomes its own piece with the same voice number (works, not
checked against NotePad for overlap); a staff with more than four voices in total is not capped.

## 2026-12-28 — DECIDED: 3.x systems with their own staff lists, and the lone stale system (round 12, pages)

- **3.x `IU(n)`, 0 < n, is system n's staff list.** A 3.x file that optimises keeps one `IU` record
  per system (same number as its `SS`), and bit 0x4000 of the `SS` flag word (sixth word) is set
  on exactly those systems. The lowest staff top in it is that system's height (piece 7014:
  12 staves to 2932 EVPU in `IU(0)`, 8 to 2139 in `IU(1)`, and NotePad puts two systems on a page).
  Where every system placed has one, the page fit works with any staff count, without `PO`.
  Over the 293 non-final and final pages of systems with own lists the existing sum
  (`stack + top + bottom + above`) is right on 263. The pages fitted are those after the first, so
  page 2's `PO` margins count (piece 7189: page 1's top is 1675 under its title, the
  others' 144). Where only some systems have one, nothing
  changes (piece 4693: the fit would add five pages NotePad lacks).
- **A lone system that ends before the piece does is reflowed** from measure 1 with its spacing
  (piece 1989, piece 6823, piece 3633: one record, measure 1 or 1-2, stretch
  321 %; NotePad puts two or three measures on every line).
- **Not done.** Multi-staff 3.x files without own lists still get no inferred pages: fitting them
  with `IU(0)` (stored page starts kept) lowered 147 files and raised 13; with the view's list
  (preference `23` +8) 108 and 13; only where one system is all that fits, 10 and 8. NotePad
  shows 2 systems where the sum says 1 (piece 1654: 1.24 of the page) and no byte that
  separates those pages was found. Carrying the flow past the last stored system (piece 1551)
  lowered 5 more files than it raised 1.
- **Result** (all files): sysbreaks 0.956 -> 0.957 (4 up), widths 6 up, credits 3 up, nothing down.

## 2026-12-28 — DECIDED: Tempo-tool changes print nothing; tempo definitions are no dynamics; pool tempo marks (round 11, dynamics)

**Evidence.** 284 of the files had `dynamics` < 0.95 against NotePad.

- **Tempo tool (`AC`).** We wrote each change as `<metronome print-object="no">`; NotePad's exports hold 216 metronomes, all
  printed, and match 1 of our 323 hidden ones. The bytes are playback, so no notation element is written: a `<direction>` with an
  empty `<words>`, the `<offset>` and `<sound tempo>`. This replaces the hidden metronome of 2026-12-15. MuseScore 4.7.5 makes the
  same invisible tempo element and the same MIDI tempo from it; a bare measure-level `<sound>` was not used because MuseScore
  ignores its `<offset>`.
- **Tempo definitions with a dynamics glyph.** A 2001-2005 `DT` whose kind byte has the tempo bit (0x10) but whose text resolves to
  a lone dynamic (piece 1082, piece 848: definition 44, tempo 110, pool `P`) is
  not written as a dynamic: of 44 score assignments of kind 0x10 with such a text, none is in a file where NotePad has as many of
  that dynamic as we wrote. The text itself is
  wrong (NotePad shows `Moderato`); finding the right one is the open pool-numbering problem.
- **Pool tempo marks.** A music-font mark in the text pool may hold a size command between the note and `= 100`
  (file 1345: `q^†..ÈÁ¼¼`). The printed characters are now parsed as the inline bytes are.

**Result (7,395 files).** `dynamics` 0.961 -> 0.973 (107 up, 1 down, 41 files with only hidden metronomes leave the feature),
`words` 4 up. Down: piece 1230 0.37 -> 0.16: 48 marks of kind-0x30 definitions removed from measure 39, where
NotePad has none; they had matched NotePad's marks elsewhere by count only.

**Left open.** A grand staff repeats a metronome assigned to the score with flag word 0 where NotePad writes it once (12 files seen,
piece 2474, piece 2472, piece 2473 differ from ours); what the flag word means is not known, so no rule. Extra dynamics from a
wrong pool text (piece 748, definition 46), from kind 0x20 and 0x08 definitions (mixed against NotePad), and
per-part copies in part files.

## 2026-12-28 — DECIDED: the staff's clef byte, the program's clef table, set-to-clef transposition (round 11, clefs)

Found against NotePad 2012's `<clef>`s (feature `clefs`, 7,388 files).

1. **The row-era `staffSpec` never carried `defaultClef`.** `IS+12` was documented but not read, so every
   measure without a frame hold before the first one got clef 0: bass parts opened in treble and changed
   to bass at their first note. **Decision:** read `IS+12` as `defaultClef`.
2. **Finale 98 and 2000 store no clef table** (no `^95`), so no clef was written at all (about 2,400 files).
   The 2001-2006 files carry the same 15 entries (432 of 601 sampled identical; others differ only in
   slots 4/7 sign-extension or in trailing custom entries). **Decision:** use that table where `^95` is absent,
   3.x included (it replaces the four-entry 3.x table: indices 4 and 5 showed as percussion and G 8 below
   in NotePad and had no definition).
3. **Characters 214 and 139** are percussion clefs, **116** an F clef 8 below, **160** a G clef 8 above; a
   Mac file can store them sign-extended (`0xFFD6`).
4. **Set-to-clef transposition.** Bit 15 of the transposition word (`IS+20`; `0x8202` tenor horns,
   `0x8000`) means the written part shows the clef at `IS+13`, although `IS+12` and every `GF` say
   bass. 192 of 192 `0x8202` staves with `IS+12` = 3 and `IS+13` = 0 are G2 in NotePad; without the bit
   (`0x42`, `0x1c0`, `0x4000`) NotePad shows `IS+12`. **Decision:** with the bit, `IS+13` replaces the
   staff clef and every frame hold's clef. A mid-piece clef change on such a staff was not observed.

**Open.** A handful of percussion and 8-below parts still differ, a few lower grand-staff clefs are missing,
and `GF` clefID 0 is still taken as clef 0 where NotePad may carry another clef.
5. **Clef lists.** A hold with `GF+2` (3.x: `GF+8`) bit 10 names a `CE` list, not a clef; read as a clef index it gave
   C3/C4/percussion where NotePad has G2/F4. **Decision:** the list's first clef is the measure's, the
   others are exported as `<attributes><clef>` before the first note of the first voice at or after their
   position (a change inside a held note moves to the next note).

## 2026-12-28 -- voices, hidden entries, clef list positions (round 13)

**Evidence and decisions.**

1. **Voice numbers.** `<voice>` is only a label within a part. NotePad numbers the voices a part
   uses from 1 without gaps, staff by staff: layers 1 and 4 are voices 1 and 2, and a grand
   staff's lower staff counts on from the upper (voice 3 after layers 1, 2). Over 7,388 files the
   matched notes with NotePad's number went from 4,076,340 (99.3 % single staff, 84 % two-staff)
   to 99.7 % with this rule. **Decision:** renumber per part after writing it. No staff of any
   file has more than four voices, so nothing is capped or merged.
2. **Hidden entries of no note value** (70, 85, 122 EDU) were dropped as spacers. Many carry
   notes: written-out trills in hidden layer 4, which NotePad exports with `print-object="no"`
   (one flute part measure 4: entries 16-19, 22-24, ... -- ours had 147 of NotePad's 266 notes).
   **Decision:** keep them; a hidden note has no `<type>` where its duration is no note value,
   such a hidden rest is a `<forward>`, and every hidden entry is `print-object="no"`.
3. **Clef list positions** are u16, not u32: the next word is the clef's vertical offset
   (file 7355: 164 EDU, offset -3; read as u32 the position was 4294770852).

**NotePad differences left.** NotePad rounds hidden durations to its file's `<divisions>` (as
coarse as 8 per quarter: 230 EDU becomes 256, 2 and 24 become 0); we keep the file's values, so
a dozen files score slightly lower in `pitchdur`/`exact` with the same pitches in every measure.
On percussion staves NotePad writes `<unpitched>`, which the comparison does not count, so
hidden rolls kept there raise our note count above its pitched count.

**Open.** file 7355 keeps one clef change NotePad leaves out: its `CE` list sits in a measure
with no entries, the only such case in the collection; Finale's file does hold the change.

## 2026-12-28 — DECIDED: staff-list places after `-1`, text repeats on every staff that shows them, tempo signs after words (round 13, words)

- A `DC` list whose first word is `0xFFFF` (-1, the top staff) can go on: each further staff number is one
  more place (`0xFFFE`, -2, the bottom staff, is skipped: seen only beside a list of every staff).
  file 4115 (-1, -2, 1..12) is exported by NotePad on all 12 parts, file 5500 (-1, 3)
  on two. Where a named staff is the top staff NotePad writes two copies on top of each other; we write one.
- A text repeat (`RU`) is not "top part only" for a flag word of 0 or 0x0400: the low byte 0 means every staff,
  as for `DY`. What limits it is the staff: `IS` byte 23 bit 0x02 hides text repeats. Over all `RU`
  assignments of the all-files set with flag 0/0x400 and a part mapping (76), the parts NotePad shows them in
  are exactly the parts with a staff without the bit (file 2860: 1 of 5). With other flag words
  116 of 120 agree; the 4 others look like staff lists, which are not read for `RU`. This replaces the
  round-5 reading of the `RU` flags.
- A text that ends in a Maestro tempo sign after words (`Tranquillo qÈÁ¼¼`, font change in between) is the
  words and a `<metronome>`, as NotePad writes it. 0xC8 (Maestro's `=`) is required.
- Falls accepted (all files, words): file 5322 and file 5303
  now show their text repeat `2.` (measure 27, flag word 0) on every part; NotePad prints no `2.` anywhere (cause
  unknown; it was on the top part before). file 3850 0.971 -> 0.970: one copy of one `rit.` of NotePad's two.

## 2026-12-29 — DECIDED: 3.x measure blocks, text-font punctuation, the Mac quarter note (round 14, words)

- A file without `TX` rows (3.x) has the `^block(N)` number itself in word 0 of an `mt` detail.
  file 3294: words 1-5 are blocks `1.`, `2.`, `Vorspiel`, `Vers`, `Zwischenspiel`, at the measures
  where NotePad writes them. These labels were dropped before.
- An expression of one punctuation character is taken for a music-font glyph only where its font is
  not known to be a text font. In a `.mus` whose definition or markup names a text font, NotePad writes `#`,
  `.`, `>`, `[` as words (file 4818, file 2666). Two characters
  (`<>` in file 454, a drawn hairpin) stay a glyph: NotePad leaves it out.
- 0xA9 is a quarter note in a music-font tempo mark (Mac files: `©ÈÁ¼¥` is quarter = 108 in NotePad).
- Left alone, no byte found that separates the cases: flag-0 `DY` marks NotePad omits or shows once
  (piece 3630, piece 4710), the repeat text `2.` of piece 5322, `ff`/`sp` with flag word
  0x0C00. NotePad's second copy of a mark on the top staff stays dropped (round 13).

## 2026-12-30 — DECIDED: the printed time signature and the measure numbers come from the file (goal 2, music 1)

- **Printed signature.** `<time>` is the signature Finale prints, not the measure's own: `MS` words 6 and 7
  where word 8 has 0x04 (98 and later), the `ms` record of the measure in 3.x. The measure keeps its own
  length (rests and notes are written with it). A pickup stored as 1/4 and printed 4/4 used to come out
  as "1/4, then 4/4". MuseScore 4 takes the length of a measure from its content (command line import:
  `len="1/4"` under a 4/4), so nothing is lost there.
- **When it is printed.** Where it differs from the measure before, printed there or not, and not where
  `MS` word 4 has 0x10. Bit 0x08 looks like "always print"; NotePad does not follow it and neither do we.
  With these rules 11,302 of 11,302 of NotePad's signatures are matched and none is added, but for the
  measures after a composite signature, which this count left out.
- **Symbols.** `symbol="common"` / `"cut"`: word 8 bit 0x02 for a displayed signature, else document option
  19 (word 2 common, word 3 cut).
- **A staff without a time signature** (`IS` +22 bit 0x10, 34 files) gets `<time print-object="no">`. NotePad
  writes none; without one a reader has no meter at all.
- **Measure numbers** come from the regions `MN` (first measure, end, number). A measure outside every region is
  `implicit="yes"` with number 0 or X1, X2, ... A short first measure inside a region is counted, as Finale
  counts it: it is no longer turned into measure 0 (1,388 files). Without any region (235 files) the old rule
  stays: a short first measure is measure 0. A number that repeats the one before is written as uncounted.

## 2026-12-30 — DECIDED: tuplets are written as Finale draws them (goal 2, music 2)

- `<tuplet>` start and stop: the end is the entry `TP` offset 8 names, or, where that is 0 (2005, most of 2006),
  where the written durations fill the tuplet; the frame's end closes any tuplet.
- `bracket`: flag 0x2000 `yes`, without it and without 0x1000 `no`. With 0x8000 as well the bracket is written `yes`
  only where no note is under a beam, else left out, as NotePad does. 0x1000 (probably a slur shape) is
  left to the reader. `show-number="none"` where 0x0001 is clear.
- `<time-modification>` has the record's own numbers (6 in the time of 4, not 3 in 2: 30 files), with
  `<normal-type>` where the note is not of the counted value and the tuplet's notes fill it exactly. Two
  eighths under "3 sixteenths in 2" do not, and MuseScore refuses a file that says so. `tuplet-actual` / `tuplet-normal` are written
  for nested tuplets and where the two sides count different values (3 eighths in 1 quarter).
- A grace note inside a tuplet no longer gets a `<time-modification>` of 1:0.
- **Not written:** `placement`. No bit of the record gives the side; NotePad writes the stem side, which a
  reader works out from the stems.

## 2026-12-30 — DECIDED: expressions are read by their bytes, the guesses go (goal 2, music 3)

- **Text.** `DT` has its words inline up to 2003 (first byte from offset 12 not below 0x20) and names a text
  block `TX` from 2004 on. The two renumbering guesses (`_shift_expression_texts`,
  `_key_expression_texts` with its vote among neighbours) are removed: 36,136 and 7,378 definitions in use
  follow the rule, and 37 without a block print nothing.
- **Playback.** Byte 10 of `DT` / `DO` says what the value is. Type 1: `<sound tempo>` = value x beat / 1024.
  Type 2: `<sound dynamics>` = velocity / 0.9. Not where the value names an executable shape (flag 0x20):
  NotePad writes `dynamics` = shape number / 0.9 there, which is no velocity. A mark that prints nothing but plays
  something, also a shape expression, is a bare `<sound>`. NotePad drops the tempo of a fermata or another
  music-font sign; ours keeps it, since the file says it.
- **Starting tempo.** Option 39 word 3, in beats of option 13 word 1, is the first measure's `<sound tempo>`
  unless a tempo mark stands at the start (nearer than a sixteenth).
- **Frames.** `De` (flag 0x08) gives the enclosure: rectangle, oval, square, circle; none with line width 0. A framed text
  of one or two characters is `<rehearsal>`, a longer one `<words enclosure>`. The label is printed as
  stored, no longer in capitals.
- **Fermatas.** `U` / `u` in a music font is a `<fermata>` (upright / inverted, as the glyph is) on the
  note or rest nearest its position. NotePad often writes `upright` for `u` as well.
- **Staves.** `DC` in a score, `dc` alone in a part (one staff, or the two staves of one brace); no list, or a list
  without a staff of the file, shows nothing. This replaces the rule fitted on `DY` bit 0x04 and the
  lifting of tempo and rehearsal marks from a silent top staff. -2 (bottom staff) is not read: NotePad shows
  none of those marks, and the baseline did not read it either.
- **Position.** `DY` word 1 plus the staff's own shift in `DI` becomes `<offset sound="yes">`, rounded to the score's
  divisions. Until now every mark stood at the start of its measure.
- **`ED` bit 15** is not "drawn": it says text (`DT`) or shape (`DO`).

## 2026-12-30 — DECIDED: text repeats play, endings have their stored text (goal 2, music 4)

- **Jumps** come from the flag word of `RU` (spec 7.10), not from the words: `dacapo`, `dalsegno`, `tocoda`,
  `fine`, with `time-only` where the pass is not the usual one. Every jump ahead is `tocoda`; NotePad writes
  `dalsegno` for 17 of them. Trigger "until the pass", action 0x30 and bit 0x0008 play nothing.
- **Signs.** `%` and `Þ` in a music font are `<segno>` and `<coda>`, labelled with their measure number where they
  do not jump themselves. The same characters as an expression text are signs without a label.
- **All placements** of a measure are written; NotePad exports the first only.
- **Place in the measure:** jumps stand behind the notes, labelled signs before them, other words by `RS` (from the
  right barline, or further right than a quarter of the measure).
- If every staff hides text repeats, the top staff keeps the bare `<sound>`: the jump is music.
- `#` in a text stands for a number nothing in the file names; it is left out, as NotePad does.
- **Endings:** the text is `ET`, empty where there is none (a `.musx` keeps the text made of the numbers). `number` is `EE`
  as stored, so a second ending of the older releases is often 1 again, as in NotePad's file.
  `print-object="no"` on staves that hide repeats or are not in the staff list. `stop` or `discontinue` follows the
  right hook. A bracket flagged only at its start reaches a later backward repeat if its
  own jump target is the measure behind that repeat.
- **`times`** is written only for a repeat without endings, and never below 2: one pass that jumps back is
  a section played twice.

## 2026-12-30 — DECIDED: every stored barline is written (goal 2, music 5)

- Bits 4-7 of the last `MS` word: none, double, dashed, heavy and final barlines, until now only double. In files
  from 2001 on the last measure gets the final barline where it stores the ordinary one, as Finale draws it.

## 2026-12-31 — DECIDED: a hairpin stands where the file puts it (goal 2, lines 1)

- The ends of a `<wedge>` are the stored positions, rounded to the score's divisions, no longer snapped to notes (this
  replaces the snapping of 2026-12-14, which was taken from a few re-entries). NotePad writes the stored position in 22,574 of 22,589 ends
  that can be paired one to one; the 15 others lie past the end of their measure or are stale. A position past the
  measure is the measure's end.
- `<offset>` keeps a position between two notes; a reader that knows only notes takes the nearest one.

## 2026-12-31 — DECIDED: trill lines go from note to note (goal 2, lines 2)

- `Sx` type 14 is `<trill-mark>` and `<wavy-line>`, type 17 the `<wavy-line>` alone. Start: the visible note nearest the
  stored position (1,122 of 1,127 where NotePad's line can be paired). Stop: the note or rest nearest the stored end in the
  start's layer (987 of 1,127). NotePad looks in all layers, so 126 of its stops stand on a
  note of the hidden layer that plays the trill; ours stay with the notes that are printed.
- A short line stops on its own first note. Copies of a line over the same span are written once; NotePad repeats them.

## 2026-12-31 — DECIDED: which slurs are drawn, and how (goal 2, lines 3)

- **All slurs of a note.** `Ex` holds one shape per 10 bytes; only the first was read, so a note that ends one slur and
  starts another could lose one.
- **Stale slurs.** A slur whose stored measures are not the measures of its entries is not written: NotePad writes 230 of
  about 3,800 of these, but 112,876 of 112,940 of the others.
- **Types.** 15 and 16 (dashed) leave the side to the program; 0 and 8 are below, 1 and 9 above (92 % and 89 % of
  NotePad's `placement`; NotePad moves a few, ours writes what is stored).
- **Between voices and staves.** A slur into another layer, or into the other staff of a grand staff, is written where it
  belongs, as NotePad does (301 of 301 and 271 of 275). Numbers are given over both staves together, and a stop may stand
  before its start in the file, as MusicXML allows. Between two parts it cannot be written (10 slurs).
- **On one note.** A slur from a note to itself has its start and its stop there (NotePad 239 of 239). MuseScore 4.7 draws a
  short curve behind the note, but drops it when the score is saved.
- A slur backwards in time is not written (NotePad writes 9).

## 2026-12-31 — DECIDED: a lyric line reaches the notes that begin before its stored end (goal 2, lines 4)

- The file stores a length in EVPU, not a last note. The place of a note is its onset's share of the stored width of its
  measure; the line starts at most 40 EVPU right of its note. Files without stored widths keep the estimate of 70 EVPU per
  note.
- A line under one held note was dropped before. It is now `<extend type="start"/>` without a stop: a stop on the next note
  makes MuseScore 4.7 draw it one note too far, and the start alone draws nothing wrong while a syllable follows. If none
  follows but notes do, MuseScore would draw on under them, so the line is left out there.
- NotePad writes a bare `<extend/>` for every stored length and leaves the end to the reader.

## 2026-12-31 — DECIDED: more chord kinds (goal 2, lines 7)

- **No suffix:** bit 0x8000 of the root word is a minor triad (NotePad 513 of 513), otherwise major (21,183 of 21,183). The
  degree of the key does not matter; the diatonic guess is gone. A suffix number without records reads the same (457).
- **Unknown root bits** no longer drop a chord; they change nothing NotePad writes.
- **Playback sets without a fifth or third** are named, and sets no kind covers get `<degree>`. `{0, 3, 6, 10}` stays
  `half-diminished`, which means the same as NotePad's minor seventh with a lowered fifth.
- **Transposing staves:** the root and the bass are degrees of the key the staff is written in, so a chord names the written
  notes like the notes under it (11 files whose roots were all wrong agree with NotePad now).
- **`Ch` takes 20 bytes a chord**, `CH` 10. The second ten bytes were read as a chord of their own; in file 6346 they looked
  like shown ones and gave false chords.
- **Not shown** (bit 0x40 clear, 225 chords): NotePad writes them as visible chords. The page does not show them, so ours
  leaves them out.

## 2026-12-31 — DECIDED: drawn lines, slides and lyric line shapes (goal 2, lines 5)

- `Sx` types 6, 7, 10, 11, 12, 18, 19, 22 are `<bracket>`, or `<dashes>` for the dashed line without hooks (type 10), as NotePad
  writes them. They stand at their stored positions like hairpins; `placement` is the side of the middle line the
  start's stored height lies on.
- Types 25 and 26 are `<glissando>` and `<slide>` on the notes the shape names. A slide stored from the later note to the
  earlier one is written from the earlier one; the drawn line is the same. NotePad adds the text `Glissando`; no text was found in the file, so ours has none.
- Type 39 names the last note of a word extension. Where such a shape exists the lyric line ends there, and the estimate
  from the length is not used (the length is only 1 in those files).
- User-made line styles (word 40) are not read.
- MuseScore 4.7 draws the hook of `line-end="down"` upwards. The value is NotePad's and is kept.

## 2026-12-31 — DECIDED: small notes and notes that are not played (goal 2, lines 7)

- **Size:** `AS` (entry) and `CN`/`cn` (one note) in percent: below 100 `<type size="cue">`, above `large`; a grace note
  set to 100 is `full`. The exact percentage is not exported, MusicXML has no place for it on a note.
- **Not played:** `<cue/>`, as NotePad writes it: the entry's extended flag 0x0400, the note flag 0x00400000, or a hidden note in a
  layer whose `LA` flags lack 0x3000. The drawn size stays on `<type>`, `full` if nothing else is said, and such a
  note has `<tied>` but no `<tie>`, as the schema asks.
- MuseScore 4.7 mutes a `<cue/>` note but also draws it small, whatever `size` says. This was accepted: only
  about 50 visible notes in all files are silent (the others are hidden), and playing them twice would be worse.

## 2026-12-31 — DECIDED: tremolos between two notes, ties over other notes (goal 2, lines 8)

- **Tremolo:** two notes in a tuplet that stretches them (2, 4, 8, ... times) and whose beams are shortened by `UE`/`DE` are
  `<tremolo type="start">` and `stop`, both notes with the length of the pair and `2 in the time of 1`. The strokes are the
  shortened beams; a beam that stays on the stems is a `<beam>` and not counted, as MusicXML has it. Without shortened beams the
  pair stays a tuplet.
- A tremolo sign stored twice on one note is written once; NotePad repeats it.
- **Ties:** a stored tie end also counts where a tie on that pitch is still open in the layer, although another note stands
  between or the end is in the other voice. This brings back the 8 ends the rule of music 1 had lost.
- **Not needed:** no file has a fermata of another shape or a stem `none` in NotePad's export (0 of 7,395). The 40 entries whose stem is
  replaced by an empty shape (`SU`/`sl` 0) are the whole notes of tremolos, which have no stem anyway.

## 2026-12-31 — DECIDED: when a verse number is a syllable (goal 2, lines 6)

- Measured on the 1,751 files with lyrics: with the rule "the number's note sings the next word" 157 files are closer to
  NotePad and 9 are further away than without it. So the rule stays, but it was too wide.
- The indices of the notes decide. No note takes the word's own index: the number's note sings the word and the number is not
  shown (153 files). A note takes it: the number is a syllable of its own (12 files, and one verse each in 2 more);
  the old rule wrote the word on two notes there.

## 2026-12-31 — DECIDED: key and time signature of one staff (goal 2, rest 1)

- **Rule.** `FL(staff, measure)` gives a staff its own key (flag 0x0800) or time (0x0400) in one measure, but only where the
  staff's `IS` word at +22 has the matching switch: 0x8000 key, 0x4000 time. The notes are read in that key.
- **Evidence.** 81 files have such rows. With the staff's switch, NotePad 2012 writes the row's key and pitches (files 604, 629,
  2809, 2815, 7340: pitch 0.12 to 0.90 before, 1.000 now); a major key in the row against the minor of the measure moves
  every note by two steps. Without the switch it writes the measure's (files 1935, 2360, 2818, 2819, 2825, 3153, and for the
  time file 6677): the rows are left over from an earlier setting.
- The record is kept as EnigmaXML's `floats`, so a `.musx` with such a staff is read the same way.

## 2026-12-31 — DECIDED: a brace pair is two parts only if both staves print a name (goal 2, rest 2)

- The rule of 2026-12-17 looked at the lower staff only and at stored names. A name the staff does not print (`IS` +22 bit 0x0100)
  counts as none, and an unnamed upper staff over a named lower one is one part as well.
- All 835 two-staff brace pairs of the 7,395 files: both names printed, NotePad 2012 writes two parts for 162 of 163; otherwise one part for
  662 of 672. The files with other names change to NotePad's form (among them 1594, 2349, 2886, 2887, 3738, 5415); file 2952 changes away from it (a
  lower staff whose name is hidden, two parts in NotePad).
- **Not explained:** NotePad splits files 1712, 1713, 2341, 2683, 3366, 5741, 5762, 5763 (no name, or only the upper one) and
  joins file 4583 (two names). Two bracket pairs without brace (6563, 7297) are one part there. Name, bracket, instrument, channel, group flags and staff
  flags do not separate them. All notes are there in either form.

## 2026-12-31 — DECIDED: the frames of 3.x files are read, never inferred (goal 2, rest 3)

- **Found.** The reader placed unnamed frames by creation order, layout order, chains and rhythm *before* it looked at the `LL`
  rows, and so gave some holds a frame that a row names for another (file 78: a row's frame went to the hold made just before
  its owner). Of the 1,426 files of 3.5, 3.7 and 97, 1,203 have `LL` rows; no numbered hold without a first frame lacks them, and only 21
  files have a frame that neither a hold nor a row names.
- **Decision.** `GF` word 0 and `LL` are the whole reading. The inferring rules (`_UNNAMED_FRAMES`, `_FRAME_IS_MEASURE`,
  `_CREATION_ORDER`, `_LAYOUT_ORDER`, the alignments of `_LATER_LAYERS` with their fitted threshold) are removed, about 1,250 lines.
  Entries of earlier dates that describe them are history.
- **Layer number.** `LL(n, k)` is layer `k + 1`, also where a layer in between is empty. Voice numbers then equal NotePad's in
  the 14 files looked at (files 2503, 2976, 3366, 4321, 5536, 6573, 7328 and others had different ones).
- **Left-over frames** are not exported. NotePad exports none of them (files 7220, 7095, 7099, 2690: ours had 17, 41, 41 and 21 notes too
  many, now none).
- **Measured** on all 1,426 files of 3.5, 3.7 and 97: pitch up in 43, exact in 48, accidentals in 16, slurs in 17, beams in 19 files,
  down in none.

## 2026-12-31 — DECIDED: a chord whose letter is not drawn is still a chord (goal 2, rest 4)

- Bit 0x40 of the `CH`/`Ch` root word says that the root's letter is drawn, not that the chord exists. NotePad 2012 writes such chords with
  `<root-step text="">`; in 945 of 945 files whose counts can be compared, the number of empty texts equals the number of clear bits
  (12 files have some; files 3272, 3284, 4439, 4582, 6111, 6884 had no chord at all before). Exported the same way.
- Unknown bits of the bass word no longer drop the chord (`0x8000`, files 4598, 4603, 6284, 6285, 6422 and others).
- A second playback list in `IK` replaces the first (files 2299, 2300, 2308, 3107, 3130, 4266, 4267: seven of seven).
- `m9` printed over a triad is a minor ninth (file 110); a root or bass moved by three semitones takes the next letter (file 2405).
- **Left as they are:** file 2516 (B sharp from the bytes; NotePad writes C there, but B sharp for the same words in file 2512), files 1436,
  1450, 1452, 63, 6568 (NotePad moves the chord inside a whole rest or to another beat, no byte for it), file 3632 (NotePad writes the
  chords of a repeated frame only once), files 5740, 5757, 6316 (same notes, another MusicXML name).

## 2026-12-31 — DECIDED: the printed number of an ending counts where its pass list was never set (goal 2, rest 5)

- `EE` is 1 in new endings, and in about 1,000 second endings (883 files) nobody changed it. NotePad copies the 1, and a player then
  never plays the ending. Where `EE` is 1 or missing and `ET` holds nothing but numbers, these are written as `<ending number>`.
- A list that was set (`EE` 2, or two entries) stays, whatever the text says (about 20 endings).
- **Cost.** The `repeats` column falls against NotePad in these files. That is intended: ours names the pass the ending is for.

## 2026-12-31 — DECIDED: groups, repeats and placed shapes are read in big-endian files too (goal 2, rest 6)

- The records hold only 16- and 32-bit words, so the byte order is all that differs. They were skipped before. None of the 7,397 files
  is big-endian; the test uses generated records in both orders.
- Looked at and left: staff list entry -2 (NotePad shows none of these marks, 23 of 23) and text repeats "until the pass" (NotePad
  plays none, and MusicXML has no word for it).

## 2026-12-31 — DECIDED: hidden notes with played lengths are written on note values (goal 2, rest 7)

- **Found.** MuseScore 4.7 called files 453, 468, 478, 584, 590, 632 and 7045 damaged. Their bars are full in the file: the hidden voice that
  plays a trill has entries of 122, 127, 78 or 179 EDU and is filled up with hidden rests of 1 to 24 EDU. MuseScore holds a note only as a
  note value with dots and rounds, so the voice no longer fills the bar.
- **Decision** (`export/note_values.py`, on the IR): a file that opens without a warning matters more than lengths equal to NotePad's. A
  voice in which everything is hidden and a note has no note value (up to four dots, down to a 1024th) goes onto a grid of 1/128 of a
  whole note; if an event would start more than one step from its place, of 1/256, 1/512 or 1/1024. Each note gets the longest value with
  up to two dots that fits before the next, and a `<forward>` fills the rest. A tied note is filled up with notes tied to it instead.
- **Kept:** every note, tie and sign, the voice's start, and full bars. The pieces of a voice that a second voice splits are each done alone.
- **Left alone:** a voice with anything visible (also a rest), a tuplet or a rest for the whole bar in it, one whose only odd lengths are
  rests, and one with more notes than the 1/1024 grid has places for.
- **Not** `print-spacing="no"` (entry flag 0x0800), which NotePad writes: MuseScore then drops the notes (390 of 390 in file 453), and
  the trilled note itself is silent.
- **Cost.** 82 of 7,390 files have such voices (630 of them). A hidden note starts up to 1/32 of a quarter early or late, and lengths
  differ from NotePad's. In the 400-file sample 8 files change (these seven and 423). Their columns for lengths, and for signs that are
  matched by onset (`exact`, `pitchdur`, `beams`, `ties`, `cue`, `unpitched`), fall; the elements themselves are the same, in the same order.
- **Checked** in MuseScore 4.7: these seven and 20 others of the 82 open without a warning, with as many notes as the export has.

## 2026-12-31 — DECIDED: place and wording of words (goal 2, place of marks)

- **Page text over the music** is placed by the geometry of the file: words if the top of the block lies between the top
  lines of the page's first and last staff, on the part and measure whose start is nearest. This replaces the rules of
  round 9 and 11 on length, depth and known words. In 162 files with such blocks 34 words of 975 stay on another
  measure than NotePad's; those pages are the ones NotePad builds anew.
- **Once-marks are not repeated on the lower staff of a piano pair.** The two copies NotePad writes in the files behind the old
  rule come from a list that names both -1 and the top staff. Two texts on top of each other help nobody; we write one.
- **Marks on every staff** are hidden by `IS` byte 23 bit 0x08 alone; bit 0x02 is only for text repeats.
- **The first bar of a multi-measure rest is as wide as the rest** (`XI` word 0), not as its own `MS` width.
- **A command left open at the end of a text** (`...^lyrics`) is not text.
- **Parentheses as articulations:** a note with both `(` and `)` gets a notehead in parentheses, where NotePad writes two texts
  one on the other; that is what the signs show. A single one, or the pair on a rest, and the small `3` are words at the note.
- **Chord roots:** the degree has five bits and counts on past the octave (modulo 7).
- **Side of articulations:** see "signs follow the stem that is drawn". The old exception for fermatas that stay above was only the
  effect of the stored bit. `<stem>` itself is still written only where the file fixes it.
- **3.x layers named by `LL`:** see "the frames of 3.x files are read, never inferred". Reading them first failed here only
  because the guesses were still in place after them; without the guesses the rows are right.
- **A text that is only `#`** prints the playback value of its definition, as NotePad writes it (2 files).

## Audit 17: what the export carries

- **Tie side fixed by the entry flag FLIPTIE** (0x2000): written as `orientation` of
  `<tied type="start">`, stem bit set = over. The only judgement is the meaning of the bit
  (spec 5.1: NotePad states that side on 73 of 77 such ties); where the flag is clear nothing
  is written and the reader chooses, also where NotePad states a side it computed itself.
- **Cross-staff notes (`CD`)** were not exported at all. A note drawn on the other staff of a
  grand staff is now written with that `<staff>` and keeps the voice of its own staff, as
  NotePad does (1,034 of 1,034 moved notes of the 53 files). A note sent to a staff of another
  part has no MusicXML form and stays on its own staff.
- **Hidden key signature** (`IS` +22 bit 0x20): the key stays (pitches are unchanged) and is
  written with `print-object="no"`, as NotePad does.
- **The export table** (spec 10) is generated from `export` rows in `mus-tags.json` and from
  `mus-export-entries.json`. A field counts as exported when changing its bytes changes the
  MusicXML; classes (a) to (d) are judgements for the rest.

## 2026-12-31 — DECIDED: several syllables of one verse on a note, and which lyric lines are drawn (goal 2, lyrics 1)

- Only the first slot of a verse was read, so a second syllable was lost. The slots' offsets say how they are printed (240
  files): on one height side by side, written as one text with an elision (`4.` and `O` are `4. O`); a line further
  down (56 notes of file 6181, one or two in 5483 and 5508) as a further line, with a number below all others.
- NotePad writes the last syllable only where they stand side by side, so these files now differ from it by the verse numbers
  it loses. Of two at the very same place the later one counts, a blank one never beside another.
- 40 EVPU, a line of 10 point text, separates "one height" from "a line further down". The stored values are 0 to 24 and
  48 or more.
- **Lines:** the length is signed, and a negative one draws nothing. A length of 1 stands for a shape of type 39; in a file that
  has such shapes a syllable without one has no line. A slot stored twice counts with its later length.
- 406 of the 422 lyric lines NotePad did not have are in the 32 files whose Russian verses it writes as one text on
  one note. Ours are right there.
- A verse run in a Russian-charset font that has accented letters and no plain ones is Windows-1251, however short.

## 2026-12-31 — DECIDED: every tempo at its own place, one per place (goal 2, lyrics 2)

- Checked by importing generated files into MuseScore 4.7.5: it ignores the `<offset>` of a bare `<sound tempo>`, and of two
  directions with a tempo written from one cursor place it keeps the first and drops the second with its words, whatever
  their offsets are. With the cursor moved (`<forward>`, direction, `<backup>`) each stays at its place.
- So a direction with a tempo is written with the cursor at its place. 631 files had a tempo that was lost or misplaced.
- **Two tempos at one place:** the one the file puts last counts; the other keeps its words only. A tempo after the
  end of the music is put at the end.
- **Not copied:** NotePad writes the number of a velocity curve (`XS`) as if it were a velocity (1,534 of the 1,544 it has
  and we do not, in 2,032 files). Played, those notes would be almost silent.

## 2026-12-31 — DECIDED: signs follow the stem that is drawn (goal 2, lyrics 3)

- `IX` puts a sign on the notehead or stem side, and the stored stem bit is only true where it is frozen. Two branches worked out the
  drawn stem; `enigma/stem_sides.py` with the `LA` flags is kept, and every rule of the other was measured against NotePad's
  `<stem>` on 195,021 notes (400 files). The rule is in the spec, 7.3.1.
- **Added:** a layer in which everything is hidden does not count as another layer (76 fewer wrong, 8 files better, none worse), and a grace
  note is up and does not end the beam group it stands in (210 fewer, 21 files better, none worse). 370 of 195,021 differ now, 666 before.
- **Not taken:** on equal distance always down (274 more wrong), first voice up where a second one sounds (16 more wrong).
- **Across the note:** a negative distance puts a fermata on the other side at once, other signs only from -48 EVPU on. On staccato, accent
  and tenuto with the notehead rule 427 of 438 stay from -1 to -47, 929 of 995 cross at -72 or less, 104 of 157 between. In the 400
  files 44 of 4,120 sides differ, 72 before. For fermatas the limit helps 5 files and hurts 5, so they have none.

## 2026-12-31 — DECIDED: small notes under a beam, a layer hidden by its hold (goal 2, lyrics 4)

- The size of an entry (`AS`) also holds for the notes after it under the same beam that have none of their own. NotePad draws
  them so in the 12 beam groups of the checked files (9 files) and nowhere otherwise but in one group of file 2660. The size of a
  single note (`CN`) does not carry on (files 5346 and 6503).
- Small hidden rests stay in our file; NotePad leaves them out.
- **Hidden layer:** in 3.x files flags 0x0006 of a frame hold (`GF`) hide layer 1 in that measure (all 161 notes; files 3627, 3629,
  3631, 3632, 4614). These notes play, whatever the layer says of its hidden notes.

## 2026-12-31 — DECIDED: data of the MIDI tool is not exported (goal 2, lyrics 5)

- `ME` holds volume curves (172 files), one volume per staff (101), pitch wheel (20), pedal (3) and program changes (14). MusicXML has
  no unprinted form for the first four that MuseScore plays; as hairpins or pedal lines they would be printed.
- **Program changes:** 11 files have them only at the start of measure 1, two (7185, 7186) repeat one in every measure. Of the files
  compared, 1458 and 7185 name the sound the part has anyway; 5347 and 6824 name sounds for parts stored as piano, where MuseScore
  chooses by name. Only file 5188 changes the sound inside the piece; it is left out for now.

## Audit 17, follow-up: split stems and secondary beam breaks

- **Split stems** (`SPLITBIT`, `UPSPBIT`) are decided per note, not written as `double` throughout. A single note has
  both stems (`double`); in a chord a note with `UPSPBIT` is `up`, another `down`. This is what the bits say, and
  NotePad writes it so on 4,743 of 4,743 notes of the 119 files. The stem is per `<note>` in MusicXML; a reader that
  draws one stem per chord takes one of them. MuseScore 4.7.5 takes the first note's and ignores `double`.
- **Secondary beam breaks** (`sB`, 10 bytes): where the first word is not zero, every beam from the second on restarts
  at that note. Three payloads exist (13 files); which byte stands for which beam level cannot be told from them, so
  no level is picked. A record with a zero first word is left alone (one case, without effect).

## 2026-12-31 — DECIDED: option 09 decides whether the last measure gets a final barline

- Word 5 of option `09`: from 2001 on, 1 adds a final barline to a last measure that stores a plain one (1,430 of 1,430 files in
  NotePad 2012), 0 leaves it plain (47 of 47). These 47 were the unexplained exceptions; ours drew a final barline there.
- Found with a generated file (`scripts/mus_testset`, case `no-final-barline`), not by the comparison, which leaves the final barline out.

## 2026-12-31 — DECIDED: hairpins that are drawings are exported as wedges

- A shape expression whose drawing is two strokes from one tip is a hairpin (spec 7.4.2). NotePad 2012 leaves them all out, so it is
  no witness here. The two in the file are the drawing and the playback curve, and they agree in 8,910 of 8,918 marks.
  Where they do not, or where there is no curve, the drawing counts: it is what the reader of the page sees.
- **Ends:** from the drawn length and the widths of the measures. They are rounded to a 32nd and not moved to a note. A place past the
  end of the measure goes on into the next ones; counting it in beats instead of widths gives the same result (3 of 196 against 3 of 194
  have a dynamic inside). A hairpin does not leave the system it starts in.
- **Not written twice:** one that overlaps a hairpin of the same kind on the same staff, drawn or smart shape, is left out.
- **Playback:** the reader of the MusicXML plays the wedge; the curve itself is not written.
- **Cost:** the `wedges` column falls against NotePad in these files, because it lacks them.

## 2027-01-01 — DECIDED: bold and italic of texts are exported

- Bits 1 (bold) and 2 (italic) stand in the definition (`DT` +2, up to 2003), in the markup (`^efx`, `^nfx`, opcode 0x84), in `RS` +8 for a
  text repeat, in `HS` +6 for 3.5 page text and in the third number of a drawing's font instruction `sf`.
- A text takes the style of its first printed character; a change inside a text is not written.
- Only `bold` and `italic` are written, never `normal`: MuseScore 4.7.5 sets a text without them plain, tempo words too.
- Checked on 619 files with NotePad, text by text: every style NotePad writes is there and none is added.
- Not written: underline (23 files), the font and its size (layout, goal 3), the style of dynamics letters.

## 2027-01-01 — DECIDED: an ending reached by playing on has the pass the repeat ended on

- An ending whose pass list nobody filled in and whose text is no number ("Coda", "3. Str.") kept the 1 Finale puts into every new one.
  MuseScore 4.7.5 then never plays it, because it arrives there on a later pass. It now has the last pass of the endings before it. Where
  nothing repeats, a new section began, or a repeat stands right before or inside it, it stays 1 (2234 and 4816 lost bars otherwise).
- NotePad 2012 writes 1, so the `repeats` column falls in these files. The printed text does not change.

## 2027-01-01 — FOUND: MuseScore does not play D.C., D.S., Fine and To Coda from MusicXML

- MuseScore 4.7.5 (`importmusicxmlpass2.cpp`, `handleRepeats`) makes jumps and markers only with the import preference "infer text type",
  which is off by default. Without it they are plain texts, however `<sound>` is written. With it, `<sound dacapo>` is a plain D.C. that
  plays to the end, past the Fine.
- Our `<sound>` attributes are right for other readers and stay. The plugin reads them back and adds MuseScore's own marks.
- **Pass of a Fine or To Coda:** Finale counts every time the bar was played, in repeats and after jumps alike. A coda of pass 4 inside a
  section played three times is the one taken after the D.S. (files 2037, 2252, 2471).

## 2027-01-01 — FOUND: two listed gaps are none

- **`Lx`/`Sx` of type 39 (word extensions):** the 289 that end on a later note and have a syllable are read already. Two end on their own
  note, 59 have no syllable of their verse (left-overs), and all others have no length.
- **Characters 40 and 41 at a note:** `(` and `)` on one note are written as `<notehead parentheses="yes">`, and MuseScore shows them. Where
  they stand on different notes they stay words, as in NotePad.

## 2027-01-01 — DECIDED: distances between systems follow the file, for every system

This replaces "Not done" of 2026-12-16 (`system-distance`, `top-system-distance`). With `h` the staff height and `first` the top of the
system's first staff, in EVPU, and the stored signs:

    top-system-distance = (first - top - above * 100 / percent) * 40 / h
    system-distance     = top-system-distance + (- bottom of the system before - (192 - h)) * 40 / h

- **Evidence:** NotePad's `<print>` values of a 400-file sample. System distance: 161 of 323 systems (46 files) within 1 tenth, in most
  other files off by 2 to 8; top distance: 59 of 74 within 2 tenths. In 40 converted files those off by more than 10 % and 5 tenths
  fell from 25 to 2 (system) and from 15 to 7 (top).
- **Not explained:** systems with a reduction of their own (off by about 10 tenths, up to 70), and 40 tenths in 416 and 470.
- **Written** in the `<print>` of the first part, when the breaks are the file's systems. `<defaults>` has the middle value of the
  systems, not Finale's document default as NotePad: MuseScore reads only `<defaults>`.

## 2027-01-01 — DECIDED: 1/512 and 1/1024 notes have a `<type>`

- Hidden notes of these lengths were written without one (file 423). MuseScore 4.7.5 took them for whole bars and merged them into chords
  tied to themselves: the saved score crashed on opening and its playback never ended. NotePad writes `512th` and `1024th`.

## 2027-01-01 — DECIDED: offsets stand on MuseScore's time steps

- `<offset>` is rounded to a 480th of a quarter note where the divisions allow finer places (1/64 of a quarter at most is lost). MuseScore
  4.7.5 rounds the place of a hairpin but not that of a text; with both between two steps the saved bar did not add up and the score was
  "damaged" when opened again (file 590). NotePad has the text at the start of the bar.

## 2027-01-01 — DECIDED: pages of 4.x and later files are filled by the spec's sum (7.8)

- A page that leaves its first system to Finale takes systems while the sum of `- top - bottom - above + depth of the lowest staff`, each
  times page percent, system percent and staff height / 96, fits between that page's own margins. Stored signs, no slack; a bottom margin
  below zero gives more room (5115, 6919). This replaces the
  sum with "the larger of two gaps" and its slack of 1.0, and the special rule for the last systems, which the new sum contains.
- **Evidence:** 822 files against NotePad: page starts right in 784 (773 before). Over all files the breaks agree better in 111 and worse in 17, 14 after
  the sign was kept. Most of those are explained by the next entry. A slack of 1.01 gives 779.

## 2027-01-01 — DECIDED: fonts and text sizes are written, and the sizes can be MuseScore's

- **Where from:** `^font` / `^size` / `^efx` of the markup (by name or number), `DT` word 0 up to 2003, `RS` for text repeats, `HS` for 3.x page
  texts, option 24 slots 8 and 9 for texts and verses that say nothing. Written as `<word-font>`, `<lyric-font>`, `font-family`, `font-size`.
- **Size:** points times page, system and staff reduction (`<scaling>`); 0x40 / `absolute` is a size on the paper, which nothing reduces.
  400 files against NotePad: page texts 1,543 of 1,543, default fonts 399 of 400, families 99.9 %, sizes of words and syllables 87 % (the
  others stand on a system or staff with a reduction of its own).
- **No font name** for music-symbol fonts and for fonts with Russian letters on Latin keys: the text is written as the letters it shows.
- **`<lyric-font>` is the font most syllables have**, not the stored default: NotePad repeats the font at every syllable.
- **`staff_sized_text`:** MuseScore 4.7.5 takes the points of words and lyrics as points at its default staff and scales them with the staff
  again (7.5 points on a 5.3 mm staff are drawn as 5.7, with NotePad's file too). With the option the sizes are points x 20/24, and a fixed size
  is divided by the reduction. The plugin uses it; the default stays plain MusicXML.

## 2027-01-01 — DECIDED: `<staff-size>` is the staff's size in the system times the system's own

- `LP(system, staff)` in percent, times the system's percent over that of `<scaling>`, written where it changes. NotePad has it in 1,049 files.
  Equal in 56 of 66 such files of 400; the others change size on pages Finale had not laid out.
- MuseScore ignores the element; the plugin sets the size on the staff.

## 2027-01-01 — DECIDED: every syllable says its height (`default-y`)

- The stored heights of its verse, chorus or section for the document, the staff and the staff in one system (0x80nn, 0x90nn, 0xA0nn; `Bv`,
  `Bc`, `Bs` in 3.5) plus the syllable's own shift: (sum - 48) x staff percent / 240 tenths from the top line. Above
  the staff with `placement="above"`, as NotePad. 400 files against NotePad:
  19,667 of 20,355 syllables found in both, all others but 2 in files 3323 and 2235 (not explained).
- MuseScore spaces verses by the height of the font, whatever the file says; the plugin sets its verse spacing from these heights.

## 2027-01-01 — DECIDED: an unnamed page starts at the first system that was not laid out

- A page spec with first system 0 is a page Finale had not laid out yet. The systems of such pages store no first measure either, so the page
  starts at the first of them, whatever room is left before it. Where all systems are laid out the page does not exist. Filling (the entry
  above) is used only from the page after that on.
- **Evidence:** 1,033 files have such pages. Page starts agree with NotePad in 950 (904 by filling alone): 47 better, one worse (4521, where the
  first page holds two systems more than were laid out). In nearly all of the other 83 the lines themselves differ.
- Not explained: 2528, 4883, 6541 (NotePad puts five systems on the later pages where six or seven fit), 5299 (a low system stays alone).

## 2027-01-01 — DECIDED: a triplet "in 2 dotted halves" of its value is a plain triplet

- Files 5272 and 5280 store 3 x 512 in 2 x 384. The bar is then 1/16 too short, and MuseScore 4.7.5 does not open a bar with such a group.
  NotePad writes 3 in 2. Read so where `refNum` is over 1 and `refDur` is 3/4 of `symbolicDur`.

## 2027-01-01 — DECIDED: distances shrink with the system, only the room above it does not

- **Replaces** "the staff distance is the mean of the stored gaps" of the same day, which divided the gaps by the system's percent. That was wrong:
  staves and their distances are stored before the reduction and shrink together (spec 7.8), so in tenths nothing is divided. In 76 files
  with a reduction NotePad's values hold the undivided gap 2,277 times of 2,441, and only the divided one 15 times.
- **Between staves:** `(top of the lower - top of the upper - 96) / 2.4`, the usual one in `<defaults>`, others as `<staff-layout>` where a system
  starts, per staff, as NotePad.
- **Above a system:** `(first staff - (top + above) / (percent x staff height / 96)) / 2.4`, and below the system before `- bottom - 96` of it.
  First systems with a reduction: NotePad's value in 95 % (before 45 %), later ones 93 % (48 %), at the top of a page 98.5 % (29 %).
- **Systems laid out anew** (more or fewer breaks than stored systems) have the distances of options 17 and 01 and the score's reduction.
  Before, they had none, and MuseScore started every page as low as the first.
- All distances of 400 files within 5 tenths of NotePad's: 2,544 of 2,948, before 2,245. Left: 3.x files where NotePad writes its default for
  every staff (2688, 3024, 1314), staves of 82 EVPU (0468 and its kind), 1660, 3323.

## 2027-01-02 — DECIDED: every page has the margins of the page spec with its number

- `<defaults>` keeps the document's default margins, as NotePad. A page whose `PS` (3.x: `PO`) has others gets them in the `<print>` it starts
  with. Before, they were not written at all: in file 0086 the first line stood 6.8 staff spaces too high.
- **Evidence:** the stored numbers, top and right with their sign turned, are NotePad's page margins within 1.6 tenths in all pages but those of
  files NotePad writes at another scale (1635, 1649, 1737 and their kind). NotePad has own margins on pages of 2,934 files.
- The number of the spec counts, not its place: 17 files have a spec numbered 0 before that of page 1. Pages after the last spec have the
  default margins.
- Page texts are set from the margins of their own page too.

## 2027-01-02 — DECIDED: words of a text repeat stand at the note they are drawn at

- "Fine", "D.S." and their kin were written at the end of the measure whenever they make a jump. Now they stand at the note drawn nearest to their
  stored place (`RS` x, from 2004 on + `RU` x), by the measure's beat chart (`BC`); words set from the right barline, or without a chart, as before.
  What they play does not change, and signs still mark the whole measure.
- **Flag of `RS`:** 0 from the left barline, 1 from the right one, 2 from the middle of the measure: NotePad's `justify` in 697 of 700 words.
- **Evidence:** the beat chart names the note NotePad draws nearest to the place in 741 of 954 measures; the others are mostly measures it spaces
  anew. The beat NotePad itself writes is no measure: it puts signs from the start of a measure at its end, with the true place as `default-x`.
- 214 files change (4522, where "Fine" belongs to the fermata on beat 3).
