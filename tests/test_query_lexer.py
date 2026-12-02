import pytest

from semestralni_prace.query.errors import QueryError
from semestralni_prace.query.lexer import Kind, lex


def kinds(text: str) -> list[Kind]:
    return [t.kind for t in lex(text)]


def test_words_and_or():
    assert kinds("python OR java") == [Kind.WORD, Kind.OR, Kind.WORD, Kind.EOF]


def test_minus_and_phrase():
    assert kinds('python -java -"a b"') == [
        Kind.WORD,
        Kind.MINUS,
        Kind.WORD,
        Kind.MINUS,
        Kind.PHRASE,
        Kind.EOF,
    ]


def test_lowercase_or_is_word():
    assert kinds("python or java") == [Kind.WORD, Kind.WORD, Kind.WORD, Kind.EOF]


def test_quoted_or_is_phrase():
    assert kinds('"OR"') == [Kind.PHRASE, Kind.EOF]


def test_hyphen_inside_word_is_part_of_word():
    tokens = lex("e-mail")
    assert [(t.kind, t.value) for t in tokens] == [
        (Kind.WORD, "e-mail"),
        (Kind.EOF, ""),
    ]


def test_positions():
    tokens = lex("ab  cd")
    assert [t.pos for t in tokens] == [0, 4, 6]


def test_phrase_keeps_quotes_and_spaces():
    assert lex('"a  b"')[0].value == '"a  b"'


def test_empty_text_gives_only_eof():
    assert kinds("   ") == [Kind.EOF]


@pytest.mark.parametrize(
    "text", ['"python', 'python "', "python -", "python - java", "--python"]
)
def test_lexer_errors(text):
    with pytest.raises(QueryError):
        lex(text)
