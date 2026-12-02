import pytest

from semestralni_prace.index.errors import (
    CorruptIndexFileError,
    EmptyIndexFileError,
    ForeignIndexFileError,
    IndexFileError,
    UnsupportedIndexVersionError,
)
from semestralni_prace.models import SearchEngineError


@pytest.mark.parametrize(
    "error",
    [
        EmptyIndexFileError,
        CorruptIndexFileError,
        ForeignIndexFileError,
        UnsupportedIndexVersionError,
    ],
)
def test_index_errors_are_search_engine_errors(error: type[IndexFileError]) -> None:
    assert issubclass(error, IndexFileError)
    assert issubclass(error, SearchEngineError)


def test_message_contains_path_and_reason() -> None:
    error = CorruptIndexFileError("index.json", "neni platny JSON")

    assert str(error) == "index.json: neni platny JSON"
