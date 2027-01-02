# The Finale `.mus` file format, Finale 3.5 to 2006

This document describes how a `.mus` file (an "Enigma binary file") written by
Finale 3.5 through Finale 2006 stores a score. It can be read on its own: every
term is defined where it first appears. Sections 8 and 9 are generated from
`mus-tags.json` (`PYTHONPATH=scripts python -m mus_spec render`); edit the JSON,
not those sections.

It is incomplete. Where something is not known, it says so. Everything needed to
decode a file is in this document; other notes in `docs/` are background only.

## 1. Scope and versions

The facts come from three kinds of source, named in the tables as "evidence":

- **converter**: the reading code of this project uses the field.
- **ETF spec**: Coda's Enigma Transportable File specification (version 98c.0),
  which describes the text form of the same records. A field marked only "ETF spec"
  has not been checked against binary files. A record with such a field counts
  as "partly" known, never "decoded".
- **NotePad compare**: the value was matched against what Finale NotePad 2012
  makes of the same file.

A number after the evidence is the number of files that support the fact. No
number means the count was not recorded.

The survey of records covered 7,397 files of these releases:

| release | 3.5 | 3.7 | 97 | 98 | 2000 | 2001 | 2002 | 2003 | 2004 | 2004b | 2005 | 2006 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| files | 750 | 185 | 491 | 90 | 2288 | 1934 | 416 | 64 | 105 | 163 | 164 | 747 |

All of them are little-endian, the byte order of Windows files; two carry a `MAC`
platform tag all the same. Files saved on a Macintosh are big-endian; they exist for
2001-2005 and have been read in smaller numbers, but were not part of the survey. Files of Finale 2007 and later are outside this document.

## 2. File header

The first 512 bytes (offsets 0x000-0x1FF) are a fixed header. It is not compressed.

| offset | size | content |
|---|---|---|
| 0x000 | 18 | the characters `ENIGMA BINARY FILE` |
| 0x020 | 64 | version banner, NUL-terminated, such as `Finale(R) 2001 ...` or `Finale(R) 3.5 ...`. Bytes after the first NUL may be left over from an older, longer banner |
| 0x066 | 3 | creation date: year minus 1900, month, day (one byte each) |
| 0x070 | 4 | creating application tag |
| 0x074 | 4 | creating platform tag (`WIN` or `MAC`) |
| 0x08C | 3 | modification date, same form |
| 0x096 | 4 | modifying application tag |
| 0x09A | 4 | modifying platform tag |
| 0x0D8 | 64 | File Info title (NUL-terminated text) |
| 0x118 | 32 | File Info composer |
| 0x138 | 64 | File Info copyright |

"File Info" is Finale's dialog for title, composer and copyright. Not known: the
varying bytes 96, 98, 105-111, 120-128, 143-149, 158, 160-166 and 376-511.

The release is the word after `Finale(R)`: a number with a dot or two digits
(`3.5`, `3.7`, `97`, `98`) or a year (`2000` to `2006`, also `2004b`).

## 3. Containers

After the header the file is a chain of **pools**, starting at 0x200 and running
to the last byte without gaps. A pool is a block of data of one sort:

- **others**: records found by one number,
- **details**: records found by two numbers,
- **entries**: the notes and rests,
- **text**: all text, with markup.

Each pool is preceded by a small header, in the writing platform's byte order.
**The pool kind in the first header says which of the two container forms the file
uses.** The release does not say it reliably: 98 and 2000 files are uncompressed
like 3.x and 97 files.

| pool kind (others, details, entries, text) | form | releases |
|---|---|---|
| 1, 2, 3, 4 | uncompressed | 3.5, 3.7, 97, 98, 2000 |
| 15, 16, 17, 18 | compressed | 2001 to 2006 |

The first block's kind is 1 or 15; read the other way round it is 256 or 3840,
which gives the byte order. One 3.7 file has 87 stray bytes at 0x200; its first
block starts after them (search for a position from which the chain of blocks ends
exactly at the end of the file).

### 3.1 Uncompressed blocks

| offset | size | field |
|---|---|---|
| 0 | 2 | pool kind, 1 to 4 |
| 2 | 4 | length of the whole block, these 6 bytes included |
| 6 | length - 6 | the pool |

### 3.2 Compressed blocks

| offset | size | field |
|---|---|---|
| 0 | 2 | pool kind, 15 to 18 |
| 2 | 4 | length of the whole block, header included |
| 6 | 4 | checksum (algorithm not known; not needed to read) |
| 10 | length - 10 | the pool, as one PKWARE DCL "implode" stream (3.3) |

A block with length 6 is an empty pool and has neither checksum nor data. It still
counts as that pool.

### 3.3 PKWARE DCL "explode"

This is the format of Mark Adler's `blast.c` (in zlib's `contrib/blast`). The
stream starts with two bytes:

- byte 0: 0 = literals are stored as plain bytes, 1 = literals are coded;
- byte 1: `dictbits`, 4, 5 or 6 (a window of 1024, 2048 or 4096 bytes).

The rest is a bit stream, read from the least significant bit of each byte. A
plain number of n bits is read lowest bit first. Then, repeatedly:

1. Read one bit.
2. **0: a literal.** Read 8 bits (plain literals) or one literal code, and append
   that byte.
3. **1: a copy.** Read a length code, symbol `s`. The length is `base[s]` plus
   `extra[s]` more bits:

       base  = 3 2 4 5 6 7 8 9 10 12 16 24 40 72 136 264
       extra = 0 0 0 0 0 0 0 0  1  2  3  4  5  6   7   8

   A length of 519 ends the stream. Otherwise read a distance code `d`, then `n`
   more bits, where `n` is 2 if the length is 2 and `dictbits` otherwise. The
   distance is `(d << n) + those bits + 1`. Copy `length` bytes from that far back
   in the output, one byte at a time (the ranges may overlap).

**The three code tables** are canonical Huffman codes given by their code lengths
in symbol order. Below, each number `b` stands for `(b >> 4) + 1` symbols in a row
with the code length `b & 15`:

    literal (256 symbols):
      11 124 8 7 28 7 188 13 76 4 10 8 12 10 12 10 8 23 8 9 7 6 7 8 7 6 55 8 23 24
      12 11 7 9 11 12 6 7 22 5 7 24 6 11 9 6 7 22 7 11 38 7 9 8 25 11 8 11 9 12 8
      12 5 38 5 38 5 11 7 5 6 21 6 10 53 8 7 24 10 27 44 253 253 253 252 252 252
      13 12 45 12 45 12 61 12 45 44 173
    length (16 symbols):    2 35 36 53 38 23
    distance (64 symbols):  2 20 53 230 247 151 248

Codes are assigned in the usual canonical way (shorter codes first, within one
length by symbol number, the next length starting at twice the next free value).
In the stream **every code bit is inverted** and a code comes highest bit first:
to decode, start with `code = 0`, and for each bit read do
`code = (code << 1) | (1 - bit)` until `code` is a code of that length.

## 4. Rows, keys, byte order and units

### 4.1 Rows and records

The others and details pools are tables of 16-byte **rows**.

    others row    cmper (2)                tag (2)   12 data bytes
    details row   cmper1 (2)  cmper2 (2)   tag (2)   10 data bytes

- A **tag** is two characters naming the record type, such as `MS`. It is stored
  as a 16-bit number, so in a little-endian file the two characters appear
  reversed (`MS` is stored `SM`).
- A **comparator** (`cmper`) is the number that identifies one record of a tag: a
  measure number, a staff number and so on. Details have two, `cmper1` and
  `cmper2`.
- A record longer than one row continues in further rows with the same tag and
  comparators. Each such row is an **incidence**, numbered from 0. The **record**
  is the data of all its rows joined in file order, and every offset in this
  document counts inside that joined data.
- Rows of one tag are next to each other in the file.
- The comparator 65534 (0xFFFE) holds **document options**: program and page
  settings, under numeric tags `01` to `98`.

An **entry detail** is a details record about one note or rest: `cmper1` is the
high 16 bits and `cmper2` the low 16 bits of the entry number (section 5).

### 4.2 Units

- **EDU** (Enigma duration unit): time. A quarter note is 1024, a whole note 4096.
- **EVPU** (Enigma virtual page unit): distance, 288 per inch. A staff space is 24.
- **Efix**: Finale's fine distance unit, 1/64 EVPU, used by the line widths in the
  document options (58, 59, 62, 64, 67, 69, 72, 27).
  (The staff height in `SS` is in 1/16 EVPU.)

Signed numbers are two's complement. Text is Windows code page 1252 in Windows
files and Mac Roman in Macintosh files, unless a font says otherwise (section 6).

### 4.3 Key signatures

A key is 16 bits. Below 16384 it is **linear**: the low byte is the number of
sharps (positive) or flats (negative) and bits 8-13 are the mode bank (0 major,
1 minor). From 16384 it is a **nonlinear** key, whose definition is not described
here. In `MS`, 0 (C major) also serves when no key is stated.

## 5. Entries and notes

An **entry** is one rest, note or chord. The entries pool is a sequence of
38-byte **slots**. An entry takes one slot, plus more if it has over two notes.

First slot:

| offset | size | field |
|---|---|---|
| 0 | 4 | entry number (unique in the file) |
| 4 | 2 | slot index, 0 in the first slot |
| 6 | 4 | number of the previous entry, 0 if none |
| 10 | 4 | number of the next entry, 0 if none |
| 14 | 2 | duration in EDU |
| 16 | 2 | manual horizontal position, signed EVPU (not read) |
| 18 | 4 | entry flag |
| 22 | 2 | extended entry flag |
| 24 | 2 | number of notes, at most 12 |
| 26 | 2 x 6 | notes 1 and 2 |

Each continuation slot repeats the entry number, carries slot index 1, 2, ... and
then five notes of 6 bytes. An entry with `n` notes therefore takes
`1 + ceil((n - 2) / 5)` slots, at least one.

Special slots: a slot whose entry flag lacks SETBIT and whose bytes after offset 6
are all zero is a free (deleted) entry; skip it. Some files also keep stale slots:
a first slot without SETBIT and with note count 0, or an all-zero continuation slot.

The manual position moves the note, positive to the right: against an unmoved note
at the same time in the measure, NotePad's `default-x` differs by it (within 3 EVPU)
in 10,521 of 11,097 cases (952 files; control "not moved": 2,945).

**How the flags below were tested.** NotePad 2012 exported the same files as
MusicXML. In 3,295 files (all releases, 1.48 million entries) each entry was paired
with its MusicXML note and every flag compared with every element. "Tested" gives
the result; "record" means that the named entry detail exists, and the counts are
entries. Flags without "tested" rest on the ETF spec. Where two layers have the same
notes the pairing can swap them, which explains most of the few exceptions.

### 5.1 Entry flag (32 bits)

Names are those of the ETF spec.

| bit | name | meaning |
|---|---|---|
| 0x80000000 | SETBIT | always set on a valid entry |
| 0x40000000 | NOTEBIT | set for a note, clear for a rest. A rest may still carry a note record that gives its height |
| 0x20000000 | CNTLRBIT | "V2 launch": a second voice starts at this entry |
| 0x10000000 | CNTLBIT | the entry belongs to voice 2 |
| 0x08000000 | | not known (11 files). In 2 compared files: 32 hidden notes that take no space, all with performance data |
| 0x04000000 | CHORDBIT | has a chord symbol record (`CH`, `Ch`). Tested: set on all 17,079 |
| 0x02000000 | | not known (25 files). 34 of 59 are notes with an ornament sign that do not play (see note flag 0x00400000) |
| 0x01000000 | FLOATREST | floating rest: placed by the program, no note record is meaningful. Tested: clear on a rest = NotePad states its height (4,112 of 4,123) |
| 0x00800000 | GRACENOTE | grace note |
| 0x00400000 | NOTEDTAIL | has a note detail record: `AS`, `CN`, `cn`, `Ah`. Tested: set on all but 2 of 24,489 |
| 0x00200000 | IMRKDTAIL | has an articulation record (`IM`). Tested: set on all 46,835; 6 % of the flags have no record |
| 0x00100000 | TEXTDTAIL | has a lyric record (`ve`, `ch`, `se`). Tested: set on all 88,546 |
| 0x00080000 | TUPLSTART | a tuplet starts here (`TP`). Tested: set exactly on the 10,369 |
| 0x00040000 | CTUPPARA | tuplet helper bit; never set in any file |
| 0x00020000 | PRFMDATA | has performance data (`ac`). Tested: set on all 45,239 |
| 0x00008000 | IGNOREBIT | hidden entry. Tested: NotePad writes print-object "no" on 97 %; it does so on almost no other |
| 0x00004000 | BMEXTDTAIL | has a beam extension record (`UE`, `DE`). Tested: set exactly on the 70 |
| 0x00002000 | FLIPTIE | tie direction frozen to the stem direction bit. Tested: where NotePad states a side, stem up = over, down = under, 73 of 77 |
| 0x00001000 | SPECIALALTS | has tie or dot alteration records (`Ts`, `Te`, `do`). Tested: set on all ties and 83 % of the dots |
| 0x00000800 | BEATBIT | the entry is not beamed to the one before. Tested, eighths and shorter: set = NotePad begins a beam or writes none (142,281 of 142,290 after a beamable note); clear = the beam goes on (360,020 of 360,134) |
| 0x00000400 | SECBEAMBIT | has a secondary beam break record (`sB`, 10 bytes). Where its first word is not zero, all beams from the second on end before this note and begin again with it, as NotePad writes them. The other bytes are not told apart |
| 0x00000200 | CNTLCONTBIT | continues controlled beaming; never set in any file |
| 0x00000100 | FREEZSTEM | stem direction frozen to UPSTEMBIT. Tested: NotePad's stem follows the bit on 12,768 of 13,109; 314 of the others are swapped equal layers |
| 0x00000080 | STEMDTAIL | has a stem or beam record (`ST`, `BH`, `BL`, `SU`, `sl`, `bH`). Tested: set on over 99 % |
| 0x00000040 | CROSUPBIT | has a cross-staff record `CD`. Despite its name it is set for moves in both directions (in a sample of 25 files, 411 named notes up and 231 down) |
| 0x00000020 | CROSDWBIT | "cross-staff downward" in the ETF spec; never set in any file |
| 0x00000010 | REVUPSTEMBIT | reverse the upstems. Tested: 16 notes with UPSTEMBIT set and no freeze have stem down (6 files); too few to be sure |
| 0x00000008 | REVDWSTEMBIT | reverse the downstems. Tested: 121 notes with UPSTEMBIT clear have stem up (3 files) |
| 0x00000004 | DBLSTEMBIT | double stem. Tested: NotePad writes "double" on 344 of 346 notes, on almost no other |
| 0x00000002 | SPLITBIT | split stem. A single note is drawn with both stems; in a chord the notes with UPSPBIT stand on the upper stem, the others on the lower. Tested: NotePad writes `double`, `up` and `down` so on 4,743 of 4,743 notes (119 files) |
| 0x00000001 | UPSTEMBIT | stem up (recomputed by Finale unless frozen). Tested without freeze: right for 91 % in measures with one layer, 68 % with more; how the drawn stem is found: 7.3.1 |

### 5.2 Extended entry flag (16 bits)

| bit | name | meaning |
|---|---|---|
| 0x0001 | STAFFEXPRDETAIL | has a note expression record (`ED`). Tested: set exactly on the 4,995 |
| 0x0004 | CHECKACCIS | recompute accidental display on load. Usually on tied notes; no effect seen in NotePad |
| 0x0020 | SMARTSHAPEDETAIL | a smart shape is attached (`Ex`). Tested: a slur in NotePad on 97 %, on almost no other |
| 0x0040 | NOLEGER | draw no ledger lines (2 files; not tested) |
| 0x0080 | ENTRY_IS_SORTED | notes are in the normal order (clear for percussion order) |
| 0x0008 | | member of a tuplet, also on rests. Tested: all 24,996 are; but 2000 and 97 files often leave it clear, so the reverse does not hold |
| 0x0010 | | rest added to fill the measure (inferred). Nearly all in files of 2001 on. 7,684 of 8,004 such rests stand in the run of rests that ends a measure (control, other rests: 13,192 of 39,915) |
| 0x0100 | | grace note with a slash (weak). 100 of 112 are grace notes. In 9 files that use it all 56 single eighths with it have NotePad's slash; elsewhere the slash comes from document option `44` +8 bit 0, which slashes every unbeamed flagged grace note (114 of 114 files with the bit; 16 of 62 without it have slashes, all from this flag) |
| 0x0200 | | not known (23 notes, 19 files) |
| 0x0400 | | the entry does not play (correlation). All such notes are hidden. NotePad writes `cue` on 589 of 591 such notes; on other hidden notes only where the layer does not play them (`LA` flags without 0x3000) |
| 0x0800 | | the entry takes no space (correlation). NotePad writes print-spacing "no" on all 1,946 (14 files); all are hidden |
| 0x1000 | | beam grouping set by hand (inferred). Of notes with it 62 % break or join the beam against the quarter-note beat, of others 16 % |

### 5.3 Note record (6 bytes)

| offset | size | field |
|---|---|---|
| 0 | 2 | tone center displacement (TCD): pitch and alteration |
| 2 | 4 | note flag |

In the TCD the upper 12 bits (signed) count diatonic steps from the tonic of the
key; 0 is the tonic in the octave of middle C, 7 is one octave higher. The low 4
bits are the alteration **relative to the key**: bits 0-2 the size, bit 3 the sign
(1 = flat). So in G major an F natural has alteration -1. On a transposing staff
the steps are counted in concert pitch and the written pitch follows from the
staff's transposition word (`IS`).

| note flag bit | name | meaning |
|---|---|---|
| 0x80000000 | SETBIT | always set |
| 0x40000000 | TSBIT | tie starts. Tested: over 99.9 % of 31,494 |
| 0x20000000 | TEBIT | tie ends. Tested: 98 % |
| 0x10000000 | CROSSBIT | cross-staff note. Tested: set exactly on the 217 notes named in `CD` |
| 0x08000000 | UPSECBIT | upstem second (not tested) |
| 0x04000000 | DWSECBIT | downstem second (not tested) |
| 0x02000000 | UPSPBIT | on the upper stem of a split stem (chords only; no effect on a single note) |
| 0x01000000 | ACCIBIT | show the accidental. Tested: NotePad writes one on 51,646 of 51,818 notes with it and on about 80 of 1,547,900 without |
| 0x00800000 | PARENACCI | accidental in parentheses. Tested: 518 of 518 where ACCIBIT is also set (157 files); without it nothing is shown |
| 0x001F0000 | TGFNID | note ID (1-12) used by note details; 0 none |
| 0x00000002 | FREEZEACCI | accidental display frozen: ACCIBIT holds even against the rules. Tested: NotePad follows ACCIBIT on 659 of 675 |
| 0x00400000 | | the note does not play (correlation). NotePad writes `cue` on all 49 (7 files); most carry an ornament sign, so the ornament is probably played by hidden notes |
| 0x00200000 | | not known. All 3,354 are on hidden entries, nearly all with extended flag 0x0800 (12 files) |
| 0x00000080 | | not known. All 34 also have 0x00400000 and an ornament sign (6 files) |

### 5.4 Pitch, key and transposition

Letters are counted C = 0, D = 1 ... B = 6. A staff position is
`7 x octave + letter`, with middle C in octave 4.

1. The measure's key (4.3, `MS`, or `FL` for this staff) has `k` sharps (negative:
   flats). Its tonic letter is `t = (4k) mod 7` in major, `(4k + 5) mod 7` in minor.
2. The staff's transposition word (`IS` offset 20) holds two signed six-bit numbers:
   `a` = bits 0-5, the change of the key signature in fifths, and `i` = bits 6-11,
   the diatonic steps from concert to written pitch. A B-flat clarinet has `a` = 2,
   `i` = 1; an E-flat alto saxophone `a` = 3, `i` = 5; a piccolo `i` = -7.
3. A note with `n` diatonic steps (TCD upper part, 5.3) is written at position

       written = 7 x 4 + t + n + i          (letter = written mod 7,
                                             octave = written div 7, rounding down)

   in the written key of `k + a` sharps, with the alteration that this key gives
   the letter (sharps are added in the order F C G D A E B, flats in the reverse
   order) plus the note's own alteration.
4. The sounding (concert) pitch has position `written - i`, so `7 x 4 + t + n`, in
   the key of `k` sharps.

Special cases of the word:

- `a` of 7 or -7 and beyond: no transposition. Except the word 0x?0F9 (bits 0-11
  equal 0x0F9), found on tenor-voice staves: NotePad treats it as an octave staff,
  `a` = 0, `i` = -7.
- `a` not 0 and `4a - i` not a multiple of 7: the two do not belong together;
  NotePad keeps the key change and ignores `i`.
- Bit 15 (0x8000): the staff shows the clef `IS` byte 13 in every measure,
  whatever `GF` and the default clef say.
- `IS` offset 22 bit 0x0001 (3.x): the staff ignores the key signature; `k` = 0 for
  its notes.

On a percussion staff see 7.9.

### 5.5 Time signatures

`MS` stores a count of beats (word at 4) and the length of one beat in EDU (word at
6). If the beat length is three times a power of two (1536 = dotted quarter, 768 =
dotted eighth), the signature is compound: numerator = beats x 3, denominator =
4096 / (length / 3). Else numerator = beats, denominator = 4096 / length. So 2 x
1536 is 6/8 and 4 x 1024 is 4/4.

**Composite signatures** (`MS` offset 8 bit 0x0040): the word at 6 is not a length
but a number `c`. `TL(c)` holds one slot of 4 bytes per group (word 0: beat length,
0 = unused slot). `TU(c)` holds one slot of 6 bytes per group (word 0: beat count).
Without `TU` there is one group, with the count in `MS` offset 4. NotePad writes one
`beats` / `beat-type` pair per group, each formed like a simple signature:
`2/4 + 4/4`, `12/8 + 9/8`.

**Displayed signature.** If `MS` byte 16 has bit 0x02 or 0x04 (records of 24 bytes
and more), the words at 12 and 14 give a signature that is printed *instead* of the
real one; NotePad shows it. The measure's content still has the length of words 4
and 6. Without those bits the words 12 and 14 are not to be used. In 7,515 measures
the two differ; NotePad shows the displayed one in 7,462. The two words are a beat
count and a beat length, except when bit 0x02 is clear and `TL(word 14)` exists:
then the displayed signature is composite, with counts in `TU(word 12)` and lengths
in `TL(word 14)` (53 measures).

**When a signature is printed.** A measure prints a new signature when its signature
(after the two rules above) differs from that of the measure before **and** `MS`
offset 8 bit 0x0010 is clear; otherwise the signature printed last stays in view.
NotePad writes exactly that: with the bit, a 5/8 measure in a 4/4 piece shows no
signature, and the next 5/8 measure none either. (In the 164 files where the bit is
set, reading it leaves 58 staff measures different, ignoring it 1,241. Over all
files 828 of 943,000 staff measures still differ, mostly a 3.5, 97 or 98 file in
which NotePad keeps 4/4; cause not known.)

**Per staff.** `FL(staff, measure)` replaces the signature for one staff in this one
measure: count and length with flag 0x0400 if the staff has `IS` offset 22 bit 0x4000,
the key with flag 0x0800 if it has bit 0x8000. Without the staff's bit the row is a
leftover and must be ignored.

### 5.6 Clefs

A clef **index** (from `GF`, `CE` or `IS` `defaultClef`) is looked up in the table
`95(65534)`, 18 bytes per index, or without that record in the fixed table of 7.2.
An entry gives `adjust` and a music-font `character`:

| character | sign | octave sign |
|---|---|---|
| 38 `&` | G | none |
| 86 `V` | G | 8 below |
| 160 | G | 8 above |
| 63 `?` | F | none |
| 116 `t` | F | 8 below |
| 66 `B` | C | none |
| 139, 214 | percussion | none |

Other characters are not known. `adjust` is the staff position of middle C for the
clef, in steps from the top line (negative: below it). The staff line of the sign,
counted 1 = bottom line to 5 = top line, is

    G:  2 + (adjust + 10) / 2        (-10: line 2, treble)
    F:  4 + (adjust - 2) / 2         (  2: line 4, bass)
    C:  3 + (adjust + 4) / 2         ( -4: line 3, alto; -2: line 4, tenor)

(division rounding down). A clef with an octave sign is drawn on the standard line
(G 2, F 4), whatever its `adjust`. The octave sign does not move the written notes:
a note's stored pitch is what is written under such a clef (17 of 18 staves).

A clef change inside a measure is a `CE` list (`GF` flag 0x0400): slots of 12 bytes,
each a clef index and its position in EDU; the slot at position 0 opens the measure.

## 6. Text pool and markup commands

The text pool is one stream of text divided into **sections**, each opened by a
command and, from Finale 97 on, closed by `^end`. In 3.x files a section runs to
the next section or the end of the pool.

| section | holds |
|---|---|
| `^verse(n)`, `^chorus(n)`, `^section(n)` | lyrics |
| `^block(n)` | text of text blocks (titles, staff names, page and measure text) |
| `^expression(n)` | words of expressions |
| `^text`, `^lyrics` | headings without content |

`^smartshape(n)` also occurs (4,152 files); it is not read.

A **command** starts with `^`. It has one of two forms. 2006 files (all 747) use
the numeric form for font, size, style and inserts; other releases use the named form.

**Named form**, `^name(arguments)` (names and meanings from the ETF spec unless the
command is one the converter reads):

| command | meaning |
|---|---|
| `^font(name,N)` | font. The low byte of N is the Windows character set (204 = Cyrillic) |
| `^size(n)` | point size |
| `^efx(style)` | style: `plain`, `bold`, `italic`, `underline`, `absolute` (fixed size); several add up, `plain` ends them. `^nfx(n)` is the same by number (bits as `DT` style) |
| `^baseline(n)`, `^superscript(n)` | shift the baseline, EVPU |
| `^tracking(n)` | letter spacing |
| `^title()`, `^composer()`, `^copyright()`, `^description()` | insert the File Info text |
| `^page(n)` | page number plus n |
| `^date(form)`, `^time(seconds)` | current date or time |
| `^sharp()`, `^flat()`, `^natural()`, `^dbsharp()`, `^dbflat()` | music signs |
| `^^` | a literal caret (inferred; 5 files) |

**Numeric form**: `^`, one byte that names the command, then a fixed number of
argument bytes. In a four-byte argument each byte is one hex digit plus 1 (bytes
0x01-0x10), high digit first.

| byte | argument bytes | meaning |
|---|---|---|
| 0x85 | 4 | font number (see `FN`) |
| 0x86 | 4 | point size |
| 0x84 | 4 | style, bits as `DT` style (7.4) |
| 0x81 | 8 | also a font command (247 files); arguments not decoded |
| 0x95 | 4 | page number |
| 0x99 | 0 | title insert |
| 0x8A | 0 | composer insert |
| 0x8B | 0 | copyright insert |
| 0x92 | 0 | flat sign |
| 0x8C, 0xB3 | 4, 0 | not known (1 file each) |

### 6.1 Which section a text block means

A text block `TX(t)` gives a number `N` (word 0). Both `^block(N)` and
`^expression(N)` can exist. Releases 2004, 2004b and 2005 say which in the two
bytes at `TX` offset 24: the characters `bl` (block) or `xp` (expression), stored
as a 16-bit number (so `lb` and `px` in a little-endian file). Other releases hold
something else there (2006: a year number). Then **the record that names the block
decides**: an expression (`DT`, 7.4) means `^expression(N)`; a staff name, group
name, measure text or page text means `^block(N)`.

### 6.2 Characters

- Text bytes are Windows-1252 in Windows files and Mac Roman in Macintosh files.
- A font whose character set is 204 (Cyrillic) makes its text Windows-1251. The set
  is the low byte of the second argument of `^font(name,N)`, and byte 0 of the
  font's `FN` record.
- Some Russian fonts put Cyrillic glyphs on the keys of the Russian keyboard: the
  file then holds Latin letters. This goes by the font name: beginning `Murmansk`,
  `Cyrillic` or `Vremya`, or containing the word `FLF`. Map by key:
  `qwertyuiop[]asdfghjkl;'zxcvbnm,` to `йцукенгшщзхъфывапролджэячсмитьб` (capitals
  alike), `=` to `ё`, `>` to a comma.
- **Music-symbol fonts** are those whose name begins with Petrucci, Maestro, Opus,
  Sonata, Engraver or New_1. Their characters are signs, not letters.
- In names, `^flat()`, `^sharp()` and the flat command of the numeric form (0x92)
  are written by NotePad as `b` and `#`; a line break becomes one space.

### 6.3 Lyric syllables

Take the verse, chorus or section text without its commands.

1. Split it into words at spaces, tabs and line ends. A hard space (0xA0) does not
   split: it joins words into one syllable (an **elision**).
2. A word that begins with `-` joins to the syllable before: mark that one as
   "goes on" and drop the leading hyphens.
3. Split each word at hyphens. Empty pieces (two hyphens in a row, or a hyphen at
   the end) are no syllables. Every syllable but the last of a word "goes on"; the
   last one does if the word ended in a hyphen.

A verse number written with the text (`1.`) takes an index like the others. What its
note sings depends on the next index, the word's own: if some note takes that one, the
number is a syllable and is shown; if none does, the number's note sings the word and the
number is not shown (NotePad does so in 153 files, and shows the number in 14).

Syllables are numbered from 1 in this order. `syllabic` follows from two facts:
whether the syllable before goes on, and whether this one does: neither = single,
only this = begin, both = middle, only the one before = end. An elided syllable is
one syllable here, so its kind comes from its two outer ends. NotePad writes one
`syllabic`, `text` and `elision` per part of it.


## 7. How records point to each other

Each step below names the record to read next. Field offsets are in section 8.

### 7.1 Staves and measures

1. Read `IU` with cmper 0 (some files: `Iu`). Each slot with a non-zero staff
   number is a staff of the score.
2. For each staff read `IS(staff)`.
3. Measures are `MS(1)`, `MS(2)`, ... one record per measure. `FL(staff, measure)`
   replaces the key or the time of one staff in one measure.

### 7.2 From a measure to its notes

1. Read `GF(staff, measure)`. No record: the measure is empty on that staff.
2. The clef is the `clef` word; if flag 0x0400 is set it is a list number: read
   `CE(number)`. Where no `GF` applies, the staff's `defaultClef` holds. Clef
   index to sign: table `95(65534)`, or without one the program's fixed table
   (below).
3. For each non-zero frame word (layers 1 to 4) read `FR(frame)`.
4. Take `startEntry`. Read that entry and follow its `next` numbers until you
   have read `endEntry`. Entry numbers along the chain need not be consecutive,
   because later edits are linked into the middle. All entries of the file form
   one linked list; a frame is a stretch of it.
5. Positions add up: start at `startTime` (or 0) and add each duration. Grace
   notes take no time. Voice 2 entries start at the position of the entry that
   carries CNTLRBIT.
6. Entries that no frame reaches are stale copies of deleted music. Ignore them.

In 3.x files a `GF` record names only layer 1; the records of the other layers are
in 7.2.1.

Fixed clef table (Finale 3.x, 98, 2000), `index: (adjust, character)`:
0 (-10, 38), 1 (-4, 66), 2 (-2, 66), 3 (2, 63), 4 (-10, 214), 5 (-3, 86),
6 (9, 116), 7 (0, 63), 8 (-12, 38), 9 (0, 66), 10 (-6, 66), 11 (-8, 66),
12 (-10, 139), 13 (-17, 160), 14 (-5, 230).

#### 7.2.1 Finding the frames of 3.x files (3.5, 3.7, 97)

A 3.x `GF` has one row of five words: frame of layer 1, clef, unknown, **made
number** (rises with the order in which the holds were created), flags. Ignore holds
on staff 32767 and past the last measure.

The further layers are in `LL(made, k)`, k = 1 to 3: word 0 is the frame of layer
`k + 1` of the hold with that made number (word 3 repeats the number). A layer in
between may be empty, and a hold whose first word is 0 may have music in its later
layers only.

That names every frame: 1,405 of the 1,426 files have none left over, and in the
other 21 the frames nobody names are remains of deleted music, which NotePad does
not export. Do not guess a place for them. Read this way the notes and pitches
equal NotePad's in 1,416 of 1,425 files, and the other 9 are above 0.98 (one of them
is split into other parts).

### 7.3 Details of one entry

With the entry number `e`, read the details with `cmper1 = e >> 16` and
`cmper2 = e & 0xFFFF`: `ve`, `ch`, `se` (lyrics), `IM` (articulations), `ED`
(expressions), `TP` (tuplet), `CH`/`Ch` (chord), `ac`, `CD`, `Ex`, `Lx`; for the look
`AS` `CN` `cn` `Ah` (size, notehead, accidental), `ST` `BH` `BL` `UE` `DE` `sB` `SU`
(stem, beam), `Ts` `Te` `do` (tie, dot) and `LE`.

- **Cross staff:** `CD` slots of 10 bytes: a note ID (note flag bits 16-20) and a
  staff. That note is drawn on that staff, above or below; the other notes of the
  entry and rests stay.
- **Lyrics:** the record gives a section number and a syllable number; see
  section 6. A hard space (0xA0) inside a syllable is an elision: NotePad writes one
  `elision` for each. In 45 of 60 files the number is equal; the others were not
  explained (records of deleted notes were counted too).
  A note can have several syllables of one verse. Those less than a line apart in height (`y`)
  stand side by side, in the order of `x`: a verse number moved left of its word, or two
  syllables on one note. NotePad then writes only the last one (800 of 848 such notes have one
  lyric). Those a line further down (`y` -48 to -58 in file 6181) are the second half of the
  strophe printed under the first; NotePad writes both.
- **Articulation:** `IM` names `IX(n)`. `IX` gives a font character, or a shape
  `SD(s)` which may draw a word. The character says which sign it is; nothing else in
  the record does. A shape draws a word if its instruction list `sL` (number: `SD`
word 0; 4 bytes per instruction, two code characters, a count, a zero byte) holds
only `os`, `fs` (font), `cd` (draw character) and `ts`; the values, 4 bytes each,
are in `sb` (number: `SD` word 1), each instruction taking `count` of them. With a
text font NotePad writes the letters as words, not as an articulation. Characters of the music font and NotePad's element (notes with one
  sign only, 3,295 files):

