"""Font-dependent text: keyboard-mapped Cyrillic and symbol-font runs."""

from __future__ import annotations

from finale_file_parser.enigma.text_fonts import is_symbol_font_text, remap_cyrillic_fonts


def test_a_mapped_cyrillic_font_run_becomes_russian() -> None:
    markup = "^font(Times,4096)^size(12)1.\xa0^font(MurmanskFLF,8392)pyf-tn Ujc-gjlm>"
    assert remap_cyrillic_fonts(markup) == (
        "^font(Times,4096)^size(12)1.\xa0^font(MurmanskFLF,8392)зна-ет Гос-подь,"
    )


def test_only_the_mapped_font_is_remapped() -> None:
    markup = "^font(MurmanskFLF,8392)ytn^font(Times,4096) ytn"
    assert remap_cyrillic_fonts(markup) == "^font(MurmanskFLF,8392)нет^font(Times,4096) ytn"


def test_commands_inside_a_mapped_run_are_left_alone() -> None:
    markup = "^font(MurmanskFLF)^size(12)^efx(plain)ytn"
    assert remap_cyrillic_fonts(markup) == "^font(MurmanskFLF)^size(12)^efx(plain)нет"


def test_punctuation_choices_read_from_the_sample() -> None:
    # `=` is yo, `>` a comma, `.` stays a full stop, `,` is the letter b.
    assert remap_cyrillic_fonts("^font(MurmanskFLF)dc=. xnj,") == "^font(MurmanskFLF)всё. чтоб"


def test_text_without_a_mapped_font_is_unchanged() -> None:
    markup = "^font(Times,4096)Weiß Je-sus"
    assert remap_cyrillic_fonts(markup) == markup


def test_a_music_font_run_is_recognised_as_symbols() -> None:
    assert is_symbol_font_text("^font(New_1,8192)^size(12)to ep t QO")
    assert is_symbol_font_text("^font(Petrucci)q")
    assert not is_symbol_font_text("^font(Times,4096)Weiß")
    assert not is_symbol_font_text("no font at all")


def test_windows_1251_text_read_as_1252_is_decoded_as_cyrillic() -> None:
    from finale_file_parser.enigma.mus_document import _decode

    russian = "На рассвете ли дня".encode("cp1251")
    assert _decode(russian, "cp1252") == "На рассвете ли дня"


def test_german_text_is_never_taken_for_cyrillic() -> None:
    from finale_file_parser.enigma.mus_document import _decode

    german = "Weiß Jesus auch, für müde Füße".encode("cp1252")
    assert _decode(german, "cp1252") == "Weiß Jesus auch, für müde Füße"


def test_a_numeric_font_command_is_resolved_through_the_font_names() -> None:
    """`^<0x85>` + four digits-plus-one names font 13; 2 is Times New Roman."""
    cyrillic = "^\u2026\x01\x01\x01\x0e"  # byte 0x85 read as cp1252
    times = "^\u2026\x01\x01\x01\x03"
    markup = f"{cyrillic}{{hbcnjc djcrhtc{times}!"
    fonts = {13: "Cyrillic", 2: "Times New Roman"}
    assert remap_cyrillic_fonts(markup, fonts) == f"{cyrillic}Христос воскрес{times}!"
    assert remap_cyrillic_fonts(markup) == markup  # without the names nothing is known


def test_cyrillic_normal_is_mapped_but_a_cyrillo_font_is_not() -> None:
    assert remap_cyrillic_fonts("^font(Cyrillic-Normal,0)Ujcgjlm^end").startswith(
        "^font(Cyrillic-Normal,0)Господь"
    )
    assert remap_cyrillic_fonts("^font(Cyrillic-Normal,0)ytn^end").endswith("нет^end")
    assert remap_cyrillic_fonts("^font(CyrilloSSK,0)ytn") == "^font(CyrilloSSK,0)ytn"


def test_flf_fonts_are_keyboard_mapped() -> None:
    assert remap_cyrillic_fonts("^font(SvobodaFLF,0)Gtcyz") == "^font(SvobodaFLF,0)Песня"


def test_font_runs_cut_at_named_and_numeric_font_commands() -> None:
    from finale_file_parser.enigma.text_fonts import font_runs

    raw = b"Hi^font(Arial,0)A^\x85\x01\x01\x01\x0eB"
    assert font_runs(raw, {13: "Cyrillic"}) == [
        ("", b"Hi"),
        ("Arial", b"^font(Arial,0)A"),
        ("Cyrillic", b"^\x85\x01\x01\x01\x0eB"),
    ]
    assert font_runs(b"^\x85\x01\x01\x01\x0eB")[0][0] == ""  # no names: unknown font


def test_each_reading_decodes_a_run_its_own_way() -> None:
    from finale_file_parser.enigma.text_fonts import read_run

    run = b"^font(X,0)ytn"
    assert read_run(run, "latin", "cp1252") == "^font(X,0)ytn"
    assert read_run(run, "keyboard", "cp1252") == "^font(X,0)нет"
    assert read_run("нет".encode("cp1251"), "cp1251", "cp1252") == "нет"


def test_a_chosen_reading_lasts_only_inside_its_block() -> None:
    from finale_file_parser.enigma.text_fonts import chosen_reading, font_readings

    with font_readings({"Times  New Roman": "keyboard", "Arial": "bogus"}):
        assert chosen_reading("times new roman") == "keyboard"
        assert chosen_reading("Arial") is None
    assert chosen_reading("Times New Roman") is None


def test_russian_typed_on_a_latin_keyboard_looks_so_and_german_does_not() -> None:
    from finale_file_parser.enigma.text_fonts import looks_keyboard_mapped

    assert looks_keyboard_mapped("Rfpybkb hbcnf / Gtcyz vjkxbn")
    assert not looks_keyboard_mapped("Erwache, Welt / Deutsch: J. Penner")
    assert not looks_keyboard_mapped("Trp. / Hrn. / Pos. / Fl.")  # abbreviations do not count


def test_short_german_words_keep_german_text_from_looking_keyboard_mapped() -> None:
    from finale_file_parser.enigma.text_fonts import looks_keyboard_mapped

    assert not looks_keyboard_mapped("1. Bin ich zu schwach für den Kampf mit der Sünd', weiß")
    assert remap_cyrillic_fonts("^font(GlasnostFLF-Demibold,0)Genm") == (
        "^font(GlasnostFLF-Demibold,0)Путь"
    )
