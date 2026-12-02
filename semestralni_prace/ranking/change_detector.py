"""Detekce novych, (ne)zmenenych a smazanych souboru oproti indexu."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from semestralni_prace.models import FileInfo
from semestralni_prace.ranking.changes import ChangeStatus
from semestralni_prace.ranking.errors import RankingError
from semestralni_prace.text_ui.text import fingerprint


def classify_file(
    path: Path | str,
    indexed_files: Mapping[str, FileInfo],
) -> tuple[ChangeStatus, FileInfo | None]:
    """Urci stav jednoho souboru na disku oproti zaznamu v indexu."""
    p = Path(path)
    norm_path = p.as_posix()
    existing = indexed_files.get(norm_path)

    if existing is None:
        return ChangeStatus.ADDED, fingerprint(p)

    try:
        st = p.stat()
    except OSError as exc:
        raise RankingError(
            f"Nelze precist metadata souboru {norm_path}: {exc}"
        ) from exc

    if st.st_size == existing.size and st.st_mtime == existing.mtime:
        return ChangeStatus.UNCHANGED, existing

    current_info = fingerprint(p)
    if current_info.sha256 == existing.sha256:
        return ChangeStatus.UNCHANGED, current_info

    return ChangeStatus.MODIFIED, current_info


def detect_changes(
    disk_paths: Iterable[Path | str],
    indexed_files: Mapping[str, FileInfo],
) -> dict[str, tuple[ChangeStatus, FileInfo | None]]:
    """Porovna seznam souboru na disku se soubory v indexu."""
    results: dict[str, tuple[ChangeStatus, FileInfo | None]] = {}
    seen_paths: set[str] = set()

    for raw_path in disk_paths:
        norm_path = Path(raw_path).as_posix()
        seen_paths.add(norm_path)
        status, info = classify_file(raw_path, indexed_files)
        results[norm_path] = (status, info)

    for indexed_path in indexed_files:
        if indexed_path not in seen_paths:
            results[indexed_path] = (ChangeStatus.DELETED, None)

    return results