| character | sign | notes |
|---|---|---|
| 46 `.` | staccato | 17,535 |
| 62 `>` | accent | 6,067 |
| 45 `-` | tenuto | 2,638 |
| 118 `v`, 94 `^` | strong accent, point down / up | 510, 357 |
| 249 | accent and staccato | 34 |
| 178 / 179 | up-bow / down-bow | 4,553 / 4,410 |
| 85 `U`, 117 `u` | fermata, upright / inverted | 3,857, 110 |
| 40 `(`, 41 `)` | parentheses at the note: both on one note are its notehead's parentheses; NotePad writes them as words, 144 of 148 (25 files) |
| 163 | small 3 at the note, words `3` in NotePad (5 files) |
| 33 `!`, 64 `@`, 190 | tremolo, 1 / 2 / 3 strokes | 1,081, 665, 635 |
| 103 `g` | arpeggio (on every note of the chord) | 874 |
| 217 | trill | 236 |
| 109 `m` | inverted mordent | 127 |
| 84 `T` | turn | 22 |
| 44 `,` / 34 `"` | breath mark / caesura | 109 / 76 |
| 102 `f`, 70 `F`, 112 `p`, 196, 185 | dynamics f, mf, p, ff, pp | 86, 76, 30, 20, at least 17 |

A strong accent points as its character does, also where that is not its side: NotePad writes 878 `v` above
the note as "down" and 1,085 `^` below as "up".

  A trill line is character 126 repeated. NotePad writes nothing for shapes and for
  the characters 92, 161, 42, 222 and 243.
- **Tuplet:** from this entry, `symbolicNum` notes of `symbolicDur` last as long
  as `refNum` notes of `refDur`. The record also names its last entry and says
  whether bracket and number are drawn.
- **Chord:** the record names a suffix `n`: the characters are `IV(n)`, the
  sounding notes `IK(n)`. Root and bass are scale degrees of the key in `MS`; in a
  minor key (mode bank 1) degree 0 is the minor tonic (16,384 of 16,387 chords). A chord
  whose letter is not drawn (root bit 0x40 clear) is still a chord.

#### 7.3.1 Which way a stem is drawn

The stored stem bit (0x1) is what Finale last worked out and is often out of date. Signs that stand
on the stem's or the notehead's side (`IX` +10) follow the drawn stem:

1. A frozen stem (0x100) keeps its bit.
2. Where another layer shows notes or rests in the measure, the `LA` flags of the layer decide (0x0B80 set):
   up with 0x0400, else down. The second voice of a layer is down, the first follows its notes.
3. A grace note is up; it does not end the beam group it stands in.
4. Else the note of the beam group or chord that is farthest from the middle line: below it up,
   above it down. At equal distance the sum of each note's highest and lowest place decides; on the line down.

NotePad 2012 draws these directions on 21,823 of 21,823 single flagged notes, 11,361 of 11,365
beamed and 14,925 of 14,960 beside another layer (58 files); with rule 3, on 194,651 of 195,021 notes
of 400 files.

### 7.4 Expressions

1. On a measure: read `DY(measure)`, 12 bytes per marking. On a note: `ED`.
2. The marking names `DT(n)` (text) or, with the shape flag, `DO(n)`, which names
   the shape `SD`.
3. The words of `DT`: up to 2003 they are inline from offset 12, and word 0 is font
   (low byte) and size. From 2004 on word 0 names a text block `TX(t)`; its words are
   in `^expression(N)` (6.1). Dynamic, words or sign: 7.4.1.
4. With `DT` flag 0x0800 the frame around the words is `De(n)`.
5. Which staves show a `DY` marking: with flag 0x10 the staff byte is a staff number
   (about 19,000 markings); 0 means every staff (24,360 of 24,741); any other value
   is the number of a staff list.
6. Staff list `n`: `DC(n)` holds the staves for the score, `dc(n)` those for
   extracted parts, `Dc(n)` the name. Which one counts depends on the file: with one
   staff, or the two staves of one brace, it is a part and `dc` alone decides
   (6,060 of 6,063 markings with one staff; 33 of 33 that tell in piano parts); else
   it is `DC` alone (178 of 223 markings that tell; 45 in 13 files show `dc`, 18 of
   them for lists with -2, 11 in copies of one piece). A list may name staves the
   file does not have: they are staves of the score the part was taken from. If the
   list that counts names no staff of the file, or does not exist, nothing is shown.
   Entries: -1 is the top staff, beside the staves named after it, and not every staff
   (3,748 words matched with this rule, 3,028 ignoring the -1); -3 in `dc` shows the mark in a part it does not
   name (20 of 20); a mark that -2 puts on the bottom staff is not shown by NotePad.
   Where a list names -1 and the top staff itself, NotePad writes the mark twice, one on
   the other. A mark for every staff is left out on staves with `IS` visibility 0x0800
   (none of 18 such staves shows it, 807 of 808 others do).
7. With flag 0x08 a staff can have its own place: the `DI(measure)` slot with this
   staff and the number in `DY` offset 6. Its x is added to the `DY` position. Staves
   without one use `DY`.
8. Position: `DY` offset 2 is the place in the measure in EDU when it is not negative.
   It was set by hand and lies a little beside the beat; NotePad writes it, rounded to
   its divisions, as `<offset>`.
9. What it plays: section 7.9.
10. A `DO` is a drawing. Many are hairpins: section 7.4.2.

The character `U` or `u` of a music font used as an expression is a fermata: NotePad
puts one on the nearest note or rest in 772 of 781 such measures (next measure: 41 of
584). It does not write the tempo such a mark may play.

#### 7.4.1 Dynamic, words or sign

Nothing in a `.mus` expression definition names its kind (the `DT` playback type is
not enough: many dynamics play nothing). It follows from the characters and the
font. The **font** of the text is:

- the name in a `^font(name,N)` command at the start of the text (the name `FontK`
  stands for the font `FN(K)`),
- else the `FN` number in a numeric font command at its start,
- else, for an inline text (up to 2003), the font `FN` named by `DT` byte 0.

Then:

1. **Music-symbol font** (6.2): the text is one or two glyphs, never words.
   - `U` or `u`: a fermata (NotePad writes one in 772 of 781 such measures; in the
     next measure in 41 of 584).
   - one character of the table below: that dynamic.
   - `sp`: NotePad writes `p`; `fsp`: nothing.
   - anything else: a sign NotePad leaves out (accents, tempo-change signs; a note
     character followed by `=` is a metronome mark).
2. **Text font:** words, also when the text is `p` or `f`.
3. **No font known** and exactly one character of the table: that dynamic.
4. A definition with an enclosure (`DT` flag 0x08, record `De`) holding a single
   letter or a one- or two-digit number is a rehearsal mark.

| byte | 0xEB | 0xEC | 0xC4 | `f` | `F` | `P` | `p` | 0xB9 | 0xB8 | 0xAF | 0xEA | `Z` | `S` | 0xA7 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mark | ffff | fff | ff | f | mf | mp | p | pp | ppp | pppp | fp | fz | sf | sfz |

(The byte 0x8D is a second sforzato whose abbreviation is not known.) Texts such as
`cresc.`, `dolce` or `subito p` are words.

#### 7.4.2 Drawn hairpins

A `DO` names a drawing: `SD` gives the instruction list `sL` and the data list `sb`, and each
instruction takes the next `dataCount` numbers. The two letters of an instruction are one word, so
a little-endian file stores them the other way round. Those a hairpin needs:

| instruction | data | meaning |
|---|---|---|
| `so` | x, y of the first point; left, top, right, bottom of the frame; scale x, scale y in thousandths; 3 more | start of an object |
| `rm` | dx, dy | move without drawing |
| `rl` | dx, dy | draw a line; times the scale |
| `st` | | draw the lines so far |

Others: `lw` line width, `sd` dash, `re` rectangle, `el` ellipse, `sf` font, `dc` character, `sg`
gray, `fs` fill, `sr` / `er` a group. Objects with lines of length 0 only mark the origin.

**Hairpin:** two strokes from one point (the tip) with nearly the same width and opposite heights,
either one bent line (`rl 360,-36  rl -360,-36`) or two objects. Tip at the right: diminuendo;
at the left: crescendo. The playback curve of the same `DO` (flag 0x2000, `XS`, whose shape
rises or falls) agrees with this in 8,910 of 8,918 marks that have both; the other 8 are one mark in eight files.
They give 18,047 hairpins in 1,031 files, about half of them without playback. NotePad 2012 exports none.

**Place:** the origin of the drawing stands at the marking's position (7.4, 8; on a note: at the
note, moved by `ED` x). The hairpin runs from x + left to x + right in EVPU, counted along the
system with the drawn widths of its measures, and each end is that share of the measure it
falls in. Test: of about 4,550 hairpins 68 have a dynamic of the same staff inside them; moved by
200 EVPU to the right 669, to the left 379.

**Tremolo between two notes.** There is no record for it. Two notes of a short value (16th, 32nd)
stand in a tuplet that stretches them to the length of the tremolo (`TP` 1 x 256 in the time of
1 x 2048: two 32nds that sound a half), with other noteheads and with shortened beams. Each note
is drawn with the length of both (here a half); the beams in the mask of `UE`/`DE` word 8 are the
strokes, the others run from stem to stem. NotePad writes `<tremolo type="start">` and `stop` with
that number of strokes on all 53 such pairs (5 files).

#### 7.4.3 Drawn numbers and words

A drawing with `dc` instructions writes characters (low byte of the number, in the font `sf` names:
font number, point size, style bits as `DT` style).

- **In a frame** (`re`, or at least four drawn lines, or `el`) one or two of them are a rehearsal mark,
  as with a framed text (`De`): 1,228 marks, nearly all numbers, in 232 files. In 184 of 186 files with
  three or more the numbers rise from the start of the piece to its end.
- **Without a frame** a word of three or more characters is words: `cresc.`, 43 marks in 18 files.

Characters of a font with the Cyrillic character set are read as such (`1` + `0xEA` in a circle: verse 1).
NotePad 2012 exports none of them.

#### 7.4.4 Signs drawn with lines

All seen in NotePad 2012, which draws them and exports none. Sizes in EVPU after the scale.

| lines | as | meaning | evidence |
|---|---|---|---|
| one, steep to the right or upright, 24 to 45 high | expression | breath mark | 163 marks in 17 files, only choir parts, on the last long note of a phrase |
| `V` and `^`: two of 10 x 28 | expression | strokes of the pick, down and up | mandolin parts; `V` on the beat 37 of 39, `^` after it 28 of 29 |
| the same | articulation | strong accent up / down | the definition's own characters are `^` |
| two of 32 x 8, with a level line of 33 | articulation | accent with tenuto | the definition's own character is `>`; 242 marks in 29 files |
| two upright, 90 to 97 high, 8 to 20 apart | expression | double barline inside the measure, before the next note | 50 marks in 11 files, each in front of an upbeat on the last quarter |

MuseScore 4.7.5 reads `<barline location="middle">` with `light-light` and draws it there.

**Vibrato.** A level line of 144 whose right end bends down, 23 x -20. It is shape 18 (expression 15) of the library Finale puts into
nearly every file (7,048), next to the same line mirrored and one with an upright end; it has no playback and no name. 33 files of
four pieces use it, 120 marks; each part file keeps the marks of its score, and only the accordion shows them (16 marks). It
stands over the start of a phrase, with no text. The owner of these files reads it as vibrato or something like it; nothing in the file says so, and no
published list of accordion signs seen has it. Exported as a `<bracket>` with a hook down and the word "vibr.", from the widths of the
measures like a hairpin. Not as `<wavy-line>`: MuseScore 4.7.5 makes a trill of that and plays it.

Not exported: two or three parallel lines 88 x 25 between the systems (dividers, layout); one upright line as
high as the staff (2 files, not known).

#### 7.4.5 Accordion registers

A circle (`el`, 72 to 132 EVPU) with two level lines, or a rectangle whose upper and lower edge are
the lines, and small circles as dots. Ellipses of scale 0 draw nothing. The fields are the ranks of reeds: above the lines 4',
between them 8', below them 16'. SMuFL names all 20 combinations (`accdnRH3Ranks...`, U+E8A0 to
U+E8B3); which one it is follows from the dots above, between (left, centre, right) and below.

| seen | marks | files |
|---|---:|---:|
| above (Piccolo) | 20 | 3 |
| below (Bassoon) | 10 | 9 |
| one between (Clarinet) | 9 | 6 |
| left and right between (TwoChoirs) | 11 | 8 |
| above and one between (Oboe) | 4 | 3 |
| all but the centre (Master) | 2 | 2 |

As expressions and as articulations. MuseScore 4.7.5 drops `<accordion-registration>`. It keeps
`<symbol>` with the SMuFL name as a staff text above the notes; `<other-direction smufl="...">` is larger but
lies on the beams. Exported: `<symbol>` alone, since both in one direction would mean two signs.
A circle with one line (2 files) is not read.

#### 7.4.6 Endings drawn by hand

A level line of 297 to 572 EVPU with an upright line down at its left end, often at the right end too;
the number beside it is a text expression or missing. The ends follow as for a hairpin (7.4.2), but the
line was placed by hand: it starts up to 0.36 measures before the barline and ends up to a quarter behind the next one.
Its middle always lies in the measure it stands for. Read as `<ending>` only if

- two such lines stand over neighbouring measures,
- a backward repeat stands between them and none behind the second,
- a number, where there is one, says 1 for the first and 2 for the second,
- there is no stored ending.

That holds in 15 files. Without numbers the count of the repeat (`BR`) says how
often the first ending is played: 3 times gives `1,2` and `3`. The numbers are no longer words. Left as they were:
two files where both lines have the number 1 and a repeat of their own, one pair without a repeat, one
single line with `1,3`.

**Prolonged endings.** In 9 files a level line of 508 without the upright end lies over the last measure
before the next stored ending, and the stored ending before it is flagged for its first
measure only. NotePad 2012 draws that bracket up to the same place. The line moves the stop there.

MuseScore 4.7.5 plays a repeat twice unless it has `times`, whatever its endings say, so these
repeats get the number of the last pass.

#### 7.4.7 Shapes of articulations

`IX` +32 and +34 name a shape where `playFlags` has 0x2 or 0x4. Words in a text font: section 8, `IX`. Also read:

- a number in a frame is a rehearsal mark at the note (7.4.3): 281 marks in 29 files, rising from
  the start of the piece to its end; parts of one piece that lack one have it as an expression. `a2` in a frame is framed words (20, 3 files).
- one character of a music font is that character: `0xD9`, a trill (6 in 3 files; NotePad exports
  a trill for all 6).
- registers (7.4.5) and signs drawn with lines (7.4.4).

A letter above 0x7F in a font with the Cyrillic character set is that letter (`0xE0` + `2` is `а2`, 21 marks in 3 files);
NotePad shows `02`.

A flag with shape number 0 draws nothing, and nothing is exported for it. Of 571 notes with such a sign on the side
that counts, 555 have the same signs in NotePad's export as here. On 9 NotePad has a fermata or a bow
more, on 7 this converter a staccato more; 3 of these are a definition with a dot on one side and
an empty shape on the other (NotePad writes the dot in 4 of 7 such places, in one of two sister files).

### 7.5 Barlines, repeats, shapes

1. `MS(m)` flags say which of `BR(m)` (backward repeat), `ES(m)`, `EE(m)`,
   `ET(m)` (endings) to read.
2. Text repeats: `RU(m)`, each slot naming `RT(n)` (words) and `RS(n)` (place and
   font). What repeats do in playback: section 7.10.
   In compressed files (2001 to 2006) the **last measure** of the piece is drawn with
   a final barline (NotePad: light-heavy) although it usually stores the normal one
   (bar style 1) and has no backward repeat. In uncompressed files (3.x, 97, 98,
   2000) it keeps the stored barline. Option `09`, word 5 (offset 10) switches it: with 1
   the bar is added (1,430 of 1,430 files that store a plain last bar), with 0 it stays
   plain (47 of 47). Before 2001 the word has no effect (files of 98 have it too).
3. Smart shapes: `Mx(m)` lists the `Sx` records of a measure. Measure-attached lines
   carry their own staff and measures. A slur names its two entries; those entries
   carry SMARTSHAPEDETAIL and an `Ex` record giving the `Sx` numbers, one per 10 bytes. A
   slur is drawn only if both stored measures are the measures of its entries: NotePad
   writes 112,876 of 112,940 such slurs, and nearly none (230 of about 3,800) of the others,
   which are left over from copied or moved music.

The two positions of a measure-attached line are places in the measure, not notes. NotePad
writes a hairpin's ends exactly there (22,574 of 22,589 ends), between two notes if need be.

Shape types (`Sx` word 0) against NotePad's element, where one shape only starts at
that staff and measure:

| type | shape | agreement |
|---|---|---|
| 0, 1, 15 | slur: curved down, curved up, side chosen by the program | 537 of 560, 487 of 514, about 59,570 of 60,934 |
| 8, 9, 16 | dashed slur: down, up, automatic | 7 of 7, not measured, 250 of 255 |
| 2, 3 | diminuendo, crescendo | 3,925 of 3,940, 3,826 of 3,845 |
| 4, 5 | octave line, below (8vb), above (8va) | 4: not counted, 5: 159 of 161 |
| 14, 17 | trill sign with wavy line, wavy line alone; NotePad starts and stops the line on the notes nearest the two positions | start 1,122 of 1,127, 6 of 6 |
| 10; 11 | dashed line; solid line | 231 of 231; 202 of 202 |
| 12 | solid line, hook down at the end | 6 of 6 |
| 18, 19 | solid line, hooks at both ends, down or up | 89 of 89, 2 of 2 |
| 22 | dashed line, hooks down at both ends | 5 of 5 |
| 6, 7 | dashed line, hook up or down at the end | 52 of 52, 321 of 322 |
| 25, 26 | glissando (wavy), slide (solid), from a note to a note | 14 of 14, 21 of 21 |
| 38 | hyphen from one syllable to the next; NotePad writes nothing for it | 1,690 shapes, 31 files |
| 39 | word extension from a syllable's entry to the last one held (372 shapes, all with `wext` in the lyric); the 4,531 that name one entry twice have no `wext`, and NotePad draws none | 41 files |

### 7.6 Text on staves and pages

- **Staff name:** `IS` `fullName` names `TX(t)`, whose word 0 names `^block(N)`.
  3.5 files type the name in `IN(staff)` and `in(staff)` instead.
- **Group:** `NG(list, n)` spans two staves and names its text blocks the same way.
  3.5: the second word of each `IU` slot is a group number for `GS(n)`.
- **Measure text:** `mt(staff, measure)` names `TX` blocks.
- **Page text:** `pT(page)` names `TX` blocks (`pT(0)`: all pages in a range).
  3.5: `HS(1)` is page 1, `HS(0)` the other pages, in slots of 12 bytes: x, y
  (signed words), font number and point size (one byte each), four zero bytes, a
  flag byte (0x80: from the top margin, else from the bottom; low bits 0 left,
  1 right, 2 centre) and a second one (0x40: pages after the first only). The
  words are in `HT(n)`, 48 bytes per block, NUL-padded, `#` = page number.
- **Page text over the music:** NotePad exports a block set from the top margin as the
  words of a measure if its top lies at or below the top line of the page's first staff
  and above the top line of its last staff (7.8, vertical places). All others are credits.
  A block for every page (`pT(0)`, `HS(0)`) is always a credit.
  306 of 306 blocks between the two lines are words, about 4,413 of 4,417 outside are
  credits. The measure is the one whose start (left end, top line of the staff) is
  nearest to the block's left top corner; measures folded into a multi-measure rest are
  not candidates (280 of 313 blocks; the rest are mostly on pages NotePad builds anew).

### 7.7 Page layout

1. Read `PS(1)`, `PS(2)`, ... Each gives page size, margins and first system.
2. From the first system on, read `SS(n)`: margins, first measure, first measure
   of the next system, stretch and reduction. A page's systems end where the next
   page's first system begins. 3.5 keeps the measures in `FS(n)`, 3.7 in `fS(n)`.
3. `FM(m)` locks the measures from `m` on into one system. It counts where no valid
   stored system starts at `m` (7.8).
4. The system's staves are list `IU(n)` / `Iu(n)` if there is one (`SS` flag
   0x4000), else list 0. A staff missing in the system's own list is hidden there.
   `LP(n, staff)` resizes one staff.
5. `XI(m)` folds measures into one multi-measure rest.
6. Each page has the margins of the `PS` with its number (3.x: its `PO`), top and
   right with the sign turned; a bottom margin below 0 lies outside the paper. `PS(0)`
   belongs to no page (17 files). Margins of pages without their own: option 16. If
   option 02 word 4 is 1, odd pages use option 02 instead. In 3.x reductions are in
   `PP` and `SP`.
7. The stored layout can be out of date. 7.8 says how to notice and what to do.

### 7.8 Spacing and page building

All counts compare with NotePad 2012, which opened 7,395 of the files and built its
own pages. Distances are EVPU, percents are used as fractions.

**Scaling.** Size on paper = EVPU x page x system x staff height / 96:

- page = `PS` percent, system = `SS` percent (3.x: `PP`, `SP`), staff height =
  `SS` staffHeight / 16, rounded to a whole number (none or below a few EVPU: 96).
- NotePad writes one scaling per file: the value all pages, or all systems, share;
  if they differ, option 39 for the page and 100 % and 96 for the system. This gives
  its millimetres in 7,372 of 7,395 files; page 1 with system 1 gives 7,317. Most of
  the exceptions are files with mixed systems.
- `LP` reduces a single staff on top of that.

**Vertical places.** The first staff of a system lies `-(above + top)` x page below the
end of the system before it (the top margin on a new page); both words keep their sign.
The other staves follow at their `IU`/`Iu` depth, and the system ends `-bottom` below the
top line of its last staff; these scale with page, system and staff height together.
NotePad's own positions agree within about 2 EVPU.

**Is the stored layout valid?** A 0 as first system (`PS`), first measure or next
measure (`SS`, `FS`, `fS`) means "work it out again". 904 files have valid systems
first and such ones after them. In about 170 more files the stored measures
no longer fit the line and NotePad moves them; nothing in the record says so, only
the fitting below shows it. 3.x files can have more music than stored systems.

**Which measures form a system.** At measure `m`:

1. A valid stored system (`SS`, 3.5 `FS`, 3.7 `fS`) starts at `m`: use it, also
   where `FM(m)` says something else. NotePad follows the stored system: of 437 files
   with such a conflict its breaks match the stored system better in 98 and `FM` in 2
   (3.5: 72 and 0); in the others the two readings score the same.
2. Else `FM(m)` exists: the system ends where it says.
3. Else fill: take measures while clef and signatures plus the sum of the `MS` widths
   (the `XI` width for a multi-measure rest) is not wider than the room.

With `FM` asked first, this gives NotePad's breaks for the whole file in 6,968 to 6,987 of 7,395 files (the
range is two ways of reading 3.5 files); stored systems alone give 6,240. The room is

    (page width - margins) / page / system x 96 / staff height - system margins

At the start of a system a clef without key signature takes about 100 to 105; clef and
key signature together take about 142 + 23 for each accidental (so 165 with one sharp).
A time signature adds about 50 to 60 more. These are fitted numbers that depend on the
music font. A filled system is
stretched, hardly ever squeezed: below 0.95 almost never. Locked systems run from 0.5
to 1.6.

**Which systems form a page.** Use `PS` firstSystem while it is not 0. A 0 is a page
Finale had not laid out when the file was saved. It starts at the first system whose
`SS` firstMeasure is 0 as well; if there is none, the page does not exist (1,033 files
with such pages: 47 more agree with NotePad than by filling alone, one less: 4521). The
pages after it are filled: a system is as high as

    (- top - bottom - above + depth of the lowest staff) x system x staff height / 96

with `above` and the staff positions negative. "Depth of the lowest staff" is the
position of its **top line** below the system's first staff (the `IU` / `Iu` value,
its sign turned); the lowest staff's own height is not added. Systems are added while the sum, the
first system's `above` included, fits the page height less its margins, divided by the
page percent. On 10,526 pages with two or more systems the sum fits in 99.6 %; the
next system would not have fitted on 98.97 % of 9,186 pages. A single system may be
higher than its page. Without the staff height only 88 % fit.

**Distances between systems.** Default distances come from the options. In every
file but one (7,394 of 7,395), in tenths of 2.4 EVPU, with `first` the position of
the first staff in list 0:

    top-system-distance = (- opt17.top - opt01.distance + first) / 2.4
    system-distance     = (- opt17.top - opt17.bottom - opt01.distance + first - 96) / 2.4

**Width of a measure.** `MS` width x `SS` horzPercent. True for 177,818 of 197,492
measures inside a system that have no signature, clef or repeat (within 1.5 %; not
stretched: 13,193). With one of these a measure is wider in 8,382 of 13,199 cases.

**Notes in a measure.** `BC(m)` lists each time at which a note begins, with its
position. NotePad's `default-x` is a straight line over these positions (292,337 of
398,971 inner notes within 1.6 tenths; the rest has not been explained), and the
first note is usually 24 EVPU from the barline. `DA` is the table behind it: a length
in EDU and its width.

**Lyrics.** The height of a verse is the sum of three records: document, staff and
system (`#v`, `#c`, `#s`). See the tag.

### 7.9 Playback

**Instrument of a staff.** `PL(staff)` gives an instrument number for each layer
(plus 1). `OC(number)` gives the MIDI channel, `oc(number)` the name. The program is
in `OC` itself (2006), or in `MP` at the channel (older: `OC` bit 0x8000). A channel has
two words in `MP`, in Finale 3.5 one; the release tells, not the length, as a two-word
list can be cut short. Channel and program found this way are NotePad's for 20,552 of
20,574 parts. NotePad lists the instruments of all layers that have notes and names the
instrument on each note where a part has several. The layers of a staff may use
different instruments: that is how a staff switches to pizzicato or tremolo sounds,
unless an expression with a program change does it.

**Volume and pan** are stored per channel in `CP`, in 2006 files only. NotePad writes
80 and centre for all others.

**Percussion.** A staff has unpitched notes when `IS` offset 10 has bit 0x2000, and only
then (all 40 such parts of NotePad, none of the others). `DS(staff)` names its percussion
map and has a mask of 128 bits: the input notes of the map that the staff has.
`DF(map, note)` are the map's notes and `DN` their names. The *input note* is the stored
pitch read in C major with its alteration (the staff's key is not used). If its bit is set
the note is drawn at the `DF` entry's staff position, plays the entry's playback note and
has the entry's notehead; otherwise it is drawn at its stored place and plays the input
note, also where the map has an entry (NotePad: 32 of 32 sounds with the bit, 19 of 19
without). Positions count from middle C in treble clef. On a one-line staff
(`topLines` 1, `botLines` 4) the line is position 6, which MusicXML, counting from the
bottom line, calls E4: 4 steps lower.

`IS` offset 6 is **not** the map. It is the font of the staff's noteheads (bit 0x20 of
offset 10), which is why pitched staves have it too. The same character is another head in
another font: 121 is an x in a percussion font and an open triangle in the music font.

**Expressions** act by the playback type in `DT` or `DO`:

| type | value | result |
|---|---|---|
| 1 | beats per minute, beat length in `aux` | tempo in quarters = value * aux / 1024 |
| 2 | key velocity 0 to 127 | NotePad `dynamics` = value / 0.9 |
| 3 | semitones | 12 and -12 on octave signs |
| 0xC0 | General MIDI program from 0 | change of sound (45 pizzicato, 48 strings) |
| 0xB0, 0xD0, 0xE0 | controller, pressure, pitch wheel | not in NotePad's XML |

With flag 0x2000 the value is the number of `XS`, a shape used as a curve. A program
change acts on the instrument of the marking's layer or note, else on the staff's first.
A `DY` mark with flag 0x80 is not shown but still plays (82 of 87 are program changes,
which NotePad writes as a bare `sound`).

NotePad does not know flag 0x2000: for the drawn hairpins (`DO` with type 2 whose value is `XS` 1 or
2) it writes the number of the curve as a velocity, `dynamics="1"` or `"2"`. Of the 1,544
velocities only NotePad has in 2,032 checked files, 1,534 are such numbers. They must not be
copied.

**Starting tempo.** Option 39 offset 6 in beats per minute, the beat being option 13
offset 2. NotePad writes it in measure 1 unless a tempo expression stands at the start.

**Continuous data** is in `ME(staff, measure)`, a list of MIDI events. **Tempo tool:**
`AC(measure)`.

### 7.10 Repeats and jumps

Backward repeats (`BR`), endings (`ES`) and text repeats (`RU`) share a pass number, a
target and a flag word. In releases 2005 and 2006 the flag word is (as in 2012):

| bits | meaning |
|---|---|
| 0x0070 | jump action: 0 automatic, 0x10 to the measure with this number (target 0: automatic or no jump), 0x20 to a measure at a distance, 0x30 not known, 0x40 stop (Fine), 0x50 no jump (endings, target always 0: 183 of 183) |
| 0x0C00 | trigger: 0 always, 0x0400 on the pass, 0x0800 until the pass (inferred from the names of the older values) |
| 0x2000 | stands with every jump at a distance in `RU`; not known |
| 0x0001, 0x0004, 0x0008, 0x0080 | not known |

- Action 0x10 with a target other than 0 is a jump to that measure number: NotePad
  writes `dalsegno` or `tocoda` with it (49 of 49).
- Action 0x20: the target is added to the measure of the repeat (95 of 95).
- Action 0x40: NotePad writes `fine`. The target is 0 or -1.
- Action 0x30: 64 text repeats; NotePad writes no jump for them. In 26 the target is
  the number of a measure with a text repeat, in the others not.

Releases 2000 to 2004 store the same facts in other bits. The rule below turns them
into the word above for 2,166 of 2,166 `BR`, 2,393 of 2,393 `ES` and 1,076 of 1,082 `RU`
records:

| old bits | new |
|---|---|
| 0x0C00 = 0, 0x0400, 0x0800 | same trigger (`ES`: 0 becomes 0x0400) |
| 0x0C00 = 0x0C00 | "stop on the pass": trigger 0x0400, action 0x40 |
| 0x0200 | action 0x30 (goes before the stop) |
| 0x1000 | action 0x20; without it 0x10 |
| 0x0040 | 0x0004, in `BR` and with the stop action only |
| 0x2000, 0x0001, and 0x0008 except in `ES`, 0x0080 in `BR` | same |

In 3.5 to 98 the trigger is a different list: in `BR` and `RU` 0x0400 becomes "always"
(246 and 142 records) and 0x0100 or 0x0800 with 0x0080 becomes always with 0x0080 in `BR`,
without it in `RU`; every `ES` becomes 0x0420. The names of those values are not known.

A `BR` with no passes and no flags (122 records) gets no backward repeat from NotePad: the
barline is `MS` flag 0x04, which those measures lack.

What NotePad plays at a text repeat (1,300 placements, all versions):

- Automatic action or 0x10 with target 0: nothing for words; the segno or coda sign (`%`, `Þ` in a
  music font) gets the label `segno` or `coda` = its own measure number (520 placements, no
  other label).
- The pass counts every time the bar was played, in repeats and after jumps alike.
- A jump to measure 1 is `dacapo`, to an earlier or the same measure `dalsegno`, to a later one
  `tocoda`. In 17 placements with the trigger "always" a jump ahead is written `dalsegno`.
- Stop on pass 2 or later is `fine`; with pass 0 or 1 nothing.
- Nothing with action 0x30, with the trigger 0x0800 (until the pass), or with the bit 0x0008
  (17 of 17).
- Only the first placement of a measure is exported.

An ending ends at the last measure flagged `MS` 0x02 before the next one starts. Where that has no
backward repeat but the target of `ES` is the measure right behind a later one, that repeat closes it
(16 of 17; the target is never there in the 121 brackets that end at the flag). It is a "stop" where the
repeat is, where `ES` jumps at a distance, or where the right hook is drawn (`ES` offset 14 below 20) and
its right end is at the barline (offset 18 below 30).

**Pass numbers of endings.** `EE` holds 1 in every ending whose passes nobody set: of the about
1,550 endings whose text is a number other than what `EE` says, about 1,520 have `EE` 1 (1,074 of them print "2.", in 883 files).
NotePad writes the 1. Read the text (`ET`) where it is nothing but numbers, also where `EE` has others (2310, 2442, 2860, 4944: only the
text fits the repeats), unless `EE` has the same and more. With 1 in `EE` and no number in the text, an ending behind a repeat is the
next pass, and one that touches the ending before it goes on with that.

**Number of passes.** `BR` holds 2 in most repeats, also where endings for three or four passes follow. Where it was filled in it is one
more than the passes of the ending (`1,2` has 3, `1,2,3` has 4). A player needs the pass of the next ending, less the other
backward repeats of the section.

### 7.11 Values a reader does not need and NotePad does

Found by writing files (`mus-testset.md`) that NotePad 2012 opened but showed without the item. They say
little about music, yet a file is only like Finale's with them.

| record | value | without it |
|---|---|---|
| `DT`, 2004 on, words 6 to 17 | 3, 0, 0, 1, 0, 0, 2, 0, 3, 0, 0, 0 | the marking stands at the start of the measure, not at its place |
| `IS`, 2003 on, words 17 to 22 | -517, 1536, 0, 0, 0, 9247 | beams are dropped, rests hidden |
| `MS` offset 10, flag 0x0100 | set where `mt` has a record | the measure text is missing |
| `Sx` types 25 and 26, words 38 to 40 | 1, 1 and 1 (glissando) or 3 (slide) | the line is missing |
| `TX`, 2006, word 12 | 2004 for text blocks, 2006 for expressions | names and page texts are missing |
| `FL`, 2000 on | 10 words, not 5 | the staff's own key is not read |
| `Iu` list 65400, 2006 | a slot for staff 32767, then all staves | no instruments |
| header 0x6C, 0x92 (4 bytes each) | version of the program | "Enigma error", the file is refused (together with the creator tags) |

NotePad does not check the checksums of the pools.

### 7.12 Staff styles and ossias

**Staff styles** (2000 on) change the settings of a staff for a run of bars. `SY(n)` defines one: words 0 to 16
as in `IS`, two mask words that say which settings it sets, and a name. `Sy(staff)` places styles, 24 bytes each.
5,438 files hold Finale's library of definitions, 17 use one (42 placements, all of whole bars). The names of the library
say what the values mean, and NotePad 2012 followed each of them on made files (2000, 2001, 2005; the cases of
`staff_styles` in all eight releases):

