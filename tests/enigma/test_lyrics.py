"""Unit tests for lyric resolution.

The syllable text and the assignment live apart -- a verse is one hyphenated
blob in the texts pool, an entry detail indexes into it -- so these tests build
both halves and check the join. Most of the attention goes to `syllabic`, which
Enigma does not store: it has to be inferred from the hyphens, and getting it
wrong produces output that looks plausible and sings wrong.
"""

from __future__ import annotations

import pytest

from finale_file_parser.enigma.document import (
    DetailsPool,
    EnigmaDocument,
    EntriesPool,
    OptionsPool,
    OthersPool,
    Pool,
    Record,
    TextsPool,
)
from finale_file_parser.enigma.lyrics import (
    LyricKind,
    Syllabic,
    lyrics_by_entry,
    verse_syllables,
)

EMPTY: tuple[Record, ...] = ()


def document(
    *, verses: dict[int, str] | None = None, details: tuple[Record, ...] = ()
) -> EnigmaDocument:
    texts = tuple(
        Record(tag="verse", attrs={"number": str(number)}, text=text, fields={})
        for number, text in (verses or {}).items()
    )
    return EnigmaDocument(
        version="test",
        header=Pool(records=EMPTY),
        mappings=Pool(records=EMPTY),
        options=OptionsPool(records=EMPTY),
        others=OthersPool(records=EMPTY),
        details=DetailsPool(records=details),
        entries=EntriesPool(records=EMPTY),
        texts=TextsPool(records=texts),
    )


def assignment(entnum: int, number: int, syll: int, *, inci: int = 0, wext: bool = False) -> Record:
    fields: dict[str, str] = {"lyricNumber": str(number), "syll": str(syll)}
    if wext:
        fields["wext"] = ""
    return Record(
        tag="lyrDataVerse",
        attrs={"entnum": str(entnum), "inci": str(inci)},
        text="",
        fields=fields,
    )


def test_a_verse_splits_into_syllables() -> None:
    doc = document(verses={1: "An-gels we have heard on high"})
    assert verse_syllables(doc, LyricKind.VERSE, 1) == (
        "An",
        "gels",
        "we",
        "have",
        "heard",
        "on",
        "high",
    )


def test_markup_is_stripped_before_splitting() -> None:
    doc = document(verses={1: "^fontid(9)^size(13)O ho-ly night!"})
    assert verse_syllables(doc, LyricKind.VERSE, 1) == ("O", "ho", "ly", "night!")


@pytest.mark.parametrize(
    ("index", "text", "syllabic"),
    [
        (1, "O", Syllabic.SINGLE),
        (2, "ho", Syllabic.BEGIN),
        (3, "ly", Syllabic.END),
        (4, "night!", Syllabic.SINGLE),
    ],
)
def test_syllabic_comes_from_the_hyphens(index: int, text: str, syllabic: Syllabic) -> None:
    """Enigma stores only hyphens; MusicXML needs begin/middle/end/single."""
    doc = document(verses={1: "O ho-ly night!"}, details=(assignment(7, 1, index),))
    lyric = lyrics_by_entry(doc)[7][0]
    assert (lyric.text, lyric.syllabic) == (text, syllabic)


def test_a_three_syllable_word_has_a_middle() -> None:
    doc = document(
        verses={1: "glo-ri-a"},
        details=(assignment(1, 1, 1), assignment(2, 1, 2), assignment(3, 1, 3)),
    )
    found = lyrics_by_entry(doc)
    assert [found[n][0].syllabic for n in (1, 2, 3)] == [
        Syllabic.BEGIN,
        Syllabic.MIDDLE,
        Syllabic.END,
    ]


def test_a_trailing_hyphen_marks_continuation_without_adding_a_syllable() -> None:
    """ "shin-" splits to ("shin", ""); the empty tail is the continuation mark,
    not a syllable, and counting it would shift every later index by one."""
    doc = document(verses={1: "shin- ing"})
    assert verse_syllables(doc, LyricKind.VERSE, 1) == ("shin", "ing")


def test_a_word_extension_is_carried_through() -> None:
    doc = document(verses={1: "ah"}, details=(assignment(4, 1, 1, wext=True),))
    assert lyrics_by_entry(doc)[4][0].extend is True


