import pytest

from semestralni_prace.index.inverted_index import InvertedIndex
from semestralni_prace.models import FileInfo, Token


def make_info(path: str) -> FileInfo:
    """Vyrobi FileInfo s vymyslenymi udaji, v testech jde jen o cestu."""
    return FileInfo(path=path, size=1, mtime=0.0, sha256="x")


@pytest.fixture
def index() -> InvertedIndex:
    """Cisty prazdny index pro kazdy test."""
    return InvertedIndex()


def test_add_document_stores_positions(index: InvertedIndex) -> None:
    tokens = [
        Token("python", 0),
        Token("je", 1),
        Token("skvely", 2),
        Token("python", 3),
    ]

    index.add_document(make_info("a.txt"), tokens)

    assert index.get_postings("python") == {0: [0, 3]}
    assert index.get_postings("je") == {0: [1]}


def test_add_document_returns_increasing_ids(index: InvertedIndex) -> None:
    first = index.add_document(make_info("a.txt"), [Token("a", 0)])
    second = index.add_document(make_info("b.txt"), [Token("b", 0)])

    assert first == 0
    assert second == 1


def test_unknown_term_returns_empty(index: InvertedIndex) -> None:
    assert index.get_postings("java") == {}


def test_looking_up_unknown_term_does_not_create_it(index: InvertedIndex) -> None:
    index.get_postings("java")

    assert "java" not in index.postings


def test_remove_document_keeps_shared_term_and_drops_empty_one(
    index: InvertedIndex,
) -> None:
    index.add_document(make_info("a.txt"), [Token("python", 0), Token("je", 1)])
    index.add_document(make_info("b.txt"), [Token("java", 0), Token("je", 1)])

    index.remove_document(0)

    assert index.get_postings("python") == {}
    assert "python" not in index.postings  # nezustal ani jako prazdny zaznam
    assert index.get_postings("je") == {1: [1]}  # sdilene slovo zustane
    assert index.get_postings("java") == {1: [0]}
    assert index.doc_count() == 1
    assert index.get_doc_id("a.txt") is None


def test_remove_unknown_document_does_nothing(index: InvertedIndex) -> None:
    index.add_document(make_info("a.txt"), [Token("a", 0)])

    index.remove_document(99)

    assert index.doc_count() == 1
    assert index.get_postings("a") == {0: [0]}


def test_removed_id_is_not_reused(index: InvertedIndex) -> None:
    index.add_document(make_info("a.txt"), [Token("a", 0)])
    index.remove_document(0)

    new_id = index.add_document(make_info("b.txt"), [Token("b", 0)])

    assert new_id == 1


def test_same_path_replaces_old_document(index: InvertedIndex) -> None:
    index.add_document(make_info("a.txt"), [Token("stare", 0)])

    new_id = index.add_document(make_info("a.txt"), [Token("nove", 0)])

    assert index.doc_count() == 1
    assert index.get_postings("stare") == {}
    assert index.get_postings("nove") == {new_id: [0]}
    assert index.get_doc_id("a.txt") == new_id


def test_doc_count(index: InvertedIndex) -> None:
    index.add_document(make_info("a.txt"), [Token("a", 0)])
    index.add_document(make_info("b.txt"), [Token("b", 0)])

    assert index.doc_count() == 2


def test_vocab_size_counts_each_word_once(index: InvertedIndex) -> None:
    assert index.vocab_size() == 0

    index.add_document(make_info("a.txt"), [Token("python", 0), Token("je", 1)])
    index.add_document(make_info("b.txt"), [Token("java", 0), Token("je", 1)])
    assert index.vocab_size() == 3  # python, java, je (je je v obou dokumentech)

    index.remove_document(0)
    assert index.vocab_size() == 2  # python zmizel, je a java zustaly


def test_doc_length_and_average(index: InvertedIndex) -> None:
    a = index.add_document(make_info("a.txt"), [Token("x", i) for i in range(4)])
    b = index.add_document(make_info("b.txt"), [Token("y", i) for i in range(3)])

    assert index.doc_length(a) == 4
    assert index.doc_length(b) == 3
    assert index.avg_doc_length() == pytest.approx(3.5)


def test_average_of_empty_index_is_zero(index: InvertedIndex) -> None:
    assert index.avg_doc_length() == 0.0


def test_document_without_words(index: InvertedIndex) -> None:
    doc_id = index.add_document(make_info("a.txt"), [])

    assert index.doc_length(doc_id) == 0
    assert index.doc_count() == 1
    assert index.get_info(doc_id).path == "a.txt"


def test_doc_terms_follow_add_and_remove(index: InvertedIndex) -> None:
    index.add_document(make_info("a.txt"), [Token("x", 0), Token("x", 1)])
    index.add_document(make_info("b.txt"), [Token("y", 0)])

    assert index.doc_terms == {0: {"x"}, 1: {"y"}}

    index.remove_document(0)

    assert index.doc_terms == {1: {"y"}}
