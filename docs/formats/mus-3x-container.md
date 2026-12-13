# The Finale 3.x `.mus` container

**Status:** container decoded; verified on **one** file (Finale 3.5, Windows, banner
`Finale(R) 3.5 Copyright (c) 1995 Coda Music Technology`). Nothing here has a second
sample or a `.musx` oracle, so treat each fact as "true of that file" until another
agrees. Byte order for Mac files is assumed big-endian by analogy with the DCL era.

## Samples seen

1. Finale 3.5, Windows (little-endian): a hymn, 17 measures, one melody staff with lyrics. All
   findings below come from it.
2. Finale 3.7, Mac (**big-endian**), from the PRONOM research samples: the same container (kinds
   1-4, 6-byte headers, tiling the file), pools of 40,224 / 13,472 / 0 / 113 bytes. It is an empty
   template -- one measure, no entries, no frame holds -- so it confirms the container and byte
   order only; the reader refuses it as carrying no music.

## Header

Same as every `.mus`: `ENIGMA BINARY FILE` at 0x00, banner at 0x20, provenance stamps
at 0x66-0x9D. The banner names the **release**, not a year: `Finale(R) 3.5 ...`
(`version.mus.parse` exposes it as `MusDetail.release`; `year` is `None`). The platform
tag at 0x74/0x9A reads `WIN`.

## Pool records

From 0x200 to the last byte, no gaps:

| offset | size | field |
| --- | --- | --- |
| 0 | 2 | `kind` 1 others, 2 details, 3 entries, 4 text |
| 2 | 4 | `length` — the whole record, **this header included** |
| 6 | `length - 6` | the pool, **uncompressed** |

This is the 2001-2005 DCL container (`mus-dcl-container.md`) without the checksum and
without the DCL stream: the header is 6 bytes rather than 10, so a pool starts at
`0x206`. The kinds are 1-4 rather than 15-18. `enigma.mus_payload._raw_pools` reports
them under the DCL ids so every downstream reader sees one labelling.

Evidence (the sample): records tile 0x200..EOF exactly (60,181 bytes), kinds 1,2,3,4 in
order, little-endian (kind 1 reads as 256 the other way round).

| kind | bytes | shape |
| --- | --- | --- |
| 1 others | 36,864 | 2,304 rows × 16 |
| 2 details | 19,232 | 1,202 rows × 16 |
| 3 entries | 2,698 | 71 entries, 38-byte slots (`mus_entries`, unchanged) |
| 4 text | 851 | ETF caret markup: `^text^lyrics^verse(1)1. Weiß ...` (cp1252) |

## Rows

Identical to the DCL era (`enigma.mus_rows`): `others` = `[u16 cmper][2-char tag][12 bytes]`,
`details` = `[u16 cmper1][u16 cmper2][2-char tag][10 bytes]`; on a little-endian file the tag
characters are stored reversed. Both are ETF's "6 twobytes" / "5 twobytes" per incidence.

## What differs from the DCL era in the rows

All of it observed on the one sample; each point says what evidence it rests on.

- **`GF` (frame hold) is one 10-byte incidence: `[frame1, clefID, 0, 0, 0]`.** Staff 1,
  measure *m* holds `(m, 0, 0, 0, 0)` for all 17 measures; staff 2 holds one record,
  `(0, 3, 0, 0, 0)` -- no frame, clef 3, the bass clef its `IS` already names as default.
  So frame numbers start at +0, not at +4 (3-incidence `IS`) or +6 as `_rows_frame_base`
  assumes. **Unknown: where a second layer's frame would go** -- the sample has one layer.
  The reader takes `frame1` only.
- **The entry chain is one list with later edits spliced in.** The sample has entries 1-68 in
  order plus 69, 70, 71 inserted at `10->69->11`, `7->70->8`, `13->71->14`. So `FR(3)` is
  "entries 7..69" and is *not* an overlap with `FR(4)` (11..): walking `next` from 7 gives
  `7,70,8,9,10,69`, six entries, one 6/8 measure. Frames must be read by walking the chain,
  never as a numeric range -- which is what `_live_entries` and `locate_entries` do.
- **No clef table.** No options record holds a Maestro clef character (38/63/66). Clef indices
  are fixed: 0 treble, 3 bass (`_3X_CLEFS`). Others are left undefined.
- **Lyrics** are ETF entry details, one incidence per assignment: `ve` verse, `ch` chorus,
  `se` section, keyed `(0, entnum)`, payload `[verse, syllable, 0, 0, wext]`. The text pool
  holds `^verse(n)...` / `^chorus(n)...` sections with **no `^end`** (Finale 97 added it), so a
  section runs to the next `^verse|^chorus|^section|^block|^end` or the end of the pool.
  Evidence: every assignment indexes a syllable of its own verse and the syllables land on
  consecutive entries in playing order, giving the sample's full hymn text (4 verses and a
  chorus). Syllable 1 of each verse is the verse number (`1.`), and the file itself assigns
  it to the pickup note -- that is the file, not a decoding error.
- Text is **cp1252** here (`ß`, `ü`, NBSP after the verse number); the platform stamp reads `WIN`.
- `IS` is 3 incidences per staff, as in a 2001 file; its third incidence `-772 -772 -4 0 0 0`
  matches the ETF spec's worked example exactly, and `defaultClef` (+12) reads 0 and 3.
- `MS` key word 509 = `0x01FD`: bank 1 (minor), -3 accidentals = C minor. `beats 2 x divbeat
  1536` = 6/8. A leading `FR` incidence carries `startTime` 2560: an eighth-note pickup.
- Not translated: staff and group names (no `TX` blocks in the sample), chorus numbering
  distinct from verses, articulations, expressions, shapes (`sL`/`sb`/`SD`), repeats.

## Sources

`docs/eeppd.txt`, `docs/etfspec.pdf` (ETF spec v98c.0), this repo's `mus-dcl-container.md`.
