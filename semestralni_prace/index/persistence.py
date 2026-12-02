"""Ulozeni indexu do souboru JSON a nacteni zpet."""

import json
import os
from pathlib import Path

from ..models import FileInfo
from .errors import (
    CorruptIndexFileError,
    EmptyIndexFileError,
    ForeignIndexFileError,
    IndexFileError,
    UnsupportedIndexVersionError,
)
from .inverted_index import InvertedIndex

FORMAT = "seekr-index"  # znacka, podle ktere poznam nas soubor
VERSION = 1  # pri zmene formatu zvysit


def save_index(index: InvertedIndex, path: Path | str) -> None:
    """Ulozi index do souboru JSON.

    Nejdriv zapise do docasneho souboru a az potom ho prejmenuje na cilovy.
    Kdyz program spadne uprostred zapisu, puvodni soubor zustane cely.
    Kdyz se zapis nepodari (plny disk, neexistujici slozka), vyhodi IndexFileError.
    """
    path = Path(path)

    documents = {}
    for doc_id, info in index.documents.items():
        documents[doc_id] = {
            "path": info.path,
            "size": info.size,
            "mtime": info.mtime,
            "sha256": info.sha256,
            "length": index.lengths[doc_id],
        }

    data = {
        "format": FORMAT,
        "version": VERSION,
        "next_id": index.next_id,
        "documents": documents,
        "postings": index.postings,
    }

    tmp_path = Path(str(path) + ".tmp")
    try:
        with tmp_path.open("w", encoding="utf-8") as file:
            json.dump(data, file)
        # Soubor je tady uz zavreny (konec with). Na Windows to je nutne.
        os.replace(tmp_path, path)
    except OSError:
        # plny disk, neexistujici slozka, chybejici prava
        tmp_path.unlink(missing_ok=True)
        raise IndexFileError(path, "index nelze ulozit")


def load_index(path: Path | str) -> InvertedIndex:
    """Nacte index ze souboru. Pri jakemkoli problemu vyhodi IndexFileError."""
    path = Path(path)

    try:
        with path.open(encoding="utf-8") as file:
            text = file.read()
    except OSError:
        raise IndexFileError(path, "soubor nelze otevrit")
    except UnicodeDecodeError:
        raise CorruptIndexFileError(path, "soubor neni platny text UTF-8")

    if not text.strip():
        raise EmptyIndexFileError(path, "soubor je prazdny")

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise CorruptIndexFileError(path, "neni platny JSON")

    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ForeignIndexFileError(path, "neni to index tohoto programu")

    if data.get("version") != VERSION:
        raise UnsupportedIndexVersionError(
            path, f"verze {data.get('version')} neni podporovana, umim {VERSION}"
        )

    if (
        not isinstance(data.get("next_id"), int)
        or not isinstance(data.get("documents"), dict)
        or not isinstance(data.get("postings"), dict)
    ):
        raise CorruptIndexFileError(path, "chybi next_id, documents nebo postings")

    index = InvertedIndex()
    index.next_id = data["next_id"]

    # V JSONu jsou klice vzdy text, cisla dokumentu proto prevedu zpet na int.
    try:
        for key, item in data["documents"].items():
            doc_id = int(key)
            info = FileInfo(
                path=item["path"],
                size=item["size"],
                mtime=item["mtime"],
                sha256=item["sha256"],
            )
            index.documents[doc_id] = info
            index.lengths[doc_id] = item["length"]
            index.path_to_id[info.path] = doc_id

        for term, docs in data["postings"].items():
            index.postings[term] = {}
            for key, positions in docs.items():
                index.postings[term][int(key)] = positions
    except (KeyError, TypeError, ValueError, AttributeError):
        raise CorruptIndexFileError(path, "index ma spatnou strukturu")

    return index
