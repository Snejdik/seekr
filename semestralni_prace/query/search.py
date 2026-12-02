"""Veřejné API části 3: text dotazu -> nalezené dokumenty a hledaná slova.

Použití (např. ze service.py):

    from semestralni_prace.query.search import search
    from semestralni_prace.text import tokenize

    result = search('python -java OR "iterator generator"', index, tokenize)
    result.doc_ids  # množina doc_id, které dotaz splňují (bez řazení)
    result.terms    # hledaná slova -> query_terms pro rank_documents, terms pro make_snippet

Řazení výsledků neřeší, to je věc části 4 (ranking).
"""

from __future__ import annotations

from dataclasses import dataclass

from .evaluator import IndexLike, evaluate
from .parser import Tokenizer, parse_query
from .terms import positive_terms


@dataclass(frozen=True)
class QueryResult:
    doc_ids: set
    terms: tuple[str, ...]


def search(text: str, index: IndexLike, tokenize: Tokenizer) -> QueryResult:
    """Vyhodnotí dotaz nad indexem. Vadný dotaz vyhodí QueryError."""
    tree = parse_query(text, tokenize)
    return QueryResult(evaluate(tree, index), tuple(positive_terms(tree)))
