"""Dotaz jako text -> doc_ids a hledaná slova, s atrapou indexu i tokenizeru."""

from collections import defaultdict

import pytest

from semestralni_prace.models import Token
from semestralni_prace.query.errors import QueryError
from semestralni_prace.query.search import search


def stub_tokenize(text: str) -> list[Token]:
    return [Token(w, i) for i, w in enumerate(text.lower().split())]


class FakeIndex:
    def __init__(self, docs: dict[int, str]) -> None:
        self._postings: dict[str, dict[int, list[int]]] = defaultdict(dict)
        for doc_id, text in docs.items():
            for token in stub_tokenize(text):
                self._postings[token.term].setdefault(doc_id, []).append(token.position)

    def get_postings(self, term):
        return self._postings.get(term, {})


DOCS = {
    1: "python generator a iterator v python",
    2: "java iterator tutorial",
    3: "python a java srovnani",
    4: "learning python",
    5: "generator basics",
}


@pytest.fixture
def index():
    return FakeIndex(DOCS)


@pytest.mark.parametrize(
    "query, expected",
    [
        ("python", {1, 3, 4}),
        ("PYTHON", {1, 3, 4}),
        ("python iterator", {1}),
        ("python OR java", {1, 2, 3, 4}),
        ("python -java", {1, 4}),
        ("-java python", {1, 4}),
        ("java -python OR generator", {1, 2, 5}),
        ('"python generator"', {1}),
        ('"generator python"', set()),
        ('"python" OR "java"', {1, 2, 3, 4}),
        ("python -python", set()),
        ("neexistuje", set()),
        ("python neexistuje", set()),
        ("python OR neexistuje", {1, 3, 4}),
    ],
)
def test_search_doc_ids(index, query, expected):
    assert search(query, index, stub_tokenize).doc_ids == expected


@pytest.mark.parametrize(
    "query, expected",
    [
        ("python", ("python",)),
        ("PYTHON iterator", ("python", "iterator")),
        ("python -java", ("python",)),
        ("java -python OR generator", ("java", "generator")),
        ('"python generator"', ("python", "generator")),
        ("python python", ("python",)),
        ("neexistuje", ("neexistuje",)),  # termy jsou z dotazu, ne z nálezů
    ],
)
def test_search_terms(index, query, expected):
    assert search(query, index, stub_tokenize).terms == expected


def test_phrase_does_not_cross_document_boundary(index):
    # doc 4 končí "python", doc 5 začíná "generator"
    result = search('"python generator"', index, stub_tokenize).doc_ids
    assert 4 not in result
    assert 5 not in result


def test_phrase_needs_consecutive_words(index):
    assert search('"generator iterator"', index, stub_tokenize).doc_ids == set()
    assert search("generator iterator", index, stub_tokenize).doc_ids == {1}


def test_invalid_query_raises(index):
    with pytest.raises(QueryError):
        search('"a" OR -b', index, stub_tokenize)
