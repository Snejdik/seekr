"""Testy parseru. Tokenizer je atrapa, takže se neřeší diakritika (to je část 1)."""

import pytest

from semestralni_prace.models import Token
from semestralni_prace.query.errors import QueryError
from semestralni_prace.query.nodes import And, Not, Or, Phrase, Term
from semestralni_prace.query.parser import parse_query


def stub_tokenize(text: str) -> list[Token]:
    """Malá písmena a dělení podle mezer — stačí na test parseru."""
    return [Token(w, i) for i, w in enumerate(text.lower().split())]


def parse(text: str):
    return parse_query(text, stub_tokenize)


def test_single_term_is_normalized_by_tokenizer():
    assert parse("Python") == Term("python")


def test_implicit_and():
    assert parse("python iterator") == And((Term("python"), Term("iterator")))


def test_three_terms_make_one_and():
    assert parse("a b c") == And((Term("a"), Term("b"), Term("c")))


def test_phrase():
    assert parse('"python generator"') == Phrase(("python", "generator"))


def test_one_word_phrase_is_term():
    assert parse('"python"') == Term("python")


def test_negation():
    assert parse("python -java") == And((Term("python"), Not(Term("java"))))


def test_negated_phrase():
    assert parse('python -"a b"') == And((Term("python"), Not(Phrase(("a", "b")))))


def test_or():
    assert parse("python OR java") == Or((Term("python"), Term("java")))


def test_precedence_and_binds_tighter_than_or():
    assert parse("java -python OR generator") == Or(
        (And((Term("java"), Not(Term("python")))), Term("generator"))
    )


def test_quoted_or_is_plain_word():
    assert parse('"OR"') == Term("or")


def test_lowercase_or_is_plain_word():
    assert parse("python or java") == And((Term("python"), Term("or"), Term("java")))


@pytest.mark.parametrize(
    "query",
    [
        "",
        "   ",
        "-java",
        "-java -python",
        "python OR",
        "OR python",
        "python OR OR java",
        '"python',
        'python "',
        '""',
        '"   "',
        "python -",
        "python - java",
        "--python",
        '"a" OR -b',
        "python OR -java",
        "-java OR python",
    ],
)
def test_invalid_queries(query):
    with pytest.raises(QueryError):
        parse(query)


def test_error_message_mentions_position():
    with pytest.raises(QueryError, match="pozici 7"):
        parse('python "')
