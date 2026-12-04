"""Testy čtení souborů, normalizace a tokenizace (text.py)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from semestralni_prace.models import (
    BinaryFileError,
    EmptyFileError,
    FileReadError,
    SearchEngineError,
    Token,
    UnreadableFileError,
)
from semestralni_prace.text_ui.text import (
    fingerprint,
    iter_tokens,
    normalize_term,
    read_text,
    tokenize,
)

DATA = (
    Path(__file__).parent / "data"
)  # file je cesta k samotnému testovacímu souboru, parent je složka, ve které leží tests/, / "data" pak přidá podsložku

# ČTENÍ SOUBORŮ


def test_read_normal_file():
    """Ověří správné načtení běžného textového souboru."""
    assert "generators" in read_text(
        DATA / "normal.txt"
    )  # read_text bere jakoukoli cestu, záleží, odkud je soubor


def test_read_file_with_diacritics():
    """Ověří načítání textu obsahujícího českou diakritiku."""
    assert "žluťoučký kůň" in read_text(DATA / "diakritika.txt")


def test_read_strips_bom(tmp_path):
    """Ověří odstranění BOM značky při načítání souboru."""
    f = tmp_path / "bom.txt"
    f.write_bytes(b"\xef\xbb\xbfAhoj")
    assert read_text(f) == "Ahoj"


def test_read_accepts_str_path():
    """Ověří, že funkce přijímá cestu ve formě řetězce."""
    assert read_text(str(DATA / "normal.txt"))


def test_read_empty_file():
    """Ověří vyvolání chyby při čtení prázdného souboru."""
    with pytest.raises(EmptyFileError):
        read_text(DATA / "empty.txt")


def test_read_whitespace_only(tmp_path):
    """Ověří odmítnutí souboru obsahujícího pouze bílé znaky."""
    f = tmp_path / "ws.txt"
    f.write_text(" \n\t \n", encoding="utf-8")
    with pytest.raises(EmptyFileError):
        read_text(f)


def test_read_binary_file():
    """Ověří rozpoznání a odmítnutí binárního souboru."""
    with pytest.raises(BinaryFileError):
        read_text(DATA / "binary.bin")


def test_read_utf16_is_treated_as_binary(
    tmp_path,
):
    """Ověří rozpoznání UTF-16 souboru jako binárního souboru."""
    # UTF-16 obsahuje nulové bajty, a proto ho bereme jako binární soubor.
    f = tmp_path / "u16.txt"
    f.write_text("Ahoj", encoding="utf-16")
    with pytest.raises(BinaryFileError):
        read_text(f)


def test_read_non_utf8_file():
    """Ověří chybové zpracování souboru v nepodporovaném kódování."""
    with pytest.raises(UnreadableFileError):
        read_text(DATA / "unreadable_cp1250.txt")


def test_read_missing_file(tmp_path):
    """Ověří chybové zpracování neexistujícího souboru."""
    with pytest.raises(UnreadableFileError):
        read_text(tmp_path / "neexistuje.txt")


def test_read_directory(tmp_path):
    """Ověří chybové zpracování cesty odkazující na adresář."""
    with pytest.raises(UnreadableFileError):
        read_text(tmp_path)


def test_errors_share_base_class_and_carry_info():
    """Ověří společnou základní třídu chyb a uchování informací o souboru."""
    with pytest.raises(SearchEngineError) as exc:
        read_text(DATA / "empty.txt")
    assert isinstance(exc.value, FileReadError)
    assert exc.value.path.endswith("empty.txt")
    assert exc.value.reason
    assert "empty.txt" in str(exc.value)


# FINGERPRINT


def test_fingerprint_values(tmp_path):
    """Ověří správnost údajů uložených ve fingerprintu souboru."""
    f = tmp_path / "a.txt"
    f.write_bytes(b"abc")
    info = fingerprint(f)
    assert info.size == 3
    assert info.sha256 == hashlib.sha256(b"abc").hexdigest()
    assert info.mtime == f.stat().st_mtime
    assert "\\" not in info.path


def test_fingerprint_changes_with_content(tmp_path):
    """Ověří změnu fingerprintu při změně obsahu souboru."""
    f = tmp_path / "a.txt"
    f.write_bytes(b"abc")
    before = fingerprint(f).sha256
    f.write_bytes(b"abd")
    assert fingerprint(f).sha256 != before


def test_fingerprint_missing_file(tmp_path):
    """Ověří chybové zpracování fingerprintu neexistujícího souboru."""
    with pytest.raises(UnreadableFileError):
        fingerprint(tmp_path / "neexistuje.txt")


# NORMALIZACE


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("Žluťoučký", "zlutoucky"),
        ("KŮŇ", "kun"),
        ("python", "python"),
        ("Łódź", "łodz"),  # nemá rozklad v NFD, zůstává
        ("", ""),
    ],
)
def test_normalize_term(word, expected):
    """Ověří normalizaci slov, diakritiky a prázdného řetězce."""
    assert normalize_term(word) == expected


def test_normalize_decomposed_input():
    """Ověří normalizaci textu s rozloženými znaky Unicode."""
    assert normalize_term("Ku\u030an") == "kun"


# TOKENIZACE


def test_tokenize_diacritics_and_positions():
    """Ověří tokenizaci českých slov a jejich pozice v textu."""
    assert tokenize("Žluťoučký kůň") == [Token("zlutoucky", 0), Token("kun", 1)]


def test_tokenize_empty_and_punctuation_only():
    """Ověří tokenizaci prázdného textu a textu obsahujícího pouze interpunkci."""
    assert tokenize("") == []
    assert tokenize(" ,.!? -- ") == []


def test_tokenize_underscore_splits_words():
    """Ověří rozdělení slov oddělených podtržítkem."""
    assert [t.term for t in tokenize("2x_a")] == ["2x", "a"]


def test_tokenize_punctuation_and_digits():
    """Ověří zpracování interpunkce, slov a čísel při tokenizaci."""
    assert [t.term for t in tokenize("Python 3.12, (rychlý)!")] == [
        "python",
        "3",
        "12",
        "rychly",
    ]


def test_tokenize_decomposed_text_is_not_split():
    """Ověří správnou tokenizaci textu s rozloženými znaky Unicode."""
    assert [t.term for t in tokenize("Ku\u030an")] == ["kun"]


def test_positions_are_consecutive():
    """Ověří, že pozice tokenů jsou postupné a začínají od nuly."""
    tokens = tokenize(" a b c d")
    assert [t.position for t in tokens] == [0, 1, 2, 3]


def test_iter_tokens_offsets_point_into_original_text():
    """Ověří, že rozsahy tokenů odpovídají jejich místům v původním textu."""
    text = "Ahoj, Žluťoučký kůň!"
    for token, start, end in iter_tokens(text):
        assert normalize_term(text[start:end]) == token.term
    assert text[slice(*list(iter_tokens(text))[1][1:])] == "Žluťoučký"


def test_tokenize_large_text():
    """Ověří správnost tokenizace rozsáhlého textového vstupu."""
    text = "slovo " * 100_000
    tokens = tokenize(text)
    assert len(tokens) == 100_000
    assert tokens[-1].position == 99_999