| setting | mask | value | NotePad exports |
|---|---|---|---|
| look: `SY` word 2, low 4 bits | second word 0x1000 | 1 slashes, 2 rhythm | `<measure-style><slash>` |
| | | 3, 4 repeat of one, two bars | `<measure-repeat>`, and the notes |
| | | 5, 6 blank | the notes with `print-object="no"` |
| layer: word 2, bits 4 and 5 | | layer less one | only this layer changes |
| other layers: word 2, 0x0200 | | clear: the other layers are not drawn either | as above |
| 0x0100 | | clear: articulations and lyrics of the blank notes are not drawn | left out |
| transposition: word 10, clef byte 13 | first word 0x0100 | as in `IS` | a new key and `<transpose>` |
| staff lines: words 7 and 8 | first word 0x0080 | as in `IS` | `<staff-details>` |
| staff not drawn: word 11, 0x0004 | second word 0x0100 | as in `IS` | `<staff-details print-object="no">` |

The masks stand at words 18 and 19 (96 bytes, up to 2002) or 36 and 37 (132 bytes). Without its mask bit a value does
nothing. Where two styles meet, the later one in the record counts for what it sets. A bar without a frame hold under
a blank style has a hidden rest (34 of 34); one with an empty hold a visible one (14 of 14).

We read the blank look and, where one style covers the whole staff, the transposition. MuseScore 4.7.5 passes over a
`<transpose>` in the middle of a part and plays the written notes, so there the staff keeps its own: two real
files, in one bar each; the only staff whose transposition would change rests in it. Slashes occur in no file. A bar repeat occurs in one, on the first bar, where nothing can be repeated; MuseScore would put the sign in place
of the notes.

**Ossias** are small extra staves that show a bar of the same file: `AH(n)` has their signatures, `AM(n)` the staff, the
bar and the size, `PM(page)` the place. 108 files have definitions, three place one. NotePad draws it and exports nothing.
In two of the three the bar shown is blank at its own place through a staff style.

## 8. Tags

"o" records are in the others pool, "d" in the details pool. Status:
**decoded** = every byte that varies between files has a meaning; **partly** =
some have; **unknown** = none; **setting** = a program setting with no known field.
Where a record's layout differs by version, fields list their versions.

<!-- tags:begin -->

### 8.1 Tags with known fields

#### `09` (others): document option

Bar line options; only the last word is known.

Kind music, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 23.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 10 | 2 | u16 | finalBar | 2001 on: 1 = the last measure gets a final barline where it stores a plain one, 0 = it stays plain; no effect before 2001 [not fully known] | NotePad light-heavy in 1,430 of 1,430 files with 1, in 0 of 47 with 0, 47 |

2012 tag 23: layout changed, 2 word(s) followed by value (7368 files).

#### `19` (others): time signature options

How 4/4 and 2/2 are printed.

Kind music, status setting. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 33.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 4 | 2 | u16 | abbreviateCommon | 1 = 4/4 is printed as C | NotePad symbol "common" in 4,037 of 4,037 files with a 4/4 |
| 6 | 2 | u16 | abbreviateCut | 1 = 2/2 is printed as cut C | NotePad symbol "cut" in 117 of 117 files with a 2/2 |

2012 tag 33: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `IS` (others): staff spec

One per staff: clef, lines, transposition, rest placement, names, visibility flags.

Kind music, status partly. 7397 files. Record 36 to 72 (usually 36) bytes. Key: cmper = staff number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 231.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | botBarlineOffset | bottom barline offset | ETF spec |
| 2 | 2 | s16 | baseyoff | base y offset (tablature) | ETF spec |
| 4 | 2 | u16 | flags2 | a flag word, not a font: the high byte is 0 in 3.x, 0x07 in 2000, 0x67 in 2001-2003, 0x77 from 2004, 0x17 in a few; bits not known [not fully known] | values by release |
| 6 | 2 | u16 | noteheadFont | FN number of the staff's own notehead font; used where offset 10 has 0x20 | names a font of the file wherever it is set: a percussion font on percussion staves, the music font on pitched ones |
| 8 | 2 | u16 | flag | staff flags; bits not listed [not fully known] | ETF spec |
| 10 | 2 | u16 | flag2 | 0x2000 percussion notation: the notes are unpitched, map in DS; 0x20 own notehead font (offset 6); 0x0200 tablature staff (21 staves in 6 files, all unused: not in the staff list of the score); 0x1000 (2006) the staff has styles (`Sy`); other bits not known [not fully known] | NotePad: set on all 40 parts with unpitched notes and on none of about 19,800 others; 0x0200: seen in NotePad 2012 on made files (2001, 2005) |
| 12 | 1 | u8 | defaultClef | clef index in force before the first frame hold | converter |
| 13 | 1 | u8 | clefAlt | second clef index, used with bit 15 of the transposition word | converter |
| 14 | 2 | u16 | topLines | 0: botLines is the number of lines; 1: botLines is a mask of the lines drawn | NotePad 2012 on made files (2001): masks 0, 4, 10, 0x20, 0x404, 0x8000 and counts 0 to 6; no file has another value |
| 16 | 2 | u16 | botLines | number of lines, drawn from the top line down (5 = normal), or with topLines 1 a mask, bit 0 the top line: 4 the middle line, 10 the second and fourth | as topLines; file 6772 has 10 and NotePad writes 2 lines |
| 18 | 2 | s16 | topBarlineOffset | top barline offset | ETF spec |
| 20 | 2 | u16 | transposition | bits 0-5 key alteration, bits 6-11 diatonic interval (both 6-bit signed), bit 15 = change to clef +13 [not fully known] | converter |
| 22 | 2 | u16 | visibility | 0x0001 staff ignores the key signature: its notes count from C; 0x0010 no time signature; 0x0020 no key signature; 0x0100 name not printed; 0x0200 text repeats not shown; 0x0800 marks placed on every staff not shown; 0x0400 no measure numbers; 0x4000 floating time; 0x8000 floating key; 0x0002 no chord symbols (no file has it); 0x0004 the staff is not drawn; 0x0008 no clefs; 0x0040 repeat barlines drawn as plain ones; 0x0080 no barlines but those of repeats; 0x1000, 0x2000 not known (335 and 820 staves): no effect on clef, signatures, notes, chords, lyrics, repeats, endings or marks [not fully known] | NotePad on 21,454 staves: key hidden 79 of 79 explained by 0x01 and 0x20; time shown on 0 of 61 staves with 0x10; name hidden on 2,530 of 2,794 with 0x0100; measure numbering none on 6,904 staves, all with 0x0400; copied unchanged into 2012 on 21,408 of 21,413; 0x0002 to 0x0080, 0x1000 and 0x2000: seen in NotePad 2012 on made files (2001, 2005) with one bit per staff, 7397 |
| 24 | 2 | u16 | dwRest | double-whole and whole rest position, two signed bytes, staff steps [not fully known] | ETF spec |
| 26 | 2 | u16 | otherRest | other rest positions, two signed bytes, staff steps [not fully known] | ETF spec |
| 28 | 2 | s16 | stemReversal | stem reversal line, staff steps from top line | ETF spec |
| 30 | 2 | u16 | fullName | text block number of the full name; 0 none | converter; ETF spec, 197 |
| 32 | 2 | u16 | abbrvName | text block number of the abbreviated name; 0 none | converter; ETF spec |

36 bytes up to 2002, 72 bytes from 2003 on (bytes 36-71 not known; words 17 to 22 are mostly -517, 1536, 0, 0, 0, 9247, and with zeros NotePad drops beams and hides rests). botLines 4 with topLines 1 is a one-line staff (NotePad staff-lines 1: 76 of 77), botLines 10 one of two lines (6772). 2012 tag 231: layout changed, 16 word(s) followed by value (7368 files).

#### `MS` (others): measure spec

One per measure: width, key, time signature, barline and repeat flags.

Kind music, status partly. 7397 files. Record 12 to 36 (usually 24) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 176.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | width | measure width, EVPU, before the stretch of the system | converter; ETF spec; NotePad width, see `SS` horzPercent, 7397 |
| 2 | 2 | u16 | key | key signature (spec section 4); 0 = none stored | converter; ETF spec |
| 4 | 2 | u16 | beats | beats per measure; with a composite signature the count of the first group | converter; ETF spec |
| 6 | 2 | u16 | divbeat | length of one beat, EDU; with a composite signature the TL/TU number | converter; ETF spec |
| 8 | 2 | u16 | auxflag | 0x0001 space by time signature (ETF); 0x0008 probably "always print the time signature" (4 files; NotePad does not follow it); 0x0010 a change of time signature is not printed here; 0x0040 composite time signature (TL/TU); 0x0400 measure spacing record MI here; 0x2000 smart shape Mx here; the other bits not known [not fully known] | converter; ETF spec; records present: MI 23,464 of 25,123, Mx 78,729 of 81,380; 0x0010: NotePad writes no time at 573 of 573 changes with it, and one at 11,302 of 11,319 without (the 17 follow a composite signature) |
| 10 | 2 | u16 | meflag | 0x01 text repeat RU here; 0x02 ending (ES, EE, ET) here; 0x04 backward repeat BR here; 0x08 forward repeat; 0x0100 measure text mt here (at 436 of 616 measures with a record and 353 of 77,352 without); bits 4-7 right barline (0 none, 1 normal, 2 double, 3 dashed, 4 heavy, 5 final); 0x4000 expression DY here; the other bits not known. In 2001 to 2006 the last measure is drawn final where it stores 1 [not fully known] | records present: RU 1,443 of 1,443, BR 3,066 of 3,066, ES 3,506 of 3,506, DY 55,491 of 55,780; NotePad barlines: double 12,596 of 12,613, final 5,024 of 5,024, heavy 1,247 of 1,270 |
| 12 | 2 | u16 | dispBeats | beats of the printed time signature, used with 0x04 of `dispFlags`; with 0x0100 the number of a TU record [records of 24 bytes or more] | NotePad time: 11,302 of 11,302 printed changes; a pickup stored as 1/4 is printed 4/4 |
| 14 | 2 | u16 | dispDivbeat | beat length of the printed time signature, EDU; with 0x0200 the number of a TL record | as dispBeats |
| 16 | 2 | u16 | dispFlags | 0x04 the printed signature is the one at 12 and 14; 0x02 it is abbreviated (C, cut C); 0x0100 and 0x0200 (seen together) it is composite; 0x0010 to 0x0080 (0xF0 in most files) and 0x0800 not known [not fully known] | NotePad: symbol "common" or "cut" on 421 of 421 with 0x06, on 0 of 321 with 0x04 alone; composite 5 files |

A record of 12 bytes (3.x) keeps the printed signature in `ms`. Bytes 18 to 35 are not known. 2012 tag 176: layout changed, 9 word(s) followed by value (7368 files).

#### `OC` (others): instrument channel

MIDI channel (and in 2006 program) of an instrument.

Kind music, status partly. 7397 files. Record 12 bytes. Key: cmper = instrument number from 1 (PL word + 1). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 185.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | channel | low byte: MIDI channel from 0; 0x8000 = the program is in MP; 0x4000 also occurs, not known [not fully known] | NotePad XML: channel and program right for 20,552 of 20,574 parts, most others in files whose parts are in another order; the next instrument 5 of 17,483 |
| 2 | 2 | u16 | program | 2006: General MIDI program from 0 [versions 2006] | 2012 copy: 2,071 of 2,071 instruments |

A channel of 16 or more is one of a second port: NotePad writes it modulo 16 (5 of 5). 2012 tag 185: merged, proven by value (OC (+MP) -> 185 (channel, program): 13758/13758 through MP, 2071/2071 direct (2006); control (next channel) 0/13043).

#### `PL` (others): staff instruments

Which playback instrument each layer of a staff uses, and whether it plays.

Kind music, status partly. 7397 files. Record 12 to 48 (usually 24) bytes. Key: cmper = staff number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 230.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | layer1 | instrument number minus 1 of layer 1 [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005] | NotePad XML: name of oc for 20,541 of 20,658 parts; channel and program 20,462 |
| 2 | 2 | u16 | layer2 | the same for layer 2 [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005] | 2012 copy; layers with notes give the instruments of the XML part in 333 of 391 |
| 4 | 2 | u16 | layer3 | the same for layer 3 [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005] | as layer 2 |
| 6 | 2 | u16 | layer4 | the same for layer 4 [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005] | as layer 2 |
| 8 | 2 | u16 | other1 | instrument of a fifth voice: chords or expressions (which one is not known) [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005; not fully known] | 2012 copy: equals slot 0 there |
| 10 | 2 | u16 | other2 | instrument of a sixth voice, the other of the two [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005; not fully known] | 2012 copy: equals slot 1 there |
| 12 | 2 | u16 | play | two bits per voice: bits 0-7 layers 1 to 4, bits 12-15 the two other voices. Low bit = plays; high bit = second flag (solo, inferred). 0x5055 = all play [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005; not fully known] | 2012 copy: flags equal in about 88,000 records |
| 0 | 2 | u16 | instrument | 2006: six slots of 8 bytes. Instrument number minus 1; slots 0 and 1 are other1 and other2, slots 2 to 5 are layers 1 to 4 [repeats every 8; versions 2006] | 2012 copy; NotePad XML |
| 6 | 2 | u16 | play | bit 0 = plays, bit 1 = second flag [repeats every 8; versions 2006; not fully known] | 2012 copy; meaning from the older mask |

Links a staff to its instruments (section 7.9). Words 1 and 2 of a 2006 slot are always 101 and 33. 2012 tag 230: layout changed, 17 word(s) followed by value (7368 files).

#### `oc` (others): instrument name

Name of an instrument.

Kind music, status decoded. 7397 files. Record 12 to 24 (usually 12) bytes. Key: cmper = instrument number from 1, as OC. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 186.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | name | NUL-terminated name [repeats every 1] | NotePad 2012 controlled compare, 10 |

The name is NotePad's score-instrument name for 20,541 of 20,658 parts. 2012 tag 186: text widened, proven by value (8 -> 16 bit characters: 15779/15779, control 3).

#### `GF` (details): frame hold

Ties a staff and a measure to its clef and to up to four frames (layers).

Kind music, status partly. 7390 files. Record 10 to 20 (usually 20) bytes. Key: cmper1 = staff number, cmper2 = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1044.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | frame1 | frame of layer 1 [versions 3.5, 3.7, 97] | converter |
| 0 | 2 | u16 | clef | clef index, or CE list number if flag 0x0400 [versions 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006] | converter |
| 2 | 2 | u16 | clef | clef index, or CE list number if flag 0x0400 [versions 3.5, 3.7, 97] | converter |
| 2 | 2 | u16 | flags | 0x0400: clef word is a CE list number [versions 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006; not fully known] | converter |
| 4 | 2 | u16 | clefPercent | clef size in percent (75) [versions 2004, 2004b, 2005, 2006] | converter, 34 |
| 4 | 2 | u16 | frame1 | frame of layer 1 [versions 98, 2000, 2001, 2002, 2003] | converter |
| 6 | 2 | u16 | frame1 | frame of layer 1 [versions 2004, 2004b, 2005, 2006] | converter |
| 6 | 2 | u16 | madeNumber | running number in the order holds were created (LL key) [versions 3.5, 3.7, 97] | converter |
| 6 | 2 | u16 | frame2 | frame of layer 2 [versions 98, 2000, 2001, 2002, 2003] | converter |
| 8 | 2 | u16 | frame2 | frame of layer 2 [versions 2004, 2004b, 2005, 2006] | converter |
| 8 | 2 | u16 | flags | 0x0400: clef word is a CE list number; 0x0006 (always both bits): layer 1 is not drawn in this measure, but plays; 0x0200 (27,331 holds) and 0x0040 not known [versions 3.5, 3.7, 97; not fully known] | converter; NotePad print-object no on all 161 notes of layer 1 in such holds and on none of 4 in layer 2, 5 |
| 8 | 2 | u16 | frame3 | frame of layer 3 [versions 98, 2000, 2001, 2002, 2003] | converter |
| 10 | 2 | u16 | frame3 | frame of layer 3 [versions 2004, 2004b, 2005, 2006] | converter |
| 10 | 2 | u16 | frame4 | frame of layer 4 [versions 98, 2000, 2001, 2002, 2003] | converter |
| 12 | 2 | u16 | frame4 | frame of layer 4 [versions 2004, 2004b, 2005, 2006] | converter |

Versions up to 2003 and 3.x differ, see the field versions. Which base applies also follows the IS length (36 bytes: +4, 72: +6); 134 of 134 sampled documents agree. 2012 tag 1044: layout changed, 7 word(s) followed by value (7362 files).

#### `FR` (others): frame

The entries of one layer of one measure: first and last entry of a chain.

Kind music, status partly. 7384 files. Record 12 to 24 (usually 12) bytes. Key: cmper = frame number (named by GF). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 146.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | u32 | startEntry | first entry number (one-incidence record) [records of 12 bytes] | converter; ETF spec |
| 0 | 4 | u32 | startTime | position of the first entry in the measure, EDU (two incidences) [records of 24 bytes] | converter |
| 4 | 4 | u32 | endEntry | last entry number (one-incidence record) [records of 12 bytes] | converter; ETF spec |
| 12 | 4 | u32 | startEntry | first entry number (two incidences) [records of 24 bytes] | converter; ETF spec |
| 16 | 4 | u32 | endEntry | last entry number (two incidences) [records of 24 bytes] | converter; ETF spec |

2012 tag 146: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7357 files).

#### `DT` (others): text expression definition

A dynamic, tempo word or other marking that can be put on measures or notes.

Kind music, status partly. 7361 files. Record 12 to 108 (usually 24) bytes. Key: cmper = expression number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 241.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | u8 | fontNumber | FN number (low byte of the word) [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003] | exists in FN: 209,561 of 209,561 |
| 1 | 1 | u8 | fontSize | point size (high byte of the word) [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003] | NotePad font-size = this times the reduction of page, system and staff (12 to 10.2, 14 to 11.9, 16 to 13.6 on 85 % pages) |
| 0 | 2 | u16 | text | number of the text block TX with the words [versions 2004, 2004b, 2005, 2006] | converter; 2012 copy |
| 2 | 2 | u16 | style | bit 0 bold, bit 1 italic, bit 2 underline, 0x40 fixed size (`absolute` of the named form): no reduction applies [versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003; not fully known] | NotePad font-weight 21,128 of 21,155, font-style 21,155 of 21,155 |
| 4 | 2 | u16 | value | playback value; meaning by the playback type. A text that is only `#` prints this number (2 files) | NotePad tempo 944 of 945, dynamics (value / 0.9) 7,330 of 7,449 |
| 6 | 2 | u16 | aux | tempo: beat length in EDU (1024 = quarter) | NotePad tempo = value * aux / 1024: 944 of 945 |
| 10 | 1 | u8 | playType | 0 none, 1 tempo, 2 key velocity, 3 transposition in semitones, 0xB0 controller, 0xC0 program change, 0xD0 channel pressure, 0xE0 pitch wheel; 4, 7 and 14 not known [not fully known] | NotePad tempo and dynamics as above; value 12 or -12 on octave signs, 45 / 48 on pizz. and arco |
| 11 | 1 | u8 | flags | 0x08 has an enclosure De; 0x20 value is the number of an executable shape XS; 0x10 occurs with types 1, 0xB0, 0xC0 only; 0xC0 user-made in 98 to 2003 (inferred), dropped later; 0x01, 0x02, 0x04 not known [not fully known] | De exists for every 0x08; XS exists for 38,426 of 38,430 |
| 12 | 1 | char[] | text | the words, NUL-terminated [repeats every 1; versions 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003] | 2012 copy; converter |

Offsets 10 and 11 are the low and high byte of one word (section 4.1). From 2004 on, offset 12 and later is as in 2012 tag 241 and not decoded. NotePad writes "rehearsal" for expressions with an enclosure, not for a kind of its own. 2012 tag 241: layout changed, 13 word(s) followed by value (7334 files).

#### `IX` (others): articulation definition

One articulation: the signs drawn above and below the note, where they go, and what they do to playback.

Kind music, status partly. 7323 files. Record 36 to 48 (usually 48) bytes. Key: cmper = articulation number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 121.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | charMain | character used when the sign is above the note | converter; NotePad compare (fermata upright/inverted, marcato up/down), 430 |
| 2 | 2 | u16 | fontMain | high byte point size, low byte font number (`FN`, 0 = the music font) | every font number exists in FN (178,594 definitions); same packing as IV, 3258 |
| 10 | 2 | u16 | flags | bits 0-2: side: 0 notehead side, 1 stem side, 2 always above, 3 always below. 0x08 y is set to yDefault. 0x10 x is centred on the note (inferred: x takes few values). 0x20 repeated sideways, 0x40 repeated (arpeggio 0x40, trill line 0x1060; inferred). 0x1000 / 0x4000 above uses main / below uses alt; 0x2000 above uses alt. 0x80, 0x200 not known [not fully known] | NotePad placement: side 0 opposite to the stem, 1 with it, 2 above, 3 below, in 33,527 of 34,499 single-layer notes; exceptions not explained, probably moved by hand, 874 |
| 12 | 2 | u16 | charAlt | character used when the sign is below the note (above with flag 0x2000) | NotePad compare: marcato 94/118, fermata 85/117, 430 |
| 14 | 2 | u16 | fontAlt | as fontMain, for charAlt | every font number exists in FN, 3258 |
| 16 | 2 | s16 | xMain | horizontal shift of the main sign, EVPU | NotePad default-x of signs whose two shifts differ: main on 669 of 729 upstem notes, 55 |
| 18 | 2 | s16 | yMain | vertical shift of the main sign, EVPU [not fully known] | place beside xMain; only a weak best fit of NotePad default-y |
| 20 | 2 | s16 | yDefault | default distance from the note, copied to y of IM | see IM y, 1369 |
| 22 | 2 | u16 | playFlags | 0x40 changes playback; 0x20 durations are percent; 0x08 velocities are percent, else added; 0x02 / 0x04 main / alt is a shape; 0x01 not known (set for staccato, tenuto, fingerings) [not fully known] | the duration, velocity and start words are non-zero only with 0x40 (18,261 definitions, none without); shape words agree with 0x02/0x04 in 99 %, 3051 |
| 28 | 2 | s16 | xAlt | horizontal shift of the alternative sign, EVPU | as xMain: alt on 1,193 of 1,310 downstem notes, 71 |
| 30 | 2 | s16 | yAlt | vertical shift of the alternative sign, EVPU [not fully known] | place beside xAlt |
| 32 | 2 | u16 | shape | SD number drawn instead of charMain (playFlags 0x02); 0 draws nothing; spec 7.4.7 | converter; values, 3024 |
| 34 | 2 | u16 | shapeAlt | SD number drawn instead of charAlt (playFlags 0x04) | values, 3024 |
| 36 | 2 | s16 | startTop | start shift of the top note, EDU; percent with playFlags 0x10 [records of 48 bytes; not fully known] | values; all but 8 are 0 |
| 38 | 2 | s16 | startBottom | start shift of the bottom note, EDU: -256 for the arpeggio [records of 48 bytes; not fully known] | values: only the arpeggio sign has it, 3039 |
| 40 | 2 | s16 | durationTop | playing length of the top note: percent with 0x20 (staccato 40, breath 50, tenuto 105) [records of 48 bytes; not fully known] | values by sign; no NotePad output to test it, 1949 |
| 42 | 2 | s16 | durationBottom | the same for the bottom note [records of 48 bytes; not fully known] | values by sign, 1949 |
| 44 | 2 | s16 | velocityTop | velocity of the top note: percent with 0x08 (accent 125), else added (accent 26) [records of 48 bytes; not fully known] | values by sign, 2182 |
| 46 | 2 | s16 | velocityBottom | the same for the bottom note [records of 48 bytes; not fully known] | values by sign, 2182 |

Words at 4, 6, 8, 24 and 26 are 0 in all 178,594 definitions looked at. Which sign it is: the character in the music font, see 7.3. Only the 48-byte form was tested. Which note is "top" and which "bottom" is inferred from the arpeggio. 2012 tag 121: layout changed, 16 word(s) followed by value (7296 files).

#### `DO` (others): shape expression definition

A marking drawn as a shape.

Kind music, status partly. 7256 files. Record 12 to 48 (usually 12) bytes. Key: cmper = shape expression number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 235.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | shape | SD number | exists in SD: 184,269 of 184,344 |
| 4 | 2 | u16 | value | playback value as in DT | same layout as DT; XS link |
| 10 | 2 | u16 | flags | low byte playback type, 0x2000 executable shape, as DT; 0x0100 and 0x0800 not known [not fully known] | same bits as DT |

From 2004 on, offset 12 and later is not decoded. 2012 tag 235: layout changed, 10 word(s) followed by value (7229 files).

#### `XS` (others): executable shape

A shape used as a playback curve by an expression.

Kind music, status partly. 7247 files. Record 12 bytes. Key: cmper = value of a DT or DO with flag 0x2000. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 136.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | shape | SD number of the curve that steers the playback; it rises for a crescendo and falls for a diminuendo | exists in SD: 79,606 of 79,817 |

Words 1 to 3 vary and are not known. Words 1 to 3 (bytes 1, 1, 4, 13, 1 mostly) are not known. 2012 tag 136: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7220 files).

#### `RT` (others): text repeat definition

Words of a text repeat such as Fine or D.S.

Kind music, status decoded. 7224 files. Record 12 to 72 (usually 12) bytes. Key: cmper = text repeat number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 246.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | text | NUL-terminated text [repeats every 1] | converter |

2012 tag 246: text widened, proven by value (8 -> 16 bit characters: 60047/60047, control 29).

#### `IV` (others): chord suffix

The characters of a chord suffix; 12 bytes per character.

Kind music, status partly. 7222 files. Record 12 to 108 (usually 48) bytes. Key: cmper = suffix number (CH). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 125.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | char | character code, or the number itself if flag 0x0800 [repeats every 12] | converter; ETF spec; the characters spell NotePad's kind text on 6,612 of 6,792 chords; the rest are music-font signs, 423 |
| 2 | 2 | s16 | x | horizontal shift, EVPU [repeats every 12] | ETF spec |
| 4 | 2 | s16 | y | vertical shift, EVPU [repeats every 12] | ETF spec |
| 6 | 2 | u16 | fontSize | high byte point size, low byte font number [repeats every 12] | ETF spec |
| 10 | 2 | u16 | flags | 0x0800: char is a number [repeats every 12; not fully known] | converter; ETF spec |

2012 tag 125: layout changed, 26 word(s) followed by value (7195 files).

#### `IK` (others): chord playback

The notes a chord suffix plays.

Kind music, status decoded. 7220 files. Record 12 to 24 (usually 12) bytes. Key: cmper = suffix number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 126.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | note | one word per note, ends at 0; a second list in the next 12 bytes replaces the first; ETF: MIDI numbers (C triad 60 64 67) [repeats every 2] | converter; ETF spec |

ETF calls them MIDI note numbers, the converter names them intervals; both give the same chord modulo 12. Modulo 12 the set gives NotePad's chord kind, e.g. 0 3 7 minor, 0 4 7 10 dominant (423 files). 2012 tag 126: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7193 files).

#### `DF` (details): percussion map note

One input note of a percussion map.

Kind music, status decoded. 7142 files. Record 10 bytes. Key: cmper1 = map number, cmper2 = MIDI input note. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 313.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | playbackNote | MIDI note played | converter |
| 2 | 2 | s16 | staffPosition | staff position, 0 = middle C as a treble clef has it (6 = middle line) | converter; NotePad compare, 1 |
| 4 | 2 | u16 | closedHead | notehead character for quarter notes and shorter, in the staff's notehead font | converter, 1 |
| 6 | 2 | u16 | openHead | notehead character for half notes and longer | converter, 1 |

A staff names its map in DS. A record of zeros is an input note without an entry. A note without one is drawn where it is stored (section 7.9). 2012 tag 313: layout changed, values prove it (10 files).

#### `DL` (others): percussion map name

Name of a percussion map.

Kind music, status decoded. 7142 files. Record 12 to 48 (usually 12) bytes. Key: cmper = map number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 131.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | name | NUL-terminated name [repeats every 1] | converter |

2012 tag 131: names widened to 32 or 16 bits per character, seen in one file only. NotePad drops unused maps.

#### `DN` (details): percussion note name

Name of a percussion map note.

Kind music, status decoded. 7141 files. Record 10 to 50 (usually 20) bytes. Key: as DF. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | name | NUL-terminated name [repeats every 1] | converter |

No 2012 counterpart found.

#### `MP` (others): channel programs

General MIDI program per channel.

Kind music, status partly. 6650 files. Record 12 to 264 (usually 264) bytes. Key: cmper = 0 for the table in use; the use of other keys (65534) is not known. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005. 2012 tag 185.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | program | one word per channel: General MIDI program from 0 [repeats every 2; versions 3.5; not fully known] | 2012 copy |
| 0 | 2 | u16 | program | low byte: General MIDI program from 0; high byte: 1 or 2 where the second word is a bank [repeats every 4; versions 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006; not fully known] | 2012 copy, OC and MP together: 13,758 of 13,758 instruments, control 0 of 13,043 |
| 2 | 2 | u16 | bank | MIDI bank, high byte CC0, low byte CC32; stored only where the high byte of the program word is not 0 [repeats every 4; versions 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006; not fully known] | NotePad midi-bank = CC0 * 128 + CC32 + 1: 1 for 0, 513 for 0x0400 |

A channel past the end of the record has program 0. 2012 tag 185: merged with OC there, proven by value.

#### `SY` (others): staff style

A named variant of the staff settings. Words 0 to 17 have the layout of `IS`, then more flags and the name in text.

Kind music, status partly. 5438 files. Record 96 to 132 (usually 96) bytes. Key: cmper = staff style number. Versions: 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 232.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 4 | 2 | u16 | look | low 4 bits: 0 normal, 1 slashes, 2 rhythm, 3 repeat of one bar, 4 of two bars, 5 and 6 blank; bits 4-5: layer less one; 0x0200 the other layers are drawn; 0x0100 their articulations and lyrics | names of the library styles; NotePad on made files (2000, 2001, 2005) |
| 16 | 2 | s16 | botLines | number of staff lines, as in `IS` [not fully known] | same place as in `IS`; values |
| 20 | 2 | s16 | transposition | as in `IS` [not fully known] | as botLines |
| 36 | 4 | u16[2] | mask | 2000 to 2002 (96 bytes): which settings the style sets. First word 0x0100 transposition, 0x0080 staff lines; second word 0x1000 look, 0x0100 staff not drawn [records of 96 bytes; not fully known] | names of the library styles; NotePad on made files (2000, 2001, 2005) |
| 48 | 48 | text | name | name of the style [records of 96 bytes] | readable |
| 72 | 4 | u16[2] | mask | 2003 to 2006 (132 bytes): the same [records of 132 bytes; not fully known] | names of the library styles; NotePad on made files (2000, 2001, 2005) |
| 84 | 48 | text | name | name of the style [records of 132 bytes] | readable |

Placed by `Sy`; used in 17 files, while 5,438 hold the library. Masks and look: 7.12. 2012 tag 232: layout changed, 13 word(s) followed by value (5407 files).

#### `DY` (others): score expression placement

Puts an expression on a measure; 12 bytes per marking.

Kind music, status partly. 5298 files. Record 12 to 348 (usually 12) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 177.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | expression | DT number (DO number if flag 0x2000); 0 = empty slot [repeats every 12] | converter; ETF spec; 2012 copy |
| 2 | 2 | s16 | position | 0 or more: place in the measure, EDU; below 0: shift, EVPU [repeats every 12] | 2012 copy, two separate words there: 110,677 of 110,682 |
| 4 | 2 | s16 | y | vertical shift, EVPU [repeats every 12] | 2012 copy |
| 6 | 2 | u16 | separate | number of this marking in DI; 0 none [repeats every 12] | DI slots: section 7.4 |
| 10 | 1 | u8 | staff | with flag 0x10 a staff number; 0 = all staves; else the number of a staff list (DC, dc) [repeats every 12] | NotePad: 0 on all staves 24,360 of 24,741; lists 28,628 of 29,653 |
| 11 | 1 | u8 | flags | 0x10 staff is a staff number; 0x20 shape expression; 0x08 has separate placements DI; 0x01, 0x02, 0x04 not known, without effect on where it is shown; 0x80 hidden, but it plays (section 7.9) [repeats every 12; not fully known] | 2012 copy; NotePad; 0x08 on 9,953 of 10,176 measures with DI |

Which staves show a marking: section 7.4. The flag MS meflag 0x4000 stands at 55,491 of the 57,258 measures with a record. 2012 tag 177: slots of 6 words became slots of 12, proven by value (5,225 files).

#### `Mx` (others): smart shapes of a measure

The smart shapes that start in, end in or pass a measure; 12 bytes each.

Kind music, status partly. 5218 files. Record 12 to 768 (usually 12) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 218.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | shape | Sx number [repeats every 12] | for 237,611 of 238,090 measures of shapes the number is listed |

A shape is listed in every measure from start to end. The flag MS auxflag 0x2000 stands at 78,729 of the 79,379 measures with a record. 2012 tag 218: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 5217 files).

#### `Sx` (others): smart shape

Slur, hairpin, octave line, trill and similar lines.

Kind music, status partly. 5218 files. Record 84 to 96 (usually 84) bytes. Key: cmper = shape number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 217.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | type | see the table in section 7.5 [not fully known] | NotePad XML; counts in section 7.5 |
| 2 | 2 | u16 | flags | 0x8200 mostly; 0x0400 and 1 on hooked, octave and trill lines; not known [not fully known] | values only |
| 4 | 2 | u16 | attach | 0x6000 both ends are entries (all slurs); 0x4000 glissando and slide; 0x1000 custom lines; 0 the ends are places in measures | link: Ex exists for all but 2 slurs |
| 6 | 2 | u16 | startStaff | start staff | converter; NotePad |
| 8 | 2 | u16 | startMeasure | start measure | converter; Mx, 75 |
| 10 | 4 | u32 | start | slur: start entry number; lines: start position in the measure, EDU | converter |
| 14 | 2 | s16 | startX | horizontal shift of the start, EVPU [not fully known] | NotePad relative-x: 959 of 1,413 lines; the others were not explained |
| 16 | 2 | s16 | startY | height of the start, EVPU | NotePad default-y: 10,670 of 12,048 |
| 18 | 2 | u16 | startConnect | where a slur is tied to the note: 0x4201, 0x4205 above; 0x4103, 0x4106 below; 0x4000 lines [not fully known] | NotePad placement (correlation) |
| 20 | 8 | s16[4] | startCurve | slur: control points; crescendo and diminuendo: 36 in the second word is the opening [not fully known] | values only |
| 36 | 2 | u16 | endStaff | end staff | same block as the start |
| 38 | 2 | u16 | endMeasure | end measure | converter; Mx, 75 |
| 40 | 4 | u32 | end | slur: end entry number; lines: end position, EDU | converter |
| 44 | 2 | s16 | endX | horizontal shift of the end, EVPU [not fully known] | same block as the start |
| 46 | 2 | s16 | endY | height of the end, EVPU | same block as the start |
| 48 | 2 | u16 | endConnect | as startConnect [not fully known] | same block as the start |
| 50 | 8 | s16[4] | endCurve | as startCurve [not fully known] | same block as the start |

