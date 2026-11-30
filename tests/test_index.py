from semestralni_prace.index.inverted_index import InvertedIndex
from semestralni_prace.models import Token


def test_add_document_stores_positions():
    index = InvertedIndex()
    tokens = [
        Token("python", 0),
        Token("je", 1),
        Token("skvely", 2),
        Token("python", 3),
    ]
    index.add_document(0, "a.txt", tokens)

    assert index.get_postings("python") == {0: [0, 3]}
    assert index.get_postings("je") == {0: [1]}


def test_unknown_term_returns_empty():
    index = InvertedIndex()
    assert index.get_postings("java") == {}


def test_remove_document_keeps_shared_term_and_drops_empty_one():
    index = InvertedIndex()
    index.add_document(0, "a.txt", [Token("python", 0), Token("je", 1)])
    index.add_document(1, "b.txt", [Token("java", 0), Token("je", 1)])

    index.remove_document(0)

    assert index.get_postings("python") == {}  # slovo jen z dokumentu 0 zmizí
    assert "python" not in index.postings  # a není tam ani jako prázdný záznam
    assert index.get_postings("je") == {1: [1]}  # sdílené slovo zůstane
    assert index.get_postings("java") == {1: [0]}
    assert index.doc_count() == 1


def test_remove_unknown_document_does_nothing():
    index = InvertedIndex()
    index.add_document(0, "a.txt", [Token("a", 0)])

    index.remove_document(99)

    assert index.doc_count() == 1
    assert index.get_postings("a") == {0: [0]}


def test_doc_count():
    index = InvertedIndex()
    index.add_document(0, "a.txt", [Token("a", 0)])
    index.add_document(1, "b.txt", [Token("b", 0)])
    assert index.doc_count() == 2
