from semestralni_prace.index.inverted_index import InvertedIndex
from semestralni_prace.models import FileInfo, Token


def info(path):
    """Vyrobí FileInfo s vymyšlenými údaji, v testech jde jen o cestu."""
    return FileInfo(path=path, size=1, mtime=0.0, sha256="x")


def test_add_document_stores_positions():
    index = InvertedIndex()
    tokens = [
        Token("python", 0),
        Token("je", 1),
        Token("skvely", 2),
        Token("python", 3),
    ]
    index.add_document(info("a.txt"), tokens)

    assert index.get_postings("python") == {0: [0, 3]}
    assert index.get_postings("je") == {0: [1]}


def test_add_document_returns_increasing_ids():
    index = InvertedIndex()
    assert index.add_document(info("a.txt"), [Token("a", 0)]) == 0
    assert index.add_document(info("b.txt"), [Token("b", 0)]) == 1


def test_unknown_term_returns_empty():
    index = InvertedIndex()
    assert index.get_postings("java") == {}


def test_remove_document_keeps_shared_term_and_drops_empty_one():
    index = InvertedIndex()
    index.add_document(info("a.txt"), [Token("python", 0), Token("je", 1)])
    index.add_document(info("b.txt"), [Token("java", 0), Token("je", 1)])

    index.remove_document(0)

    assert index.get_postings("python") == {}  # slovo jen z dokumentu 0 zmizí
    assert "python" not in index.postings  # a není tam ani jako prázdný záznam
    assert index.get_postings("je") == {1: [1]}  # sdílené slovo zůstane
    assert index.get_postings("java") == {1: [0]}
    assert index.doc_count() == 1
    assert index.get_doc_id("a.txt") is None  # zmizela i mapa cest


def test_remove_unknown_document_does_nothing():
    index = InvertedIndex()
    index.add_document(info("a.txt"), [Token("a", 0)])

    index.remove_document(99)

    assert index.doc_count() == 1
    assert index.get_postings("a") == {0: [0]}


def test_removed_id_is_not_reused():
    index = InvertedIndex()
    index.add_document(info("a.txt"), [Token("a", 0)])
    index.remove_document(0)
    assert index.add_document(info("b.txt"), [Token("b", 0)]) == 1


def test_same_path_replaces_old_document():
    index = InvertedIndex()
    index.add_document(info("a.txt"), [Token("stare", 0)])
    new_id = index.add_document(info("a.txt"), [Token("nove", 0)])

    assert index.doc_count() == 1
    assert index.get_postings("stare") == {}
    assert index.get_postings("nove") == {new_id: [0]}
    assert index.get_doc_id("a.txt") == new_id


def test_doc_count():
    index = InvertedIndex()
    index.add_document(info("a.txt"), [Token("a", 0)])
    index.add_document(info("b.txt"), [Token("b", 0)])
    assert index.doc_count() == 2


def test_doc_length_and_average():
    index = InvertedIndex()
    a = index.add_document(info("a.txt"), [Token("x", 0)] * 4)
    b = index.add_document(info("b.txt"), [Token("y", 0)] * 3)

    assert index.doc_length(a) == 4
    assert index.doc_length(b) == 3
    assert index.avg_doc_length() == 3.5


def test_average_of_empty_index_is_zero():
    assert InvertedIndex().avg_doc_length() == 0.0


def test_document_without_words():
    index = InvertedIndex()
    doc_id = index.add_document(info("a.txt"), [])

    assert index.doc_length(doc_id) == 0
    assert index.doc_count() == 1
    assert index.get_info(doc_id).path == "a.txt"
