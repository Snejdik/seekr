"""Parser: tokeny dotazu -> strom dotazu (ručně psaný rekurzivní sestup).

Gramatika (priorita: NOT > AND > OR):

    query    := or_expr
    or_expr  := and_expr ( "OR" and_expr )*
    and_expr := unary+                      # implicitní AND
    unary    := "-" primary | primary
    primary  := WORD | PHRASE

Každá větev OR musí obsahovat aspoň jeden kladný term. Samotná negace
(-java, "a" OR -b) je chyba, protože by vyžadovala množinu všech dokumentů.

Normalizaci a tokenizaci slov dělá funkce `tokenize` z text.py (část 1), která se
předává jako parametr. Díky tomu se dotaz zpracuje stejně jako dokumenty.
Slovo, které se rozpadne na víc tokenů (e-mail), se bere jako fráze.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from ..models import Token
from .errors import QueryError
from .lexer import Kind, LexToken, lex
from .nodes import And, Node, Not, Or, Phrase, Term

Tokenizer = Callable[[str], Sequence[Token]]

_STARTS_UNARY = (Kind.WORD, Kind.PHRASE, Kind.MINUS)


class _Parser:
    def __init__(self, tokens: list[LexToken], tokenize: Tokenizer) -> None:
        self._tokens = tokens
        self._i = 0
        self._tokenize = tokenize

    def _peek(self) -> LexToken:
        return self._tokens[self._i]

    def _next(self) -> LexToken:
        tok = self._tokens[self._i]
        if tok.kind is not Kind.EOF:
            self._i += 1
        return tok

    def parse(self) -> Node:
        if self._peek().kind is Kind.EOF:
            raise QueryError("Prázdný dotaz.")
        node = self._or_expr()
        if self._peek().kind is not Kind.EOF:  # pojistka, při této gramatice nenastane
            raise QueryError(f"Neočekávaný token na pozici {self._peek().pos}.")
        return node

    def _or_expr(self) -> Node:
        parts = [self._and_expr()]
        while self._peek().kind is Kind.OR:
            self._next()
            parts.append(self._and_expr())
        return parts[0] if len(parts) == 1 else Or(tuple(parts))

    def _and_expr(self) -> Node:
        parts = [self._unary()]
        while self._peek().kind in _STARTS_UNARY:
            parts.append(self._unary())
        return parts[0] if len(parts) == 1 else And(tuple(parts))

    def _unary(self) -> Node:
        if self._peek().kind is Kind.MINUS:
            self._next()
            return Not(self._primary())
        return self._primary()

    def _primary(self) -> Term | Phrase:
        tok = self._next()
        if tok.kind is Kind.WORD:
            terms = [t.term for t in self._tokenize(tok.value)]
            if not terms:
                raise QueryError(
                    f"Slovo '{tok.value}' na pozici {tok.pos} neobsahuje žádné "
                    "hledatelné znaky."
                )
        elif tok.kind is Kind.PHRASE:
            terms = [t.term for t in self._tokenize(tok.value[1:-1])]
            if not terms:
                raise QueryError(f"Prázdná fráze na pozici {tok.pos}.")
        elif tok.kind is Kind.OR:
            raise QueryError(
                f"'OR' na pozici {tok.pos} musí stát mezi dvěma částmi dotazu."
            )
        else:
            raise QueryError("Dotaz končí neúplně — za 'OR' nebo '-' chybí term.")
        return Term(terms[0]) if len(terms) == 1 else Phrase(tuple(terms))


def _validate(node: Node) -> None:
    """Každá větev musí mít aspoň jeden kladný term."""
    if isinstance(node, Or):
        for child in node.children:
            _validate(child)
    elif isinstance(node, And):
        if all(isinstance(c, Not) for c in node.children):
            raise QueryError(
                "Dotaz obsahuje jen negace — přidej aspoň jeden kladný term."
            )
    elif isinstance(node, Not):
        raise QueryError(
            "Samotná negace nejde vyhodnotit — přidej aspoň jeden kladný term."
        )


def parse_query(text: str, tokenize: Tokenizer) -> Node:
    """Text dotazu -> strom. Vadný dotaz vyhodí QueryError."""
    node = _Parser(lex(text), tokenize).parse()
    _validate(node)
    return node
