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
# tři konstanty, kam se ukládá index a jak dlouhý je výřez, když bude změna, tak na jednom místě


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
    root = Path(
        folder
    ).resolve()  # převede zadanou složku na absolutní cestu, protože cesty v indexu jsou absolutní
    if not root.is_dir():
        raise FolderNotFoundError(folder)  # pokud není složka - vyhodí error
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower()
        == EXTENSION  # rglob - projde složku s podsložkami a nechá soubory s příponou .txt, seřazené abecedně
    )


def index_folder(
    folder: Path | str, index_path: Path | str = DEFAULT_INDEX
) -> IndexReport:
    """Zaindexuje složku od nuly a uloží index. Vadné soubory přeskočí."""
    start = time.perf_counter()
    report = IndexReport()
    index = InvertedIndex()

    for path in collect_files(
        folder
    ):  # pro každý soubor zavolá fingerprint a read_text
        try:
            info = fingerprint(path)
            text = read_text(path)
        except FileReadError as exc:  # v případě selhání čtení zachytí error, zapíše se soubor do report.skipped s důvodem a pokračujeme, díky tomu program nespadne
            report.skipped.append((exc.path, exc.reason))
            continue
        index.add_document(
            info, tokenize(text)
        )  # úspěšný soubor rozdělí tokenize na tokeny a předá indexu
        report.indexed += 1

    save_index(index, index_path)  # index uloží na disk a spočítá unikátní slova a čas
    report.unique_words = len(index.postings)
    report.seconds = time.perf_counter() - start
    return report


def search(
    query: str,
    index_path: Path | str = DEFAULT_INDEX,
    limit: int = 10,
) -> list[SearchResult]:
    """Najde dokumenty pro dotaz, seřadí je podle BM25 a doplní výřezy."""
    if limit < 1:
        raise ValueError("limit musí být kladné číslo")

    index = load_index(
        index_path
    )  # načtení indexu, přečte soubor z disku. Při hledání se čte jen index
    found = run_query(
        query, index, tokenize
    )  # převede text dotazu na strom a vyhodnotí. Vrátí množinu čísel dokumentů (doc_ids) a seznam hledaných slov (terms).
    # zadaný dotaz prochází funkcí tokenize (KŮŇ -> kun)
    ranked = _rank(
        index, list(found.terms), found.doc_ids
    )  # pro každý nalezený dokument sestaví údaje pro BM25 (četnost slova, v kolika dokumentech je slovo, ...)

    results = []
    for result in ranked[:limit]:  # výřez se čte jen u zobrazených výsledků
        results.append(replace(result, snippet=_snippet(result.path, found.terms)))
    return results


# z prvních limit výsledků se přečte soubor a vyřízne text kolem shody - doplní výřez do výsledku - searchresult je zmrazený


def update_folder(
    folder: Path | str, index_path: Path | str = DEFAULT_INDEX
) -> UpdateReport:
    """Aktualizuje index podle změn na disku a uloží ho, jen když se něco změnilo."""
    start = time.perf_counter()
    files = collect_files(folder)
    index = load_index(index_path)

    # soubory předem ověříme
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

    summary = update_index(
        index, usable
    )  # porovná disk s indexem a vrátí, co je nové, změněné, smazané a nezměněné
    if summary.added or summary.modified or summary.deleted:
        save_index(index, index_path)
    return UpdateReport(summary, skipped, time.perf_counter() - start)


# pokud se cokoli změnilo, index uloží. Beze změn se na disk nezapisuje


def _rank(
    index: InvertedIndex, terms: list[str], doc_ids: set[int]
) -> list[SearchResult]:
    """Přeloží doc_id na cesty a spočítá BM25."""
    paths = {
        doc_id: index.get_info(doc_id).path for doc_id in doc_ids
    }  # get_info(doc_id).path - ranking pracuje s cestami
    doc_term_freqs: dict[str, dict[str, int]] = {}
    doc_lengths: dict[str, int] = {}
    for doc_id, path in paths.items():
        doc_lengths[path] = index.doc_length(
            doc_id
        )  # délka dokumentů (počet tokenů) uložená pod cestou
        doc_term_freqs[path] = {
            term: len(index.get_postings(term)[doc_id])
            for term in terms
            if doc_id in index.get_postings(term)
        }
    doc_freqs = {
        term: len(index.get_postings(term)) for term in terms
    }  # v kolika dokumentech je slovo

    return rank_documents(  # zavolá se i s průměrnou délkou dokumentu, celkovým počtem dokumentů. Vrátí seřazený seznam
        terms,
        list(paths.values()),
        doc_term_freqs,
        doc_freqs,
        doc_lengths,
        index.avg_doc_length(),
        index.doc_count(),
    )


def _snippet(path: str, terms: tuple[str, ...]):
    """Výřez ze souboru, nebo None, když se soubor mezitím změnil či zmizel."""
    try:
        return make_snippet(read_text(path), terms, SNIPPET_WIDTH)
    except FileReadError:
        return None
