import json
from pathlib import Path

import pytest

from semestralni_prace.index.errors import (
    CorruptIndexFileError,
    EmptyIndexFileError,
    ForeignIndexFileError,
    IndexFileError,
    UnsupportedIndexVersionError,
)
from semestralni_prace.index.inverted_index import InvertedIndex
from semestralni_prace.index.persistence import load_index, save_index
from semestralni_prace.models import FileInfo, Token

# tmp_path je docasna slozka, kterou pytest vyrobi pro kazdy test a pak smaze


@pytest.fixture
def index() -> InvertedIndex:
    """Index se dvema dokumenty."""
    result = InvertedIndex()
    result.add_document(
        FileInfo("a.txt", 10, 1.5, "hash-a"),
        [Token("python", 0), Token("je", 1), Token("python", 2)],
    )
    result.add_document(
        FileInfo("slozka/b.txt", 20, 2.5, "hash-b"),
        [Token("java", 0), Token("je", 1)],
    )
    return result


@pytest.fixture
def saved_data(index: InvertedIndex, tmp_path: Path) -> dict:
    """Ulozi index a vrati obsah souboru jako slovnik, aby ho test mohl pokazit."""
    save_index(index, tmp_path / "index.json")
    return json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))


def test_save_and_load_gives_same_index(index: InvertedIndex, tmp_path: Path) -> None:
    file = tmp_path / "index.json"

    save_index(index, file)
    loaded = load_index(file)

    assert loaded.postings == index.postings
    assert loaded.documents == index.documents
    assert loaded.lengths == index.lengths
    assert loaded.path_to_id == index.path_to_id
    assert loaded.doc_terms == index.doc_terms
    assert loaded.next_id == index.next_id


def test_loaded_index_keeps_working(index: InvertedIndex, tmp_path: Path) -> None:
    file = tmp_path / "index.json"
    save_index(index, file)

    loaded = load_index(file)

    assert loaded.get_postings("python") == {0: [0, 2]}
    assert loaded.avg_doc_length() == pytest.approx(2.5)

    new_id = loaded.add_document(FileInfo("c.txt", 1, 0.0, "x"), [])
    assert new_id == 2  # cisla dokumentu jsou po nacteni zase int, ne text


def test_empty_index_can_be_saved_and_loaded(tmp_path: Path) -> None:
    file = tmp_path / "index.json"

    save_index(InvertedIndex(), file)
    loaded = load_index(file)

    assert loaded.doc_count() == 0
    assert loaded.postings == {}


def test_document_without_words_survives(tmp_path: Path) -> None:
    file = tmp_path / "index.json"
    original = InvertedIndex()
    original.add_document(FileInfo("prazdny.txt", 0, 0.0, "x"), [])

    save_index(original, file)
    loaded = load_index(file)

    assert loaded.doc_count() == 1
    assert loaded.doc_length(0) == 0


def test_save_overwrites_old_file_and_leaves_no_tmp(
    index: InvertedIndex, tmp_path: Path
) -> None:
    file = tmp_path / "index.json"
    save_index(InvertedIndex(), file)

    save_index(index, file)

    assert load_index(file).doc_count() == 2
    assert not (tmp_path / "index.json.tmp").exists()


def test_save_into_missing_folder_raises(index: InvertedIndex, tmp_path: Path) -> None:
    with pytest.raises(IndexFileError, match="nelze ulozit"):
        save_index(index, tmp_path / "neexistuje" / "index.json")


