"""Obraceny index: ke kazdemu slovu si pamatuje, kde vsude se vyskytuje."""

from collections import defaultdict

from ..models import FileInfo, Token


class InvertedIndex:
    def __init__(self) -> None:
        # slovo -> {cislo dokumentu: [pozice slova v dokumentu]}
        # defaultdict zalozi prazdny slovnik sam, kdyz slovo jeste neexistuje
        self.postings: defaultdict[str, dict[int, list[int]]] = defaultdict(dict)
        # cislo dokumentu -> FileInfo (cesta, velikost, cas zmeny, hash)
        self.documents: dict[int, FileInfo] = {}
        # cislo dokumentu -> pocet tokenu v dokumentu
        self.lengths: dict[int, int] = {}
        # cesta -> cislo dokumentu (poznam, jestli soubor uz v indexu je)
        self.path_to_id: dict[str, int] = {}
        # cislo dokumentu -> slova, ktera obsahuje (at se pri mazani neprochazi
        # cely slovnik). Do souboru se neuklada, load_index ji slozi z postings.
        self.doc_terms: dict[int, set[str]] = {}
        # cislo pro dalsi pridany dokument, po smazani se nevraci zpet
        self.next_id: int = 0

    def add_document(self, info: FileInfo, tokens: list[Token]) -> int:
        """Prida dokument do indexu a vrati jeho nove cislo.

        info je FileInfo souboru, tokens je seznam Tokenu z tokenize().
        Pokud soubor se stejnou cestou uz v indexu je, stary zaznam se smaze.
        """
        if info.path in self.path_to_id:
            self.remove_document(self.path_to_id[info.path])

        doc_id = self.next_id
        self.next_id += 1

        self.documents[doc_id] = info
        self.lengths[doc_id] = len(tokens)
        self.path_to_id[info.path] = doc_id
        self.doc_terms[doc_id] = set()

        for token in tokens:
            docs = self.postings[token.term]
            if doc_id not in docs:
                docs[doc_id] = []
            docs[doc_id].append(token.position)
            self.doc_terms[doc_id].add(token.term)
        return doc_id

    def remove_document(self, doc_id: int) -> None:
        """Smaze dokument z indexu. Kdyz tam neni, nic se nestane."""
        if doc_id not in self.documents:
            return
        del self.path_to_id[self.documents[doc_id].path]
        del self.documents[doc_id]
        del self.lengths[doc_id]

        # Projdou se jen slova tohoto dokumentu.
        for term in self.doc_terms[doc_id]:
            docs = self.postings[term]
            del docs[doc_id]
            if not docs:
                del self.postings[term]
        del self.doc_terms[doc_id]

    def get_postings(self, term: str) -> dict[int, list[int]]:
        """Vrati {doc_id: [pozice]} pro slovo. Neznamy termin da prazdny slovnik."""
        # get misto [], aby se hledanim neexistujiciho slova nezalozil novy zaznam
        return self.postings.get(term, {})

    def doc_count(self) -> int:
        """Vrati pocet dokumentu v indexu."""
        return len(self.documents)

    def vocab_size(self) -> int:
        """Vrati pocet ruznych slov (terminu) v indexu."""
        return len(self.postings)

    def doc_length(self, doc_id: int) -> int:
        """Vrati pocet tokenu dokumentu. Potrebuje ho ranking."""
        return self.lengths[doc_id]

    def avg_doc_length(self) -> float:
        """Vrati prumernou delku dokumentu. Prazdny index da 0.0."""
        if not self.lengths:
            return 0.0
        return sum(self.lengths.values()) / len(self.lengths)

    def get_info(self, doc_id: int) -> FileInfo:
        """Vrati FileInfo dokumentu (cesta, velikost, cas zmeny, hash)."""
        return self.documents[doc_id]

    def get_doc_id(self, path: str) -> int | None:
        """Vrati cislo dokumentu podle cesty. Kdyz soubor v indexu neni, vrati None."""
        return self.path_to_id.get(path)
