"""Testy pro detekci zmen souboru."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from semestralni_prace.ranking.change_detector import classify_file, detect_changes
from semestralni_prace.ranking.changes import ChangeStatus
from semestralni_prace.ranking.errors import RankingError
from semestralni_prace.text_ui.text import fingerprint


def test_detect_changes_added_modified_deleted_unchanged(tmp_path: Path) -> None:
    """Overeni rozpoznani vsech 4 stavu souboru."""
    unchanged_file = tmp_path / "unchanged.txt"
    modified_file = tmp_path / "modified.txt"
    deleted_file = tmp_path / "deleted.txt"
    added_file = tmp_path / "added.txt"

    unchanged_file.write_text("stejny obsah", encoding="utf-8")
    modified_file.write_text("puvodni text", encoding="utf-8")
    deleted_file.write_text("brzy zmizi", encoding="utf-8")

    indexed_files = {
        unchanged_file.as_posix(): fingerprint(unchanged_file),
        modified_file.as_posix(): fingerprint(modified_file),
        deleted_file.as_posix(): fingerprint(deleted_file),
    }

    modified_file.write_text("novy upraveny text", encoding="utf-8")
    deleted_file.unlink()
    added_file.write_text("novy soubor", encoding="utf-8")

    changes = detect_changes(
        disk_paths=[unchanged_file, modified_file, added_file],
        indexed_files=indexed_files,
    )

    assert changes[unchanged_file.as_posix()][0] == ChangeStatus.UNCHANGED
    assert changes[modified_file.as_posix()][0] == ChangeStatus.MODIFIED
    assert changes[deleted_file.as_posix()] == (ChangeStatus.DELETED, None)
    assert changes[added_file.as_posix()][0] == ChangeStatus.ADDED


def test_classify_file_same_content_different_mtime_is_unchanged(
    tmp_path: Path,
) -> None:
    """Soubor je UNCHANGED i kdyz se zmeni mtime, pokud SHA-256 zustane stejne."""
    doc = tmp_path / "note.txt"
    doc.write_text("nemenny obsah", encoding="utf-8")
    original_info = fingerprint(doc)

    os.utime(doc, (original_info.mtime + 60, original_info.mtime + 60))

    status, info = classify_file(doc, {doc.as_posix(): original_info})

    assert status == ChangeStatus.UNCHANGED
    assert info is not None
    assert info.sha256 == original_info.sha256


def test_classify_file_missing_indexed_file_raises_ranking_error(
    tmp_path: Path,
) -> None:
    """Pokud soubor v indexu je, ale pri cteni metadat zmizi, vyhodi RankingError."""
    ghost = tmp_path / "ghost.txt"
    ghost.write_text("duch", encoding="utf-8")
    indexed = {ghost.as_posix(): fingerprint(ghost)}
    ghost.unlink()

    with pytest.raises(RankingError):
        classify_file(ghost, indexed)