84 or 96 bytes. Three blocks: start (word 3 on), end (word 18 on), and a third (words 30 to 37) of the same kind for lines that cross a system break (inferred). Words 14 and 29 are flags, not known. 2012 tag 217: payload copied unchanged (97 % of the records that differ from their neighbour, shifted control 0 %; 5217 files).

#### `Ex` (details): entry to smart shape link

Says which smart shape is attached to a note.

Kind music, status decoded. 5048 files. Record 10 to 200 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1064.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | shape | Sx number [repeats every 10] | converter |

2012 tag 1064: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 5047 files).

#### `DC` (others): staff list

Staves on which a mark is shown in the score.

Kind music, status partly. 4362 files. Record 12 to 48 (usually 12) bytes. Key: cmper = staff list number (low byte of the DY staff word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 228.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | staff | staff numbers, ended by 0; 0xFFFF (-1) top staff, beside the staves named after it, 0xFFFE (-2) bottom staff: NotePad does not show the mark there [repeats every 2; not fully known] | NotePad: section 7.4 |

Used in a score; for extracted parts dc. 2012 tag 228: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 4355 files).

#### `Dc` (others): staff list name

Name of a staff list.

Kind music, status decoded. 4124 files. Record 12 to 48 (usually 24) bytes. Key: cmper = staff list number, as DC. Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 225.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | name | NUL-terminated name [repeats every 1] | 2012 copy: 14,186 of 14,186 |

2012 tag 225: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 4117 files).

#### `De` (others): expression enclosure

The frame drawn around a text expression.

Kind music, status partly. 3922 files. Record 12 bytes. Key: cmper = DT number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 242.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | shift, EVPU (0 mostly) [not fully known] | inferred from the range of values |
| 2 | 2 | s16 | y | shift, EVPU (0 mostly) [not fully known] | inferred from the range of values |
| 4 | 2 | s16 | width | margin, EVPU (18 mostly) [not fully known] | inferred from the range of values |
| 6 | 2 | s16 | height | margin, EVPU (18 mostly) [not fully known] | inferred from the range of values |
| 8 | 2 | u16 | lineWidth | line width (147 mostly); 0: the frame is not seen [not fully known] | NotePad writes no enclosure for width 0 |
| 10 | 2 | u16 | flags | low nibble: 1 rectangle, 2 oval; 0x4000 equal sides (square, circle); 0x0800, 0x1000, 0x8000 not known [not fully known] | NotePad: oval 448 of 448 with 0x1000, circle 7 of 7 with 0x4000; rectangle or rehearsal mark otherwise |

Exists for every DT with flag 0x0800; 19 records have no such DT. 2012 tag 242: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 3915 files).

#### `dc` (others): staff list for parts

Staves on which a mark is shown in extracted parts.

Kind music, status partly. 3773 files. Record 12 to 48 (usually 12) bytes. Key: cmper = staff list number, as DC. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 226.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | staff | staff numbers, ended by 0; 0xFFFF (-1) top staff, beside the staves named after it, 0xFFFE (-2) bottom staff, 0xFFFD (-3) shown in a part the list does not name otherwise (every other staff, inferred) [repeats every 2; not fully known] | NotePad: section 7.4; -3 in 20 of 20 markings of 6 one-staff files |

Holds every staff of DC and mostly more (15,120 of 15,891 lists). 2012 tag 226: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 3766 files).

#### `95` (others): clef table

Document option: the clef definitions, 18 bytes per clef index.

Kind music, status partly. 3593 files. Record 288 to 324 (usually 288) bytes. Key: cmper = 65534. Versions: 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 109.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | adjust | staff position of the clef's middle C reference [repeats every 18] | converter; ETF spec, 432 |
| 2 | 2 | u16 | clefChar | music-font character of the clef [repeats every 18] | converter, 432 |
| 4 | 2 | s16 | clefYDisp | vertical display offset [repeats every 18] | converter |
| 8 | 2 | u16 | shapeID | shape drawn instead of a character, 0 none [repeats every 18] | converter |

Absent before 2001 and in 3.x: the clefs are then the program's fixed table (spec section 5). 2012 tag by the rule NN+14 (value-checked for 51 of the 94 option tags, not listed per tag).

#### `IM` (details): articulation placement

Articulations on a note; 10 bytes each.

Kind music, status partly. 3373 files. Record 10 to 60 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1009.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | definition | IX number [repeats every 10] | converter; ETF spec |
| 2 | 2 | s16 | x | horizontal offset from the left edge of the notehead, EVPU. Drawn at x plus the xMain or xAlt of IX [repeats every 10] | NotePad default-x agrees within 2.5 EVPU for 35,268 of 39,086 (control x = 0: 10,843), 1369 |
| 4 | 2 | s16 | xLength | length added to a sideways repeated sign (wavy line, char 126); 0 on nearly all others [repeats every 10; not fully known] | values: non-zero in 43 of 48,305, 27 of them char 126, 16 the arpeggio char 103, 28 |
| 6 | 2 | s16 | y | vertical distance, EVPU. Negative (fermata) or -48 and less (other signs): the sign is across the note from the side its rule names, counted from the drawn stem (7.3.1), not from the stored stem bit [repeats every 10; not fully known] | equals yDefault of IX in 88 % of the signs whose definition has flag 0x08 (2 % without); NotePad compare for the side, 1369 |
| 8 | 2 | s16 | yLength | second vertical value of the arpeggio sign (repeated upwards); 0 on nearly all others [repeats every 10; not fully known] | values: 892 of the 915 non-zero ones are char 103, 22 char 126, 128 |

The spec once had x at offset 4; the ETF example `1 0 0 10 0` and the comparison both put it at 2. Which end of a stem or note y counts from is fitted, not proven: signs above an upstem start at the stem end (84 EVPU over the note). 2012 tag 1009: payload copied unchanged (94 % of the records that differ from their neighbour, shifted control 0 %; 3370 files).

#### `BR` (others): backward repeat bar

Data of a backward repeat barline of a measure.

Kind music, status partly. 2438 files. Record 24 to 48 (usually 24) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 203.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | oldCount | releases up to 2003: 0 to 6, later 0; NotePad drops it. Looks like a leftover pass counter (inferred) [not fully known] | 2012 copy: not taken over |
| 2 | 2 | u16 | totalPasses | number of passes that jump back | converter; 2012 copy: copied in all |
| 4 | 2 | s16 | target | 0 = automatic; otherwise measure number, or distance in measures, by the jump action | 2012 copy: copied in all; meaning by section 7.10 |
| 6 | 2 | s16 | x1 | position of the bracket or handle, EVPU [not fully known] | 2012 copy: copied in all; meaning inferred from range |
| 8 | 2 | s16 | y1 | position, EVPU [not fully known] | as x1 |
| 10 | 2 | u16 | flags | jump action and trigger, section 7.10 | 2012 copy: 2,683 of 2,683 records from 2000 on follow the rule |
| 18 | 2 | s16 | x2 | second position, EVPU [not fully known] | as x1 |
| 20 | 2 | s16 | y2 | second position, EVPU [not fully known] | as x1 |

The flag MS meflag 0x04 stands at 3,066 of these measures and nowhere else. 2012 tag 203: layout changed, 11 word(s) followed by value (2425 files).

#### `EE` (others): ending passes

On which passes the ending is played.

Kind music, status decoded. 2254 files. Record 12 bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 206.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | pass | pass number; list ends at 0; 1 is also the value nobody set (section 7.10) [repeats every 2] | converter |

The passes are NotePad's ending number in 3,506 of 3,506 endings. 2012 tag 206: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 2245 files).

#### `ve` (details): verse lyric

Which syllables of a verse text are sung on a note; 10 bytes each.

Kind music, status decoded. 1790 files. Record 10 to 140 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1108.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | number | verse number (text pool section) [repeats every 10] | converter; ETF spec |
| 2 | 2 | u16 | syllable | syllable index in that section, from 1 [repeats every 10] | converter; ETF spec |
| 4 | 2 | s16 | x | extra horizontal offset, EVPU [repeats every 10] | NotePad relative-x equals it on 2,673 of 2,673 notes with one lyric (all three tags together); 154 more have a value and no relative-x, 174 |
| 6 | 2 | s16 | y | extra vertical offset, EVPU, positive upwards [repeats every 10] | NotePad default-y: 175 of 289 within 3 EVPU (control unmoved: 49), three tags together; the staff median used as reference is rough, 58 |
| 8 | 2 | s16 | wext | word-extension line length, EVPU, signed; 0 or negative: none; 1: the line is an `Sx` of type 39 [repeats every 10] | converter; ETF spec; NotePad extend exactly with it: 194 of 195, and never without (54,661), 48 |

NotePad names the lyric nothing or "verse". An elision is not in the record: it is a hard space (0xA0) inside the syllable, see 7.3. 2012 tag 1108: layout changed, 26 word(s) followed by value (1790 files).

#### `ES` (others): ending start

A repeat ending (volta) starts at this measure.

Kind music, status partly. 1579 files. Record 24 bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 204.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staffList | 2004 and later: number of the staff list; before: leftover counter as in BR [not fully known] | 2012 copy: later values copied, earlier dropped |
| 2 | 2 | s16 | target | measure to jump to at the end of the ending, by the jump action (mostly a distance) | equals the distance to the next ending in 593 records; 2012 copy: copied in all |
| 4 | 2 | s16 | x1 | horizontal position, EVPU [not fully known] | range only |
| 6 | 2 | s16 | x2 | horizontal position, EVPU [not fully known] | range only |
| 8 | 2 | s16 | hookY | height of the lower end of the left hook, EVPU | NotePad end-length = y - hookY for every pair of endings inside a file (249 of 249), 258 |
| 10 | 2 | u16 | flags | jump action and trigger, section 7.10 | 2012 copy: 2,881 of 2,881 records from 2000 on follow the rule |
| 14 | 2 | s16 | rightHookY | height of the lower end of the right hook, EVPU; equal to y: no hook. Not used before 2000 | NotePad end-length of the stop = (y - this) / 2.4: 406 of 678, the others within the drawing of long brackets |
| 16 | 2 | s16 | p2 | position, EVPU [not fully known] | range only |
| 18 | 2 | s16 | rightEnd | right end of the bracket from the barline of its last measure, EVPU | 30 or more: NotePad does not close the bracket there (156 of 157 with a hook) |
| 20 | 2 | s16 | y | height of the bracket line, EVPU, from a base that is fixed per file (0, 72, 96 or 144 mostly) | NotePad default-y: 187 of 187 pairs inside a file, 258 |

NotePad writes an ending start at exactly the measures with this record (157 of 157, 80 files). Which of the position words is text, line or end offset was not separated: the XML values equal none of them directly. 2012 tag 204: layout changed, 8 word(s) followed by value (1570 files).

#### `ET` (others): ending text

Text of a repeat ending bracket.

Kind music, status decoded. 1565 files. Record 12 to 48 (usually 12) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 205.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | text | ending text, NUL-terminated [repeats every 1] | 2012 copy: 2,210 of 2,210, control 13 |

2012 tag 205: text widened, proven by value (8 -> 16 bit characters: 2210/2210, control 13).

#### `TP` (details): tuplet

Tuplet starting at an entry: "n notes of length a in the time of m of length b".

Kind music, status partly. 1512 files. Record 30 to 60 (usually 30) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1072.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | symbolicNum | number of notes played | converter; ETF spec |
| 2 | 2 | u16 | symbolicDur | their written length, EDU | converter; ETF spec |
| 4 | 2 | u16 | refNum | in the time of this many | converter; ETF spec |
| 6 | 2 | u16 | refDur | of this length, EDU | converter; ETF spec |
| 8 | 2 | u16 | lastEntry | index in the frame, from 0, of the last entry of the tuplet; 0 in 2005 and most of 2006: the end is then where the written durations add up to symbolicNum x symbolicDur, or the end of the frame | computed from the durations: 9,544 of 10,369 (control index+1: 497); both ways give the same end in 300 files with tuplets, NotePad's in 12,093 of 12,188 start and stop marks, 545 |
| 10 | 2 | s16 | numberX | horizontal shift of the number, EVPU [not fully known] | inferred from place and values |
| 12 | 2 | s16 | numberY | vertical distance of the number, EVPU [not fully known] | inferred from place and values |
| 14 | 2 | s16 | bracketX | horizontal shift of the bracket, EVPU [not fully known] | inferred from place and values |
| 16 | 2 | s16 | bracketY | vertical distance of the bracket, EVPU [not fully known] | inferred from place and values |
| 18 | 2 | u16 | flags | 0x2000 bracket; 0x8000 bracket only where none of the notes is under a beam (two beamed notes after a rest are enough to drop it); 0x1000 other shape (probably a slur; 46 tuplets); 0x0001 show the number. Without 0x2000 and 0x1000: no bracket. Other bits not known (usual low part 0x691) [not fully known] | NotePad bracket yes/no/absent follows the three bits in 10,267 of 10,341; show-number none exactly where 0x0001 is clear (589 of 589, 3 files); bracket and number equal to NotePad's on 6,049 of 6,089 tuplets of 300 files with this reading, 566 |
| 20 | 2 | s16 | hookLeft | length of the left hook, EVPU, negative towards the notes [not fully known] | inferred: equals hookRight in all 10,369 |
| 24 | 2 | s16 | hookRight | length of the right hook, EVPU [not fully known] | inferred, see hookLeft |

Where NotePad states a side it is the stem side (9,216 of 9,548), whatever the flags. The exceptions to lastEntry were not explained. Words at 22, 26 and 28 are 0 in 97 % of the records and not known. 2012 tag 1072: layout changed, 14 word(s) followed by value (1509 files).

#### `ED` (details): note expression

Expressions attached to a note; 10 bytes each.

Kind music, status partly. 1271 files. Record 10 to 60 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 177.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | expression | DT number, or DO number where bit 15 of the flags is clear [repeats every 10] | converter; ETF spec; 2012 copy: 13,053 of 13,288 |
| 2 | 2 | s16 | x | horizontal offset, EVPU [repeats every 10] | 2012 copy |
| 4 | 2 | s16 | y | vertical offset, EVPU [repeats every 10] | 2012 copy |
| 8 | 2 | u16 | flags | bit 15 set: the number is a DT, clear: a DO; 0x0100, 0x0800, 0x00F0 not known [repeats every 10; not fully known] | where only one of the two definitions plays a velocity, or both play different ones, NotePad plays the one the bit says, 296 |

2012 tag (8 of 11). 2012 tag 177: rekeyed, proven by value (entry -> measure; expression id found in 13053/13288; ED word 1 = 177 word 2 and ED word 2 = 177 word 3 where not relaid (8808/13288, control 1486)).

#### `LL` (details): later-layer link

3.x: names the frames of the second and later layers of a frame hold.

Kind music, status partly. 1203 files. Record 10 bytes. Key: cmper1 = GF madeNumber, cmper2 = 1..3 for layer 2..4 (0 is all zero). Versions: 3.5, 3.7, 97.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | frame | frame number of this layer | converter, 164 |
| 6 | 2 | u16 | madeNumber | repeats cmper1 | converter, 164 |
| 8 | 2 | u16 | flag | 0x0200, as in the hold [not fully known] | converter, 164 |

Names every frame a hold does not: in 1,405 of 1,426 files no frame is left over, in the other 21 the rest is deleted music. No 2012 counterpart found.

#### `PD` (others): expression MIDI dump

Raw MIDI data sent by an expression.

Kind music, status partly. 1178 files. Record 12 bytes. Key: cmper = DT value with MIDI-dump playback. Versions: 2000, 2004, 2004b, 2005, 2006. 2012 tag 192.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | u8[] | midi | MIDI data bytes [repeats every 1; not fully known] | ETF spec |

Mostly zero; 314 files have 3, 0x90, 127 in words 0, 1, 3. The expression that uses a record was not found. 2012 tag 192: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 1176 files).

#### `DS` (others): percussion map of a staff

Which percussion map a staff uses, and which notes of it.

Kind music, status decoded. 1046 files. Record 24 bytes. Key: cmper = staff number. Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 132.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | map | percussion map number (DL, DF, DN) | NotePad display position and midi-unpitched follow this map on the 40 percussion parts, one note excepted |
| 2 | 16 | u16[8] | inputs | 128 bits: input note n is one of the staff's where bit n mod 16 of word n div 16 is set | NotePad: 32 of 32 sounds taken from the map have the bit, 19 of 19 drawn as stored do not; every set bit has a DF entry |

Read only for staves with percussion notation (IS offset 10, 0x2000); a record can stay behind on others, and a percussion staff can lack one (7 staves). Bytes 18-23 are 0. 2012 tag 132: same key and constant value, not proven (6 files).

#### `Ch` (details): chord symbol

Chord symbols on a note; 20 bytes each. (2000 on)

Kind music, status partly. 758 files. Record 20 to 60 (usually 20) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1104.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | root | bits 0-4 scale degree of the root modulo 7, 0 = tonic (of the minor key in minor); bits 8-11 alteration, signed; 0x40 the letter is drawn (without it the chord is still there); 0x20 played (ETF); 0x2000 the suffix is printed (never set in 3.5, which prints it always); 0x8000 drawn as a small letter, and minor if there is no suffix; 0x80, 0x1000 and 0x4000 change nothing in the picture; 0xF000 all set is the sign of a lowered root [repeats every 20; not fully known] | ETF spec; NotePad root 10,529 of 10,529; drawing bits seen in NotePad 2012 on made files of 3.5 to 2005 with one bit per staff, 328 |
| 2 | 2 | u16 | bass | alternate bass, coded like root; written only if 0x40 is set; 0x80 stands under a line below the root, 0x4000 at a slant, 0x8000 small letter [repeats every 20; not fully known] | ETF spec; NotePad bass 244 of 244, none without 0x40 (10,285); drawing bits seen in NotePad 2012 on made files of 3.5 to 2005 with one bit per staff, 56 |
| 4 | 2 | u16 | suffix | IV/IK number; 0 none [repeats every 20] | converter; ETF spec |
| 6 | 2 | s16 | x | horizontal offset, EVPU [repeats every 20] | ETF spec; NotePad gives a relative-x only now and then, not equal to it |
| 8 | 2 | s16 | y | vertical offset, EVPU, positive upwards [repeats every 20] | NotePad default-y between chords of one measure: 148 of 148 (control 19), 22 |

The second 10 bytes hold 0/12/24, 0/102, 0/1/2 and two zeros; not known (perhaps the fretboard). Read as 10-byte slots they would give a false second chord. 2012 tag 1104: rekeyed, proven by value (entry -> (staff, measure); suffix and next word agree 590/893 (CH), 2661/3454 (Ch), control 27/893, 111/3454; missing ones: chords NotePad drops or renumbers, not split).

#### `IN` (others): staff name

3.x: full staff name as typed text.

Kind music, status decoded. 701 files. Record 12 to 24 (usually 12) bytes. Key: cmper = staff number. Versions: 3.5.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | name | text, padded with NUL or space [repeats every 1] | converter |

3.5 files. 2012 tag 246 shares the keys only; no value proof.

#### `RU` (others): text repeat placement

Puts a text repeat on a measure; 12 bytes per placement.

Kind music, status partly. 654 files. Record 12 to 48 (usually 12) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 243.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | 2004 and later: horizontal shift, EVPU (see RS). Before: leftover counter as in BR [repeats every 12; not fully known] | 2012 copy |
| 2 | 2 | u16 | pass | pass on which the jump is made, by the trigger; 0 = none [repeats every 12] | NotePad time-only shows this number from 3 on; with 1 (jump back) and 2 (to coda, fine) it is left out |
| 4 | 2 | s16 | target | measure number, or distance in measures, by the jump action; 0 or -1 with "stop" [repeats every 12] | NotePad dalsegno and tocoda: 49 of 49 absolute, 95 of 95 as a distance |
| 6 | 2 | u16 | repeatNumber | RT and RS number; 0 = empty slot [repeats every 12] | converter; ETF spec |
| 8 | 2 | s16 | y | vertical shift, EVPU, added to RS y [repeats every 12] | 2012 copy: 1,285 of 1,285 |
| 10 | 2 | u16 | flags | jump action and trigger, section 7.10. Not a staff number [repeats every 12; not fully known] | 2012 copy: 1,076 of 1,082 records of 2000 to 2004 follow the rule |

The flag MS meflag 0x01 stands at exactly the 1,443 measures with a used slot. The 6 exceptions of the flag rule have the "stop" action and differ in the unknown bit 0x04. Which staves show the text is not known: the low bits do not separate one staff from all. 2012 tag 243: layout changed, 4 word(s) followed by value (651 files).

#### `in` (others): abbreviated staff name

3.x: abbreviated staff name.

Kind music, status decoded. 524 files. Record 12 to 24 (usually 12) bytes. Key: cmper = staff number. Versions: 3.5.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | char[] | name | text, padded with NUL or space [repeats every 1] | converter |

2012 tag 304 shares the keys only; no value proof.

#### `CP` (others): channel volume and pan

Volume and pan of a MIDI channel.

Kind music, status partly. 505 files. Record 12 bytes. Key: cmper = MIDI channel from 0; 65535 not known. Versions: 2006. 2012 tag 124.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | volume | channel volume 0 to 127 | NotePad XML volume = value / 1.27: 910 of 910 instruments, the next channel 33 of 872, 503 |
| 4 | 2 | u16 | pan | 0 left, 64 centre, 127 right | NotePad XML pan = (value - 64) / 64 * 90 left of the centre, / 63 right of it, 503 |

Without a record NotePad writes volume 80 and pan 0 (468 of 468 instruments). Files before 2006 store neither. Words 1, 3, 5 are 0x21, 0x11, 0x10. Key 65535 is an extra record with other bits, not known. 2012 tag 124: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 505 files).

#### `CH` (details): chord symbol

Chord symbols on a note; 10 bytes each. (3.5 to 98)

Kind music, status partly. 401 files. Record 10 to 20 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98. 2012 tag 1104.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | root | bits 0-4 scale degree of the root modulo 7, 0 = tonic (of the minor key in minor); bits 8-11 alteration, signed; 0x40 the letter is drawn (without it the chord is still there); 0x20 played (ETF); 0x2000 the suffix is printed (never set in 3.5, which prints it always); 0x8000 drawn as a small letter, and minor if there is no suffix; 0x80, 0x1000 and 0x4000 change nothing in the picture; 0xF000 all set is the sign of a lowered root [repeats every 10; not fully known] | ETF spec; NotePad root 5,855 of 5,858, and root-step text "" exactly as often as 0x40 is clear in 945 of 945 files; drawing bits seen in NotePad 2012 on made files of 3.5 to 2005 with one bit per staff, 164 |
| 2 | 2 | u16 | bass | alternate bass, coded like root; written only if 0x40 is set; 0x80 stands under a line below the root, 0x4000 at a slant, 0x8000 small letter [repeats every 10; not fully known] | ETF spec; NotePad bass 135 of 135, none without 0x40 (5,723); drawing bits seen in NotePad 2012 on made files of 3.5 to 2005 with one bit per staff, 24 |
| 4 | 2 | u16 | suffix | IV/IK number; 0 none [repeats every 10] | converter; ETF spec |
| 6 | 2 | s16 | x | horizontal offset, EVPU [repeats every 10] | ETF spec; NotePad relative-x is it plus 12 |
| 8 | 2 | s16 | y | vertical offset, EVPU, positive upwards [repeats every 10] | NotePad default-y between chords of one measure: 63 of 65 (control 8), 26 |

CH values confirmed against 2012 files: root byte, x, y 160 of 160 (3 files). 2012 tag 1104: rekeyed, proven by value (entry -> (staff, measure); suffix and next word agree 590/893 (CH), 2661/3454 (Ch), control 27/893, 111/3454; missing ones: chords NotePad drops or renumbers, not split).

#### `TU` (others): composite time: beat counts

Upper half of a composite time signature.

Kind music, status partly. 389 files. Record 12 to 24 (usually 12) bytes. Key: cmper = number stored in MS divbeat. Versions: 3.5, 2001, 2004, 2004b, 2005, 2006. 2012 tag 238.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | count | beats of a group, one slot per group of TL [repeats every 6] | converter |

Also used by a displayed composite signature (MS dispBeats, spec 5.5). Word 1 of a slot is 0, word 2 is 1. 2012 tag 238: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 389 files).

#### `ch` (details): chorus lyric

Which syllables of a chorus text are sung on a note; 10 bytes each.

Kind music, status decoded. 321 files. Record 10 to 40 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 97, 98, 2000, 2001, 2002, 2004, 2004b, 2006. 2012 tag 1106.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | number | chorus number (text pool section) [repeats every 10] | converter; ETF spec |
| 2 | 2 | u16 | syllable | syllable index in that section, from 1 [repeats every 10] | converter; ETF spec |
| 4 | 2 | s16 | x | extra horizontal offset, EVPU [repeats every 10] | NotePad relative-x equals it on 2,673 of 2,673 notes with one lyric (all three tags together); 154 more have a value and no relative-x, 174 |
| 6 | 2 | s16 | y | extra vertical offset, EVPU, positive upwards [repeats every 10] | NotePad default-y: 175 of 289 within 3 EVPU (control unmoved: 49), three tags together; the staff median used as reference is rough, 58 |
| 8 | 2 | s16 | wext | word-extension line length, EVPU, signed; 0 or negative: none; 1: the line is an `Sx` of type 39 [repeats every 10] | converter; ETF spec; NotePad extend exactly with it: 194 of 195, and never without (54,661), 48 |

NotePad names the lyric "chorus". An elision is not in the record: it is a hard space (0xA0) inside the syllable, see 7.3. 2012 tag 1106: payload copied unchanged (93 % of the records that differ from their neighbour, shifted control 0 %; 321 files).

#### `ac` (details): performance data

MIDI playing deviations of single notes; 10 bytes per note.

Kind music, status decoded. 301 files. Record 10 to 60 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 2000, 2001, 2002, 2003, 2004b, 2005, 2006. 2012 tag 1060.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | note ID inside the entry [repeats every 10] | ETF spec; is an ID of the entry in 53,930 of 53,976, 135 |
| 2 | 2 | s16 | startDelta | start shift, EDU [repeats every 10] | ETF spec; at most half the note length in 53,971 of 53,976 (values only), 135 |
| 4 | 2 | s16 | endDelta | end shift, EDU [repeats every 10] | ETF spec; values |
| 6 | 2 | s16 | keyDelta | MIDI note number change [repeats every 10] | ETF spec; values: 0, or -126 together with velocity -128, which must silence the note, 114 |
| 8 | 2 | s16 | velocity | change of MIDI velocity, signed, added to the marking in force; -120 and less turns the note off [repeats every 10] | ETF spec; values from -128 up, 24 % negative, 135 |

Entry flag PRFMDATA is set on every record. NotePad does not export it. 2012 tag 1060: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 301 files).

#### `IO` (others): second staff list, score

A second list beside DC with the same number.

Kind music, status partly. 283 files. Record 12 bytes. Key: cmper = staff list number, as DC. Versions: 3.5, 98, 2000, 2001, 2002, 2004b, 2006. 2012 tag 229.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | staff | staff numbers, ended by 0; 0xFFFF (-1) top staff, 0xFFFE (-2) bottom staff, 0xFFFD (-3) not known [repeats every 2; not fully known] | same values as DC; layout copied to 2012 |

Probably the staves where a mark is forced on or off; inferred, their use was not measured. 2012 tag 229: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 283 files).

#### `ME` (details): MIDI expression

Continuous MIDI data of a measure; 10 bytes each.

Kind music, status partly. 277 files. Record 10 to 4710 (usually 20) bytes. Key: cmper1 = staff number or 0, cmper2 = measure number. Versions: 3.5, 97, 2000, 2001, 2002, 2006. 2012 tag 1054.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | position | place in the measure, EDU [repeats every 10] | order and range |
| 4 | 2 | u16 | status | MIDI status: 0xB0 controller, 0xC0 program, 0xD0 pressure, 0xE0 pitch wheel; 0x80B0 in 8 files not known [repeats every 10; not fully known] | values only |
| 6 | 2 | u16 | controller | controller number (7 volume, 64 pedal, 5, 6, 100, 101); with status 0xC0 the program, from 0 [repeats every 10] | values only |
| 8 | 2 | u16 | value | 0 to 127 [repeats every 10] | range |

NotePad writes none of it to MusicXML, so the meaning rests on the values (MIDI numbers) and on the ETF name. Contents: volume (controller 7) in 273 files, as curves in 172 and one value per staff in 101; pitch wheel off centre in 20; pedal (64) in 3; program changes in 14: at the start of measure 1 (11), in every measure (7185, 7186), inside the piece (5188, the only ones exported). 2012 tag 1054: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 277 files).

#### `io` (others): second staff list, parts

A second list beside dc with the same number.

Kind music, status partly. 223 files. Record 12 bytes. Key: cmper = staff list number, as DC. Versions: 3.5, 2000, 2001, 2002, 2004b, 2006. 2012 tag 227.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | staff | staff numbers, ended by 0; 0xFFFF (-1) top staff, 0xFFFE (-2) bottom staff, 0xFFFD (-3) not known [repeats every 2; not fully known] | same values as dc; layout copied to 2012 |

Probably the staves where a mark is forced on or off; inferred, their use was not measured. 2012 tag 227: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 223 files).

#### `AC` (others): tempo change

Tempo tool changes inside a measure; 12 bytes each.

Kind music, status partly. 185 files. Record 12 to 144 (usually 12) bytes. Key: cmper = measure number. Versions: 97, 2000, 2001, 2002, 2004b, 2006. 2012 tag 240.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | u32 | position | position in the measure, EDU [repeats every 12] | converter; ETF spec |
| 4 | 4 | u32 | ratio | absolute: EDU per time unit; relative: percent [repeats every 12] | converter; ETF spec |
| 8 | 2 | u16 | unit | time unit of the ratio [repeats every 12] | converter; ETF spec |
| 10 | 2 | u16 | flags | absolute or relative [repeats every 12; not fully known] | converter; ETF spec |

Offset 10: 0 = absolute ratio, 1 = relative; 0x8000 not known (89 records, 6 files). With 1 the ratio is always below 5000 (236 of 236), with 0 never. 2012 tag 240: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 185 files).

#### `CE` (others): clef list

Clefs of a measure with clef changes; the GF clef word names the list.

Kind music, status partly. 149 files. Record 12 to 36 (usually 24) bytes. Key: cmper = clef list number. Versions: 3.5, 97, 2000, 2001, 2002, 2004b, 2006. 2012 tag 127.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | clef | clef index [repeats every 12] | converter |
| 2 | 2 | u16 | position | position in the measure, EDU; 0 = the clef that opens it [repeats every 12] | converter |
| 4 | 2 | s16 | yOffset | vertical offset, set when moved by hand [repeats every 12] | converter, 7 |
| 6 | 2 | u16 | percent | size in percent [repeats every 12] | converter |

2012 tag 127: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 148 files).

#### `FL` (details): floating key and time

Overrides key or time signature of one measure on one staff.

Kind music, status partly. 81 files. Record 10 to 20 (usually 20) bytes. Key: cmper1 = staff number, cmper2 = measure number. Versions: 3.5, 97, 2000, 2001, 2006. 2012 tag 1041.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | key | key of this staff in this measure, coded as in MS; used with flag 0x0800 and IS offset 22 bit 0x8000 | NotePad 2012 writes this key on every staff that has the bit (6 files with another key than MS) and the key of MS on every staff without it (6 files with another key here), 15 |
| 2 | 2 | u16 | beats | number of beats; used with flag 0x0400 and IS offset 22 bit 0x4000 | NotePad time: 189 of 190, 7 |
| 4 | 2 | u16 | beatLength | length of a beat, EDU (1024 quarter, 1536 dotted quarter) | NotePad time: 190 of 190, 7 |
| 8 | 2 | u16 | flags | 0x0400 own time, 0x0800 own key | the two tests above hold only with the flag, 19 |

The row counts only if the staff allows it (IS offset 22: 0x8000 key, 0x4000 time); rows left from before the switch was turned off stay in the file. The second row (2001 on; words 5-9) is not known. 2012 tag 1041: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 81 files).

#### `se` (details): section lyric

Which syllables of a section text are sung on a note; 10 bytes each.

Kind music, status decoded. 79 files. Record 10 to 40 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 98, 2000, 2001. 2012 tag 1107.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | number | section number (text pool section) [repeats every 10] | converter; ETF spec |
| 2 | 2 | u16 | syllable | syllable index in that section, from 1 [repeats every 10] | converter; ETF spec |
| 4 | 2 | s16 | x | extra horizontal offset, EVPU [repeats every 10] | NotePad relative-x equals it on 2,673 of 2,673 notes with one lyric (all three tags together); 154 more have a value and no relative-x, 174 |
| 6 | 2 | s16 | y | extra vertical offset, EVPU, positive upwards [repeats every 10] | NotePad default-y: 175 of 289 within 3 EVPU (control unmoved: 49), three tags together; the staff median used as reference is rough, 58 |
| 8 | 2 | s16 | wext | word-extension line length, EVPU, signed; 0 or negative: none; 1: the line is an `Sx` of type 39 [repeats every 10] | converter; ETF spec; NotePad extend exactly with it: 194 of 195, and never without (54,661), 48 |

NotePad names the lyric "section". An elision is not in the record: it is a hard space (0xA0) inside the syllable, see 7.3. 2012 tag 1107: layout changed, 13 word(s) followed by value (79 files).

#### `ms` (others): printed time signature (3.x)

The time signature printed at a measure whose own differs, such as a pickup.

Kind music, status partly. 59 files. Record 12 bytes. Key: cmper = measure number. Versions: 3.5, 97, 98. 2012 tag 176.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 4 | 2 | u16 | dispBeats | beats | NotePad time on all printed changes in the 59 files |
| 6 | 2 | u16 | dispDivbeat | length of one beat, EDU | as dispBeats |
| 8 | 2 | u16 | flags | 2 = abbreviated (C, cut C) [not fully known] | NotePad symbol; values 0 and 2 only looked at |

From Finale 98 on these words are `MS` 12 to 16. 2012 tag 176: layout changed, 2 word(s) followed by value (59 files).

#### `CD` (details): cross staff

Moves single notes to another staff.

