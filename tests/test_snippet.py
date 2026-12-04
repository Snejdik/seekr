"""Testy výřezu a zvýraznění (snippet.py)."""

from __future__ import annotations

from semestralni_prace.text_ui.snippet import make_snippet


def _marked(snippet):
    """Vrátí zvýrazněné části textu úryvku."""
    return [snippet.text[a:b] for a, b in snippet.highlights]


def test_highlights_use_original_text_with_diacritics():
    """Ověří zachování původní diakritiky ve zvýrazněných výrazech."""
    s = make_snippet("Ahoj, Žluťoučký kůň skáče.", {"kun", "zlutoucky"})
    assert _marked(s) == ["Žluťoučký", "kůň"]


def test_short_text_is_returned_whole_without_ellipsis():
    """Ověří vrácení krátkého textu bez zkrácení a výpustek."""
    s = make_snippet("Ahoj kůň", {"kun"})
    assert s.text == "Ahoj kůň"


def test_no_match_returns_beginning_without_highlights():
    """Ověří vrácení začátku textu bez zvýraznění při nenalezení shody."""
    s = make_snippet("ahoj světe", {"neni"})
    assert s.text == "ahoj světe"
    assert s.highlights == []


def test_empty_terms_and_empty_text():
    """Ověří zpracování prázdného seznamu hledaných výrazů a prázdného textu."""
    assert make_snippet("ahoj", set()).highlights == []
    assert make_snippet("", {"a"}).text == ""


def test_long_text_is_cut_and_marked_with_ellipsis():
    """Ověří zkrácení dlouhého textu, použití výpustek a zachování zvýraznění."""
    text = "x " * 200 + "kůň " + "y " * 200
    s = make_snippet(text, {"kun"}, width=60)
    assert s.text.startswith("...")
    assert s.text.endswith("...")
    assert len(s.text) <= 60 + 2 * len("...")
    assert _marked(s) == ["kůň"]


def test_match_at_start_has_no_leading_ellipsis():
    """Ověří, že úryvek se shodou na začátku nemá úvodní výpustku."""
    text = "kůň " + "y " * 200
    s = make_snippet(text, {"kun"}, width=40)
    assert not s.text.startswith("...")
    assert s.text.endswith("...")
    assert _marked(s) == ["kůň"]


def test_match_at_end_has_no_trailing_ellipsis():
    """Ověří, že úryvek se shodou na konci nemá koncovou výpustku."""
    text = "y " * 200 + "kůň"
    s = make_snippet(text, {"kun"}, width=40)
    assert s.text.startswith("...")
    assert not s.text.endswith("...")
    assert _marked(s) == ["kůň"]


def test_newlines_become_spaces_and_offsets_stay_valid():
    """Ověří nahrazení nových řádků mezerami a správnost pozic zvýraznění."""
    s = make_snippet("prvni\nřádek kůň\ntřetí", {"kun"})
    assert "\n" not in s.text
    assert _marked(s) == ["kůň"]


def test_highlights_stay_inside_snippet():
    """Ověří, že všechna zvýraznění leží uvnitř úryvku a odpovídají původnímu textu."""
    text = "kůň " * 100
    s = make_snippet(text, {"kun"}, width=50)
    assert all(0 <= a < b <= len(s.text) for a, b in s.highlights)
    assert all(s.text[a:b] == "kůň" for a, b in s.highlights)
