"""Společná logika pro CLI i GUI.

Rozhraní (ui.py) volá jen tyto funkce a nic jiného. Modul spojuje textovou
vrstvu (čtení, tokenizace, výřez) s indexem (část 2), dotazy (část 3)
a rankingem a aktualizací (část 4).

Rozhodnutí:
- soubor indexu je ve výchozím stavu seekr_index.json v aktuální složce,
  tedy mimo indexovanou složku, takže se nezaindexuje sám,
- indexují se soubory s příponou .txt včetně podsložek,
- cesty v indexu jsou absolutní (resolve), takže update funguje odkudkoli
  a výřez se vždy najde.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..index.inverted_index import InvertedIndex
from ..index.persistence import load_index, save_index
from ..models import FileReadError, IndexReport, SearchEngineError, SearchResult
from ..query.search import search as run_query
from ..ranking.bm25 import rank_documents
from ..ranking.changes import UpdateSummary
from ..ranking.index_updater import update_index
from .snippet import make_snippet
from .text import fingerprint, read_text, tokenize

DEFAULT_INDEX = Path("seekr_index.json")
EXTENSION = ".txt"
SNIPPET_WIDTH = 160

# Režimy řazení. Výchozí je relevance (BM25), ostatní jsou volitelné.
SORT_MODES = ("relevance", "count", "name", "date", "size", "length")
DEFAULT_SORT = "relevance"
# Přirozený směr: True = sestupně (nejvyšší, nejnovější, největší první).
_NATURAL_DESCENDING = {
    "relevance": True,
    "count": True,
    "name": False,
    "date": True,
    "size": True,
    "length": True,
}


class FolderNotFoundError(SearchEngineError):
    """Zadaná složka neexistuje nebo to není složka."""

    def __init__(self, path: object) -> None:
        self.path = str(path)
        super().__init__(f"{self.path}: složka neexistuje")


@dataclass
class UpdateReport:
    """Výsledek aktualizace: souhrn od části 4 + přeskočené nové soubory."""

    summary: UpdateSummary
    skipped: list[tuple[str, str]] = field(default_factory=list)
    seconds: float = 0.0


def collect_files(folder: Path | str) -> list[Path]:
    """Seřazený seznam .txt souborů ve složce (rekurzivně), s absolutními cestami."""
    root = Path(folder).resolve()
    if not root.is_dir():
        raise FolderNotFoundError(folder)
    return sorted(
        p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == EXTENSION
    )


def index_folder(
    folder: Path | str, index_path: Path | str = DEFAULT_INDEX
) -> IndexReport:
    """Zaindexuje složku od nuly a uloží index. Vadné soubory přeskočí."""
    start = time.perf_counter()
    report = IndexReport()
    index = InvertedIndex()

    for path in collect_files(folder):
        try:
            info = fingerprint(path)
            text = read_text(path)
        except FileReadError as exc:
            report.skipped.append((exc.path, exc.reason))
            continue
        index.add_document(info, tokenize(text))
        report.indexed += 1

    save_index(index, index_path)
    report.unique_words = index.vocab_size()
    report.seconds = time.perf_counter() - start
    return report


def search(
    query: str,
    index_path: Path | str = DEFAULT_INDEX,
    limit: int = 10,
    sort_by: str = DEFAULT_SORT,
    descending: bool | None = None,
) -> list[SearchResult]:
    """Najde dokumenty pro dotaz, seřadí je a doplní výřezy.

    sort_by: relevance (BM25, výchozí), count (počet výskytů hledaných slov),
        name (název souboru), date (čas změny), size (velikost souboru),
        length (počet slov v dokumentu).
    descending: None = přirozený směr režimu (u name vzestupně, jinak sestupně).
    Při shodě klíče rozhoduje vždy cesta vzestupně. SearchResult.score zůstává
    skóre BM25 bez ohledu na zvolené řazení.
    """
    if limit < 1:
        raise ValueError("limit musí být kladné číslo")
    if sort_by not in SORT_MODES:
        raise ValueError(
            f"neznámé řazení '{sort_by}', povolené: {', '.join(SORT_MODES)}"
        )

    index = load_index(index_path)
    found = run_query(query, index, tokenize)
    ranked = _rank(index, list(found.terms), found.doc_ids)
    if descending is None:
        descending = _NATURAL_DESCENDING[sort_by]
    ordered = _sort_results(index, ranked, found.terms, sort_by, descending)

    results = []
    for result in ordered[:limit]:  # výřez se čte jen u zobrazených výsledků
        results.append(replace(result, snippet=_snippet(result.path, found.terms)))
    return results


def update_folder(
    folder: Path | str, index_path: Path | str = DEFAULT_INDEX
) -> UpdateReport:
    """Aktualizuje index podle změn na disku a uloží ho, jen když se něco změnilo."""
    start = time.perf_counter()
    files = collect_files(folder)
    index = load_index(index_path)

    # update_index (část 4) zatím na vadném novém souboru spadne, proto nové
    # soubory předem ověříme. TODO: smazat, až to ošetří část 4.
    known = {info.path for info in index.documents.values()}
    usable: list[Path] = []
    skipped: list[tuple[str, str]] = []
    for path in files:
        if path.as_posix() not in known:
            try:
                read_text(path)
            except FileReadError as exc:
                skipped.append((exc.path, exc.reason))
                continue
        usable.append(path)

    summary = update_index(index, usable)
    if summary.added or summary.modified or summary.deleted:
        save_index(index, index_path)
    return UpdateReport(summary, skipped, time.perf_counter() - start)


def _rank(
    index: InvertedIndex, terms: list[str], doc_ids: set[int]
) -> list[SearchResult]:
    """Přeloží doc_id na cesty a spočítá BM25.

    TODO: patří spíš do části 4 (rank(index, terms, doc_ids)).
    """
    paths = {doc_id: index.get_info(doc_id).path for doc_id in doc_ids}
    doc_term_freqs: dict[str, dict[str, int]] = {}
    doc_lengths: dict[str, int] = {}
    for doc_id, path in paths.items():
        doc_lengths[path] = index.doc_length(doc_id)
        doc_term_freqs[path] = {
            term: len(index.get_postings(term)[doc_id])
            for term in terms
            if doc_id in index.get_postings(term)
        }
    doc_freqs = {term: len(index.get_postings(term)) for term in terms}

    return rank_documents(
        terms,
        list(paths.values()),
        doc_term_freqs,
        doc_freqs,
        doc_lengths,
        index.avg_doc_length(),
        index.doc_count(),
    )


def _sort_results(
    index: InvertedIndex,
    results: list[SearchResult],
    terms: tuple[str, ...],
    sort_by: str,
    descending: bool,
) -> list[SearchResult]:
    """Seřadí výsledky podle zvoleného režimu, při shodě podle cesty vzestupně."""

    def doc_id(result: SearchResult) -> int:
        found_id = index.get_doc_id(result.path)
        assert found_id is not None  # výsledek pochází z indexu
        return found_id

    keys: dict[str, Callable[[SearchResult], float | str]] = {
        "relevance": lambda r: r.score,
        "count": lambda r: sum(
            len(index.get_postings(term).get(doc_id(r), ())) for term in terms
        ),
        "name": lambda r: Path(r.path).name.lower(),
        "date": lambda r: index.get_info(doc_id(r)).mtime,
        "size": lambda r: index.get_info(doc_id(r)).size,
        "length": lambda r: index.doc_length(doc_id(r)),
    }
    # Dvě stabilní řazení: nejdřív podle cesty, pak podle klíče. Shody klíče tak
    # zůstanou seřazené podle cesty bez ohledu na směr (reverse zachovává stabilitu).
    by_path = sorted(results, key=lambda r: r.path)
    return sorted(by_path, key=keys[sort_by], reverse=descending)


def _snippet(path: str, terms: tuple[str, ...]):
    """Výřez ze souboru, nebo None, když se soubor mezitím změnil či zmizel."""
    try:
        return make_snippet(read_text(path), terms, SNIPPET_WIDTH)
    except FileReadError:
        return None
