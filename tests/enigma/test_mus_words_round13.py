"""Round 13: Maestro tempo signs after words."""

from __future__ import annotations

from finale_file_parser.enigma.expressions import _split_tempo_tail


def test_tempo_sign_after_words_is_split() -> None:
    head, mark = _split_tempo_tail("Tranquillo q\xc8\xc1\xbc\xbc")
    assert head == "Tranquillo"
    assert mark is not None and mark.per_minute == 100
    assert _split_tempo_tail("Coda") == ("Coda", None)