Kind music, status decoded. 53 files. Record 10 to 40 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 97, 98, 2000, 2001, 2002, 2004, 2004b, 2005, 2006. 2012 tag 1036.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | ID of the note that moves (note flag bits 16-20, spec 5.3) [repeats every 10] | ETF spec; is an ID of the entry in 217 of 217, 3 |
| 2 | 2 | u16 | staff | staff the note is drawn on [repeats every 10] | ETF spec; entry flag CROSUPBIT and note flag CROSSBIT are set on all 214, 3 |

Only the named notes move; NotePad draws them on the given staff, upwards or downwards (leaving them on their own staff loses them: 627 against 245 unmatched notes in 25 files). A rest with a CD record is not moved. 2012 tag 1036: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 53 files).

#### `TL` (others): composite time: beat lengths

Lower half of a composite time signature.

Kind music, status partly. 41 files. Record 12 to 24 (usually 12) bytes. Key: cmper = number stored in MS divbeat. Versions: 3.5, 2001, 2006. 2012 tag 237.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | unit | beat length of a group, EDU; 0 unused [repeats every 4] | converter |
| 2 | 2 | u16 | one | always 1 [repeats every 4; not fully known] | converter |

Also used by a displayed composite signature (MS dispDivbeat, spec 5.5). The second word of a slot is always 1. 2012 tag 237: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 41 files).

#### `Lx` (details): lyric line link

Smart shapes attached to the lyrics of a note: hyphens and word extensions (2004 on); 10 bytes each.

Kind music, status partly. 40 files. Record 10 to 150 (usually 20) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 2004, 2004b, 2005, 2006. 2012 tag 1064.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | shape | Sx number. Sx type 38 is a hyphen line, 39 a word extension [repeats every 10] | 3,701 of 3,701 name an Sx of type 38 or 39; type 38 starts at syllables begin/middle (91 of 91), 39 at single/end (263 of 263), 15 |

Kind of the line proven by NotePad syllabic on notes with one lyric. 2012 tag 1064: payload copied unchanged (95 % of the records that differ from their neighbour, shifted control 0 %; 36 files).

#### `Sy` (others): staff style placement

Puts a staff style on a run of bars of a staff; 24 bytes each. Where two set the same thing, the later one counts.

Kind music, status decoded. 17 files. Record 24 to 96 (usually 24) bytes. Key: cmper = staff number. Versions: 2000, 2001, 2006.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | style | staff style number (`SY`) [repeats every 24] | link: 42 of 42, shifted control 13; NotePad, 42 |
| 12 | 2 | u16 | startMeasure | first bar [repeats every 24] | NotePad: real and made files, 42 |
| 14 | 4 | u32 | startTime | time in the first bar, EDU, low word first; always 0 [repeats every 24] | NotePad on made files, 42 |
| 18 | 2 | u16 | endMeasure | last bar [repeats every 24] | as startMeasure; not above the number of bars in 42 of 42, 42 |
| 20 | 4 | u32 | endTime | time in the last bar; always 0x7FFFFFFF, the end of the bar [repeats every 24] | as startTime, 42 |

What the styles do: 7.12. In 2006 `IS` offset 10 bit 0x1000 says that the staff has styles; NotePad passes the record over without it. Bytes 2 to 11 are 0.

#### `CL` (details): chord baseline

Height of chord symbols, levels as in `#v`.

Kind layout, status partly. 7397 files. Record 10 bytes. Key: (0,0) document, (0,staff) staff, (system,staff) system. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1010.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline above the staff, EVPU: 144 or 289 in the document record, 0 or an offset below it [not fully known] | values (4,343 of 144, 1,455 of 289, 15,178 of 0); ETF example 144; key levels as `#v`. The sum was not tested against chord heights, 7397 |
| 2 | 2 | s16 | word1 | 0 (22,871) or -1 (357); not known [not fully known] | values |

2012 tag 1010: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7214 files).

#### `01` (others): system distances

Default distances of systems.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 15.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 8 | 2 | s16 | distance | distance between systems, EVPU, usually negative | NotePad system-distance, together with option 17 and the first staff: 7,394 of 7,395 files (without this word 2,944 of 4,702 of 2000-2003), 7394 |
| 10 | 2 | s16 | firstDistance | probably the distance of the first system [not fully known] | values |

2012 tag 15: layout changed, 4 word(s) followed by value (7368 files).

#### `02` (others): odd page margins

Margins of odd pages.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 16.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | negTop | minus the top margin of odd pages, EVPU | NotePad: 469 of 469 files with mirroredPages 1 (page 1's own margins 430, option 16 348), 469 |
| 2 | 2 | s16 | left | left margin of odd pages | as negTop, 469 |
| 4 | 2 | s16 | bottom | bottom margin of odd pages | as negTop, 469 |
| 6 | 2 | s16 | negRight | minus the right margin of odd pages | as negTop, 469 |
| 8 | 2 | s16 | mirroredPages | 1 = even pages use option 16, odd pages the margins here; 0 = all pages use option 16 | as negTop, 469 |
| 10 | 2 | s16 | firstPageTop | top margin of the first page [not fully known] | equal to option 77 word 21 in 88 % (control 39 %) |

2012 tag 16: layout changed, 6 word(s) followed by value (7368 files).

#### `03` (others): first system

Default margins of the first system.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 17.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | top | top margin, EVPU [not fully known] | place beside left; values |
| 2 | 2 | s16 | left | left margin of the first system, EVPU | the 2012 copy gives it to system 1 of files that store none: 34 of 34, 34 |

2012 tag 17: layout changed, 4 word(s) followed by value (7368 files).

#### `04` (others): staff name position (inferred)

Default position and font. Which of 04, 66, 79 and 80 belongs to which name is inferred.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 18.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 4 | 2 | s16 | font | font number (`FN`) [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 6 | 2 | s16 | size | point size [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 8 | 2 | u16 | effects | font effects [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 10 | 2 | u16 | flags | not known [not fully known] | values |

2012 tag 18: layout changed, 3 word(s) followed by value (7368 files).

#### `14` (others): page format: height

Document option holding the default page height.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 28.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | u32 | pageHeight | default page height, EVPU, high word first | NotePad `<defaults>`: 7,278 of 7,395 with option 15; the others follow `PS`, 7278 |

2012 tag 28: layout changed, 2 word(s) followed by value (7368 files).

#### `15` (others): page format: width, hyphens

Default page width; distance of hyphens.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 29.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 2 | 2 | s16 | hyphenDistance | greatest distance between two hyphens of a word, EVPU | NotePad `<defaults>`: 7,395 of 7,395, 7395 |
| 4 | 4 | u32 | pageWidth | default page width, EVPU, high word first | NotePad `<defaults>`: 7,273 of 7,395; the others follow `PS`, 7273 |

2012 tag 29: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `16` (others): page margins

Default margins of all pages, or of even pages when option 02 word 4 is 1.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 30.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | negTop | minus the top margin | converter, 6669 |
| 2 | 2 | s16 | left | left margin | converter, 6669 |
| 4 | 2 | s16 | bottom | bottom margin | converter, 6669 |
| 6 | 2 | s16 | negRight | minus the right margin | converter, 6669 |

6,669 of 6,671 files of 2000-2006 and 716 of 716 3.x files agree with NotePad. 2012 tag 30: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `17` (others): system margins

Default margins of a system.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 31.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | top | top margin, EVPU (space upwards is negative) | see option 01 distance; 2012 `SS` top in new systems, 7394 |
| 2 | 2 | s16 | left | left margin | stored `SS` left in 928 of 935 3.x files, 935 |
| 4 | 2 | s16 | right | right margin | stored `SS` right in 931 of 935 3.x files, 935 |
| 6 | 2 | s16 | bottom | bottom margin | see option 01 distance, 7394 |

2012 tag 31: layout changed, 5 word(s) followed by value (7368 files).

#### `23` (others): grace size, view

Grace note size; the view in use.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 37.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | gracePercent | size of grace notes in percent (50 or 60) | NotePad `<defaults>`: 7,395 of 7,395 (NotePad writes it for cue notes as well), 7395 |
| 8 | 2 | u16 | viewList | instrument list number of the view in use | NotePad marks the staves that list leaves out as hidden (with the systems' own lists 2,496 of 2,540 marks in 802 files); 0 = the score's list, 65528 = special part extraction; not used where systems have lists, 5167 |

2012 tag 37: layout changed, 3 word(s) followed by value (7368 files).

#### `24` (others): default fonts

Default fonts, 6 bytes each: font number (`FN`, 0 = music font), point size, effects.

Kind layout, status partly. 7397 files. Record 192 to 264 (usually 240) bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 38.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 6 | bytes | musicFont | slot 0: music font; font number, size, effects | NotePad music-font (as Maestro or Petrucci) |
| 48 | 6 | bytes | textFont | slot 8: text blocks; font number, size, effects | NotePad word-font 98.4 % of 7,395, 7277 |
| 54 | 6 | bytes | verseFont | slot 9: verse lyrics; font number, size, effects | NotePad lyric-font 98.5 % of 7,395, 7284 |

32 slots in 3.5, 40, 41 or 44 later. Every font number exists in `FN`, slots 0-29 in all 7,397 files. The other slots follow, by the order of Finale's dialog and not by a test: 1 key, 2 clef, 3 time, 4 chord, 5 chord accidental, 6 ending, 7 tuplet, 10 chorus, 11 section, 12 multi-rest, 13 tablature. The few exceptions are fonts that NotePad replaced. 2012 tag 38: layout changed, 33 word(s) followed by value (7368 files).

#### `27` (others): enclosure line

Line width of enclosures.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 41.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 6 | 2 | s16 | enclosure | line width in 1/64 EVPU; enclosure | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

2012 tag 41: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `39` (others): page reduction

Default reduction of pages.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 53.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 4 | 2 | s16 | pagePercent | default page reduction in percent; used where no `PS` exists or pages differ | NotePad scaling, see 7.8: 7,372 of 7,395, 7372 |
| 6 | 2 | u16 | baseTempo | tempo playback starts with, in beats per minute; the beat is option 13 offset 2 | NotePad tempo of measure 1 = this times the beat / 1024: 6,198 of 6,199 |

2012 tag 53: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `58` (others): line widths

Widths of barlines and staff lines.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 72.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 8 | 2 | s16 | lightBarline | line width in 1/64 EVPU; light barline | NotePad `<defaults>`: 7,395 of 7,395, 7395 |
| 10 | 2 | s16 | staffLine | line width in 1/64 EVPU; staff line | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

2012 tag 72: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `59` (others): ledger line

Width of ledger lines.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 73.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | ledger | line width in 1/64 EVPU; ledger line | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

2012 tag 73: layout changed, 2 word(s) followed by value (7368 files).

#### `62` (others): beam

Thickness of beams.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 76.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 10 | 2 | s16 | beam | line width in 1/64 EVPU; beam | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

2012 tag 76: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `64` (others): stem

Width of stems.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 78.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 10 | 2 | s16 | stem | line width in 1/64 EVPU; stem | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

2012 tag 78: payload copied unchanged (99 % of the records that differ from their neighbour, shifted control 1 %; 7368 files).

#### `66` (others): abbreviated staff name position (inferred)

Default position and font. Which of 04, 66, 79 and 80 belongs to which name is inferred.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 80.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 4 | 2 | s16 | font | font number (`FN`) [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 6 | 2 | s16 | size | point size [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 8 | 2 | u16 | effects | font effects [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 10 | 2 | u16 | flags | not known [not fully known] | values |

2012 tag 80: layout changed, 3 word(s) followed by value (7368 files).

#### `67` (others): heavy barline

Widths and distances in heavy barlines.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 81.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 4 | 2 | s16 | heavy1 | line width in 1/64 EVPU; heavy barline (one of three equal words here) [not fully known] | NotePad `<defaults>`: 7,395 of 7,395, 7395 |
| 6 | 2 | s16 | heavy2 | as heavy1; not told apart [not fully known] | NotePad `<defaults>`: 7,395 of 7,395, 7395 |
| 8 | 2 | s16 | heavy3 | as heavy1; not told apart [not fully known] | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

2012 tag 81: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `69` (others): tuplet bracket

Width of tuplet brackets.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 83.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | tupletBracket | line width in 1/64 EVPU; tuplet bracket | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

2012 tag 83: layout changed, 6 word(s) followed by value (7368 files).

#### `72` (others): ending line

Width of ending brackets.

Kind layout, status partly. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 86.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 2 | 2 | s16 | ending | line width in 1/64 EVPU; ending bracket | NotePad `<defaults>`: 7,395 of 7,395, 7395 |

NotePad's wedge width equals it in 90.7 % only; the option for hairpins was not found. 2012 tag 86: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `DA` (others): spacing width

How wide a note of a given length is spaced.

Kind layout, status decoded. 7397 files. Record 12 bytes. Key: cmper = duration in EDU (96, 128, 256 ... 4096); 0 not known. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 134.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | width | width in EVPU | 6 or more normal note lengths as keys in 7,002 files; the distances in `BC` equal it in 682,671 of 1,193,312 (57 %), 7002 |

Lengths not in the table lie between the listed ones; how Finale interpolates was not tested. 2012 tag 134: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `FN` (others): font name

Fonts used by the document, by number.

Kind layout, status partly. 7397 files. Record 24 to 48 (usually 24) bytes. Key: cmper = font number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 144.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 1 | u8 | charset | Windows character set (204 = Cyrillic) | converter |
| 12 | 1 | char[] | name | NUL-terminated font name [repeats every 1] | converter |

2012 tag 144: layout changed, 14 word(s) followed by value (7368 files).

#### `SD` (others): shape definition

A drawn shape: points to its instruction and data lists.

Kind layout, status partly. 7397 files. Record 12 to 60 (usually 12) bytes. Key: cmper = shape number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 214.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | instructionList | sL number | converter; ETF spec |
| 2 | 2 | u16 | dataList | sb number | converter; ETF spec |

ETF: the other four words are unused. 2012 tag 214: payload copied unchanged (99 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `sL` (others): shape instructions

Drawing instructions, 4 bytes each.

Kind layout, status partly. 7397 files. Record 12 to 444 (usually 24) bytes. Key: cmper = instruction list number (SD). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 215.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | tag | instruction type, two characters (the types are not described) [repeats every 4; not fully known] | converter; ETF spec |
| 2 | 1 | u8 | dataCount | number of 4-byte data items it takes [repeats every 4] | converter; ETF spec |
| 3 | 1 | u8 | revision | version info [repeats every 4] | ETF spec |

ETF writes SL. The instruction types themselves are not described. 2012 tag 215: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `sb` (others): shape data

Numbers used by the shape instructions, 4 bytes each.

Kind layout, status partly. 7397 files. Record 12 to 1320 (usually 84) bytes. Key: cmper = data list number (SD). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 213.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | s32 | value | one data item; meaning set by the instruction that takes it (some are floats) [repeats every 4; not fully known] | converter; ETF spec |

ETF writes SB. 2012 tag 213: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7368 files).

#### `LA` (others): layer attributes

Settings of one layer.

Kind layout, status partly. 7395 files. Record 12 bytes. Key: cmper = layer, 0 to 3. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 163.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | restOffset | vertical offset of rests in this layer, steps [not fully known] | values: layer 1 +6 (5,885 files), layer 2 -6 (6,083), others 0; the 2012 copy keeps it. Not compared with drawn rests, 7395 |
| 10 | 2 | u16 | flags | 0x0B80 set: the layer fixes its stems where another layer has notes in the measure, up with 0x0400, else down (7.3.1). 0x0F80 or 0x7F80 in layer 1, 0x0B80 or 0x7B80 in layer 2, 0 or 0x3000 in 3 and 4; without 0x3000 hidden notes do not play. Other bits not known [not fully known] | values; stems worked out this way are NotePad's on 14,925 of 14,960 notes beside another layer (58 files), 7395 |

Words 1 to 4 are 0 in all files. 2012 tag 163: layout changed, values prove it (10 files).

#### `PS` (others): page spec

Page size, margins and first system of a page.

Kind layout, status partly. 7363 files. Record 12 to 24 (usually 24) bytes. Key: cmper = page number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 187.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | u32 | height | page height, EVPU | converter; ETF spec |
| 4 | 4 | u32 | width | page width, EVPU | converter; ETF spec |
| 8 | 2 | u16 | firstSystem | first system on the page; 0 = to be recomputed (7.8) | converter; ETF spec; breaks agree with NotePad in all but about 15 files once 2012 has recomputed them |
| 10 | 2 | u16 | flags | 0x02 set on nearly every page (6,637 of 6,646), 0x01 on 7; meaning not known (ETF: hold margins, ossia) [not fully known] | values |
| 12 | 2 | s16 | top | top margin, EVPU (stored negative) | converter; ETF spec |
| 14 | 2 | s16 | left | left margin | converter; ETF spec |
| 16 | 2 | s16 | bottom | bottom margin | converter; ETF spec |
| 18 | 2 | s16 | right | right margin (stored negative) | converter; ETF spec |
| 20 | 2 | u16 | percent | page reduction in percent | converter; ETF spec; NotePad scaling, see 7.8 (7,372 of 7,395), 7372 |

12 bytes in 3.x: margins are then in PO and the percent in PP. Page 1 only may exist; see 7.8. 2012 tag 187: layout changed, 9 word(s) followed by value (7329 files).

#### `SS` (others): staff system spec

One system of staves: margins, measures, stretch.

Kind layout, status partly. 7363 files. Record 12 to 36 (usually 24) bytes. Key: cmper = system number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 223.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | top | top margin, EVPU (room is negative) | converter; ETF spec |
| 2 | 2 | s16 | left | left margin | converter; ETF spec |
| 4 | 2 | s16 | right | right margin | converter; ETF spec |
| 6 | 2 | s16 | bottom | bottom margin (negative) | converter; ETF spec |
| 8 | 2 | u16 | firstMeasure | first measure of the system; 0 = recompute | converter; ETF spec; stored lists alone give NotePad's breaks in 6,240 of 7,395 files, with `FM` and filling 6,987, 6240 |
| 10 | 2 | u16 | flags | 0x4000 the system has its own staff list; 0x0400 it has staff reductions (`LP`); 0x0001 SSPEC_HOLD_MARGINS, set on every system with a reduction or its own staff height; 0x0800 (3.x) an `SP` record exists; 0x0080 always set in 3.x; 0x0002 goes with most reductions, 0x0004 (412 systems, mostly locked ones): not known [not fully known] | record present against bit: list 1.000 with, at most 0.013 without; LP 1.000 against 0.02 to 0.05 (systems without); SP 1.000 against 0, 7363 |
| 12 | 2 | u16 | nextMeasure | first measure of the next system; 0 = recompute | converter; ETF spec |
| 14 | 4 | u16[2] | horzPercent | stretch of the measure widths, hundredths of a percent, high word first | NotePad measure width = `MS` width times it: 177,818 of 197,492 measures without signature, clef or repeat (control unstretched 13,193) |
| 18 | 2 | u16 | percent | system reduction in percent | NotePad scaling, see 7.8 |
| 20 | 2 | s16 | above | distance above the system, EVPU (usually negative) | pages fill as NotePad's when it is added, see 7.8 |
| 22 | 2 | u16 | staffHeight | staff height in 1/16 EVPU, 1536 = normal; rounded to whole EVPU; small values such as 2 mean normal | NotePad scaling, see 7.8 |

12 bytes in 3.x: the measures are then in FS (3.5) or fS (3.7) and the percent in SP. A system with firstMeasure or nextMeasure 0 is recomputed (904 files hold valid systems first and such ones after them); its stretch stays. 2012 tag 223: layout changed, 11 word(s) followed by value (7056 files).

#### `BC` (others): beat chart

Horizontal position of every time at which a note begins in the measure. Written by Finale's spacing, so notes need no spacing of our own.

Kind layout, status partly. 7235 files. Record 24 to 432 (usually 60) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 122.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | time | row 0: length of the measure; later rows: time of the position from the start of the measure, EDU [repeats every 12] | row 0 equals the measure length in 260,545 of 260,613; later rows increase in 260,609, 7235 |
| 4 | 2 | u16 | position | row 0: width of the spaced music, EVPU; later rows: position of that time, EVPU from the first note [repeats every 12] | NotePad default-x is linear in it: 292,337 of 398,971 inner notes within 1.6 tenths, 7235 |
| 6 | 2 | u16 | end | later rows: position of the next row, in the last row the width of row 0. Row 0: not known [repeats every 12; not fully known] | next row 259,085 of 260,613 measures; last row 260,178, 7235 |
| 8 | 2 | u16 | minimum | later rows: a second position, never decreasing. Row 0: a second width. Probably the least space without collisions [repeats every 12; not fully known] | grows in 260,579 of 260,613; last row at most row 0 word 3 in all, 7235 |

Rows of 12 bytes; the first describes the measure. Word 1 is 0; word 5 of row 0 is 1 in 186,525, else 0. The distance between two rows equals the `DA` width of their time difference in 682,671 of 1,193,312; lyrics and accidentals widen the rest. `MS` width less the width of row 0 is usually 24 (50,577) or 30, more with signatures and clefs. Files saved without spacing have no record for a measure. 2012 tag 122: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7209 files).

#### `RS` (others): text repeat style

Position and font of a text repeat.

Kind layout, status partly. 7224 files. Record 12 to 24 (usually 12) bytes. Key: cmper = text repeat number, as RT. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 244.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position, EVPU | 2012 copy: 1,285 of 1,285 placements |
| 2 | 2 | s16 | y | vertical position, EVPU | 2012 copy: RS y + RU y, 1,285 of 1,285 |
| 4 | 2 | u16 | font | FN number | exists in FN: 78,652 of 78,652 |
| 6 | 2 | u16 | fontSize | point size | NotePad font-size = this times the page reduction |
| 8 | 2 | u16 | style | font style bits as in DT [not fully known] | NotePad font-weight and font-style: 519 of 519 |
| 10 | 2 | u16 | flags | x counts from: 0 the left barline, 0x01 the right barline, 0x02 the middle of the measure; 0x40, 0x80 not known [not fully known] | x is 0 or negative with 0x01 in 194 of 240 placements, positive in 489 of 506 without; NotePad puts the words in the second half of the measure |

Word 5 (0, 1, 0x40, 0x80) is not known. 2012 tag 244: payload copied unchanged (96 % of the records that differ from their neighbour, shifted control 1 %; 7197 files).

#### `MN` (others): measure number region

Which measures are numbered and how.

Kind layout, status partly. 7162 files. Record 84 to 96 (usually 96) bytes. Key: cmper = region number, from 1. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 164.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | font | font number (`FN`, 0 = music font) | exists in FN for 6,905 of 6,906; same word in the 2012 copy (6,411 of 6,411), 7162 |
| 2 | 2 | u16 | size | point size | as font, 7162 |
| 4 | 2 | u16 | effects | font effects, 64 = fixed size | as font, 7162 |
| 6 | 2 | u16 | firstMeasure | first measure of the region | first <= last in all; same value in 2012 (6,411 of 6,411); 470 of 495 next regions begin where one ends, 7162 |
| 8 | 2 | u16 | endMeasure | first measure after the region (999 or 1000 = to the end) | NotePad measure numbers, 7162 |
| 10 | 2 | s16 | startOffset | 0 to 4; not the number (that is at 16) [not fully known] | values, 7162 |
| 12 | 2 | u16 | zeroChar | character of the digit 0: 48 in all [not fully known] | values |
| 14 | 2 | u16 | base | number of digits: 10 in all [not fully known] | values |
| 16 | 2 | s16 | number | number of the first measure, minus 1 with flag 0x0080 | NotePad measure numbers in 7,343 of 7,395 files; measures outside every region are implicit there |
| 18 | 2 | s16 | x | horizontal shift of the number, EVPU [not fully known] | same words in the 2012 copy (6,411 of 6,411); order of x and y read from the usual 52, 36, 7162 |
| 20 | 2 | s16 | y | vertical shift, EVPU [not fully known] | as x, 7162 |
| 82 | 2 | u16 | flags | 0x8000 a number at each system; 0x4000 a number at intervals; 0x0080 the first number is one more than `number`; others not known (0x1000, 0x0400, 0x0008) [not fully known] | NotePad measure-numbering "system" with 0x8000 (5,700), "measure" with 0x4000 (105 of 105); "none" (605) comes from `IS` 0x0400, 7162 |

Words from 22 to 81 hold leftovers in many files. 2012 tag 164: layout changed, 16 word(s) followed by value (7139 files).

#### `#c` (details): chorus lyric baseline

Height of chorus lyrics, tags 0x90nn, nn = chorus number. Three levels are added up.

Kind layout, status partly. 6649 files. Record 10 bytes. Key: tag low byte = chorus number; (0,0) document, (0,staff) staff, (system,staff) one system. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005. 2012 tag 1014.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline, EVPU, negative = below. The three levels and the y of the syllable's own record add up; from the top staff line that is (sum - 48) x staff percent / 100 | NotePad default-y, staves of normal size: 911 of 932 (section table 51), 6649 |

Height above the top staff line = (sum - 48) x staff percent / 100; with the syllable's own y equal to NotePad on all but 2 of 400 files: on resized verse staves 2,550 of 2,655 (control unscaled 61). Where a system value exists the sum fits 2,979 of 3,142 verses (62 without it), where a staff value exists 259 of 290 (37 without it). Word 1 is -1 (202,610) or 0 (31,461), not known. 3.5 keeps the values in `Bc`. 2012 tag 1014: the records of all numbers joined into one; word 0 of number n is word 5*(n-1) there.

#### `#s` (details): section lyric baseline

Height of section lyrics, tags 0xA0nn, nn = section number. Three levels are added up.

Kind layout, status partly. 6649 files. Record 10 bytes. Key: tag low byte = section number; (0,0) document, (0,staff) staff, (system,staff) one system. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005. 2012 tag 1015.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline, EVPU, negative = below. The three levels and the y of the syllable's own record add up; from the top staff line that is (sum - 48) x staff percent / 100 | NotePad default-y, staves of normal size: 412 of 418 (verse table 10), 6649 |

Height above the top staff line = (sum - 48) x staff percent / 100; with the syllable's own y equal to NotePad on all but 2 of 400 files: on resized verse staves 2,550 of 2,655 (control unscaled 61). Where a system value exists the sum fits 2,979 of 3,142 verses (62 without it), where a staff value exists 259 of 290 (37 without it). Word 1 is -1 (202,610) or 0 (31,461), not known. 3.5 keeps the values in `Bs`. 2012 tag 1015: the records of all numbers joined into one; word 0 of number n is word 5*(n-1) there.

#### `#v` (details): verse lyric baseline

Height of verse lyrics, tags 0x80nn, nn = verse number. Three levels are added up.

Kind layout, status partly. 6649 files. Record 10 bytes. Key: tag low byte = verse number; (0,0) document, (0,staff) staff, (system,staff) one system. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005. 2012 tag 1016.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline, EVPU, negative = below. The three levels and the y of the syllable's own record add up; from the top staff line that is (sum - 48) x staff percent / 100 | NotePad default-y, staves of normal size: 22,191 of 23,038 (wrong table 5 to 48 %), 6649 |

Height above the top staff line = (sum - 48) x staff percent / 100; with the syllable's own y equal to NotePad on all but 2 of 400 files: on resized verse staves 2,550 of 2,655 (control unscaled 61). Where a system value exists the sum fits 2,979 of 3,142 verses (62 without it), where a staff value exists 259 of 290 (37 without it). Word 1 is -1 (202,610) or 0 (31,461), not known. 3.5 keeps the values in `Bv`. 2012 tag 1016: the records of all numbers joined into one; word 0 of number n is word 5*(n-1) there.

#### `77` (others): page format for parts (inferred)

The page format of options 02, 03, 14 to 17 and 39 once more, probably for extracted parts. NotePad does not use it for the score.

Kind layout, status partly. 6647 files. Record 84 to 108 (usually 108) bytes. Key: cmper = 65534 (document options). Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 91.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | u32 | pageHeight | page height, EVPU, high word first | equals option 14 in 95 to 99 % of the files, 6300 |
| 4 | 4 | u32 | pageWidth | page width, EVPU, high word first | as pageHeight, 6300 |
| 8 | 2 | s16 | pagePercent | page reduction [not fully known] | equals option 39 in 62 to 75 % |
| 10 | 2 | s16 | negTop | margins as option 16 [not fully known] | place and values |
| 12 | 2 | s16 | left | as option 16 [not fully known] | place and values |
| 14 | 2 | s16 | bottom | as option 16 [not fully known] | place and values |
| 16 | 2 | s16 | negRight | as option 16 [not fully known] | place and values |
| 18 | 2 | s16 | oddNegTop | odd page margins as option 02 [not fully known] | place and values |
| 20 | 2 | s16 | oddLeft | as option 02 [not fully known] | place and values |
| 22 | 2 | s16 | oddBottom | as option 02 [not fully known] | place and values |
| 24 | 2 | s16 | oddNegRight | as option 02 [not fully known] | place and values |
| 26 | 2 | s16 | systemTop | as option 17 top [not fully known] | equal in 92 % |
| 28 | 2 | s16 | systemLeft | as option 17 left [not fully known] | place and values |
| 30 | 2 | s16 | systemBottom | as option 17 bottom [not fully known] | place and values |
| 32 | 2 | s16 | systemRight | as option 17 right [not fully known] | place and values |
| 34 | 2 | s16 | systemDistance | as option 01 distance [records of 108 bytes; not fully known] | equal in 81 % |
| 42 | 2 | s16 | firstPageTop | as option 02 firstPageTop [records of 108 bytes; not fully known] | equal in 88 % (control 39 %) |
| 44 | 2 | s16 | firstSystemTop | as option 03 [records of 108 bytes; not fully known] | place and values |
| 46 | 2 | s16 | firstSystemLeft | as option 03 [records of 108 bytes; not fully known] | place and values |
| 36 | 2 | s16 | firstPageTop96 | as option 02 firstPageTop [records of 96 bytes; not fully known] | as in the long form |
| 38 | 2 | s16 | firstSystemTop96 | as option 03 [records of 96 bytes; not fully known] | place and values |
| 40 | 2 | s16 | firstSystemLeft96 | as option 03 [records of 96 bytes; not fully known] | place and values |

Whether it is really the format for parts was not tested. Bytes 48 on are not known. 2012 tag 91: layout changed, 35 word(s) followed by value (6619 files).

#### `79` (others): group name position (inferred)

Default position and font. Which of 04, 66, 79 and 80 belongs to which name is inferred.

Kind layout, status partly. 6647 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 93.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 4 | 2 | s16 | font | font number (`FN`); the value -32759 shows that this word is something else here [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 6 | 2 | s16 | size | point size [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 8 | 2 | u16 | effects | font effects [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 10 | 2 | u16 | flags | not known [not fully known] | values |

2012 tag 93: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 6619 files).

#### `80` (others): abbreviated group name position (inferred)

Default position and font. Which of 04, 66, 79 and 80 belongs to which name is inferred.

Kind layout, status partly. 6647 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 94.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 4 | 2 | s16 | font | font number (`FN`); the value -32759 shows that this word is something else here [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 6 | 2 | s16 | size | point size [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 8 | 2 | u16 | effects | font effects [not fully known] | shape of the records `ns` and `NS`; equals their usual values (98 % fonts, about 65 % positions of 6,419 files) |
| 10 | 2 | u16 | flags | not known [not fully known] | values |

2012 tag 94: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 6619 files).

#### `pT` (others): page text

Attaches text blocks to pages; 24 bytes per block.

Kind layout, status partly. 6636 files. Record 12 to 600 (usually 48) bytes. Key: cmper = first page; 0 = blocks on every page from a first page on. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 194.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | textBlock | TX number [repeats every 24] | converter; ETF spec |
| 2 | 2 | s16 | x | x from the page reference point, EVPU [repeats every 24] | converter; ETF spec |
| 4 | 2 | s16 | y | y, EVPU [repeats every 24] | converter; ETF spec |
| 6 | 2 | u16 | firstPage | first page [repeats every 24] | converter; ETF spec |
| 8 | 2 | u16 | lastPage | last page; 0 or 0xFFFF = end [repeats every 24] | converter; ETF spec |
| 10 | 2 | u16 | flags | bits 0-1 odd/even pages; bits 2-5 left 0x00 / right 0x14 / centre 0x28; 0x100 from bottom margin [repeats every 24; not fully known] | converter; ETF spec |

2012 tag 194: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 6609 files).

#### `TX` (others): text block

Layout of one block of text used by page, measure, staff and group records.

Kind layout, status partly. 6629 files. Record 36 to 48 (usually 36) bytes. Key: cmper = text block number. Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 183.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | textNumber | number N of the ^block(N) or ^expression(N) text (section 6.1) | converter; ETF spec |
| 8 | 2 | u16 | lineSpacing | line height in percent | ETF spec |
| 14 | 2 | u16 | flags | justification, wrap, shape display (ETF example 6664) [not fully known] | ETF spec |
| 24 | 2 | u16 | kind | 2004, 2004b, 2005 only: the characters 'bl' (block text) or 'xp' (expression text), stored as a 16-bit number. Other releases hold something else here (2006: a year number); the referring record then decides (section 6.1) [versions 2004, 2004b, 2005; not fully known] | converter |

2012 tag 183: layout changed, 6 word(s) followed by value (6517 files).

#### `ns` (others): staff name position

Position and font of a staff name on one staff. The full and the abbreviated name have one record each, this tag and `NS`; which is which is open.

Kind layout, status partly. 6419 files. Record 12 bytes. Key: cmper = staff number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 179.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position left of the staff, EVPU [not fully known] | inferred: usually the values of options 04 and 66 (-72, -22 or -64) |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | as x |
| 4 | 2 | s16 | font | font number (`FN`, 0 = music font) [not fully known] | equal to options 04 and 66 in 98 % of 6,419 files; only read as a font there |
| 6 | 2 | s16 | size | point size; 0 with font 0 [not fully known] | as font |
| 8 | 2 | u16 | effects | font effects [not fully known] | place beside size |
| 10 | 2 | u16 | flags | not known (1, 0x0011, 0x8011) [not fully known] | values |

Key is a staff of `IS` in 95 % of 31,300 records. A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. Tried: which staves have only one of the two names; too few to decide. 2012 tag 179: payload copied unchanged (93 % of the records that differ from their neighbour, shifted control 0 %; 6075 files).

#### `NS` (others): staff name position

Position and font of a staff name on one staff. The full and the abbreviated name have one record each, this tag and `ns`; which is which is open.

Kind layout, status partly. 6415 files. Record 12 bytes. Key: cmper = staff number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 181.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position left of the staff, EVPU [not fully known] | inferred: usually the values of options 04 and 66 (-72, -22 or -64) |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | as x |
| 4 | 2 | s16 | font | font number (`FN`, 0 = music font) [not fully known] | equal to options 04 and 66 in 98 % of 6,419 files; only read as a font there |
| 6 | 2 | s16 | size | point size; 0 with font 0 [not fully known] | as font |
| 8 | 2 | u16 | effects | font effects [not fully known] | place beside size |
| 10 | 2 | u16 | flags | not known (1, 0x0011, 0x8011) [not fully known] | values |

Key is a staff of `IS` in 95 % of 31,300 records. A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. Tried: which staves have only one of the two names; too few to decide. 2012 tag 181: payload copied unchanged (95 % of the records that differ from their neighbour, shifted control 0 %; 5953 files).

#### `Iu` (others): instrument list, 24-byte slots

Like IU with two incidences per slot.

Kind layout, status partly. 5881 files. Record 24 to 576 (usually 48) bytes. Key: cmper = instrument list number (0 = the score's list); 1..0x7FFF = system. Versions: 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 159.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff number [repeats every 24] | converter |
| 8 | 4 | s32 | top | vertical position, EVPU (negative) [repeats every 24] | converter; as `IU`; a staff missing in a system's own list is hidden there: NotePad print-object no 773 times, yes 3; in the list: 1 and 456, 5881 |

For list 0 the converter orders staves by the position, not the slot. The second half of a slot is constant in most files (1, 0, 0, 32767, -1, 32767: probably the measure range). 2012 tag 159: layout changed, 9 word(s) followed by value (5853 files).

#### `ls` (others): line style

How a line of the glissando kind is drawn: a row of characters, a solid or a dashed line, its ends, and the text blocks along it. A library that comes with the template.

Kind layout, status partly. 5881 files. Record 72 bytes. Key: cmper = line style number. Versions: 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 222.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | kind | 0 solid, 1 dashed, 2 made of a character | values: a width follows for 0 and 1 (dash and gap equal in 8,749 of 8,754), character, font and size for 2 |
| 2 | 2 | u16 | what | line width in 1/64 EVPU, or the character (126 = wavy) | values |
| 4 | 4 | u16[2] | detail | dash and gap in 1/64 EVPU, or font and size in the second word of the pair [not fully known] | values |
| 14 | 4 | u16[2] | ends | start and end: 0 plain, 2 a drawing, 3 a hook, 1 an arrow from a list (probably) [not fully known] | a number in `SD` follows 2 in 24,444 of 24,444; a length 3 |
| 18 | 8 | u16[4] | endDetail | shape number or hook length [not fully known] | values |
| 28 | 10 | u16[5] | texts | `^smartshape(N)` texts at start, continuation, end, middle, middle short [not fully known] | the texts read in three files: style 1 names `Glissando` and `Gliss.` in the last two; which place is which from the values |

Only the glissando (`Sx` type 25: style 1) and the slide (26: style 2) use it: 35 lines in 21 files. No file has a line of the custom kind, so the other styles are never drawn. NotePad writes the text `Glissando` of style 1 into `<glissando>`; we write the line without the word. 2012 tag 222: layout changed, 23 word(s) followed by value (5858 files).

#### `FM` (others): locked system

Measures the user locked together as one system. Overrides `SS`.

Kind layout, status partly. 4310 files. Record 12 bytes. Key: cmper = first measure of the system. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 147.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | nextMeasure | first measure of the next system | NotePad has a system with exactly these measures for 25,944 of 27,641 records, begins one there for 26,469 (control one measure later: 70), 4306 |
| 2 | 2 | u16 | flag | 0 or 1 (1 in 9,150 of 27,648); not known [not fully known] | values |

The exceptions are mostly locks that no longer fit the measures after later edits (not all checked). 2012 tag 147: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 4306 files).

#### `NG` (details): staff group

Bracket or brace over a run of staves.

Kind layout, status partly. 3017 files. Record 30 to 40 (usually 40) bytes. Key: cmper1 = instrument list, cmper2 = group number. Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1057.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | startStaff | first staff | converter; ETF spec, 176 |
| 2 | 2 | u16 | endStaff | last staff | converter; ETF spec, 176 |
| 4 | 2 | u16 | fullName | text block of the name; 0 none | converter; ETF spec |
| 6 | 2 | s16 | nameX | name x offset | ETF spec |
| 8 | 2 | s16 | nameY | name y offset | ETF spec |
| 10 | 2 | u16 | bracket | bracket type (1 line, 2 and 6 bracket, 3 brace) | converter; ETF spec, 243 |
| 12 | 2 | s16 | bracketX | bracket horizontal position | ETF spec |
| 14 | 2 | s16 | bracketTop | bracket top from top line | ETF spec |
| 16 | 2 | s16 | bracketBottom | bracket bottom from bottom line | ETF spec |
| 18 | 2 | u16 | bracketFlag | 1 = show bracket also on a single staff | converter; ETF spec |
| 20 | 2 | u16 | flag | 0x0400 barlines run through the group; 0x8000 name hidden [not fully known] | converter; ETF spec |
| 22 | 2 | u16 | abbrvName | text block of the abbreviated name | converter; ETF spec |
| 24 | 2 | s16 | abbrvX | abbreviated name x | ETF spec |
| 26 | 2 | s16 | abbrvY | abbreviated name y | ETF spec |
| 28 | 2 | u16 | auxflag | auxiliary flags [not fully known] | ETF spec |

3.5 has no NG (groups are in IU and GS). 2012 tag 1057: layout changed, 15 word(s) followed by value (2095 files).

#### `NY` (others): name position (second kind)

The shape of `ns` and `NS`, with keys that are not staves. Probably the names of groups.

Kind layout, status partly. 2620 files. Record 12 bytes. Key: not established: 1 to 19, whether or not such staves exist. Versions: 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position, EVPU [not fully known] | equals option 66 in 2,592 of 2,620 files |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | as x |
| 10 | 2 | u16 | flags | not known [not fully known] | values |

#### `Ny` (others): name position (second kind)

The shape of `ns` and `NS`, with keys that are not staves. Probably the names of groups.

Kind layout, status partly. 2620 files. Record 12 bytes. Key: not established: 1 to 19, whether or not such staves exist. Versions: 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | horizontal position, EVPU [not fully known] | equals option 66 in 2,592 of 2,620 files |
| 2 | 2 | s16 | y | vertical position, EVPU [not fully known] | as x |
| 10 | 2 | u16 | flags | not known [not fully known] | values |

#### `XI` (others): multi-measure rest

Measures folded into one rest.

Kind layout, status partly. 2343 files. Record 24 bytes. Key: cmper = first measure of the rest. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 175.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | width | width of the rest, EVPU | converter, 265 |
| 2 | 2 | u16 | nextMeasure | first measure after the rest | converter, 500 |
| 4 | 2 | s16 | numberY | vertical position of the number, EVPU (-8, -12 or -32); inferred [not fully known] | values of 5,643 records |
| 12 | 2 | u16 | firstChar | character for digit 0 of the number: 48 in all [not fully known] | values of 5,643 records |
| 16 | 2 | s16 | lineLeft | inset of the rest line, EVPU: 0 or 30 (inferred) [not fully known] | values: 30 in 120, always with -30 in the next word |
| 18 | 2 | s16 | lineRight | inset at the right: 0 or -30 (inferred) [not fully known] | as lineLeft |

Words 3 to 5 are nearly constant (1, 2, 9) and not known. The width in a system of rests counts as one measure when systems are filled. 2012 tag 175: payload copied unchanged (99 % of the records that differ from their neighbour, shifted control 0 %; 2337 files).

#### `GL` (details): baseline 247

A baseline (247 as a rule). Probably of fretboard diagrams; not proven.

Kind layout, status partly. 1756 files. Record 10 bytes. Key: as `CL`. Versions: 3.5, 97, 98, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1013.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline, EVPU [not fully known] | values |

2012 tag 1013: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 1756 files).

#### `DI` (others): separate expression placement

Place of a score expression on single staves; 12 bytes per staff.

Kind layout, status decoded. 1533 files. Record 12 to 432 (usually 12) bytes. Key: cmper = measure number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff the shift is for [repeats every 12] | 2012 copy |
| 2 | 2 | u16 | number | the DY slot with this number in offset 6 [repeats every 12] | 2012 copy |
| 4 | 2 | s16 | x | position on this staff, as DY position [repeats every 12] | 2012 copy: 11,927 of 11,996, control 4 of 10,237 |
| 6 | 2 | s16 | y | position on this staff, as DY y [repeats every 12] | 2012 copy: 11,917 of 11,996 |

A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. Bytes 8-11 are 0. A slot with staff 0 is empty. A staff without a slot uses the place in DY (8,299 of 8,367). 2012 has no such record: each staff has its own slot of tag 177 there.

#### `IU` (others): instrument list

Which staves are shown and where; 12 bytes per slot.

Kind layout, status decoded. 1516 files. Record 12 to 276 (usually 12) bytes. Key: cmper = instrument list number (0 = the score's list); 1..0x7FFF = list of that system. Versions: 3.5, 3.7, 97, 98. 2012 tag 159.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff number; 0 = empty slot [repeats every 12] | converter; ETF spec |
| 2 | 2 | u16 | group | 3.5: staff group number (GS); 0 none [repeats every 12; versions 3.5, 3.7, 97] | converter |
| 8 | 4 | s32 | top | top line of the staff below the system top, EVPU (negative) [repeats every 12] | converter; ETF spec; the first staff's value enters NotePad's system distances, right in 7,394 of 7,395 files (7.8), 1516 |

2012 tag 159: layout changed, 8 word(s) followed by value (1507 files).

#### `LP` (details): staff reduction in a system

Size of one staff within one system.

Kind layout, status partly. 1225 files. Record 10 bytes. Key: cmper1 = system number, cmper2 = staff number. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1040.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | percent | size of the staff in percent | ETF spec; NotePad lyric height on such staves scales with it: 2,550 of 2,655 (control unscaled 61); the distance to the next staff counts from the bottom line of the reduced staff, 1225 |

A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. `SS` flag 0x0400 is set on every system with such records, and on 2 to 5 % of the others. 2012 tag 1040: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 1225 files).

#### `mt` (details): measure text

Text blocks attached to a measure of a staff; 10 bytes each.

Kind layout, status decoded. 1186 files. Record 10 to 60 (usually 10) bytes. Key: cmper1 = staff, cmper2 = measure. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1056.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | textBlock | TX number (3.x without TX rows: ^block number) [repeats every 10] | converter; ETF spec |
| 2 | 2 | s16 | x | offset from the measure left, EVPU [repeats every 10] | converter; ETF spec |
| 4 | 2 | s16 | y | offset from the measure top, EVPU [repeats every 10] | converter; ETF spec |

The records count only where the measure has `MS` +10 bit 0x0100; the others (680 of 3,488 rows, 528 files) are left over and NotePad prints none. 2012 tag 1056: layout changed, 6 word(s) followed by value (1185 files).

#### `XA` (details): baseline above the staff

A baseline above the staff (144). Probably of expressions; not proven.

Kind layout, status partly. 1179 files. Record 10 bytes. Key: as `CL`. Versions: 2004, 2004b, 2005, 2006. 2012 tag 1011.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline, EVPU [not fully known] | values |

Exists in 2004-2006 only. 2012 tag 1011: same key and constant value, not proven (3 files).

#### `XB` (details): baseline below the staff

A baseline below the staff (-144 or -118). Probably of expressions; not proven.

Kind layout, status partly. 1179 files. Record 10 bytes. Key: as `CL`. Versions: 2004, 2004b, 2005, 2006. 2012 tag 1012.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline, EVPU [not fully known] | values |

Exists in 2004-2006 only. 2012 tag 1012: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 1177 files).

#### `do` (details): dot alteration

Moves the augmentation dots of one note; 10 bytes per note.

Kind layout, status partly. 1055 files. Record 10 to 20 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1037.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | note ID [repeats every 10] | is an ID of the entry in 999 of 1,008, 285 |
| 2 | 2 | s16 | x | horizontal shift, EVPU [repeats every 10] | NotePad dot relative-x: 508 of 522, 173 |
| 4 | 2 | s16 | y | vertical shift, EVPU (inferred from place and values) [repeats every 10; not fully known] | NotePad does not export it |
| 6 | 2 | s16 | spacing | distance between dots, EVPU, usually 12 or 8 (inferred) [repeats every 10; not fully known] | values |

Entry flag SPECIALALTS is set on 83 %. 2012 tag 1037: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 1048 files).

#### `MI` (details): measure number placement

A measure number moved, shown or hidden by hand on one staff in one bar.

Kind layout, status partly. 1004 files. Record 30 to 60 (usually 30) bytes. Key: cmper1 = staff number, cmper2 = measure number (91,306 of 91,375). Versions: 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1055.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | region | measure number region (`MN`) | link: 91,254 of 91,329, shifted control 167, 91254 |
| 2 | 2 | s16 | x | shift to the side, EVPU [not fully known] | values; the same numbers as in the 3.5 record of another edition of a piece |
| 4 | 2 | s16 | y | shift in height, EVPU [not fully known] | as x |
| 8 | 2 | u16 | show | 0 with a shift; mostly 2, also 1 and 4: shown or hidden by hand, not known which is which [not fully known] | values |

Bytes 22 to 29 are leftovers. 2012 tag 1055: layout changed, 12 word(s) followed by value (1004 files).

#### `Cx` (details): smart shape piece adjustment

Hand adjustment of a smart shape in one of the systems it crosses.

Kind layout, status partly. 903 files. Record 30 bytes. Key: cmper1 = `Sx` number (10,285 of 11,861; control 0), cmper2 = piece, from 1. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1030.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | s16[2] | start | shift of the start, x and y; mostly on lines (5,111 of 5,439), hardly on slurs [not fully known] | values by shape type |
| 4 | 2 | u16 | startFlag | 0x4000 where the start is set [not fully known] | values |
| 6 | 4 | s16[2] | end | shift of the end [not fully known] | as start |
| 10 | 2 | u16 | endFlag | 0x4000 where the end is set [not fully known] | values |
| 12 | 8 | s16[4] | curve | slur: two control points, mirrored (word 0 = minus word 2 on 4,012 of 4,012); hairpin: opening [not fully known] | values by shape type |
| 20 | 2 | u16 | curveFlag | 0x4000 set, with 0x0200 above, 0x0100 below [not fully known] | sign of the height |

Layout only: where the shape begins and ends is in `Sx`. 2012 tag 1030: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 903 files).

#### `HS` (others): page text placement (3.x)

3.5: where the page text blocks sit; 12 bytes per block.

Kind layout, status partly. 750 files. Record 12 to 144 (usually 12) bytes. Key: cmper = 1 page one, 0 other pages. Versions: 3.5. 2012 tag 194.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | x | x from the left, centre or right margin, EVPU [repeats every 12] | converter, 105 |
| 2 | 2 | s16 | y | baseline: down from top margin or up from bottom [repeats every 12] | converter, 105 |
| 4 | 1 | u8 | font | font number [repeats every 12; not fully known] | converter |
| 5 | 1 | u8 | size | point size [repeats every 12] | converter |
| 6 | 2 | u16 | style | font style bits as in DT [repeats every 12] | NotePad font-weight and font-style: 69 of 69 with a bit set, 405 of 411 without; found on a third of the files |
| 10 | 1 | u8 | align | 0x80 from the top margin else bottom; low bits 0 left, 1 right, 2 centre [repeats every 12; not fully known] | converter, 105 |
| 11 | 1 | u8 | pages | 0x40 pages after the first only [repeats every 12; not fully known] | converter, 105 |

Fields cross-checked with 217 blocks of 105 exports. Words are in HT with the same cmper. 2012 tag 194: layout changed, 2 word(s) followed by value (749 files).

#### `HT` (others): page text words (3.x)

The words of the HS blocks; 48 bytes per block.

Kind layout, status decoded. 750 files. Record 48 to 576 (usually 48) bytes. Key: as HS. Versions: 3.5.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 48 | char[48] | words | NUL-padded text; # = page number [repeats every 48] | converter |

2012 tag 194 shares the keys only; no value proof.

#### `Bc` (details): chorus lyric baselines (3.5)

As `#c`, all chorus numbers in one record: slots of 10 bytes, slot 0 = chorus 1.

Kind layout, status partly. 747 files. Record 10 to 110 (usually 100) bytes. Key: (0,0) document, (0,staff) staff, (system,staff) system. Versions: 2006. 2012 tag 1014.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline of one chorus, EVPU, as in `#c` [repeats every 10; not fully known] | copied unchanged into the 2012 baseline record (part of the tag pairing); not tested against NotePad positions |

2012 tag 1014: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 745 files).

#### `Bs` (details): section lyric baselines (3.5)

As `#s`, all section numbers in one record: slots of 10 bytes, slot 0 = section 1.

Kind layout, status partly. 747 files. Record 10 to 100 (usually 100) bytes. Key: (0,0) document, (0,staff) staff, (system,staff) system. Versions: 2006. 2012 tag 1015.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline of one section, EVPU, as in `#s` [repeats every 10; not fully known] | copied unchanged into the 2012 baseline record (part of the tag pairing); not tested against NotePad positions |

2012 tag 1015: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 746 files).

#### `Bv` (details): verse lyric baselines (3.5)

As `#v`, all verse numbers in one record: slots of 10 bytes, slot 0 = verse 1.

Kind layout, status partly. 747 files. Record 10 to 390 (usually 100) bytes. Key: (0,0) document, (0,staff) staff, (system,staff) system. Versions: 2006. 2012 tag 1016.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | y | baseline of one verse, EVPU, as in `#v` [repeats every 10; not fully known] | copied unchanged into the 2012 baseline record (part of the tag pairing); not tested against NotePad positions |

2012 tag 1016: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 746 files).

#### `FS` (others): measures of a system (3.5)

Which measures a system holds, with its stretch. 3.x keeps this outside `SS`.

Kind layout, status partly. 717 files. Record 12 bytes. Key: cmper = system number. Versions: 3.5. 2012 tag 223.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | firstMeasure | first measure; 0 = recompute | equals `firstMeasure` / `nextMeasure` of the 2012 copy (tag 223): 98 % of 4,836, 717 |
| 2 | 2 | u16 | nextMeasure | first measure of the next system | equals `firstMeasure` / `nextMeasure` of the 2012 copy (tag 223): 97 % of 4,852, 717 |
| 4 | 2 | s16 | stretch | stretch of the measure widths in whole percent | page width equals prefix plus stretched widths; same rule as `SS` horzPercent, 717 |
| 6 | 2 | s16 | prefix | width of the clef and key signature at the start of the system, EVPU | the same; about 100 without a key, 717 |

Files with systems past the last stored one exist: Finale filled those (7.8). Word 5 is 0 or 1024 (152 of 5,090), not known. 2012 tag 223: layout changed, 2 word(s) followed by value (709 files).

#### `PO` (others): page margins

3.x: margins of a page.

Kind layout, status decoded. 717 files. Record 12 bytes. Key: cmper = page number. Versions: 3.5. 2012 tag 187.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | top | top margin | converter, 716 |
| 2 | 2 | s16 | left | left margin | converter, 716 |
| 4 | 2 | s16 | bottom | bottom margin | converter, 716 |
| 6 | 2 | s16 | right | right margin | converter, 716 |

2012 tag 187: layout changed, 4 word(s) followed by value (715 files).

#### `GS` (others): group bracket style

3.5: bracket type of a staff group.

Kind layout, status partly. 635 files. Record 12 to 24 (usually 12) bytes. Key: cmper = group number in IU slots. Versions: 3.5.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | bracket | 1 line, 2 and 6 bracket, 3 brace | converter |

2012 tag 301 shares the keys only; no value proof.

#### `RI` (others): text repeat placement on one staff

Text repeat text or bracket moved on a single staff; 12 bytes per staff.

Kind layout, status partly. 487 files. Record 12 to 468 (usually 12) bytes. Key: not established (not a measure). Versions: 3.5, 97, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 212.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff number [repeats every 12] | see note, 487 |
| 2 | 2 | u16 | measure | measure number [repeats every 12] | the measure has an `RU` for 4,375 of 5,195, 487 |
| 4 | 2 | s16 | x1 | offset, EVPU [repeats every 12; not fully known] | values; order x, y read from their size |
| 6 | 2 | s16 | y1 | offset, EVPU [repeats every 12; not fully known] | as x1 |
| 8 | 2 | s16 | x2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |
| 10 | 2 | s16 | y2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |

A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. 2012 tag 212: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 486 files).

#### `ST` (details): stem length

Manual change of the stem length; one slot per stem.

Kind layout, status partly. 415 files. Record 10 to 120 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1066.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | up | move of the end of an upstem, EVPU, positive upwards [repeats every 10] | NotePad stem default-y moves by it on 382 of 421 single unbeamed notes (control unmoved: 34), 62 |
| 2 | 2 | s16 | down | move of the end of a downstem, EVPU, positive upwards [repeats every 10] | the same: 230 of 254 (control 30); an unused direction has no effect (62 of 63), 54 |

Entry flag STEMDTAIL is set on 99 %. Word at 8: small values, possibly a fraction; not known. Slots after the first not tested. 2012 tag 1066: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 415 files).

