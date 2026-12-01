"""Vyjimky pro ulozeni a nacteni souboru s indexem."""

from ..models import SearchEngineError


class IndexFileError(SearchEngineError):
    """Se souborem s indexem je problem. Drzi cestu a duvod."""

    def __init__(self, path: object, reason: str) -> None:
        self.path = str(path)
        self.reason = reason
        super().__init__(f"{self.path}: {reason}")


class EmptyIndexFileError(IndexFileError):
    """Soubor s indexem je prazdny."""


class CorruptIndexFileError(IndexFileError):
    """Soubor neni platny JSON nebo ma spatnou strukturu."""


class ForeignIndexFileError(IndexFileError):
    """Je to platny JSON, ale neni to nas index (chybi znacka formatu)."""


class UnsupportedIndexVersionError(IndexFileError):
    """Je to nas index, ale v jine verzi formatu, nez umime cist."""
