"""Inkrementalni aktualizace invertovaneho indexu podle zmen souboru na disku."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from semestralni_prace.index.inverted_index import InvertedIndex
from semestralni_prace.models import FileReadError
from semestralni_prace.ranking.change_detector import classify_file
from semestralni_prace.ranking.changes import ChangeStatus, UpdateSummary
from semestralni_prace.text_ui.text import read_text, tokenize


def update_index(
    index: InvertedIndex,
    disk_paths: Iterable[Path | str],
) -> UpdateSummary:
    """Provede inkrementalni aktualizaci indexu oproti aktualnim souborum na disku."""
    indexed_files = {info.path: info for info in index.documents.values()}
    changes = {}
    seen_paths: set[str] = set()

    added: list[str] = []
    modified: list[str] = []
    deleted: list[str] = []
    skipped: list[tuple[str, str]] = []
    unchanged = 0

    # Detekce po jednotlivých souborech umožní přeskočit vadný soubor
    # a přesto zpracovat všechny ostatní.
    for raw_path in disk_paths:
        norm_path = Path(raw_path).as_posix()
        seen_paths.add(norm_path)
        try:
            changes[norm_path] = classify_file(raw_path, indexed_files)
        except FileReadError as exc:
            skipped.append((norm_path, exc.reason))

    for indexed_path in indexed_files:
        if indexed_path not in seen_paths:
            changes[indexed_path] = (ChangeStatus.DELETED, None)

    for path, (status, info) in sorted(changes.items()):
        if status is ChangeStatus.UNCHANGED:
            unchanged += 1

        elif status is ChangeStatus.DELETED:
            doc_id = index.get_doc_id(path)
            if doc_id is not None:
                index.remove_document(doc_id)
            deleted.append(path)

        elif status is ChangeStatus.MODIFIED:
            doc_id = index.get_doc_id(path)
            if doc_id is not None:
                index.remove_document(doc_id)
            try:
                if info is not None:
                    tokens = tokenize(read_text(path))
                    index.add_document(info, tokens)
                modified.append(path)
            except FileReadError as exc:
                skipped.append((path, exc.reason))

        elif status is ChangeStatus.ADDED:
            try:
                if info is not None:
                    tokens = tokenize(read_text(path))
                    index.add_document(info, tokens)
                added.append(path)
            except FileReadError as exc:
                skipped.append((path, exc.reason))

    return UpdateSummary(
        added=tuple(added),
        modified=tuple(modified),
        deleted=tuple(deleted),
        skipped=tuple(skipped),
        unchanged=unchanged,
    )