#### `BL` (details): downstem beam position

Manual height and slope of the beam of downstem notes; on the first note of the beam. The other direction's record has no effect.

Kind layout, status partly. 324 files. Record 10 to 20 (usually 20) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1025.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | level | 0 in the first slot; 2 or 3 in later slots, not known [repeats every 10; not fully known] | values |
| 2 | 2 | s16 | y | move of the beam at its first note, EVPU, positive upwards [repeats every 10] | NotePad stem ends of the first and last note, both directions together: 86 of 100 beams (control 12), measured against the same beam elsewhere in the file, 43 |
| 6 | 2 | s16 | slope | further move at its last note, EVPU [repeats every 10] | the same: 96 of 100 (control 80, most are 0), 43 |

Entry flag STEMDTAIL is set on over 99 %. A record for the direction not in use changed nothing in 76 of 76 beams (22 files). -1 at 2 in the second slot is usual. 2012 tag 1025: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 324 files).

#### `CN` (details): notehead alteration

Per-note size and shifts of notehead and accidental (3.5 to 2000; from 2001 split into `cn` and `Ah`).

Kind layout, status partly. 318 files. Record 10 to 40 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001. 2012 tag 1058.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | note ID [repeats every 10] | ETF spec; is an ID of the entry in 671 of 747, 134 |
| 2 | 2 | u16 | percent | notehead size in percent; 0 = unchanged [repeats every 10] | ETF spec; NotePad marks the note cue size, 15 |
| 4 | 2 | s16 | noteheadX | horizontal shift of the notehead, EVPU (inferred from the small values) [repeats every 10; not fully known] | values; NotePad does not export it |
| 6 | 2 | s16 | accidentalX | horizontal shift of the accidental, EVPU [repeats every 10] | 113 of 123 single notes with a value show an accidental; NotePad does not export the shift, 57 |
| 8 | 2 | u16 | character | low byte: notehead character in the staff's notehead font, 0 = unchanged; high byte only its sign (-30 is 226) [repeats every 10] | NotePad writes diamond, x and open normal heads on these notes; 243 (slash, 1 file) it leaves out |

Entry flag NOTEDTAIL is set on 608 of 610. 2012 tag 1058: layout changed, 5 word(s) followed by value (84 files).

#### `AS` (details): entry size

Size of a whole note, chord or rest in percent.

Kind layout, status decoded. 307 files. Record 10 bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1008.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 2 | 2 | u16 | percent | size in percent; 100 = unchanged; also holds for the notes after it under the same beam that have none | NotePad: type size "cue" below 100 and "large" above in 7,028 of 7,031; 38 of 16,497 records of 100 are "cue", 59 |

Entry flag NOTEDTAIL is set on all 23,528 records seen. 2012 tag 1008: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 307 files).

#### `BH` (details): upstem beam position

Manual height and slope of the beam of upstem notes; on the first note of the beam. The other direction's record has no effect.

Kind layout, status partly. 307 files. Record 10 to 40 (usually 20) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1026.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | level | 0 in the first slot; 2 or 3 in later slots, not known [repeats every 10; not fully known] | values |
| 2 | 2 | s16 | y | move of the beam at its first note, EVPU, positive upwards [repeats every 10] | NotePad stem ends of the first and last note, both directions together: 86 of 100 beams (control 12), measured against the same beam elsewhere in the file, 43 |
| 6 | 2 | s16 | slope | further move at its last note, EVPU [repeats every 10] | the same: 96 of 100 (control 80, most are 0), 43 |

Entry flag STEMDTAIL is set on over 99 %. A record for the direction not in use changed nothing in 76 of 76 beams (22 files). -1 at 2 in the second slot is usual. 2012 tag 1026: payload copied unchanged (99 % of the records that differ from their neighbour, shifted control 0 %; 307 files).

#### `SM` (others): split bar

Where a bar is cut that begins in one system and ends in the next: distance from its start, EVPU.

Kind layout, status decoded. 302 files. Record 12 bytes. Key: cmper = measure number (551 of 551). Versions: 3.5, 97, 98, 2000, 2001, 2002, 2003, 2004b, 2006. 2012 tag 221.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | at | place of the cut, EVPU from the start of the bar | the same number stands in `Fs`: 705 of 705, with the bar shifted by one 0, 705 |

NotePad exports one whole bar, and so do we. 2012 tag 221: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 302 files).

#### `Ah` (details): accidental alteration

Per-note size and shift of the accidental (2001 on); 10 bytes per note.

Kind layout, status partly. 284 files. Record 20 to 40 (usually 20) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1007.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | note ID [repeats every 10] | is an ID of the entry in 240 of 240, 111 |
| 2 | 2 | u16 | percent | size of the accidental in percent; always 100 in the compared files [repeats every 10; not fully known] | values |
| 6 | 2 | s16 | x | horizontal shift of the accidental, EVPU [repeats every 10] | 229 records with a shift are on notes that show an accidental; the values are those of CN accidentalX; NotePad does not export it, 108 |

Entry flag NOTEDTAIL is set on 240 of 240. 2012 tag 1007: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 284 files).

#### `SP` (others): system reduction

3.x: system reduction.

Kind layout, status partly. 279 files. Record 12 bytes. Key: cmper = system number. Versions: 3.5, 3.7. 2012 tag 223.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | percent | system reduction in percent; record absent = 100 | SS flag 0x0800 exactly where the record exists; NotePad scaling, 279 |

2012 tag 223: layout changed, 2 word(s) followed by value (131 files).

#### `EI` (others): ending end placement on one staff

Ending end text or bracket moved on a single staff; 12 bytes per staff.

Kind layout, status partly. 221 files. Record 12 to 180 (usually 36) bytes. Key: cmper = measure number. Versions: 3.5, 97, 98, 2000, 2001, 2002, 2004, 2005, 2006. 2012 tag 210.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff number [repeats every 12] | see note, 221 |
| 2 | 2 | u16 | measure | measure number [repeats every 12] | equals the key in 1,269 of 1,314; the measure has an `EE` in 393 of 398 keys, 221 |
| 4 | 2 | s16 | x1 | offset, EVPU [repeats every 12; not fully known] | values; order x, y read from their size |
| 6 | 2 | s16 | y1 | offset, EVPU [repeats every 12; not fully known] | as x1 |
| 8 | 2 | s16 | x2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |
| 10 | 2 | s16 | y2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |

A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. 2012 tag 210: layout changed, 23 word(s) followed by value (221 files).

#### `Fs` (others): system with a split bar

The part of a split bar at the end or start of a system.

Kind layout, status decoded. 209 files. Record 12 bytes. Key: cmper = system number. Versions: 3.5, 98, 2000, 2001, 2002, 2004b, 2006. 2012 tag 152.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | endMeasure | bar cut at the end of this system; 0 none | link: `SM` 389 of 389; the bar after the system in `SS` for 232 of 237, 389 |
| 2 | 2 | u16 | endAt | the cut, as in `SM` | equal in 389 of 389, 389 |
| 4 | 2 | u16 | startMeasure | bar whose rest begins this system; 0 none | link: `SM` 316 of 316; first bar of the system in 224 of 227, 316 |
| 6 | 2 | u16 | startAt | the cut, as in `SM` | equal in 316 of 316, 316 |
| 8 | 2 | u16 | width | width of the rest of the bar, EVPU | width in `MS` less the cut: 187 of 187, 187 |

All 209 files also have `SM`. 2012 tag 152: layout changed, 5 word(s) followed by value (64 files).

#### `LI` (others): ending placement on one staff

Ending text or bracket moved on a single staff; 12 bytes per staff.

Kind layout, status partly. 187 files. Record 12 to 108 (usually 36) bytes. Key: cmper = measure number. Versions: 3.5, 97, 98, 2000, 2001, 2002, 2004, 2005, 2006. 2012 tag 211.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff number [repeats every 12] | see note, 187 |
| 2 | 2 | u16 | measure | measure number [repeats every 12] | equals the key in 981 of 981; the measure has an `EE` in 344 of 357 keys, an `ES` in 337, 187 |
| 4 | 2 | s16 | x1 | offset, EVPU [repeats every 12; not fully known] | values; order x, y read from their size |
| 6 | 2 | s16 | y1 | offset, EVPU [repeats every 12; not fully known] | as x1 |
| 8 | 2 | s16 | x2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |
| 10 | 2 | s16 | y2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |

A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. 2012 tag 211: layout changed, 18 word(s) followed by value (187 files).

#### `fS` (others): measures of a system (3.7)

As `FS`; two words swapped and a finer stretch.

Kind layout, status partly. 185 files. Record 12 bytes. Key: cmper = system number. Versions: 3.7. 2012 tag 223.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | firstMeasure | first measure; 0 = recompute | equals `firstMeasure` / `nextMeasure` of the 2012 copy (tag 223): 99 % of 1,715, 185 |
| 2 | 2 | u16 | nextMeasure | first measure of the next system | equals `firstMeasure` / `nextMeasure` of the 2012 copy (tag 223): 98 % of 1,715, 185 |
| 4 | 2 | s16 | prefix | width of the clef and key signature, EVPU | as in FS, 185 |
| 6 | 2 | u16 | stretch | stretch in hundredths of a percent | as in FS, 185 |

2012 tag 223: layout changed, 2 word(s) followed by value (185 files).

#### `LE` (details): lyric entry options

Settings for all lyrics of one note; only word 4 is used.

Kind layout, status partly. 173 files. Record 10 bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 98, 2000, 2001, 2002, 2006. 2012 tag 1051.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 8 | 2 | u16 | options | two small numbers, 0 to 3, in the two bytes. Probably alignment and justification, as in later Finale; not tested [not fully known] | every one is on a note with lyrics (113 of 113), 64 |

NotePad exports nothing that follows it. 2012 tag 1051: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 173 files).

#### `MI` (others): measure number placement (3.5)

A measure number moved by hand on one staff; 12 bytes per staff.

Kind layout, status partly. 169 files. Record 12 to 108 (usually 12) bytes. Key: cmper = measure number (2,100 of 2,100). Versions: 3.5.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff number [repeats every 12] | link: 2,100 of 2,100, shifted control 622, 2100 |
| 2 | 2 | u16 | measure | the key once more [repeats every 12] | equal in 2,053 of 2,100 |
| 4 | 2 | s16 | x | shift to the side, EVPU [repeats every 12; not fully known] | values |
| 6 | 2 | s16 | y | shift in height, EVPU [repeats every 12; not fully known] | values |

3.5 only; from 3.7 on the detail `MI` holds the same per staff and bar. No file has both.

#### `PP` (others): page reduction

3.x: page reduction.

Kind layout, status partly. 156 files. Record 12 bytes. Key: cmper = page number. Versions: 3.5. 2012 tag 187.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | percent | percent; record absent = 100 | NotePad scaling, see 7.8, 156 |

2012 tag 187: layout changed, 2 word(s) followed by value (156 files).

#### `Ts` (details): tie start alteration

Manual shape of the tie that starts at a note; 30 bytes per note.

Kind layout, status partly. 117 files. Record 10 to 60 (usually 30) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 3.7, 97, 2000, 2001, 2002, 2006. 2012 tag 1071.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | note ID [repeats every 30] | is an ID of the entry in 303 of 303, 43 |
| 12 | 2 | s16 | y | vertical position of the first end, EVPU [repeats every 30] | NotePad tied relative-y: 122 of 122. For 116 other records with a value NotePad gives none, 16 |
| 14 | 2 | s16 | y2 | vertical position of the second end, EVPU (inferred: equals y in 85 of 122) [repeats every 30; not fully known] | values |

Entry flag SPECIALALTS is set on all. The other words (end x, control points, flags 0x5000/0x6000) are not known. 2012 tag 1071: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 117 files).

#### `BI` (others): repeat bar placement on one staff

Repeat bar text or bracket moved on a single staff; 12 bytes per staff.

Kind layout, status partly. 110 files. Record 12 to 60 (usually 36) bytes. Key: cmper = measure number. Versions: 3.5, 97, 98, 2000, 2001, 2004, 2004b, 2005, 2006. 2012 tag 209.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | staff | staff number [repeats every 12] | see note, 110 |
| 2 | 2 | u16 | measure | measure number [repeats every 12] | equals the key in 286 of 324; the measure has a `BR` in 141 of 143 keys, 110 |
| 4 | 2 | s16 | x1 | offset, EVPU [repeats every 12; not fully known] | values; order x, y read from their size |
| 6 | 2 | s16 | y1 | offset, EVPU [repeats every 12; not fully known] | as x1 |
| 8 | 2 | s16 | x2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |
| 10 | 2 | s16 | y2 | second offset, EVPU [repeats every 12; not fully known] | as x1 |

A staff number can belong to a staff that is no longer in `IS`: extracted parts keep the records of the other staves. 2012 tag 209: layout changed, 12 word(s) followed by value (110 files).

#### `AH` (others): ossia header

Signatures with which an ossia (a small extra staff beside the music) is drawn. Same place as in `MS`: key, beats, beat length.

Kind layout, status partly. 108 files. Record 12 bytes. Key: cmper = ossia number, from 1. Versions: 3.5, 3.7, 97, 2000, 2001, 2002, 2004b, 2005, 2006. 2012 tag 119.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 2 | 2 | u16 | key | key word as in `MS` | values; equals the key of the bar shown in 129 of 257 |
| 4 | 2 | u16 | beats | beats | as key; 156 of 257 have the time of the bar shown |
| 6 | 2 | u16 | beatLength | length of a beat, EDU | as beats |
| 10 | 2 | u16 | flags | 0, 16, 64, 80 or 96; not known [not fully known] | values |

