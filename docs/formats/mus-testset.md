# Generated `.mus` test files

`scripts/mus_testset` writes small Finale files of the twelve releases from 3.5 to 2006 and knows what
each of them says in music. They replace a run over a large collection while a change is being made: 700
files are written, converted and compared in a few seconds, and a line of the result names the case, the
releases and the fact that is wrong. Nothing in them comes from a real score, and they are never committed.

## Commands

Run with `PYTHONPATH=scripts` (and `src`, or a converter bundle in its place).

| command | what it does |
|---|---|
| `python -m mus_testset list` | the cases and the releases each exists for |
| `python -m mus_testset check [CASE ...]` | writes, converts and prints what is not as the case says |
| `python -m mus_testset build DIR [CASE ...]` | writes the files and, beside each, the expected facts (`.json`) |
| `python -m mus_testset check-notepad DIR` | the same comparison for Finale NotePad's exports of a build |
| `python -m mus_testset catalogue docs/formats/mus-features.json [LIST]` | brings the cases of each feature up to date; with a list of real files (one path a line) also the counts |

`make check` runs `check` as `tests/test_mus_testset.py`.

## Parts

| file | holds |
|---|---|
| `container.py` | header, pools, compression |
| `piece.py` | the records of a piece in the layout of a release; reads nothing from the converter, on purpose |
| `sheet.py` | puts something into a piece and says in musical words what was put in |
| `cases.py` | the cases, one theme each |
| `observe.py` | any MusicXML as sorted facts (`m2.s1@1 staccato`: measure 2, staff 1, beat 1 from 0) |
| `check.py` | the comparison, and the lists of known differences with their reasons |
| `features.py` | tests that say which of 218 features a file has |
| `catalogue.py` | writes `mus-features.json` |

## Adding a case

1. Write a function in `cases.py` with `@case(...)`. Its name is the case; `since` and `until` limit the
   releases by number (3.5 is 1, 2006 is 12).
2. Put the feature in with a method of `Sheet`, or with raw words through `s.piece.other` and
   `s.piece.detail`. State what it means with `s.expect(kind, ...)`.
3. Run `check CASE`. A difference is a fault of the converter or of the case. Export the build with NotePad
   to see which: it has opened every file so far.
4. If a difference is right as it is, add it to `KNOWN` or `KNOWN_NOTEPAD` with the reason. An entry that no
   longer happens is reported as well.

Use the values Finale itself writes, also in words that look unimportant. NotePad drops the text, line or
place of a mark without them; spec 7.11 lists those found. Also found with the generated files:

| NotePad does not ... | without |
|---|---|
| read all notes of two layers | a linked list of entries for each layer of a staff (previous and next) |
| write changed noteheads | option 06 (words 1 to 3: black, half, whole notehead) and music-font slots in option 24 |
| read composite counts (`TU`) | `MS` offset 8 bit 0x80; bit 0x40 takes the units from `TL` |
| show 3.5 page text | a positive `y` in `HS` |
| read a pickup once | 0x0800 in word 5 of a two-row `FR` record |

## What is covered

`mus-features.json` lists the 218 features: meaning, cause in the bytes, how many of 7,397 real files have
it, in which releases, and the cases that contain it (`most`: ten or more). Without a case are only
features no real file has (big-endian, other key modes, clefs 8 to 11), staff styles (`style.any`) and
files without any note (`file.no-notes`: the converter refuses blank scores on purpose).

A case says what the music is. Where a switch or a record only changes the look (locked systems, a
smaller staff, margins of odd pages) it only shows that the music does not change.

Not covered: big-endian (Macintosh) files. The writer can make them (`order="big"`), but there is no real
file of these releases to compare with, so a test would only repeat what the reader assumes.