def test_several_verses_land_on_one_entry() -> None:
    doc = document(
        verses={1: "one", 2: "two"},
        details=(assignment(9, 1, 1), assignment(9, 2, 1, inci=1)),
    )
    assert {(item.number, item.text) for item in lyrics_by_entry(doc)[9]} == {
        (1, "one"),
        (2, "two"),
    }


def test_a_syllable_index_past_the_end_is_dropped() -> None:
    """A verse shortened after the notes were entered leaves the index
    dangling. Dropping beats inventing a syllable or raising."""
    doc = document(verses={1: "one two"}, details=(assignment(3, 1, 9),))
    assert lyrics_by_entry(doc) == {}


def test_a_detail_without_an_assignment_is_ignored() -> None:
    """Positioning-only lyric details are real in the corpus."""
    positioning = Record(
        tag="lyrDataVerse", attrs={"entnum": "5", "inci": "0"}, text="", fields={"horzOff": "12"}
    )
    doc = document(verses={1: "one"}, details=(positioning,))
    assert lyrics_by_entry(doc) == {}


def test_an_assignment_with_no_verse_text_is_dropped() -> None:
    doc = document(details=(assignment(2, 1, 1),))
    assert lyrics_by_entry(doc) == {}


def test_a_non_breaking_space_joins_words_into_one_syllable() -> None:
    """Finale sings `1.<NBSP>Ei-ne` with the number on the first word's note, not before it."""
    doc = document(verses={1: "1. Ei-ne ist so"})
    assert verse_syllables(doc, LyricKind.VERSE, 1) == ("1. Ei", "ne", "ist", "so")


def test_ordinary_spaces_still_separate_syllables() -> None:
    doc = document(verses={1: "Weiße Zei-le  auch\r\nwenn"})
    assert verse_syllables(doc, LyricKind.VERSE, 1) == ("Weiße", "Zei", "le", "auch", "wenn")


def _sung_texts(text: str, *indices: int) -> list[str]:
    taken = tuple(assignment(entry, 1, index) for entry, index in enumerate(indices, 1))
    lyrics = lyrics_by_entry(document(verses={1: text}, details=taken))
    return [lyrics[entry][0].text for entry in range(1, len(indices) + 1)]


def test_a_verse_number_sings_the_next_word_where_no_note_takes_that_word() -> None:
    """`1. Mus-ter` (plain space): the notes take indices 1, 3, 4, never 2, and NotePad writes
    "Mus" on the first note without the number."""
    assert _sung_texts("1. Mus-ter tes-te", 1, 3, 4) == ["Mus", "ter", "tes"]


def test_a_verse_number_range_sings_the_word_after_it() -> None:
    assert _sung_texts("1.-4.\xa0Ei-ne Zei-le", 1, 3, 4) == ["4.\xa0Ei", "ne", "Zei"]


def test_a_verse_number_is_a_syllable_where_a_note_takes_the_word() -> None:
    """The number stands under its own note, and the word is not sung twice."""
    assert _sung_texts("1. Mus-ter tes-te", 1, 2, 3) == ["1.", "Mus", "ter"]


@pytest.mark.parametrize(
    ("text", "syllables"),
    [
        ("Zei - le früh", ("Zei", "le", "früh")),  # a hyphen opening a word is no syllable
        ("ge--we-sen ist", ("ge", "we", "sen", "ist")),  # nor is the gap of a doubled hyphen
        ("-ab", ("ab",)),
    ],
)
def test_stray_hyphens_take_no_syllable_index(text: str, syllables: tuple[str, ...]) -> None:
    assert verse_syllables(document(verses={1: text}), LyricKind.VERSE, 1) == syllables


def test_a_hyphen_opening_a_word_continues_the_syllable_before() -> None:
    doc = document(verses={1: "Zei - le"}, details=(assignment(1, 1, 1), assignment(2, 1, 2)))
    lyrics = lyrics_by_entry(doc)
    assert [lyrics[1][0].syllabic, lyrics[2][0].syllabic] == [Syllabic.BEGIN, Syllabic.END]
