"""Integrační testy CLI: main() nad dočasnou složkou a spuštění přes python -m."""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from semestralni_prace.models import Snippet
from semestralni_prace.text_ui import ui

REPO_ROOT = Path(__file__).resolve().parent.parent


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run(argv: Sequence[str | Path], capsys) -> tuple[int, str, str]:
    code = ui.main([str(a) for a in argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    folder = tmp_path / "documents"
    write(
        folder / "python.txt",
        "Python supports generators and iterators. Python is great.",
    )
    write(folder / "java.txt", "Java is a language, not python.")
    write(folder / "sub" / "kun.txt", "Žluťoučký kůň skáče přes plot.")
    return folder


@pytest.fixture
def index_path(tmp_path: Path) -> Path:
    return tmp_path / "index.json"


@pytest.fixture
def indexed(docs: Path, index_path: Path, capsys) -> Path:
    assert run(["index", docs, "--index", index_path], capsys)[0] == 0
    return docs


# INDEX


def test_index_prints_summary(docs, index_path, capsys):
    code, out, err = run(["index", docs, "--index", index_path], capsys)
    assert code == 0
    assert "3 documents indexed" in out
    assert re.search(r"^\d+ unique words$", out, re.MULTILINE)
    assert re.search(r"^Index created in \d+\.\d+ seconds$", out, re.MULTILINE)
    assert err == ""
    assert index_path.exists()


def test_index_reports_skipped_files_on_stderr(docs, index_path, capsys):
    write(docs / "prazdny.txt", "")
    (docs / "binarni.txt").write_bytes(b"a\x00b")
    code, out, err = run(["index", docs, "--index", index_path], capsys)
    assert code == 0
    assert "3 documents indexed" in out
    assert "Přeskočeno souborů: 2" in err
    assert "prazdny.txt" in err and "binarni.txt" in err


def test_index_missing_folder(tmp_path, index_path, capsys):
    code, out, err = run(["index", tmp_path / "nic", "--index", index_path], capsys)
    assert code == 1
    assert out == ""
    assert err.startswith("Chyba:")


# SEARCH


def test_search_prints_numbered_results_with_score_and_snippet(
    indexed, index_path, capsys
):
    code, out, _ = run(["search", "python generators", "--index", index_path], capsys)
    assert code == 0
    assert re.search(r"^1\. .*python\.txt score: \d+\.\d{2}$", out, re.MULTILINE)
    assert "Python supports generators" in out


def test_search_output_is_plain_when_not_a_terminal(indexed, index_path, capsys):
    _, out, _ = run(["search", "python", "--index", index_path], capsys)
    assert "\033[" not in out


def test_search_with_diacritics(indexed, index_path, capsys):
    code, out, _ = run(["search", "KŮŇ", "--index", index_path], capsys)
    assert code == 0
    assert "kun.txt" in out
    assert "Žluťoučký kůň" in out


def test_search_exclusion(indexed, index_path, capsys):
    _, out, _ = run(["search", "python -java", "--index", index_path], capsys)
    assert "python.txt" in out
    assert "java.txt" not in out


def test_search_no_results(indexed, index_path, capsys):
    code, out, _ = run(["search", "neexistuje", "--index", index_path], capsys)
    assert code == 0
    assert "Nic nenalezeno." in out


@pytest.mark.parametrize("query", ["python OR", '"neuzavřená', '""', "   "])
def test_search_bad_query_returns_error(indexed, index_path, query, capsys):
    code, out, err = run(["search", query, "--index", index_path], capsys)
    assert code == 1
    assert out == ""
    assert err.startswith("Chyba:")


def test_search_missing_index(tmp_path, capsys):
    code, _, err = run(["search", "python", "--index", tmp_path / "nic.json"], capsys)
    assert code == 1
    assert err.startswith("Chyba:")


def test_search_limit(indexed, index_path, capsys):
    _, out, _ = run(
        ["search", "python OR java OR kun", "--limit", "2", "--index", index_path],
        capsys,
    )
    assert len(re.findall(r"^\d+\. ", out, re.MULTILINE)) == 2


def test_search_sort_prints_header_and_orders(indexed, index_path, capsys):
    _, out, _ = run(
        ["search", "python OR java", "--sort", "size", "--index", index_path], capsys
    )
    assert "Řazeno podle: velikost" in out
    assert out.index("python.txt") < out.index("java.txt")


def test_search_default_sort_has_no_header(indexed, index_path, capsys):
    _, out, _ = run(["search", "python", "--index", index_path], capsys)
    assert "Řazeno podle" not in out


def test_search_asc_and_desc(indexed, index_path, capsys):
    _, asc, _ = run(
        ["search", "python OR java", "--sort", "size", "--asc", "--index", index_path],
        capsys,
    )
    _, desc, _ = run(
        ["search", "python OR java", "--sort", "size", "--desc", "--index", index_path],
        capsys,
    )
    assert asc.index("java.txt") < asc.index("python.txt")
    assert desc.index("python.txt") < desc.index("java.txt")


@pytest.mark.parametrize(
    "extra",
    [["--sort", "barva"], ["--limit", "0"], ["--limit", "abc"], ["--asc", "--desc"]],
)
def test_search_invalid_arguments_exit_with_2(indexed, index_path, extra, capsys):
    with pytest.raises(SystemExit) as exc:
        ui.main(["search", "python", "--index", str(index_path), *extra])
    assert exc.value.code == 2


def test_no_command_exits_with_2():
    with pytest.raises(SystemExit) as exc:
        ui.main([])
    assert exc.value.code == 2


def test_help_exits_with_0(capsys):
    with pytest.raises(SystemExit) as exc:
        ui.main(["-h"])
    assert exc.value.code == 0
    assert "index" in capsys.readouterr().out


# UPDATE


def test_update_without_changes(indexed, index_path, capsys):
    code, out, _ = run(["update", indexed, "--index", index_path], capsys)
    assert code == 0
    assert "přidáno: 0, změněno: 0, smazáno: 0, beze změny: 3" in out


def test_update_lists_changes_and_search_follows(indexed, index_path, capsys):
    write(indexed / "nove.txt", "zcela novy dokument")
    write(indexed / "java.txt", "Teď je tu úplně jiný text o rustu.")
    (indexed / "sub" / "kun.txt").unlink()
    code, out, _ = run(["update", indexed, "--index", index_path], capsys)
    assert code == 0
    assert "přidáno: 1, změněno: 1, smazáno: 1, beze změny: 1" in out
    assert re.search(r"^\+ .*nove\.txt$", out, re.MULTILINE)
    assert re.search(r"^~ .*java\.txt$", out, re.MULTILINE)
    assert re.search(r"^- .*kun\.txt$", out, re.MULTILINE)

    assert "nove.txt" in run(["search", "novy", "--index", index_path], capsys)[1]
    assert "Nic nenalezeno." in run(["search", "kun", "--index", index_path], capsys)[1]


def test_update_reports_unreadable_new_file_on_stderr(indexed, index_path, capsys):
    write(indexed / "prazdny.txt", "")
    code, _out, err = run(["update", indexed, "--index", index_path], capsys)
    assert code == 0
    assert "Přeskočeno souborů: 1" in err
    assert "prazdny.txt" in err


def test_update_missing_index(docs, tmp_path, capsys):
    code, _, err = run(["update", docs, "--index", tmp_path / "nic.json"], capsys)
    assert code == 1
    assert err.startswith("Chyba:")


# POMOCNÉ FUNKCE


def test_render_snippet_plain_and_colored():
    snippet = Snippet("Ahoj kůň světe", [(5, 8)])
    assert ui.render_snippet(snippet, color=False) == "Ahoj kůň světe"
    colored = ui.render_snippet(snippet, color=True)
    assert colored == f"Ahoj {ui._HIGHLIGHT}kůň{ui._RESET} světe"


def test_render_snippet_without_highlights_or_with_overlap():
    assert ui.render_snippet(Snippet("text", []), color=True) == "text"
    overlapping = Snippet("abcdef", [(0, 4), (2, 5)])
    colored = ui.render_snippet(overlapping, color=True)
    assert colored.count(ui._HIGHLIGHT) == 1


def test_display_path_relative_and_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ui.display_path(str(tmp_path / "a" / "b.txt")) == "a/b.txt"
    outside = Path(tmp_path.anchor) / "jinde" / "c.txt"
    assert ui.display_path(str(outside)).endswith("jinde/c.txt")


# CELÝ PROGRAM PŘES PYTHON -M


def _cli(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "semestralni_prace", *map(str, args)],
        check=False,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_full_workflow_through_python_dash_m(docs, index_path):
    indexed = _cli("index", docs, "--index", index_path)
    assert indexed.returncode == 0
    assert "3 documents indexed" in indexed.stdout

    found = _cli("search", "KŮŇ", "--index", index_path)
    assert found.returncode == 0
    assert "kun.txt" in found.stdout
    assert "kůň" in found.stdout

    write(docs / "nove.txt", "novy soubor")
    updated = _cli("update", docs, "--index", index_path)
    assert updated.returncode == 0
    assert "přidáno: 1" in updated.stdout

    bad = _cli("search", '"neuzavřená', "--index", index_path)
    assert bad.returncode == 1
    assert "Chyba:" in bad.stderr


def test_update_missing_folder(indexed, index_path, tmp_path, capsys):
    code, out, err = run(["update", tmp_path / "nic", "--index", index_path], capsys)
    assert code == 1
    assert out == ""
    assert err.startswith("Chyba:")


def test_search_corrupted_index(indexed, index_path, capsys):
    index_path.write_text("{ tohle není json", encoding="utf-8")
    code, _, err = run(["search", "python", "--index", index_path], capsys)
    assert code == 1
    assert err.startswith("Chyba:")


def test_update_modified_file_becoming_empty_is_skipped(indexed, index_path, capsys):
    write(indexed / "java.txt", "")
    code, _out, err = run(["update", indexed, "--index", index_path], capsys)
    assert code == 0
    assert "Přeskočeno souborů: 1" in err
    assert "java.txt" in err
    assert (
        "Nic nenalezeno." in run(["search", "java", "--index", index_path], capsys)[1]
    )


def test_search_colors_matches_on_terminal(indexed, index_path, monkeypatch, capsys):
    monkeypatch.setattr(ui, "_use_color", lambda no_color: not no_color)
    _, out, _ = run(["search", "python", "--index", index_path], capsys)
    assert ui._HIGHLIGHT in out
    _, out, _ = run(["search", "python", "--no-color", "--index", index_path], capsys)
    assert "\033[" not in out
