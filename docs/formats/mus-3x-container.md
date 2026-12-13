# The Finale 3.x `.mus` container

**Status:** container decoded; verified on **one** file (Finale 3.5, Windows, banner
`Finale(R) 3.5 Copyright (c) 1995 Coda Music Technology`). Nothing here has a second
sample or a `.musx` oracle, so treat each fact as "true of that file" until another
agrees. Byte order for Mac files is assumed big-endian by analogy with the DCL era.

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

Recorded as found; see `ARCHITECTURE.md` once decoded.

- `GF` (frame hold) is **one 10-byte incidence** here. In the sample, staff 1 measure *m*
  holds `(m, 0, 0, 0, 0)`; staff 2 measure 1 holds `(0, 3, 0, 0, 0)`. Frame numbers start at
  +0, not at +4 (3-incidence `IS`) or +6 as `_rows_frame_base` assumes.
- `FR(3)` spans entries 7..69 although `FR(4)` starts at 11: spans overlap.
- `IS` is 3 incidences per staff, as in a 2001 file; its third incidence `-772 -772 -4 0 0 0`
  matches the ETF spec's worked example exactly.

## Sources

`docs/eeppd.txt`, `docs/etfspec.pdf` (ETF spec v98c.0), this repo's `mus-dcl-container.md`.
