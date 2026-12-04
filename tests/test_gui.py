"""Testy GUI: čisté funkce bez okna a okno pod displejem (bez displeje se přeskočí)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

tk = pytest.importorskip("tkinter")

from semestralni_prace.models import SearchResult, Snippet
from semestralni_prace.text_ui import gui, ui


def write(path: Path, text: str) -> Path:
    """Vytvoří soubor s daným textovým obsahem a vrátí jeho cestu."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ČISTÉ FUNKCE


def test_snippet_segments_marks_hits():
    """Ověří rozdělení úryvku na zvýrazněné a běžné části."""
    snippet = Snippet("Ahoj kůň světe", [(5, 8)])
    assert gui.snippet_segments(snippet) == [
        ("Ahoj ", False),
        ("kůň", True),
        (" světe", False),
    ]


def test_snippet_segments_without_highlights_overlap_and_edges():
    """Ověří zpracování prázdných, překrývajících se a krajních zvýraznění."""
    assert gui.snippet_segments(Snippet("text", [])) == [("text", False)]
    assert gui.snippet_segments(Snippet("", [])) == []
    assert gui.snippet_segments(Snippet("abcdef", [(0, 4), (2, 5)])) == [
        ("abcd", True),
        ("ef", False),
    ]
    assert gui.snippet_segments(Snippet("abc", [(0, 3)])) == [("abc", True)]


def test_result_segments_structure():
    """Ověří strukturu a formátování segmentů výsledků vyhledávání."""
    results = [
        SearchResult("a.txt", 1.5, Snippet("kůň běží", [(0, 3)])),
        SearchResult("b.txt", 0.25, None),
    ]
    segments = gui.result_segments(results)
    tags = [tag for _, tag in segments]
    assert segments[0][0].startswith("1. ") and segments[0][1] == "title"
    assert ("   score: 1.50\n", "score") in segments
    assert ("kůň", "hit") in segments
    assert tags.count("title") == 2
    assert tags.count("hit") == 1
    assert gui.result_segments([]) == []


def test_every_sort_mode_has_a_label_and_direction():
    """Ověří dostupnost popisků řazení a směrů řazení."""
    assert set(gui._SORT_KEYS.values()) == set(gui.service.SORT_MODES)
    assert gui.DIRECTIONS["výchozí"] is None


# OKNO


@pytest.fixture
def window(tmp_path):
    """Vytvoří testovací okno GUI nebo test přeskočí, pokud není dostupný displej."""
    try:
        win = gui.SearchWindow(tmp_path / "index.json")
    except tk.TclError:
        pytest.skip("není dostupný displej")
    win.withdraw()
    yield win
    win.destroy()


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    """Připraví testovací složku s několika textovými dokumenty."""
    folder = tmp_path / "documents"
    write(
        folder / "python.txt",
        "Python supports generators and iterators. Python is great.",
    )
    write(folder / "java.txt", "Java is a language, not python.")
    write(folder / "sub" / "kun.txt", "Žluťoučký kůň skáče přes plot.")
    return folder


def shown(win) -> str:
    """Vrátí text aktuálně zobrazený ve výsledkovém okně."""
    return win._results.get("1.0", "end")


def hits(win) -> list[str]:
    """Vrátí všechny části textu zvýrazněné jako nalezené výrazy."""
    ranges = win._results.tag_ranges("hit")
    return [
        win._results.get(ranges[i], ranges[i + 1]) for i in range(0, len(ranges), 2)
    ]


def test_window_index_and_search_highlights_original_text(window, docs):
    """Ověří indexování, vyhledávání a zvýraznění původního textu."""
    window._folder.set(str(docs))
    window._on_index()
    assert "Zaindexováno 3 dokumentů" in window._status.get()

    window._query.set("KŮŇ")
    window._on_search()
    assert "kun.txt" in shown(window)
    assert hits(window) == ["kůň"]
    assert window._status.get() == "Zobrazeno výsledků: 1"


def test_window_index_lists_skipped_files(window, docs):
    """Ověří zobrazení souborů přeskočených při indexování."""
    write(docs / "prazdny.txt", "")
    window._folder.set(str(docs))
    window._on_index()
    assert "Přeskočené soubory (1)" in shown(window)
    assert "prazdny.txt" in shown(window)


def test_window_sort_and_direction(window, docs):
    """Ověří řazení výsledků podle zvoleného kritéria a směru."""
    window._folder.set(str(docs))
    window._on_index()
    window._query.set("python OR java")
    window._sort.set("velikost")
    window._on_search()
    text = shown(window)
    assert text.index("python.txt") < text.index("java.txt")
    window._direction.set("vzestupně")
    window._on_search()
    text = shown(window)
    assert text.index("java.txt") < text.index("python.txt")


def test_window_no_results(window, docs):
    """Ověří zobrazení zprávy při nenalezení žádných výsledků."""
    window._folder.set(str(docs))
    window._on_index()
    window._query.set("neexistuje")
    window._on_search()
    assert "Nic nenalezeno." in shown(window)


def test_window_bad_query_and_missing_index_show_error(window, docs):
    """Ověří zobrazení chyb při chybějícím indexu a neplatném dotazu."""
    window._query.set("python")
    window._on_search()  # index ještě neexistuje
    assert window._status.get().startswith("Chyba:")

    window._folder.set(str(docs))
    window._on_index()
    window._query.set('"neuzavřená')
    window._on_search()
    assert window._status.get().startswith("Chyba:")


def test_window_empty_inputs(window):
    """Ověří chybová hlášení při zadání prázdného dotazu nebo složky."""
    window._on_search()
    assert window._status.get() == "Zadej dotaz."
    window._on_index()
    assert "složku" in window._status.get()
    window._on_update()
    assert "složku" in window._status.get()


def test_window_update_shows_changes(window, docs):
    """Ověří aktualizaci indexu a zobrazení přidaných a odstraněných souborů."""
    window._folder.set(str(docs))
    window._on_index()
    write(docs / "nove.txt", "novy dokument")
    (docs / "java.txt").unlink()
    window._on_update()
    text = shown(window)
    assert "+ " in text and "nove.txt" in text
    assert "- " in text and "java.txt" in text
    assert "přidáno 1" in window._status.get()
    assert "smazáno 1" in window._status.get()


# PŘÍKAZ GUI V CLI


def test_gui_command_calls_run_with_index_path(monkeypatch, tmp_path):
    """Ověří předání cesty k indexu grafickému rozhraní z příkazu CLI."""
    calls = []
    monkeypatch.setattr(gui, "run", lambda index_path: calls.append(index_path))
    assert ui.main(["gui", "--index", str(tmp_path / "i.json")]) == 0
    assert calls == [tmp_path / "i.json"]


def test_gui_command_without_tkinter_gives_error(monkeypatch, capsys):
    """Ověří chybové hlášení při nedostupnosti knihovny Tkinter."""
    package = sys.modules["semestralni_prace.text_ui"]
    monkeypatch.setitem(sys.modules, "semestralni_prace.text_ui.gui", None)
    monkeypatch.delattr(package, "gui", raising=False)  # import by jinak vzal atribut
    assert ui.main(["gui"]) == 1
    assert "Tkinter není k dispozici" in capsys.readouterr().err
