"""Testy service.py: indexace, hledání a aktualizace nad dočasnou složkou."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from semestralni_prace.index.errors import CorruptIndexFileError, IndexFileError
from semestralni_prace.models import SearchEngineError
from semestralni_prace.query.errors import QueryError
from semestralni_prace.text_ui import service
from semestralni_prace.text_ui.service import FolderNotFoundError


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def names(paths) -> list[str]:
    return sorted(Path(p).name for p in paths)


def found(query: str, index_path: Path, **kwargs) -> list[str]:
    return [Path(r.path).name for r in service.search(query, index_path, **kwargs)]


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
def indexed(docs: Path, index_path: Path) -> Path:
    service.index_folder(docs, index_path)
    return docs


# COLLECT FILES


def test_collect_files_only_txt_recursive_sorted_absolute(docs):
    """Jen .txt (i velkou příponou), rekurzivně, seřazeně, s absolutními cestami."""
    write(docs / "poznamky.md", "python")
    write(docs / "UPPER.TXT", "velka pripona")
    files = service.collect_files(docs)
    assert names(files) == ["UPPER.TXT", "java.txt", "kun.txt", "python.txt"]
    assert files == sorted(files)
    assert all(p.is_absolute() for p in files)


def test_collect_files_empty_folder(tmp_path):
    assert service.collect_files(tmp_path) == []


def test_collect_files_missing_folder(tmp_path):
    with pytest.raises(FolderNotFoundError):
        service.collect_files(tmp_path / "neexistuje")


def test_collect_files_path_is_a_file(docs):
    with pytest.raises(FolderNotFoundError):
        service.collect_files(docs / "python.txt")


def test_folder_error_is_search_engine_error(tmp_path):
    with pytest.raises(SearchEngineError):
        service.collect_files(tmp_path / "neexistuje")


# INDEX FOLDER


def test_index_folder_report_and_index_file(docs, index_path):
    report = service.index_folder(docs, index_path)
    assert report.indexed == 3
    assert report.skipped == []
    assert report.unique_words > 0
    assert report.seconds >= 0
    assert index_path.exists()


def test_index_folder_skips_bad_files_with_reason(docs, index_path):
    """Prázdný, binární a špatně kódovaný soubor se přeskočí a nese důvod."""
    write(docs / "prazdny.txt", "")
    (docs / "binarni.txt").write_bytes(b"a\x00b")
    (docs / "cp1250.txt").write_bytes("Příliš žluťoučký".encode("cp1250"))
    report = service.index_folder(docs, index_path)
    assert report.indexed == 3
    assert names(path for path, _ in report.skipped) == [
        "binarni.txt",
        "cp1250.txt",
        "prazdny.txt",
    ]
    assert all(reason for _, reason in report.skipped)


def test_index_folder_empty_folder(tmp_path, index_path):
    folder = tmp_path / "prazdna"
    folder.mkdir()
    report = service.index_folder(folder, index_path)
    assert report.indexed == 0
    assert report.unique_words == 0
    assert found("python", index_path) == []


def test_index_folder_document_without_words(docs, index_path):
    """Soubor jen s interpunkcí se zaindexuje, i když nemá žádná slova."""
    write(docs / "interpunkce.txt", "!!! ... ???")
    report = service.index_folder(docs, index_path)
    assert report.indexed == 4


def test_index_folder_missing_folder(tmp_path, index_path):
    """Neexistující složka vyvolá chybu a soubor indexu se nevytvoří."""
    with pytest.raises(FolderNotFoundError):
        service.index_folder(tmp_path / "neexistuje", index_path)
    assert not index_path.exists()


def test_index_folder_twice_gives_same_result(docs, index_path):
    first = service.index_folder(docs, index_path)
    second = service.index_folder(docs, index_path)
    assert (first.indexed, first.unique_words) == (second.indexed, second.unique_words)


# SEARCH


def test_search_single_word_with_snippet(indexed, index_path):
    results = service.search("generators", index_path)
    assert [Path(r.path).name for r in results] == ["python.txt"]
    snippet = results[0].snippet
    assert snippet is not None
    assert [snippet.text[a:b] for a, b in snippet.highlights] == ["generators"]


def test_search_results_have_absolute_paths(indexed, index_path):
    assert all(Path(r.path).is_absolute() for r in service.search("python", index_path))


def test_search_ignores_diacritics_and_case(indexed, index_path):
    assert found("KŮŇ", index_path) == ["kun.txt"]
    assert found("kun", index_path) == ["kun.txt"]


def test_search_highlights_original_text_with_diacritics(indexed, index_path):
    """Zvýrazní se původní tvar (kůň), i když se hledalo bez diakritiky."""
    snippet = service.search("kun", index_path)[0].snippet
    assert snippet is not None
    assert [snippet.text[a:b] for a, b in snippet.highlights] == ["kůň"]


def test_search_implicit_and(indexed, index_path):
    assert found("python generators", index_path) == ["python.txt"]
    assert found("python kun", index_path) == []


def test_search_or(indexed, index_path):
    assert sorted(found("generators OR kun", index_path)) == ["kun.txt", "python.txt"]


def test_search_exclusion(indexed, index_path):
    assert found("python -java", index_path) == ["python.txt"]


def test_search_phrase(indexed, index_path):
    assert found('"python is"', index_path) == ["python.txt"]
    assert found('"is python"', index_path) == []


def test_search_no_match(indexed, index_path):
    assert found("neexistuje", index_path) == []


def test_search_sorted_by_relevance_not_by_name(tmp_path, index_path):
    """Výchozí řazení je podle skóre BM25, ne podle názvu souboru."""
    folder = tmp_path / "rel"
    write(folder / "a.txt", "python other other other other")
    write(folder / "b.txt", "python python python python other")
    write(folder / "c.txt", "nic podobneho")
    service.index_folder(folder, index_path)
    results = service.search("python", index_path)
    assert [Path(r.path).name for r in results] == ["b.txt", "a.txt"]
    assert results[0].score > results[1].score


def test_search_equal_scores_sorted_by_path(tmp_path, index_path):
    """Při stejném skóre rozhoduje cesta vzestupně, pořadí je tedy stabilní."""
    folder = tmp_path / "shoda"
    write(folder / "b.txt", "python slovo")
    write(folder / "a.txt", "python slovo")
    write(folder / "c.txt", "jiny text")
    service.index_folder(folder, index_path)
    assert found("python", index_path) == ["a.txt", "b.txt"]


def test_search_limit(indexed, index_path):
    assert len(service.search("python OR java OR kun", index_path, limit=2)) == 2


@pytest.mark.parametrize("limit", [0, -1])
def test_search_invalid_limit(indexed, index_path, limit):
    with pytest.raises(ValueError):
        service.search("python", index_path, limit=limit)


@pytest.mark.parametrize(
    "query",
    ["", "   ", "-java", '"neuzavřená', '""', "python OR", "OR python", "python -"],
)
def test_search_bad_query(indexed, index_path, query):
    with pytest.raises(QueryError):
        service.search(query, index_path)


def test_search_missing_index_file(tmp_path):
    with pytest.raises(IndexFileError):
        service.search("python", tmp_path / "neexistuje.json")


def test_search_corrupt_index_file(tmp_path):
    broken = tmp_path / "rozbity.json"
    broken.write_text("{ tohle neni json", encoding="utf-8")
    with pytest.raises(CorruptIndexFileError):
        service.search("python", broken)


def test_search_snippet_is_none_when_file_disappeared(indexed, index_path):
    """Soubor smazaný po indexaci zůstane ve výsledcích, jen bez výřezu."""
    (indexed / "python.txt").unlink()
    results = service.search("generators", index_path)
    assert [Path(r.path).name for r in results] == ["python.txt"]
    assert results[0].snippet is None


# UPDATE FOLDER


def test_update_without_changes_does_not_save(indexed, index_path, monkeypatch):
    """Bez změn na disku se index znovu neukládá."""
    saved = []
    monkeypatch.setattr(service, "save_index", lambda *args: saved.append(args))
    report = service.update_folder(indexed, index_path)
    assert report.summary.added == ()
    assert report.summary.modified == ()
    assert report.summary.deleted == ()
    assert report.summary.unchanged == 3
    assert saved == []


def test_update_touched_file_with_same_content_is_unchanged(indexed, index_path):
    """Změněný čas úpravy bez změny obsahu není změna (rozhoduje SHA-256)."""
    target = indexed / "java.txt"
    os.utime(target, (1_000_000_000, 1_000_000_000))
    report = service.update_folder(indexed, index_path)
    assert report.summary.modified == ()
    assert report.summary.unchanged == 3


def test_update_added_file(indexed, index_path):
    write(indexed / "nove.txt", "zcela novy dokument o pythonu")
    report = service.update_folder(indexed, index_path)
    assert names(report.summary.added) == ["nove.txt"]
    assert report.summary.unchanged == 3
    assert found("novy", index_path) == ["nove.txt"]


def test_update_modified_file_changes_only_that_file(indexed, index_path):
    write(indexed / "java.txt", "Teď je tu úplně jiný text o rustu.")
    report = service.update_folder(indexed, index_path)
    assert names(report.summary.modified) == ["java.txt"]
    assert report.summary.unchanged == 2
    assert found("rustu", index_path) == ["java.txt"]
    assert found("language", index_path) == []
    assert found("generators", index_path) == ["python.txt"]


def test_update_deleted_file_disappears_from_results(indexed, index_path):
    (indexed / "sub" / "kun.txt").unlink()
    report = service.update_folder(indexed, index_path)
    assert names(report.summary.deleted) == ["kun.txt"]
    assert report.summary.unchanged == 2
    assert found("kun", index_path) == []


def test_update_saves_when_something_changed(indexed, index_path, monkeypatch):
    saved = []
    original = service.save_index
    monkeypatch.setattr(
        service, "save_index", lambda *args: (saved.append(args), original(*args))
    )
    write(indexed / "nove.txt", "novy obsah")
    service.update_folder(indexed, index_path)
    assert len(saved) == 1


def test_update_second_run_finds_nothing_new(indexed, index_path):
    write(indexed / "nove.txt", "novy obsah")
    service.update_folder(indexed, index_path)
    report = service.update_folder(indexed, index_path)
    assert report.summary.added == ()
    assert report.summary.unchanged == 4


def test_update_bad_new_files_are_skipped_not_fatal(indexed, index_path):
    """Vadné nové soubory se přeskočí a dobrý soubor se přesto zaindexuje."""
    write(indexed / "prazdny.txt", "")
    (indexed / "binarni.txt").write_bytes(b"a\x00b")
    write(indexed / "dobry.txt", "dobry novy soubor")
    report = service.update_folder(indexed, index_path)
    assert names(report.summary.added) == ["dobry.txt"]
    assert names(path for path, _ in report.skipped) == ["binarni.txt", "prazdny.txt"]
    assert found("dobry", index_path) == ["dobry.txt"]


def test_update_missing_index_file(docs, tmp_path):
    with pytest.raises(IndexFileError):
        service.update_folder(docs, tmp_path / "neexistuje.json")


def test_update_missing_folder(indexed, index_path, tmp_path):
    with pytest.raises(FolderNotFoundError):
        service.update_folder(tmp_path / "neexistuje", index_path)


def test_update_indexed_file_becomes_empty(indexed, index_path):
    """Soubor, který se stal prázdným, zmizí z hledání a update nespadne."""
    write(indexed / "java.txt", "")
    service.update_folder(indexed, index_path)
    assert found("language", index_path) == []


# ŘAZENÍ


@pytest.fixture
def sorted_docs(tmp_path: Path, index_path: Path) -> Path:
    """a: nejkratší a nejstarší, b: nejdelší a nejnovější, c: uprostřed."""
    folder = tmp_path / "razeni"
    files = {
        "a.txt": ("python", 1_000_000_000),
        "b.txt": ("python python python filler words here more", 1_000_000_300),
        "c.txt": ("python python other", 1_000_000_200),
        "d.txt": ("nic podobneho", 1_000_000_100),
    }
    for name, (text, mtime) in files.items():
        path = write(folder / name, text)
        os.utime(path, (mtime, mtime))
    service.index_folder(folder, index_path)
    return folder


@pytest.mark.parametrize(
    ("sort_by", "expected"),
    [
        ("count", ["b.txt", "c.txt", "a.txt"]),
        ("name", ["a.txt", "b.txt", "c.txt"]),
        ("date", ["b.txt", "c.txt", "a.txt"]),
        ("size", ["b.txt", "c.txt", "a.txt"]),
        ("length", ["b.txt", "c.txt", "a.txt"]),
    ],
)
def test_sort_modes_natural_direction(sorted_docs, index_path, sort_by, expected):
    assert found("python", index_path, sort_by=sort_by) == expected


def test_sort_default_is_relevance(sorted_docs, index_path):
    default = found("python", index_path)
    assert default == found("python", index_path, sort_by="relevance")
    scores = [r.score for r in service.search("python", index_path)]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.parametrize(
    ("sort_by", "expected"),
    [
        ("count", ["a.txt", "c.txt", "b.txt"]),
        ("name", ["c.txt", "b.txt", "a.txt"]),
        ("date", ["a.txt", "c.txt", "b.txt"]),
        ("size", ["a.txt", "c.txt", "b.txt"]),
    ],
)
def test_sort_reversed_direction(sorted_docs, index_path, sort_by, expected):
    assert (
        found("python", index_path, sort_by=sort_by, descending=sort_by == "name")
        == expected
    )


@pytest.mark.parametrize("descending", [True, False])
def test_sort_ties_are_ordered_by_path(tmp_path, index_path, descending):
    """Shoda klíče řazení se řeší cestou vzestupně v obou směrech."""
    folder = tmp_path / "shoda"
    write(folder / "y.txt", "python")
    write(folder / "x.txt", "python")
    write(folder / "z.txt", "jiny text")
    service.index_folder(folder, index_path)
    result = found("python", index_path, sort_by="count", descending=descending)
    assert result == ["x.txt", "y.txt"]


def test_sort_limit_applies_after_sorting(sorted_docs, index_path):
    """Limit se použije až po seřazení, vrací tedy první výsledek řazení."""
    assert found("python", index_path, sort_by="size", limit=1) == ["b.txt"]


def test_sort_keeps_score_as_bm25_and_snippet(sorted_docs, index_path):
    """Změna řazení nemění zobrazené skóre BM25 ani výřezy."""
    by_size = {r.path: r for r in service.search("python", index_path, sort_by="size")}
    by_relevance = {r.path: r for r in service.search("python", index_path)}
    assert {p: r.score for p, r in by_size.items()} == {
        p: r.score for p, r in by_relevance.items()
    }
    assert all(r.snippet is not None for r in by_size.values())


def test_sort_unknown_mode_is_checked_before_loading_index(tmp_path):
    """Neznámý režim řazení selže hned, ještě před načtením indexu."""
    with pytest.raises(ValueError):
        service.search("python", tmp_path / "neexistuje.json", sort_by="barva")


def test_sort_modes_constant():
    assert service.DEFAULT_SORT == "relevance"
    assert service.DEFAULT_SORT in service.SORT_MODES
