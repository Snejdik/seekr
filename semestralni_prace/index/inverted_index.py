"""Obrácený index: ke každému slovu si pamatuje, kde se vyskytuje."""


class InvertedIndex:
    def __init__(self):
        # slovo -> {číslo dokumentu: [pozice slova v dokumentu]}
        self.postings = {}
        # číslo dokumentu -> FileInfo (cesta, velikost, čas změny, hash)
        self.documents = {}
        # číslo dokumentu -> počet tokenů v dokumentu
        self.lengths = {}
        # cesta -> číslo dokumentu (poznáme, jestli soubor už v indexu je)
        self.path_to_id = {}
        # číslo, které dostane další přidaný dokument; nikdy se nevrací zpět
        self.next_id = 0

    def add_document(self, info, tokens):
        """Přidá dokument do indexu a vrátí jeho nové číslo.

        info je FileInfo souboru, tokens jsou jeho Tokeny z tokenize().
        Je-li soubor se stejnou cestou už v indexu, starý záznam se nahradí.
        """
        if info.path in self.path_to_id:
            self.remove_document(self.path_to_id[info.path])

        doc_id = self.next_id
        self.next_id += 1

        self.documents[doc_id] = info
        self.lengths[doc_id] = len(tokens)
        self.path_to_id[info.path] = doc_id

        for token in tokens:
            if token.term not in self.postings:
                self.postings[token.term] = {}
            if doc_id not in self.postings[token.term]:
                self.postings[token.term][doc_id] = []
            self.postings[token.term][doc_id].append(token.position)
        return doc_id

    def remove_document(self, doc_id):
        """Odstraní dokument z indexu. Neznámé číslo dokumentu se ignoruje."""
        if doc_id not in self.documents:
            return
        del self.path_to_id[self.documents[doc_id].path]
        del self.documents[doc_id]
        del self.lengths[doc_id]

        # Během procházení slovníku se z něj nesmí mazat, proto si prázdná
        # slova nejdřív poznamenáme a smažeme je až potom.
        empty_terms = []
        for term, docs in self.postings.items():
            if doc_id in docs:
                del docs[doc_id]
            if not docs:
                empty_terms.append(term)

        for term in empty_terms:
            del self.postings[term]

    def get_postings(self, term):
        """Vrátí {doc_id: [pozice]} pro slovo. Neznámé slovo = prázdný slovník."""
        return self.postings.get(term, {})

    def doc_count(self):
        """Počet dokumentů v indexu."""
        return len(self.documents)

    def doc_length(self, doc_id):
        """Počet tokenů dokumentu (potřebuje ranking)."""
        return self.lengths[doc_id]

    def avg_doc_length(self):
        """Průměrná délka dokumentu v kolekci; prázdný index = 0.0."""
        if not self.lengths:
            return 0.0
        return sum(self.lengths.values()) / len(self.lengths)

    def get_info(self, doc_id):
        """FileInfo dokumentu (cesta, velikost, čas změny, hash)."""
        return self.documents[doc_id]

    def get_doc_id(self, path):
        """Číslo dokumentu podle cesty, nebo None, když soubor v indexu není."""
        return self.path_to_id.get(path)
