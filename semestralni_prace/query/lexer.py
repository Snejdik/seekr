"""Lexer: text dotazu -> seznam tokenů dotazu.

Pravidla:
- "OR" je klíčové slovo jen velkými písmeny; v uvozovkách ("OR") je to obyčejné slovo.
- "-" je negace jen tehdy, když bezprostředně předchází termu nebo frázi (-java, -"a b").
  Uvnitř slova (e-mail) je to běžný znak.

Lexer nic nenormalizuje ani netokenizuje. Slova předává dál tak, jak je uživatel napsal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum, auto

from .errors import QueryError


class Kind(Enum):
    WORD = auto()
    PHRASE = auto()
    MINUS = auto()
    OR = auto()
    EOF = auto()


@dataclass(frozen=True)
class LexToken:  # jiný než models.Token, ten patří indexu
    kind: Kind
    value: str
    pos: int  # pozice v textu dotazu, kvůli chybovým hláškám


_TOKEN_RE = re.compile(
    r"""(?P<ws>\s+)
      | (?P<phrase>"[^"]*")
      | (?P<minus>-(?=[^\s-]))
      | (?P<word>[^\s"-][^\s"]*)""",
    re.VERBOSE,
)


def lex(text: str) -> list[LexToken]:
    tokens: list[LexToken] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if m is None:
            if text[pos] == '"':
                raise QueryError(f"Nevyvážené uvozovky na pozici {pos}.")
            raise QueryError(
                f"Pomlčka na pozici {pos} musí bezprostředně předcházet "
                "termu nebo frázi (např. -java)."
            )
        kind = m.lastgroup
        value = m.group()
        if kind == "phrase":
            tokens.append(LexToken(Kind.PHRASE, value, pos))
        elif kind == "minus":
            tokens.append(LexToken(Kind.MINUS, value, pos))
        elif kind == "word":
            tokens.append(LexToken(Kind.OR if value == "OR" else Kind.WORD, value, pos))
        pos = m.end()
    tokens.append(LexToken(Kind.EOF, "", len(text)))
    return tokens