Always together with `AM` and `AB` (108 of 108 files). The bars shown are bars of the same file and are exported at their own place; MusicXML has no word for an ossia. Not exported. 2012 tag 119: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 108 files).

#### `AM` (others): ossia music

Which bar an ossia shows, and how large.

Kind layout, status partly. 108 files. Record 12 bytes. Key: cmper = ossia number, from 1. Versions: 3.5, 3.7, 97, 2000, 2001, 2002, 2004b, 2005, 2006. 2012 tag 120.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | percent | size in percent; 0 on some [not fully known] | values 30 to 100; NotePad draws 50 and 70 smaller |
| 6 | 2 | u16 | staff | staff whose bar is shown | link: `IS` has it for 240 of 257, shifted control 88 |
| 8 | 2 | u16 | measure | the bar shown | link: `MS` has it for 257 of 257, shifted control 87 |
| 10 | 2 | u16 | flags | 0x00A0 always; the others say what is drawn; not known [not fully known] | values |

The bars shown are bars of the same file and are exported at their own place; MusicXML has no word for an ossia. Not exported. 2012 tag 120: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 108 files).

#### `cn` (details): notehead alteration

Per-note size and shift of the notehead (2001 on); 10 bytes per note.

Kind layout, status partly. 58 files. Record 20 to 40 (usually 20) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 2001, 2002, 2003, 2004b, 2006. 2012 tag 1058.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | note ID [repeats every 10] | is an ID of the entry in 118 of 121, 15 |
| 2 | 2 | u16 | percent | notehead size in percent; 100 = unchanged [repeats every 10] | NotePad marks the note cue size, 3 |
| 4 | 2 | s16 | noteheadX | horizontal shift of the notehead, EVPU (inferred from the small values) [repeats every 10; not fully known] | values; NotePad does not export it |
| 6 | 2 | u16 | character | low byte: notehead character in the staff's notehead font, 0 = unchanged; high byte only its sign (-30 is 226) [repeats every 10] | as CN |

Entry flag NOTEDTAIL is set on 111 of 111. 2012 tag 1058: payload copied unchanged (97 % of the records that differ from their neighbour, shifted control 0 %; 58 files).

#### `UE` (details): upstem beam extension

Beam of upstem notes drawn beyond its first or last note.

Kind layout, status partly. 43 files. Record 10 bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.5, 97, 2001, 2002, 2004b. 2012 tag 1022.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | end1 | length change at one end, EVPU; which end is not established [not fully known] | values |
| 2 | 2 | s16 | end2 | length change at the other end, EVPU [not fully known] | values |

Named from the entry flag: BMEXTDTAIL is set on every record, and 40 of 42 are on upstem beams (13 files). NotePad does not export it. Word at 8 is 2560 in all. 2012 tag 1022: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 43 files).

#### `DE` (details): downstem beam extension

Beam of downstem notes drawn beyond its first or last note.

Kind layout, status partly. 37 files. Record 10 to 20 (usually 10) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 3.7, 97, 2000, 2001, 2002, 2004b. 2012 tag 1021.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | s16 | end1 | length change at one end, EVPU; which end is not established [not fully known] | values |
| 2 | 2 | s16 | end2 | length change at the other end, EVPU [not fully known] | values |

Named from the entry flag: BMEXTDTAIL is set on every record, and 28 of 28 are on downstem beams (3 files). NotePad does not export it. Word at 8 is 2560 in all. 2012 tag 1021: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 37 files).

#### `SU` (details): custom upstem

Replaces the stem by a shape.

Kind layout, status partly. 7 files. Record 10 bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 2001, 2002. 2012 tag 1068.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | shape | SD number | exists in SD in 11 of 11, 2 |
| 4 | 2 | s16 | x | horizontal shift (inferred) [not fully known] | values |
| 6 | 2 | s16 | y | vertical shift (inferred) [not fully known] | values |

Entry flag STEMDTAIL is set on all 11; all are upstems (2 files). 2012 tag 1068: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 7 files).

#### `mg` (details): graphic in a measure

As `sg`, hung on a bar.

Kind layout, status partly. 6 files. Record 40 bytes. Key: cmper1 = staff number, cmper2 = measure number (by the values, 4 and 55). Versions: 2001.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 4 | 2 | s16 | x | place [not fully known] | values |
| 6 | 4 | u16[2] | size | width and height as drawn [not fully known] | values, as in `sg` |

The same six files as `sg`.

#### `sg` (others): graphic on a page

A picture linked with `Fd` and `Fp`: its place and size. The picture is not in the file.

Kind layout, status partly. 6 files. Record 36 bytes. Key: cmper = page number (by its value, 1). Versions: 2001.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 4 | 2 | s16 | x | place [not fully known] | values |
| 6 | 4 | u16[2] | size | width and height as drawn; the same two numbers stand at byte 24, where `mg` has them too: the original size [not fully known] | values |

Six files, one payload. NotePad draws nothing: the linked file is missing.

#### `sl` (details): custom downstem

As `SU`, for downstems: replaces the stem by a drawing.

Kind layout, status partly. 5 files. Record 10 bytes. Key: cmper1:cmper2 = entry number (by the values seen). Versions: 2001, 2002.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | shape | shape number (`SD`); 0 on 20 of 25 | link: 5 of 5; the files also have `SU`, 5 |
| 4 | 4 | s16[2] | shift | shift, EVPU [not fully known] | values |

#### `bH` (details): secondary beam position, upstem

As `BH`, for one of the inner beams.

Kind layout, status partly. 4 files. Record 20 bytes. Key: cmper1:cmper2 = entry number (by the values seen). Versions: 2001.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 2 | 2 | s16 | height | shift in height, EVPU [not fully known] | values, as in `BH` |
| 8 | 2 | u16 | length | 256: the beam of the sixteenths [not fully known] | values: 8 of 8 |

Read from the values and the place beside `BH`.

#### `Te` (details): tie end alteration

Manual shape of the tie that ends at a note; 30 bytes per note.

Kind layout, status partly. 3 files. Record 30 to 60 (usually 30) bytes. Key: cmper1:cmper2 = entry number (high word, low word). Versions: 2001.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | noteId | note ID [repeats every 30] | is an ID of the entry in 1 of 1, 1 |

Entry flag SPECIALALTS is set on all. The other words (end x, control points, flags 0x5000/0x6000) are not known. One record in the compared files.

#### `PM` (others): ossia placement on a page

Puts an ossia at a place of a page.

Kind layout, status partly. 3 files. Record 12 bytes. Key: cmper = page number. Versions: 97, 2000, 2001.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | ossia | ossia number (`AH`, `AM`) | exists in 3 of 3 |
| 2 | 4 | s32 | y | height on the page, EVPU, low word first; negative downwards [not fully known] | NotePad 2012 draws it there |
| 6 | 4 | s32 | x | distance from the left, EVPU, low word first [not fully known] | as y |
| 10 | 2 | u16 | width | probably the width [not fully known] | values |

Three files, one ossia each: the only ossias that are placed anywhere. NotePad 2012 draws it and does not export it. The other 105 files with `AH` hold definitions left over. `PS` flag 0x01 is set in 10 files, all with `AH`. The bars shown are bars of the same file and are exported at their own place; MusicXML has no word for an ossia. Not exported.

#### `bL` (details): secondary beam position, downstem

As `BL`, for one of the inner beams.

Kind layout, status partly. 2 files. Record 20 bytes. Key: cmper1:cmper2 = entry number (by the values seen). Versions: 2001.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 2 | 2 | s16 | height | shift in height, EVPU [not fully known] | values, as in `BL` |
| 8 | 2 | u16 | length | 256: the beam of the sixteenths [not fully known] | values: 4 of 4 |

Read from the values and the place beside `BL`.

#### `ts` (details): tie start alteration, short form

A small record beside `Ts` on the same note: note number and a shift.

Kind layout, status partly. 2 files. Record 10 to 20 (usually 10) bytes. Key: cmper1:cmper2 = entry number (by the values seen). Versions: 3.5, 3.7.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | note | note of the chord, from 1 [not fully known] | values 1 and 2 |
| 2 | 2 | s16 | shift | a shift, EVPU [not fully known] | values |

Each of its 148 notes has a `Ts` as well.

#### `te` (details): tie end alteration, short form

As `ts`, for the end of a tie.

Kind layout, status partly. 1 files. Record 10 bytes. Key: cmper1:cmper2 = entry number (by the values seen). Versions: 3.5.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | note | note of the chord [not fully known] | one record |

One record.

#### `13` (others): beat of the starting tempo

Playback settings; one is known.

Kind setting, status setting. 7397 files. Record 12 bytes. Key: cmper = 65534 (document options). Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 27.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 2 | 2 | u16 | tempoBeat | beat length of the starting tempo (option 39 offset 6), EDU | 1024 in 778 of 778 files where NotePad's tempo is the number of option 39; the factor in 41 of the 42 others |

2012 tag by the rule NN+14 (value-checked for 51 of the 94 option tags, not listed per tag).

#### `GT` (details): chord tone table

Library: for a root, the MIDI notes of up to 16 chord types. Identical in every file, so not music.

Kind setting, status partly. 4254 files. Record 160 bytes. Key: cmper1 = MIDI note of the root (60 = C), 12 per file. Versions: 3.5, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1034.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | type | number of the chord type [repeats every 10; not fully known] | values |

Each 10-byte slot: a number, then MIDI notes, one per byte. For root 60: 1 = 60 64 67, 2 = 60 63 67, 3 = 60 64 68, 4 = 60 64 67 70, 5 = 60 64 67 71. For other roots the notes do not start at the root (144 of 192 slots). One set in all 1,906 files looked at. 2012 tag 1034: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 4234 files).

#### `KF` (others): key format

Steps and letters of an octave: 24 and 7 in the stock formats 3 and 5 (a quarter-tone scale); 1, 2 and 4 hold zeros and a 1.

Kind setting, status setting. 2349 files. Record 12 bytes. Key: cmper = number of the key format, 1 to 5. Versions: 3.5, 3.7, 97, 98, 2000, 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 160.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | steps | steps of the octave: 24 | values |
| 2 | 2 | u16 | letters | note names of the octave: 7 | values |

Part of the stock quarter-tone key format; one constant set in every file that has it. No measure of any file has a key of another kind than major or minor in the high byte of its `MS` key word, so it is never used. 2012 tag 160: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 2348 files).

#### `fb` (details): fretboard diagram

Library of guitar chord diagrams. The same few sets are in every file, so it is a program library, not music.

Kind setting, status partly. 2172 files. Record 10 to 50 (usually 40) bytes. Key: cmper1 = diagram number, cmper2 = root step (inferred: 0, 1, 2 of number 1 are A, A sharp, B). Versions: 2001, 2002, 2003, 2004, 2004b, 2005, 2006. 2012 tag 1043.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | frets | frets drawn (4 in all) [not fully known] | values |
| 6 | 2 | u16 | dots | number of dot pairs that follow | equals the pairs counted less the barre pairs in every diagram (6 different sets), 958 |
| 8 | 2 | u16 | barres | number of barre pairs after the dots [not fully known] | equals the pairs without a string number, in every diagram, 958 |

From offset 10 rows of two pairs (position, type) and an empty word. Position: string number times 8 in the high byte, fret in the low byte; type 1 finger dot, 2 open string, 4 probably unplayed string. So `4 2 1 5 0 / 2002 1, 1802 1 / 1002 1, 2800 2 / 0800 2` is x02220. 2012 tag 1043: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 2172 files).

#### `VS` (others): last cursor position

Entry, note, staff, bar and time (EDU) of a cursor in the last view; probably of the Simple Entry tool, new in 2004.

Kind setting, status setting. 642 files. Record 48 bytes. Key: cmper = 0 or 1. Versions: 2004, 2004b, 2005, 2006. 2012 tag 247.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 4 | u32 | entry | entry number [not fully known] | exists in 18 of 61 sampled, shifted control 0; the others are leftovers of the template |
| 4 | 2 | u16 | note | note of the chord [not fully known] | values |
| 8 | 2 | u16 | staff | staff [not fully known] | link: 395 of 911, shifted control 212 |
| 10 | 2 | u16 | measure | bar [not fully known] | within the piece on 754 of 911 |
| 24 | 2 | u16 | time | time in the bar, EDU [not fully known] | never beyond the bar: 754 of 754 |

No music. 2012 tag 247: payload copied unchanged (97 % of the records that differ from their neighbour, shifted control 0 %; 641 files).

#### `hC` (details): learned chord

Chord library entry, not part of the score.

Kind setting, status partly. 90 files. Record 10 to 40 (usually 20) bytes. Key: cmper1 = root, cmper2 = bass. Versions: 3.5, 3.7, 97, 2000, 2001, 2002, 2004b, 2005, 2006. 2012 tag 1047.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 2 | u16 | root | as in CH [repeats every 10; not fully known] | ETF spec |
| 2 | 2 | u16 | bass | as in CH [repeats every 10; not fully known] | ETF spec |
| 4 | 2 | u16 | suffix | IV number [repeats every 10] | ETF spec |
| 6 | 2 | u16 | intervals | bit set of the half steps above the root [repeats every 10] | ETF spec |

2012 tag 1047: layout changed, 5 word(s) followed by value (90 files).

#### `BK` (others): bookmark

A named view: zoom, page or bar.

Kind setting, status setting. 43 files. Record 72 bytes. Key: cmper = 32768 and up. Versions: 3.5, 97, 2000, 2001. 2012 tag 123.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 48 | text | name | name of the bookmark | readable |
| 50 | 2 | u16 | zoom | size of the view in percent | values 75 and 100 |
| 62 | 2 | u16 | place | bar or page [not fully known] | values |

No music. 2012 tag 123: layout changed, 5 word(s) followed by value (43 files).

#### `Fp` (others): path of a graphic file

The path of a linked file, `:<` or `<` before the first folder. Mostly instrument sets of the template.

Kind setting, status setting. 34 files. Record 36 to 48 (usually 48) bytes. Key: cmper = number of the file, as `Fd`. Versions: 97, 2001, 2002, 2003, 2004b, 2005, 2006. 2012 tag 139.

| offset | size | type | name | meaning | evidence (files) |
|---|---|---|---|---|---|
| 0 | 48 | text | path | the path, Windows-1252 | readable |

No music. 2012 tag 139: payload copied unchanged (100 % of the records that differ from their neighbour, shifted control 0 %; 34 files).

### 8.2 Tags with no known field

Notes on single tags are in `mus-tags.json`.

| tag | pool | name | kind | status | files | bytes | 2012 tag |
|---|---|---|---|---|---|---|---|
| `05` | others | document option | setting | setting | 7397 | 12 | 19 |
| `06` | others | document option | setting | setting | 7397 | 12 | 20 |
| `07` | others | document option | setting | setting | 7397 | 12 | 21 |
| `08` | others | document option | setting | setting | 7397 | 12 | 22 |
| `10` | others | document option | setting | setting | 7397 | 12 | 24 |
| `11` | others | document option | setting | setting | 7397 | 12 | 25 |
| `12` | others | document option | setting | setting | 7397 | 12 | 26 |
| `18` | others | document option | setting | setting | 7397 | 12 | 32 |
| `20` | others | document option | setting | setting | 7397 | 12 | 34 |
| `21` | others | document option | setting | setting | 7397 | 12 | 35 |
| `22` | others | document option | setting | setting | 7397 | 12 | 36 |
| `25` | others | document option | setting | setting | 7397 | 24 | 39 |
| `26` | others | document option | setting | setting | 7397 | 156 to 180 (usually 156) | 40 |
| `28` | others | document option | setting | setting | 7397 | 12 | 42 |
| `29` | others | document option | setting | setting | 7397 | 12 | 43 |
| `30` | others | document option | setting | setting | 7397 | 12 | 44 |
| `31` | others | document option | setting | setting | 7397 | 12 | 45 |
| `32` | others | document option | setting | setting | 7397 | 12 | 46 |
| `33` | others | document option | setting | setting | 7397 | 12 | 47 |
| `34` | others | document option | setting | setting | 7397 | 12 | 48 |
| `35` | others | document option | setting | setting | 7397 | 12 | 49 |
| `36` | others | document option | setting | setting | 7397 | 12 | 50 |
| `37` | others | document option | setting | setting | 7397 | 12 | 51 |
| `38` | others | document option | setting | setting | 7397 | 12 | 52 |
| `40` | others | document option | setting | setting | 7397 | 1536 | 54 |
| `41` | others | document option | setting | setting | 7397 | 12 to 36 (usually 12) | 55 |
| `42` | others | document option | setting | setting | 7397 | 12 | 56 |
| `43` | others | document option | setting | setting | 7397 | 12 | 57 |
| `44` | others | document option | setting | setting | 7397 | 12 | 58 |
| `45` | others | document option | setting | setting | 7397 | 12 | 59 |
| `46` | others | document option | setting | setting | 7397 | 12 | 60 |
| `50` | others | document option | setting | setting | 7397 | 12 | 64 |
| `51` | others | document option | setting | setting | 7397 | 12 | 65 |
| `52` | others | document option | setting | setting | 7397 | 24 | 66 |
| `53` | others | document option | setting | setting | 7397 | 12 to 24 (usually 12) | 67 |
| `56` | others | document option | setting | setting | 7397 | 36 | 70 |
| `60` | others | document option | setting | setting | 7397 | 12 | 74 |
| `61` | others | document option | setting | setting | 7397 | 12 | 75 |
| `63` | others | document option | setting | setting | 7397 | 12 | 77 |
| `65` | others | document option | setting | setting | 7397 | 12 | 79 |
| `68` | others | document option | setting | setting | 7397 | 12 | 82 |
| `70` | others | document option | setting | setting | 7397 | 12 | 84 |
| `71` | others | document option | setting | setting | 7397 | 12 | 85 |
| `73` | others | document option | setting | setting | 7397 | 12 | 87 |
| `74` | others | document option | setting | setting | 7397 | 12 | 88 |
| `75` | others | document option | setting | setting | 7397 | 12 | 89 |
| `FI` | others | (program settings) | setting | setting | 7397 | 12 to 276 (usually 12) | 141 |
| `76` | others | document option | setting | setting | 6844 | 12 | 90 |
| `78` | others | document option | setting | setting | 6647 | 96 | 92 |
| `81` | others | document option | setting | setting | 6462 | 12 | 95 |
| `82` | others | document option | setting | setting | 6462 | 12 | 96 |
| `83` | others | document option | setting | setting | 6462 | 12 | 97 |
| `84` | others | document option | setting | setting | 6462 | 48 | 98 |
| `85` | others | document option | setting | setting | 6462 | 48 | 99 |
| `86` | others | document option | setting | setting | 6462 | 60 | 100 |
| `87` | others | document option | setting | setting | 5971 | 24 | 101 |
| `88` | others | document option | setting | setting | 5881 | 120 to 132 (usually 132) | 102 |
| `90` | others | document option | setting | setting | 5881 | 108 | 104 |
| `91` | others | document option | setting | setting | 5881 | 12 | 105 |
| `92` | others | document option | setting | setting | 5881 | 12 | 106 |
| `93` | others | document option | setting | setting | 5859 | 12 | 107 |
| `94` | others | document option | setting | setting | 5859 | 36 | 108 |
| `&a` | others | metatool a | setting | setting | 5782 | 12 | 165 |
| `&d` | others | metatool d | setting | setting | 4350 | 12 | 168 |
| `FB` | others | fretboard list | setting | setting | 4254 | 12 |  |
| `pd` | others |  | setting | setting | 4174 | 12 | 190 |
| `FY` | others |  | setting | setting | 4141 | 24 |  |
| `&s` | others | metatool s | setting | setting | 4110 | 12 | 172 |
| `&f` | others | metatool f | setting | setting | 3593 | 12 | 167 |
| `fI` | others | fretted instrument | setting | setting | 3593 | 72 to 84 (usually 72) | 149 |
| `ft` | others | fretboard style | setting | setting | 3593 | 156 | 151 |
| `96` | others | document option | setting | setting | 3483 | 12 | 110 |
| `97` | others | document option | setting | setting | 3341 | 12 to 24 (usually 12) | 111 |
| `KA` | others | key attributes | setting | setting | 2659 | 12 to 216 (usually 12) | 162 |
| `Op` | others | order of sharps | setting | setting | 2347 | 24 | 117 |
| `On` | others | order of flats | setting | setting | 2346 | 24 | 116 |
| `KM` | others | key map | setting | setting | 2345 | 96 | 161 |
| `Tn` | others | tonal centres, flat keys | setting | setting | 2345 | 24 | 154 |
| `Tp` | others | tonal centres, sharp keys | setting | setting | 2345 | 24 | 155 |
| `KS` | details | accidental characters of a key format | setting | setting | 2344 | 10 | 1046 |
| `Ap` | others | size of a sharp in the key | setting | setting | 2334 | 24 | 115 |
| `An` | others | size of a flat in the key | setting | setting | 2333 | 24 | 114 |
| `&r` | others | metatool r | setting | setting | 2191 | 12 | 170 |
| `fg` | others | fretboard group | setting | setting | 2172 | 60 to 420 (usually 120) |  |
| `HY` | details | shape-note heads | setting | setting | 2002 | 210 | 1063 |
| `&k` | others | metatool k | setting | setting | 1918 | 12 | 169 |
| `&c` | others | metatool c | setting | setting | 1656 | 12 to 24 (usually 12) | 166 |
| `GU` | others |  | setting | setting | 1632 | 12 to 24 (usually 12) | 156 |
| `HI` | details | shape-note heads | setting | setting | 1616 | 20 to 210 (usually 210) | 1062 |
| `CS` | others |  | setting | setting | 1516 | 12 | 158 |
| `98` | others | document option | setting | setting | 1243 | 48 | 112 |
| `55` | others | document option | setting | setting | 1179 | 60 | 69 |
| `57` | others | document option | setting | setting | 1179 | 12 | 71 |
| `hp` | others | Human Playback settings (guess) | setting | setting | 1179 | 36 | 158 |
| `GP` | others | document option | setting | setting | 750 | 12 |  |
| `TD` | others |  | setting | setting | 750 | 12 |  |
| `47` | others | document option | setting | setting | 747 | 12 | 61 |
| `&h` | others | metatool h | setting | setting | 388 | 12 | 171 |
| `&t` | others | metatool t | setting | setting | 367 | 12 | 173 |
| `VI` | others | VST instruments | setting | setting | 150 | 12 |  |
| `VP` | others | VST effect settings | setting | setting | 143 | 2280 |  |
| `Vi` | others | VST effect | setting | setting | 143 | 540 |  |
| `AB` | others | ossia, third record | layout | unknown | 108 | 12 |  |
| `PT` | others | text block number (3.5) | layout | unknown | 51 | 12 |  |
| `Fd` | others | graphic file | setting | setting | 34 | 12 |  |
| `EB` | others | (empty) | setting | setting | 25 | 12 |  |
| `89` | others | document option | setting | setting | 23 | 36 | 103 |
| `ZM` | others | (view setting) | setting | setting | 18 | 12 |  |
| `hex:00b8` | others | (2 numbers) | setting | setting | 18 | 12 |  |
| `hex:2020` | others | filler | setting | setting | 13 | 384 |  |
| `sB` | details | secondary beam break | layout | partly | 12 | 10 |  |
| `St` | details | (stem detail) | layout | unknown | 11 | 10 to 30 (usually 20) |  |
| `FA` | others | (empty) | unclear | unknown | 5 | 12 |  |
| `Rx` | others | (mark at a bar) | unclear | unknown | 5 | 12 |  |
| `XL` | others | (one number) | unclear | unknown | 2 | 12 |  |
| `Cn` | details | octave of the flats per clef | layout | partly | 1 | 20 |  |
| `Cp` | details | octave of the sharps per clef | layout | partly | 1 | 20 |  |
| `KS` | others | accidental characters (others) | setting | setting | 1 | 276 |  |
| `Me` | others | (mark at a bar) | unclear | unknown | 1 | 12 |  |
| `Pd` | others | (empty) | unclear | unknown | 1 | 12 |  |

<!-- tags:end -->

## 9. Status and open questions

<!-- status:begin -->

| kind | decoded | partly | unknown | setting | total |
|---|---|---|---|---|---|
| music | 19 | 42 | 0 | 1 | 62 |
| layout | 9 | 94 | 3 | 0 | 106 |
| setting | 0 | 3 | 0 | 114 | 117 |
| unclear | 0 | 0 | 5 | 0 | 5 |
| all | 28 | 139 | 8 | 115 | 290 |

**music, unknown** (pool o/d, files): none.

**music, partly** (pool o/d, files): `09` o (7397), `IS` o (7397), `MS` o (7397), `OC` o (7397), `PL` o (7397), `GF` d (7390), `FR` o (7384), `DT` o (7361), `IX` o (7323), `DO` o (7256), `XS` o (7247), `IV` o (7222), `MP` o (6650), `SY` o (5438), `DY` o (5298), `Mx` o (5218), `Sx` o (5218), `DC` o (4362), `De` o (3922), `dc` o (3773), `95` o (3593), `IM` d (3373), `BR` o (2438), `ES` o (1579), `TP` d (1512), `ED` d (1271), `LL` d (1203), `PD` o (1178), `Ch` d (758), `RU` o (654), `CP` o (505), `CH` d (401), `TU` o (389), `IO` o (283), `ME` d (277), `io` o (223), `AC` o (185), `CE` o (149), `FL` d (81), `ms` o (59), `TL` o (41), `Lx` d (40).

**layout, unknown** (pool o/d, files): `AB` o (108), `PT` o (51), `St` d (11).

**layout, partly** (pool o/d, files): `CL` d (7397), `01` o (7397), `02` o (7397), `03` o (7397), `04` o (7397), `14` o (7397), `15` o (7397), `16` o (7397), `17` o (7397), `23` o (7397), `24` o (7397), `27` o (7397), `39` o (7397), `58` o (7397), `59` o (7397), `62` o (7397), `64` o (7397), `66` o (7397), `67` o (7397), `69` o (7397), `72` o (7397), `FN` o (7397), `SD` o (7397), `sL` o (7397), `sb` o (7397), `LA` o (7395), `PS` o (7363), `SS` o (7363), `BC` o (7235), `RS` o (7224), `MN` o (7162), `#c` d (6649), `#s` d (6649), `#v` d (6649), `77` o (6647), `79` o (6647), `80` o (6647), `pT` o (6636), `TX` o (6629), `ns` o (6419), `NS` o (6415), `Iu` o (5881), `ls` o (5881), `FM` o (4310), `NG` d (3017), `NY` o (2620), `Ny` o (2620), `XI` o (2343), `GL` d (1756), `LP` d (1225), `XA` d (1179), `XB` d (1179), `do` d (1055), `MI` d (1004), `Cx` d (903), `HS` o (750), `Bc` d (747), `Bs` d (747), `Bv` d (747), `FS` o (717), `GS` o (635), `RI` o (487), `ST` d (415), `BL` d (324), `CN` d (318), `BH` d (307), `Ah` d (284), `SP` o (279), `EI` o (221), `LI` o (187), `fS` o (185), `LE` d (173), `MI` o (169), `PP` o (156), `Ts` d (117), `BI` o (110), `AH` o (108), `AM` o (108), `cn` d (58), `UE` d (43), `DE` d (37), `sB` d (12), `SU` d (7), `mg` d (6), `sg` o (6), `sl` d (5), `bH` d (4), `Te` d (3), `PM` o (3), `bL` d (2), `ts` d (2), `Cn` d (1), `Cp` d (1), `te` d (1).

<!-- status:end -->

### Open questions

- **Containers:** the checksum of compressed pools; the unnamed header bytes.
- **Entries:** entry flags 0x08000000 and 0x02000000, extended flag 0x0200, note flags
  0x00200000 and 0x00000080 have no meaning yet; six more rest on a correlation (5.2,
  5.3). Hidden layers that seem to play the ornaments were not followed up.
- **Entry details:** rare `St` (11 files); the exact words of `sl`, `bH`, `bL`, `ts`, `te`; most words
  of `Ts`; which byte of `sB` stands for which beam; the ends of `UE`, `DE`; `LE`; the second half of
  `Ch` and flag 0x80 and bits 12-15 of the chord root. NotePad does not export these.
- **Articulations:** flags 0x80 and 0x200 and play flag 0x01 of `IX`. The playback words
  are read from their values only.
- **Repeats:** jump action 0x30, bits 0x01, 0x04, 0x08, 0x80 and 0x2000 of the flag word
  (7.10), which position word of `ES` and `BR` is which, which staves show a text repeat.
- **3.x:** frames that no record names (7.2); holds words 2 and 4.
- **Expressions:** `DT` and `DO` from byte 12 on in 2004 and later; playback types 4, 7, 14;
  several flag bits of `DT`, `DO`, `DY`, `De`; list staff -3; the lists `IO`, `io`; words 1-3
  of `XS`; which expression uses a `PD` record.
- **Playback:** which of the two extra instruments of `PL` is for chords and which for
  expressions; `OC` bit 0x4000; the `CP` record 65535.
- **Staff spec:** bytes 36-71 of the long `IS`; the bits of words 4 and 8.
- **Smart shapes:** types 6 and 7; the flag words 1, 14, 29; curve words; the third block.
- **Shapes:** the instruction types of `sL`.
- **Document options:** those not named in section 8 are taken as program settings.
  The width of hairpins was not found. The order of the fonts in option 24 is only
  tested for music, text and verse. Option 77 is probably the format for parts.
- **Pages:** no mark in `SS` tells that a stored system no longer fits (7.8). `FM` word
  1, `SS` flags 0x0002 and 0x0004 and `PS` flags are not known.
- **Spacing:** the second positions in `BC` (minimum), `SM`, and the notes whose place
  does not follow `BC`.
- **Baselines:** `CL`, `XA`, `XB`, `GL` are named from their values only.
- **Staff names:** which of `ns` / `NS`, and of options 04, 66, 79 and 80, is which.
- **Staff flags:** `IS` visibility bits 0x1000 and 0x2000.
- **Placements on one staff:** `MI`, `Cx`, `ls` are not decoded.
- **Macintosh (big-endian) files:** none of the 7,397 files is one. Repeat, group and smart
  shape records are 16- and 32-bit words and are read in the file's byte order, but only
  generated data has shown it.

## 10. What the export carries

For every field of the records of kind "music" and every entry and note flag: does the
file's content reach the MusicXML? This is about content, not about agreement with NotePad.

**How it was tested.** The converter was run on a file, then again with the field's bytes
changed in memory (every record of that tag in the file which something uses; a flag word
bit by bit), and the two MusicXML files compared. Up to 8 files a field that hold a value
other than the usual one were tried. "exported" means a change showed; the few rows where no
change showed but the reading code and a hand test say it is read are also "exported" (`CD`,
`DF`, `DN`, `DS`, `FL`, option 19). A class (a) to (d) is a judgement where no change showed.

**files** counts the files of 7,395 that hold a value other than the usual one (for a flag:
the other state) in a record that is used: library records such as `DT`, `IX` or `IV` count
only where an assignment names them. Entry counts include entries no frame reaches.

<!-- export:begin -->

| class | rows |
|---|---|
| exported | 199 |
| exported in part | 23 |
| (a) no MusicXML form, or only a link between records | 28 |
| (b) meaning not known | 36 |
| (c) playback detail MuseScore ignores | 24 |
| (d) layout or look, goal 3 | 82 |
| (e) MISSING | 0 |

### Missing, by number of files

| record | field | files | carried | MusicXML element, or why not |
|---|---|---|---|---|

### All fields

