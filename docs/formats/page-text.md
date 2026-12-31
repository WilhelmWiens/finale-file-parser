> The current reference for the `.mus` format is [`mus-spec.md`](mus-spec.md); this file holds background and evidence.

# Page text blocks, and how NotePad 2012 exports them

What a `.mus` stores for the text laid on a page (titles, credits, running heads, page numbers,
verses set between the systems), and what Finale NotePad 2012's MusicXML export does with it.
Evidence: the NotePad exports of 7,395 files (`Example2/notepad_all`), read by round 9.

## Where the blocks are

- **2000-2006 files**: list `pT` (one row per page number; row 0 holds the blocks set on every page
  from a first page on). A block is 24 bytes: `TX` number (word), x (word, signed EVPU), y (word,
  signed), first page, last page (0 or 0xFFFF = the end), flags (word), 12 bytes not used. Flags:
  bits 0-1 odd/even pages only, bits 2-5 left `0x00` / right `0x14` / centre `0x28`, `0x100` set from
  the bottom margin. The `TX` row's first word is the `^block(N)` that holds the words.
- **3.x / Finale 97 files**: `HS` (slots of 12 bytes) with the words in `HT` (48 bytes each).
  See `mus-3x-container.md`.
- The text of a block carries `^font(name,N)`: **N's low byte is the Windows character set**
  (0xCC = 204, Russian). 661 of 7,397 files have such a font; of those, 8 files' page text was left
  as Latin-1 mojibake before round 9 (`Ïñ. 134` for `Пс. 134`).

## What NotePad writes

- A credit of a block with the page insert carries `<credit-type>page number</credit-type>`; the block
  is written once per page it is set on, with that page's number.
- A block on page 1 above the first system, or below the last, is a `<credit>`.
- A block *between* page 1's first system and the foot of its last one is **not** a credit: NotePad
  writes its words as a `<direction><words>` of the measure under it (file 42: sixteen verse
  lines of a hymn set between the systems are words of measures 2, 6, 7 and 10; the five lines under
  the last system and the title are credits). Long and short blocks alike (see DECISIONS
  "page text between the systems").
- A short block over the music keeps being words: `Solo`, `Allegretto`, `Fine`. We write the blocks we take for such words as
  `<words>` of the top part (round 11).
- NotePad cuts such words at the width of the text it reads, and pads them with spaces: they never
  match our page text letter for letter, so the credits and words scores can only count them out of
  one feature, not into the other.
- The 14 piece 6866 part files: title, arranger and part name, all above the first system,
  are words because `SS` stores `top` and `bottom` with the wrong sign (+91, +113; room is stored
  negative), so NotePad's systems climb the page (`system-distance -92`) and the whole page is music.
- Not explained: piece 3419 (`Allegretto` above the first system).
