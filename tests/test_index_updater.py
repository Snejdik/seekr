"""Testy pro aktualizaci indexu."""

from __future__ import annotations

from pathlib import Path

from semestralni_prace.index.inverted_index import InvertedIndex
from semestralni_prace.ranking.index_updater import update_index


def test_update_index_initial_and_no_changes(tmp_path: Path) -> None:
    f1 = tmp_path / "a.txt"
    f2 = tmp_path / "b.txt"
    f1.write_text("python programování", encoding="utf-8")
    f2.write_text("vyhledávač dokumentů", encoding="utf-8")

    index = InvertedIndex()

    first_summary = update_index(index, [f1, f2])
    assert first_summary.added == (f1.as_posix(), f2.as_posix())
    assert first_summary.modified == ()
    assert first_summary.deleted == ()
    assert first_summary.unchanged == 0
    assert index.doc_count() == 2

    id_a_before = index.get_doc_id(f1.as_posix())
    id_b_before = index.get_doc_id(f2.as_posix())

    second_summary = update_index(index, [f1, f2])
    assert second_summary.added == ()
    assert second_summary.modified == ()
    assert second_summary.deleted == ()
    assert second_summary.unchanged == 2

    assert index.get_doc_id(f1.as_posix()) == id_a_before
    assert index.get_doc_id(f2.as_posix()) == id_b_before


def test_update_index_handles_added_modified_deleted_and_unchanged(
    tmp_path: Path,
) -> None:
    unchanged = tmp_path / "unchanged.txt"
    modified = tmp_path / "modified.txt"
    deleted = tmp_path / "deleted.txt"

    unchanged.write_text("stálý obsah kočka", encoding="utf-8")
    modified.write_text("staré slovo", encoding="utf-8")
    deleted.write_text("smazané slovo", encoding="utf-8")

    index = InvertedIndex()
    update_index(index, [unchanged, modified, deleted])

    unchanged_id_before = index.get_doc_id(unchanged.as_posix())
    modified_id_before = index.get_doc_id(modified.as_posix())

    modified.write_text("nový text pes", encoding="utf-8")
    deleted.unlink()
    added = tmp_path / "added.txt"
    added.write_text("čerstvý dokument", encoding="utf-8")

    summary = update_index(index, [unchanged, modified, added])

    assert summary.added == (added.as_posix(),)
    assert summary.modified == (modified.as_posix(),)
    assert summary.deleted == (deleted.as_posix(),)
    assert summary.unchanged == 1
    assert index.doc_count() == 3

    assert index.get_doc_id(unchanged.as_posix()) == unchanged_id_before

    modified_id_after = index.get_doc_id(modified.as_posix())
    assert modified_id_after is not None
    assert modified_id_after != modified_id_before
    assert index.get_postings("stare") == {}
    assert modified_id_after in index.get_postings("pes")

    assert index.get_doc_id(deleted.as_posix()) is None
    assert index.get_postings("smazane") == {}


def test_update_index_skips_file_that_disappears_during_detection(
    tmp_path: Path,
) -> None:
    """Chyba detekce jednoho souboru nesmí zastavit aktualizaci ostatních."""
    vanished = tmp_path / "vanished.txt"
    good = tmp_path / "good.txt"
    vanished.write_text("brzy zmizí", encoding="utf-8")
    good.write_text("platný dokument", encoding="utf-8")
    paths = [vanished, good]
    vanished.unlink()

    index = InvertedIndex()
    summary = update_index(index, paths)

    assert summary.added == (good.as_posix(),)
    assert summary.modified == ()
    assert summary.deleted == ()
    assert summary.unchanged == 0
    assert len(summary.skipped) == 1
    skipped_path, reason = summary.skipped[0]
    assert skipped_path == vanished.as_posix()
    assert reason
    assert index.doc_count() == 1
    assert index.get_doc_id(good.as_posix()) is not None
