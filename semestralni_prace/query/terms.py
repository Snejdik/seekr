"""Hledaná slova z dotazu jako vstup pro ranking (BM25)"""

from __future__ import annotations

from .nodes import And, Node, Or, Phrase, Term


def positive_terms(node: Node) -> list[str]:
    """Normalizovaná slova z dotazu bez negovaných, bez duplicit, v pořadí dotazu.

    Slova z fráze se vrací jednotlivě. Negovaná slova (-java) vynechává, protože
    dokumenty s nimi ve výsledcích nejsou a nemá smysl je hodnotit ani zvýrazňovat.
    """
    found: dict[str, None] = {}  # dict drží pořadí, takže slouží jako množina s pořadím
    _collect(node, found)
    return list(found)


def _collect(node: Node, found: dict[str, None]) -> None:
    if isinstance(node, Term):
        found[node.text] = None
    elif isinstance(node, Phrase):
        for term in node.terms:
            found[term] = None
    elif isinstance(node, (And, Or)):
        for child in node.children:
            _collect(child, found)
    # Not se přeskočí