| record | field | files | carried | MusicXML element, or why not |
|---|---|---|---|---|
| `09` (others) | finalBar (+10) | 1477 | yes | `bar-style` of the last measure |
| `19` (others) | abbreviateCommon (+4) | 1355 | yes | `time symbol="common"` |
| `19` (others) | abbreviateCut (+6) | 857 | yes | `time symbol="cut"` |
| `IS` (others) | botBarlineOffset (+0) | 889 | d | placement or look |
| `IS` (others) | baseyoff (+2) | 5 | d | placement or look |
| `IS` (others) | flags2 (+4), bits 0x100 (1521), 0x200 (1521), 0x400 (1521), 0x1000 (540), 0x2000 (3339), 0x4000 (3339) | 3339 | b | meaning not known |
| `IS` (others) | noteheadFont (+6) | 47 | d | which heads a font has |
| `IS` (others) | flag (+8), bits 0x2 (1), 0x100 (197), 0x200 (219), 0x400 (222), 0x800 (2398), 0x1000 (2188) | 2398 | b | staff flags |
| `IS` (others) | flag2 (+10), bits 0x1 (11), 0x100 (98), 0x4000 (6) | 98 | b | meaning not known |
| `IS` (others) | flag2 (+10), bit 0x1000 | 1 | yes | styles are read from `Sy` |
| `IS` (others) | flag2 (+10), bit 0x200 | 6 | a | tablature; 21 staves, none in the staff list, so nothing to export |
| `IS` (others) | flag2 (+10), bit 0x20 | 42 | d | own notehead font |
| `IS` (others) | flag2 (+10), bit 0x2000 | 127 | yes | percussion: `unpitched` |
| `IS` (others) | defaultClef (+12) | 4423 | yes | `clef` |
| `IS` (others) | clefAlt (+13) | 2049 | yes | `clef` |
| `IS` (others) | topLines (+14) | 894 | yes | `staff-lines` |
| `IS` (others) | botLines (+16) | 899 | yes | `staff-lines` |
| `IS` (others) | topBarlineOffset (+18) | 889 | d | placement or look |
| `IS` (others) | transposition (+20) | 3301 | yes | `transpose`, written pitch |
| `IS` (others) | visibility (+22), bit 0x1 | 845 | yes | `key`, pitch |
| `IS` (others) | visibility (+22), bits 0x1000 (568), 0x2000 (909) | 909 | b | no effect seen |
| `IS` (others) | visibility (+22), bit 0x4 | 33 | d | the staff is not drawn; one exported staff has it |
| `IS` (others) | visibility (+22), bit 0x8 | 795 | yes | `clef print-object="no"`; 25 files have it on an exported staff |
| `IS` (others) | visibility (+22), bit 0x40 | 759 | d | MusicXML has no hidden repeat; 10 files have it on an exported staff |
| `IS` (others) | visibility (+22), bit 0x80 | 18 | yes | `bar-style` none |
| `IS` (others) | visibility (+22), bit 0x10 | 44 | yes | no `time` |
| `IS` (others) | visibility (+22), bit 0x20 | 884 | yes | `key print-object="no"`; only 19 files have it on a staff that holds music and a key |
| `IS` (others) | visibility (+22), bit 0x100 | 2635 | yes | `part-name print-object="no"` |
| `IS` (others) | visibility (+22), bit 0x200 | 2179 | yes | no text repeats |
| `IS` (others) | visibility (+22), bit 0x400 | 4644 | d | no measure numbers |
| `IS` (others) | visibility (+22), bit 0x800 | 110 | yes | no score-wide marks |
| `IS` (others) | visibility (+22), bits 0x4000 (21), 0x8000 (24) | 24 | yes | the staff may have its own key / time (`FL`) |
| `IS` (others) | dwRest (+24) | 889 | d | rest position |
| `IS` (others) | otherRest (+26) | 0 | d | rest position |
| `IS` (others) | stemReversal (+28) | 0 | d | stem direction the reader chooses |
| `IS` (others) | fullName (+30) | 5516 | yes | `part-name` |
| `IS` (others) | abbrvName (+32) | 4753 | yes | `part-abbreviation` |
| `MS` (others) | width (+0) | 7115 | yes | `measure width` (layout) |
| `MS` (others) | key (+2) | 6542 | yes | `key` |
| `MS` (others) | beats (+4) | 3851 | yes | `time/beats` |
| `MS` (others) | divbeat (+6) | 2625 | yes | `time/beat-type` |
| `MS` (others) | auxflag (+8), bit 0x1 | 23 | d | spacing by time signature |
| `MS` (others) | auxflag (+8), bits 0x2 (2965), 0x4 (23), 0x8 (62), 0x20 (2), 0x40 (26), 0x80 (25), 0x100 (299), 0x400 (1130), 0x800 (112), 0x1000 (5262), 0x2000 (5254), 0x4000 (39), 0x8000 (938) | 5262 | b | meaning not known |
| `MS` (others) | auxflag (+8), bit 0x10 | 164 | yes | no new `time` printed |
| `MS` (others) | meflag (+10), bit 0x1 | 654 | yes | text repeat here (the `RU` record is read anyway) |
| `MS` (others) | meflag (+10), bit 0x2 | 1587 | yes | `ending` here |
| `MS` (others) | meflag (+10), bit 0x4 | 2396 | yes | backward `repeat` |
| `MS` (others) | meflag (+10), bit 0x8 | 2068 | yes | forward `repeat` |
| `MS` (others) | meflag (+10), bits 0x10 (4767), 0x20 (4587), 0x40 (5092), 0x80 (28) | 5092 | yes | `barline/bar-style` |
| `MS` (others) | meflag (+10), bits 0x100 (1378), 0x200 (77), 0x400 (5), 0x1000 (3), 0x2000 (6304), 0x4000 (5314), 0x8000 (9) | 6304 | b | meaning not known |
| `MS` (others) | dispBeats (+12) | 2137 | yes | printed `time` |
| `MS` (others) | dispDivbeat (+14) | 2029 | yes | printed `time` |
| `MS` (others) | dispFlags (+16), bits 0x2 (539), 0x4 (1119), 0x100 (5), 0x200 (5) | 1119 | yes | printed `time`: displayed, abbreviated, composite |
| `MS` (others) | dispFlags (+16), bits 0x10 (63), 0x20 (93), 0x40 (125), 0x80 (142), 0x800 (6) | 142 | b | meaning not known |
| `OC` (others) | channel (+0), bits 0x1 (5896), 0x2 (5653), 0x4 (5355), 0x8 (3423), 0x10 (35), 0x20 (3), 0x8000 (760) | 5896 | yes | `midi-channel`, where the program is |
| `OC` (others) | channel (+0), bit 0x4000 | 254 | b | meaning not known |
| `OC` (others) | program (+2) | 744 | yes | `midi-program` |
| `PL` (others) | layer1 (+0) | 5516 | yes | `midi-instrument`, `score-instrument` |
| `PL` (others) | layer2 (+2) | 5514 | yes | `midi-instrument`, `score-instrument` |
| `PL` (others) | layer3 (+4) | 5441 | yes | `midi-instrument`, `score-instrument` |
| `PL` (others) | layer4 (+6) | 5438 | yes | `midi-instrument`, `score-instrument` |
| `PL` (others) | other1 (+8) | 5437 | c | instrument of chords / expressions |
| `PL` (others) | other2 (+10) | 5429 | c | instrument of chords / expressions |
| `PL` (others) | play (+12), bits 0x1 (1178), 0x2 (273), 0x4 (1188), 0x8 (273), 0x10 (1199), 0x20 (271), 0x40 (1190), 0x80 (271), 0x1000 (1367), 0x2000 (270), 0x4000 (1197), 0x8000 (271) | 1367 | c | play, mute, solo |
| `PL` (others) | instrument (+0) | 657 | yes | `midi-instrument`, `score-instrument` |
| `PL` (others) | play (+6), bits 0x1 (111), 0x2 (20) | 111 | c | play, mute, solo |
| `oc` (others) | name (+0) | 7395 | yes | `instrument-name` |
| `GF` (details) | frame1 (+0) | 1425 | yes | the notes of layer 1 |
| `GF` (details) | clef (+0) | 3126 | yes | `clef` |
| `GF` (details) | clef (+2) | 702 | yes | `clef` |
| `GF` (details) | flags (+2), bits 0x1 (20), 0x10 (3), 0x20 (8), 0x40 (2) | 20 | b | meaning not known |
| `GF` (details) | flags (+2), bit 0x400 | 50 | yes | clef list `CE` |
| `GF` (details) | clefPercent (+4) | 10 | d | clef size |
| `GF` (details) | frame1 (+4) | 4786 | yes | the notes of layer 1 |
| `GF` (details) | frame1 (+6) | 1177 | yes | the notes of layer 1 |
| `GF` (details) | madeNumber (+6) | 734 | yes | finds the later layers (`LL`) |
| `GF` (details) | frame2 (+6) | 2151 | yes | layer 2 |
| `GF` (details) | frame2 (+8) | 515 | yes | layer 2 |
| `GF` (details) | flags (+8), bits 0x2 (11), 0x4 (11), 0x40 (3), 0x200 (734) | 734 | b | meaning not known |
| `GF` (details) | flags (+8), bit 0x400 | 11 | yes | clef list `CE` |
| `GF` (details) | frame3 (+8) | 201 | yes | layer 3 |
| `GF` (details) | frame3 (+10) | 21 | yes | layer 3 |
| `GF` (details) | frame4 (+10) | 155 | yes | layer 4 |
| `GF` (details) | frame4 (+12) | 16 | yes | layer 4 |
| `FR` (others) | startEntry (+0) | 7381 | yes | the notes of the measure |
| `FR` (others) | startTime (+0) | 1412 | b | a change does not reach the output; the two measures compared stand as NotePad has them |
| `FR` (others) | endEntry (+4) | 7382 | yes | the notes of the measure |
| `FR` (others) | startEntry (+12) | 1250 | yes | the notes of the measure |
| `FR` (others) | endEntry (+16) | 1748 | yes | the notes of the measure |
| `DT` (others) | fontNumber (+0) | 4464 | part | decides words / dynamic / sign; the font itself is layout |
| `DT` (others) | fontSize (+1) | 4492 | d | text size |
| `DT` (others) | text (+0) | 896 | yes | `words`, `dynamics`, `rehearsal` |
| `DT` (others) | style (+2) | 3612 | yes | `font-weight`, `font-style`, `underline` |
| `DT` (others) | value (+4) | 3882 | part | `sound` for the playback types of 7.9 |
| `DT` (others) | aux (+6) | 2873 | yes | `sound tempo` |
| `DT` (others) | playType (+10) | 3524 | part | `sound`; controller, pressure, wheel not written (c) |
| `DT` (others) | flags (+11), bits 0x1 (21), 0x2 (23), 0x4 (3), 0x10 (2259), 0x40 (2286), 0x80 (2283) | 2286 | b | meaning not known |
| `DT` (others) | flags (+11), bit 0x8 | 948 | yes | enclosure: `rehearsal` |
| `DT` (others) | flags (+11), bit 0x20 | 1738 | yes | playback by a shape |
| `DT` (others) | text (+12) | 4720 | yes | `words`, `dynamics`, `rehearsal` |
| `IX` (others) | charMain (+0) | 2766 | yes | `articulations`, `ornaments`, `technical`, `fermata` |
| `IX` (others) | fontMain (+2) | 691 | part | tells signs from words |
| `IX` (others) | flags (+10), bits 0x1 (687), 0x2 (1814), 0x2000 (21) | 1814 | yes | side of the sign |
| `IX` (others) | flags (+10), bits 0x8 (606), 0x10 (831) | 831 | d | centred, default height |
| `IX` (others) | flags (+10), bits 0x20 (44), 0x40 (293), 0x80 (33), 0x200 (475), 0x1000 (1774), 0x4000 (2276) | 2276 | b | meaning not known |
| `IX` (others) | charAlt (+12) | 2803 | yes | the same, sign below |
| `IX` (others) | fontAlt (+14) | 691 | part | tells signs from words |
| `IX` (others) | xMain (+16) | 546 | d | placement or look |
| `IX` (others) | yMain (+18) | 1906 | d | placement or look |
| `IX` (others) | yDefault (+20) | 2870 | d | placement or look |
| `IX` (others) | playFlags (+22), bit 0x1 | 1406 | b | meaning not known |
| `IX` (others) | playFlags (+22), bits 0x2 (251), 0x4 (260) | 260 | yes | the sign is a shape |
| `IX` (others) | playFlags (+22), bits 0x8 (463), 0x10 (11), 0x20 (1329), 0x40 (1866) | 1866 | c | what the other playback words mean |
| `IX` (others) | xAlt (+28) | 355 | d | placement or look |
| `IX` (others) | yAlt (+30) | 1316 | d | placement or look |
| `IX` (others) | shape (+32) | 235 | part | words, framed numbers, accordion registers, one music-font character, signs drawn with lines (spec 7.4.7) |
| `IX` (others) | shapeAlt (+34) | 241 | part | as shape |
| `IX` (others) | startTop (+36) | 18 | c | playback detail |
| `IX` (others) | startBottom (+38) | 262 | c | playback detail |
| `IX` (others) | durationTop (+40) | 1337 | c | playback detail |
| `IX` (others) | durationBottom (+42) | 806 | c | playback detail |
| `IX` (others) | velocityTop (+44) | 867 | c | playback detail |
| `IX` (others) | velocityBottom (+46) | 866 | c | playback detail |
| `DO` (others) | shape (+0) | 1264 | part | `wedge` where the drawing is a hairpin; other drawings are left out |
| `DO` (others) | value (+4) | 1264 | part | `sound` for the playback types of 7.9 |
| `DO` (others) | flags (+10), bits 0x1 (16), 0x2 (623), 0x20 (13), 0x40 (13), 0x80 (13), 0x2000 (434) | 623 | part | playback type and shape flag: `sound` |
| `DO` (others) | flags (+10), bits 0x100 (5), 0x400 (1), 0x1000 (3) | 5 | b | meaning not known |
| `XS` (others) | shape (+0) | 2029 | c | playback curve |
| `RT` (others) | text (+0) | 647 | yes | `words`, `segno`, `coda` |
| `IV` (others) | char (+0) | 956 | yes | `harmony/kind` |
| `IV` (others) | x (+2) | 517 | d | placement or look |
| `IV` (others) | y (+4) | 357 | d | placement or look |
| `IV` (others) | fontSize (+6) | 796 | d | text size |
| `IV` (others) | flags (+10), bits 0x40 (2), 0x80 (7) | 7 | b | meaning not known |
| `IV` (others) | flags (+10), bit 0x800 | 812 | yes | the character is a number |
| `IK` (others) | note (+0) | 1022 | yes | `harmony/kind` |
| `DF` (details) | playbackNote (+0) | 125 | yes | `midi-unpitched` |
| `DF` (details) | staffPosition (+2) | 125 | yes | `display-step`, `display-octave` |
| `DF` (details) | closedHead (+4) | 111 | yes | `notehead` |
| `DF` (details) | openHead (+6) | 111 | yes | `notehead` |
| `DL` (others) | name (+0) | 125 | a | name of a percussion map |
| `DN` (details) | name (+0) | 125 | yes | `instrument-name` |
| `MP` (others) | program (+0) | 6305 | yes | `midi-program` |
| `MP` (others) | program (+0) | 6305 | yes | `midi-program` |
| `MP` (others) | bank (+2) | 1 | yes | `midi-bank` |
| `SY` (others) | look (+4) | 14 | part | blank: `print-object="no"`; slashes and bar repeats are not written |
| `SY` (others) | botLines (+16) | 0 | d | staff lines of a style: placement or look |
| `SY` (others) | transposition (+20) | 3 | part | `transpose` where the style covers the staff |
| `SY` (others) | mask (+36) | 17 | part | look and transposition are read |
| `SY` (others) | name (+48) | 0 | a | a name of the library |
| `SY` (others) | mask (+72) | 1 | part | look and transposition are read |
| `SY` (others) | name (+84) | 0 | a | a name of the library |
| `DY` (others) | expression (+0) | 5256 | yes | `direction` |
| `DY` (others) | position (+2) | 5233 | yes | `direction/offset` |
| `DY` (others) | y (+4) | 5268 | d | placement or look |
| `DY` (others) | separate (+6) | 1505 | yes | `direction/offset` of one staff |
| `DY` (others) | staff (+10) | 3908 | yes | the parts that get the `direction` |
| `DY` (others) | flags (+11), bits 0x1 (169), 0x2 (236), 0x4 (1610) | 1610 | b | no effect on where it is shown |
| `DY` (others) | flags (+11), bit 0x8 | 1490 | yes | separate placements |
| `DY` (others) | flags (+11), bit 0x10 | 2896 | yes | staff or staff list |
| `DY` (others) | flags (+11), bit 0x20 | 1397 | yes | shape marking |
| `DY` (others) | flags (+11), bit 0x80 | 21 | yes | not shown, still plays |
| `Mx` (others) | shape (+0) | 5204 | a | link; the `Sx` records are read directly |
| `Sx` (others) | type (+0) | 2148 | yes | `slur`, `wedge`, `bracket`, `glissando`, `octave-shift` ... |
| `Sx` (others) | flags (+2), bits 0x1 (2240), 0x8 (4), 0x20 (6), 0x400 (831) | 2240 | b | meaning not known |
| `Sx` (others) | attach (+4) | 1703 | part | entry-bound or measure-bound shape |
| `Sx` (others) | startStaff (+6) | 4634 | yes | the staff of the line |
| `Sx` (others) | startMeasure (+8) | 5208 | yes | where it starts |
| `Sx` (others) | start (+10) | 5196 | yes | where it starts |
| `Sx` (others) | startX (+14) | 2146 | d | placement or look |
| `Sx` (others) | startY (+16) | 2731 | part | side of a line |
| `Sx` (others) | startConnect (+18) | 2738 | d | placement or look |
| `Sx` (others) | startCurve (+20) | 2083 | d | curve shape |
| `Sx` (others) | endStaff (+36) | 4633 | a | a line is written on its start staff |
| `Sx` (others) | endMeasure (+38) | 5182 | yes | where it ends |
| `Sx` (others) | end (+40) | 5212 | yes | where it ends |
| `Sx` (others) | endX (+44) | 2115 | d | placement or look |
| `Sx` (others) | endY (+46) | 2831 | d | placement or look |
| `Sx` (others) | endConnect (+48) | 2844 | d | placement or look |
| `Sx` (others) | endCurve (+50) | 2088 | d | curve shape |
| `Ex` (details) | shape (+0) | 5037 | yes | `slur` |
| `DC` (others) | staff (+0) | 2442 | yes | which parts show a `direction` |
| `Dc` (others) | name (+0) | 2359 | a | name of a staff list |
| `De` (others) | x (+0) | 4 | d | placement or look |
| `De` (others) | y (+2) | 65 | d | placement or look |
| `De` (others) | width (+4) | 118 | d | placement or look |
| `De` (others) | height (+6) | 148 | d | placement or look |
| `De` (others) | lineWidth (+8) | 313 | part | 0 = no frame |
| `De` (others) | flags (+10), bits 0x1 (88), 0x2 (87), 0x4000 (49) | 88 | yes | `enclosure` shape |
| `De` (others) | flags (+10), bits 0x100 (1), 0x800 (23), 0x1000 (50), 0x8000 (60) | 60 | b | meaning not known |
| `dc` (others) | staff (+0) | 2513 | yes | which parts show a `direction` |
| `95` (others) | adjust (+0) | 3591 | yes | `clef/line` |
| `95` (others) | clefChar (+2) | 3591 | yes | `clef/sign`, `clef-octave-change` |
| `95` (others) | clefYDisp (+4) | 3591 | d | placement or look |
| `95` (others) | shapeID (+8) | 1241 | yes | `clef/sign` |
| `IM` (details) | definition (+0) | 2962 | yes | the sign of `IX` |
| `IM` (details) | x (+2) | 3294 | d | placement or look |
| `IM` (details) | xLength (+4) | 66 | d | length of a wavy sign |
| `IM` (details) | y (+6) | 3163 | part | the side of the sign; else placement |
| `IM` (details) | yLength (+8) | 288 | d | length of an arpeggio |
| `BR` (others) | oldCount (+0) | 1196 | b | leftover counter |
| `BR` (others) | totalPasses (+2) | 667 | yes | `repeat times` |
| `BR` (others) | target (+4) | 1425 | a | a backward `repeat` names no target |
| `BR` (others) | x1 (+6) | 655 | d | placement or look |
| `BR` (others) | y1 (+8) | 637 | d | placement or look |
| `BR` (others) | flags (+10), bits 0x1 (124), 0x4 (23), 0x10 (70), 0x40 (523), 0x80 (366), 0x100 (157), 0x400 (242), 0x800 (820), 0x1000 (112) | 820 | b | jump action and trigger of a backward repeat: no element |
| `BR` (others) | x2 (+18) | 773 | d | placement or look |
| `BR` (others) | y2 (+20) | 906 | d | placement or look |
| `EE` (others) | pass (+0) | 317 | yes | `ending number` |
| `ve` (details) | number (+0) | 1654 | yes | `lyric` |
| `ve` (details) | syllable (+2) | 1788 | yes | `lyric/text` |
| `ve` (details) | x (+4) | 699 | d | placement or look |
| `ve` (details) | y (+6) | 351 | d | placement or look |
| `ve` (details) | wext (+8) | 152 | yes | `lyric/extend` |
| `ES` (others) | staffList (+0) | 939 | part | staves that show the ending |
| `ES` (others) | target (+2) | 753 | yes | `ending` stop or discontinue |
| `ES` (others) | x1 (+4) | 1120 | d | placement or look |
| `ES` (others) | x2 (+6) | 948 | d | placement or look |
| `ES` (others) | hookY (+8) | 984 | d | placement or look |
| `ES` (others) | flags (+10), bits 0x1 (125), 0x8 (112), 0x1000 (510), 0x2000 (404) | 510 | b | meaning not known |
| `ES` (others) | flags (+10), bits 0x10 (178), 0x20 (32), 0x40 (152), 0x400 (494), 0x800 (2) | 494 | part | jump action and trigger: form of the `ending` |
| `ES` (others) | rightHookY (+14) | 1010 | yes | `ending type` |
| `ES` (others) | p2 (+16) | 1188 | d | placement or look |
| `ES` (others) | rightEnd (+18) | 1147 | yes | `ending type` |
| `ES` (others) | y (+20) | 1159 | d | placement or look |
| `ET` (others) | text (+0) | 1565 | yes | `ending` text |
| `TP` (details) | symbolicNum (+0) | 96 | yes | `time-modification` |
| `TP` (details) | symbolicDur (+2) | 297 | yes | `time-modification` |
| `TP` (details) | refNum (+4) | 122 | yes | `time-modification` |
| `TP` (details) | refDur (+6) | 319 | yes | `time-modification` |
| `TP` (details) | lastEntry (+8) | 1482 | yes | end of the tuplet |
| `TP` (details) | numberX (+10) | 313 | d | placement or look |
| `TP` (details) | numberY (+12) | 902 | d | placement or look |
| `TP` (details) | bracketX (+14) | 79 | d | placement or look |
| `TP` (details) | bracketY (+16) | 744 | d | placement or look |
| `TP` (details) | flags (+18), bits 0x1 (18), 0x1000 (37), 0x2000 (105), 0x8000 (611) | 611 | yes | `tuplet` bracket, number |
| `TP` (details) | flags (+18), bits 0x10 (74), 0x80 (131), 0x100 (44), 0x200 (13), 0x400 (53), 0x800 (7), 0x4000 (42) | 131 | b | look of the tuplet |
| `TP` (details) | hookLeft (+20) | 666 | d | placement or look |
| `TP` (details) | hookRight (+24) | 666 | d | placement or look |
| `ED` (details) | expression (+0) | 1252 | yes | `direction` at the note |
| `ED` (details) | x (+2) | 1262 | d | placement or look |
| `ED` (details) | y (+4) | 1209 | d | placement or look |
| `ED` (details) | flags (+8), bits 0x10 (16), 0x20 (14), 0x40 (14), 0x80 (14), 0x100 (77), 0x800 (7) | 77 | b | meaning not known |
| `ED` (details) | flags (+8), bit 0x8000 | 90 | yes | text or shape marking |
| `LL` (details) | frame (+0) | 1160 | yes | layers 2 to 4 of 3.x |
| `LL` (details) | madeNumber (+6) | 1203 | a | link |
| `LL` (details) | flag (+8), bits 0x2 (9), 0x4 (9), 0x40 (23), 0x200 (1203), 0x400 (1) | 1203 | b | meaning not known |
| `PD` (others) | midi (+0) | 42 | c | MIDI dump |
| `DS` (others) | map (+0) | 125 | yes | `unpitched`, `score-instrument` |
| `DS` (others) | inputs (+2) | 31 | yes | `unpitched`, `score-instrument` |
| `Ch` (details) | root (+0), bits 0x1 (740), 0x2 (716), 0x4 (745), 0x8 (1), 0x100 (121), 0x200 (45), 0x400 (45), 0x800 (45) | 745 | yes | `root`, `bass` step and alter |
| `Ch` (details) | root (+0), bit 0x20 | 95 | c | played |
| `Ch` (details) | root (+0), bit 0x40 | 13 | yes | shown |
| `Ch` (details) | root (+0), bit 0x80 | 100 | d | no effect seen |
| `Ch` (details) | root (+0), bits 0x1000 (2), 0x2000 (405), 0x4000 (29), 0x8000 (72) | 405 | yes | `kind text`, `root-step text`, `kind` |
| `Ch` (details) | bass (+2), bits 0x1 (90), 0x2 (104), 0x4 (130), 0x100 (139), 0x200 (131), 0x400 (131), 0x800 (131) | 139 | yes | `root`, `bass` step and alter |
| `Ch` (details) | bass (+2), bit 0x20 | 43 | c | played |
| `Ch` (details) | bass (+2), bit 0x40 | 119 | yes | shown |
| `Ch` (details) | bass (+2), bit 0x80 | 27 | yes | `bass arrangement` |
| `Ch` (details) | bass (+2), bits 0x4000 (1), 0x8000 (6) | 6 | yes | `bass-step text`, `bass arrangement` |
| `Ch` (details) | suffix (+4) | 662 | yes | `harmony/kind` |
| `Ch` (details) | x (+6) | 458 | d | placement or look |
| `Ch` (details) | y (+8) | 155 | d | placement or look |
| `IN` (others) | name (+0) | 698 | yes | `part-name` |
| `RU` (others) | x (+0) | 145 | d | placement or look |
| `RU` (others) | pass (+2) | 260 | yes | `sound` of the jump |
| `RU` (others) | target (+4) | 282 | yes | `sound` of the jump |
| `RU` (others) | repeatNumber (+6) | 578 | yes | `direction` |
| `RU` (others) | y (+8) | 47 | d | placement or look |
| `RU` (others) | flags (+10), bits 0x1 (323), 0x4 (10), 0x80 (39), 0x100 (4), 0x1000 (117), 0x2000 (128), 0x4000 (31) | 323 | b | meaning not known |
| `RU` (others) | flags (+10), bits 0x8 (16), 0x10 (45), 0x20 (5), 0x40 (133), 0x200 (66), 0x400 (297), 0x800 (142) | 297 | yes | jump action and trigger: `sound`, `words` |
| `in` (others) | name (+0) | 524 | yes | `part-abbreviation` |
| `CP` (others) | volume (+0) | 226 | yes | `midi-instrument/volume` |
| `CP` (others) | pan (+4) | 374 | yes | `midi-instrument/pan` |
| `CH` (details) | root (+0), bits 0x1 (393), 0x2 (382), 0x4 (396), 0x8 (2), 0x10 (1), 0x100 (56), 0x200 (14), 0x400 (14), 0x800 (14) | 396 | yes | `root`, `bass` step and alter |
| `CH` (details) | root (+0), bit 0x20 | 26 | c | played |
| `CH` (details) | root (+0), bit 0x40 | 7 | yes | shown |
| `CH` (details) | root (+0), bit 0x80 | 24 | d | no effect seen |
| `CH` (details) | root (+0), bits 0x1000 (7), 0x2000 (118), 0x4000 (7), 0x8000 (21) | 118 | yes | `kind text`, `root-step text`, `kind` |
| `CH` (details) | bass (+2), bits 0x1 (32), 0x2 (38), 0x4 (54), 0x100 (19), 0x200 (16), 0x400 (16), 0x800 (16) | 54 | yes | `root`, `bass` step and alter |
| `CH` (details) | bass (+2), bit 0x20 | 17 | c | played |
| `CH` (details) | bass (+2), bit 0x40 | 75 | yes | shown |
| `CH` (details) | bass (+2), bit 0x80 | 61 | yes | `bass arrangement` |
| `CH` (details) | bass (+2), bits 0x1000 (1), 0x2000 (1), 0x4000 (1), 0x8000 (1) | 1 | yes | `bass-step text`, `bass arrangement` |
| `CH` (details) | suffix (+4) | 377 | yes | `harmony/kind` |
| `CH` (details) | x (+6) | 160 | d | placement or look |
| `CH` (details) | y (+8) | 144 | d | placement or look |
| `TU` (others) | count (+0) | 387 | yes | composite `time` |
| `ch` (details) | number (+0) | 123 | yes | `lyric` |
| `ch` (details) | syllable (+2) | 312 | yes | `lyric/text` |
| `ch` (details) | x (+4) | 60 | d | placement or look |
| `ch` (details) | y (+6) | 31 | d | placement or look |
| `ch` (details) | wext (+8) | 59 | yes | `lyric/extend` |
| `ac` (details) | noteId (+0) | 161 | yes | which note |
| `ac` (details) | startDelta (+2) | 129 | c | performance data |
| `ac` (details) | endDelta (+4) | 256 | c | performance data |
| `ac` (details) | keyDelta (+6) | 101 | c | performance data |
| `ac` (details) | velocity (+8) | 264 | yes | `note dynamics`, `cue` |
| `IO` (others) | staff (+0) | 1 | b | which marking uses the list |
| `ME` (details) | position (+0) | 186 | c | continuous MIDI data |
| `ME` (details) | status (+4) | 172 | part | program change inside the piece: `sound/midi-instrument`; the rest is playback MuseScore ignores |
| `ME` (details) | controller (+6) | 191 | c | continuous MIDI data |
| `ME` (details) | value (+8) | 203 | c | continuous MIDI data |
| `io` (others) | staff (+0) | 9 | b | which marking uses the list |
| `AC` (others) | position (+0) | 36 | yes | `direction/offset` |
| `AC` (others) | ratio (+4) | 142 | yes | `sound tempo`, hidden `metronome` |
| `AC` (others) | unit (+8) | 0 | yes | `sound tempo` (one value in all files) |
| `AC` (others) | flags (+10), bit 0x1 | 95 | yes | relative or absolute tempo |
| `AC` (others) | flags (+10), bit 0x8000 | 8 | b | meaning not known |
| `CE` (others) | clef (+0) | 149 | yes | mid-measure `clef` |
| `CE` (others) | position (+2) | 149 | yes | place of the mid-measure `clef` |
| `CE` (others) | yOffset (+4) | 23 | d | placement or look |
| `CE` (others) | percent (+6) | 0 | d | clef size |
| `FL` (details) | key (+0) | 50 | yes | `key` of one staff |
| `FL` (details) | beats (+2) | 41 | yes | `time` of one staff |
| `FL` (details) | beatLength (+4) | 41 | yes | `time` of one staff |
| `FL` (details) | flags (+8), bits 0x400 (40), 0x800 (21) | 40 | yes | own time / own key of a staff |
| `se` (details) | number (+0) | 51 | yes | `lyric` |
| `se` (details) | syllable (+2) | 74 | yes | `lyric/text` |
| `se` (details) | x (+4) | 17 | d | placement or look |
| `se` (details) | y (+6) | 9 | d | placement or look |
| `se` (details) | wext (+8) | 15 | yes | `lyric/extend` |
| `ms` (others) | dispBeats (+4) | 16 | yes | printed `time` |
| `ms` (others) | dispDivbeat (+6) | 14 | yes | printed `time` |
| `ms` (others) | flags (+8), bit 0x2 | 16 | yes | `time symbol` |
| `CD` (details) | noteId (+0) | 16 | yes | `note/staff` (grand staff) |
| `CD` (details) | staff (+2) | 39 | yes | `note/staff` (grand staff) |
| `TL` (others) | unit (+0) | 26 | yes | composite `time` |
| `TL` (others) | one (+2) | 0 | b | always 1 |
| `Lx` (details) | shape (+0) | 38 | a | link; the `Sx` record is what is read |
| `Sy` (others) | style (+0) | 17 | part | blank notation: `print-object="no"`; the transposition of a whole staff: `transpose` |
| `Sy` (others) | startMeasure (+12) | 17 | yes | where the style begins |
| `Sy` (others) | startTime (+14) | 0 | a | a bar covered in part is left as it is |
| `Sy` (others) | endMeasure (+18) | 17 | yes | where the style ends |
| `Sy` (others) | endTime (+20) | 0 | a | a bar covered in part is left as it is |
| entry | duration | 7352 | yes | `duration`, `type`, `dot` |
| entry | manual position (+16) | 4117 | d | placement or look |
| entry flag | SETBIT | 0 | a | slot is valid |
| entry flag | NOTEBIT | 6665 | yes | note or `rest` |
| entry flag | CNTLRBIT | 111 | yes | second `voice` starts |
| entry flag | CNTLBIT | 111 | yes | `voice` |
| entry flag | 0x08000000 | 11 | b | 32 hidden notes in 2 compared files take no space |
| entry flag | CHORDBIT | 1252 | a | link to `CH` |
| entry flag | 0x02000000 | 25 | b | 34 of 59 are notes with an ornament sign that do not play |
| entry flag | FLOATREST | 6621 | yes | rest without a place |
| entry flag | GRACENOTE | 371 | yes | `grace` |
| entry flag | NOTEDTAIL | 872 | a | link to note details |
| entry flag | IMRKDTAIL | 3460 | a | link to `IM` |
| entry flag | TEXTDTAIL | 1823 | a | link to lyrics |
| entry flag | TUPLSTART | 1512 | a | link to `TP` |
| entry flag | PRFMDATA | 303 | c | link to `ac` |
| entry flag | IGNOREBIT | 1172 | yes | `print-object="no"` |
| entry flag | BMEXTDTAIL | 55 | d | beam extension |
| entry flag | FLIPTIE | 1576 | yes | `tied orientation` |
| entry flag | SPECIALALTS | 601 | d | shape of ties and dots (`Ts`, `Te`, `do`) |
| entry flag | BEATBIT | 6979 | yes | `beam` |
| entry flag | SECBEAMBIT | 13 | yes | all secondary `beam`s restart (`sB`) |
| entry flag | FREEZSTEM | 2017 | yes | `stem` |
| entry flag | STEMDTAIL | 674 | d | link to stem and beam records |
| entry flag | CROSUPBIT | 54 | a | link to `CD` |
| entry flag | REVUPSTEMBIT | 38 | d | reverses a stem the reader chooses |
| entry flag | REVDWSTEMBIT | 46 | d | reverses a stem the reader chooses |
| entry flag | DBLSTEMBIT | 56 | yes | `stem` double |
| entry flag | SPLITBIT | 119 | yes | `stem`: `double` on a single note |
| entry flag | UPSTEMBIT | 7127 | part | `stem` where frozen or a tie side is fixed; else the reader chooses |
| extended entry flag | 0x0001 | 1271 | a | link to `ED` |
| extended entry flag | 0x0004 | 623 | a | recompute accidentals: no effect seen |
| extended entry flag | 0x0008 | 1080 | a | tuplet member, repeats `TP` |
| extended entry flag | 0x0010 | 1508 | b | rest that fills the measure (inferred) |
| extended entry flag | 0x0020 | 4844 | a | link to `Ex` |
| extended entry flag | 0x0040 | 2 | a | no ledger lines: no element |
| extended entry flag | 0x0080 | 2363 | a | order of the notes |
| extended entry flag | 0x0100 | 54 | yes | `grace slash` |
| extended entry flag | 0x0200 | 50 | b | meaning not known |
| extended entry flag | 0x0400 | 699 | yes | `cue` |
| extended entry flag | 0x0800 | 110 | d | takes no space (`print-spacing`) |
| extended entry flag | 0x1000 | 780 | a | beaming by hand; `BEATBIT` says the result |
| note | tone steps | 7376 | yes | `pitch/step`, `octave` |
| note | alteration | 6163 | yes | `pitch/alter`, `accidental` |
| note flag | TSBIT | 3038 | yes | `tie`, `tied` |
| note flag | TEBIT | 3004 | yes | `tie`, `tied` |
| note flag | CROSSBIT | 53 | yes | `note/staff` (with `CD`) |
| note flag | UPSECBIT | 1848 | d | side of a second |
| note flag | DWSECBIT | 1848 | d | side of a second |
| note flag | UPSPBIT | 60 | yes | `stem` up of a note of a split chord |
| note flag | ACCIBIT | 6154 | yes | `accidental` |
| note flag | PARENACCI | 407 | yes | `accidental parentheses` |
| note flag | 0x00400000 | 12 | yes | `cue` |
| note flag | 0x00200000 | 99 | b | all on hidden entries |
| note flag | note ID (0x001F0000) | 3873 | a | link to note details |
| note flag | 0x00000080 | 11 | b | with 0x00400000 and an ornament sign |
| note flag | FREEZEACCI | 276 | a | `ACCIBIT` then holds as it is |

<!-- export:end -->