def test_failed_save_keeps_old_file_and_removes_tmp(
    index: InvertedIndex, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "index.json"
    save_index(InvertedIndex(), file)

    def broken_dump(data: object, target: object) -> None:
        target.write('{"format": "seekr-')  # pulka zapsana
        raise OSError("disk je plny")

    # monkeypatch na chvili nahradi json.dump a po testu ho vrati zpet
    monkeypatch.setattr(json, "dump", broken_dump)

    with pytest.raises(IndexFileError, match="nelze ulozit"):
        save_index(index, file)

    assert load_index(file).doc_count() == 0  # puvodni prazdny index zustal
    assert not (tmp_path / "index.json.tmp").exists()


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(IndexFileError, match="nelze otevrit"):
        load_index(tmp_path / "neexistuje.json")


@pytest.mark.parametrize(
    "content, error",
    [
        ("", EmptyIndexFileError),
        ("   \n", EmptyIndexFileError),
        ('{"format": "seekr-index", "vers', CorruptIndexFileError),
        ('{"neco": 1}', ForeignIndexFileError),
        ("[1, 2, 3]", ForeignIndexFileError),
    ],
)
def test_bad_file_content_raises(
    content: str, error: type[IndexFileError], tmp_path: Path
) -> None:
    file = tmp_path / "index.json"
    file.write_text(content, encoding="utf-8")

    with pytest.raises(error):
        load_index(file)


def test_binary_file_raises(tmp_path: Path) -> None:
    file = tmp_path / "index.json"
    file.write_bytes(b"\xff\xfe\x00\x01")

    with pytest.raises(CorruptIndexFileError, match="UTF-8"):
        load_index(file)


def test_wrong_version_raises(saved_data: dict, tmp_path: Path) -> None:
    file = tmp_path / "index.json"
    saved_data["version"] = 999
    file.write_text(json.dumps(saved_data), encoding="utf-8")

    with pytest.raises(UnsupportedIndexVersionError, match="999"):
        load_index(file)


@pytest.mark.parametrize("missing", ["next_id", "documents", "postings"])
def test_missing_part_raises_corrupt(
    missing: str, saved_data: dict, tmp_path: Path
) -> None:
    file = tmp_path / "index.json"
    del saved_data[missing]
    file.write_text(json.dumps(saved_data), encoding="utf-8")

    with pytest.raises(CorruptIndexFileError):
        load_index(file)


def test_broken_document_record_raises_corrupt(
    saved_data: dict, tmp_path: Path
) -> None:
    file = tmp_path / "index.json"
    del saved_data["documents"]["0"]["sha256"]
    file.write_text(json.dumps(saved_data), encoding="utf-8")

    with pytest.raises(CorruptIndexFileError, match="struktur"):
        load_index(file)


def test_error_message_has_path_and_reason(tmp_path: Path) -> None:
    file = tmp_path / "index.json"
    file.write_text("", encoding="utf-8")

    with pytest.raises(EmptyIndexFileError) as error:
        load_index(file)

    assert "index.json" in str(error.value)
    assert "prazdny" in str(error.value)


@pytest.mark.parametrize(
    "field, value",
    [
        ("path", 5),
        ("sha256", None),
        ("size", "10"),
        ("mtime", "1.5"),
        ("length", "3"),
        ("length", True),
    ],
)
def test_wrong_type_in_document_raises_corrupt(
    field: str, value: object, saved_data: dict, tmp_path: Path
) -> None:
    file = tmp_path / "index.json"
    saved_data["documents"]["0"][field] = value
    file.write_text(json.dumps(saved_data), encoding="utf-8")

    with pytest.raises(CorruptIndexFileError, match="struktur"):
        load_index(file)


@pytest.mark.parametrize("positions", [5, "0", None, ["0"], [[]]])
def test_wrong_positions_raise_corrupt(
    positions: object, saved_data: dict, tmp_path: Path
) -> None:
    file = tmp_path / "index.json"
    saved_data["postings"]["python"]["0"] = positions
    file.write_text(json.dumps(saved_data), encoding="utf-8")

    with pytest.raises(CorruptIndexFileError, match="struktur"):
        load_index(file)


def test_posting_to_unknown_document_raises_corrupt(
    saved_data: dict, tmp_path: Path
) -> None:
    file = tmp_path / "index.json"
    saved_data["postings"]["python"]["99"] = [0]
    file.write_text(json.dumps(saved_data), encoding="utf-8")

    with pytest.raises(CorruptIndexFileError, match="struktur"):
        load_index(file)


def test_save_under_a_file_raises_index_error(
    index: InvertedIndex, tmp_path: Path
) -> None:
    # cast cesty je soubor, takze nejde zapsat ani smazat docasny soubor
    (tmp_path / "soubor.txt").write_text("x", encoding="utf-8")

    with pytest.raises(IndexFileError):
        save_index(index, tmp_path / "soubor.txt" / "index.json")


def test_remove_document_after_load(index: InvertedIndex, tmp_path: Path) -> None:
    file = tmp_path / "index.json"
    save_index(index, file)
    loaded = load_index(file)

    loaded.remove_document(0)

    assert "python" not in loaded.postings
    assert loaded.get_postings("je") == {1: [1]}
