# Část 3: dotazovací jazyk a vyhodnocení dotazu

Tento dokument popisuje část 3 projektu: lexikální analýzu, parsování, validaci a vyhodnocení vyhledávacích dotazů nad obráceným indexem. Kód je ve složce `semestralni_prace/query/`.

## 1. Co dotazovací vrstva dělá

Převádí textový dotaz uživatele na abstraktní syntaktický strom (AST), zkontroluje jeho sémantickou platnost, vyhodnotí ho nad posting listy indexu a vrátí množinu vyhovujících dokumentů spolu se seznamem kladných hledaných termů pro ranking a výřezy.

```
dotaz -> lex -> LexToken[] -> parse_query (+ tokenize) -> AST (Node)
                                                            ├── evaluate(index) -> doc_ids
                                                            └── positive_terms  -> terms
```

Dotazovací vrstva nepracuje přímo se soubory na disku ani neřeší řazení výsledků (to je úkol části 4). Od textové vrstvy je oddělená: funkci `tokenize` dostává jako parametr od volajícího (`service.py`), takže importuje jen `models.py`.

## 2. Soubory

| Soubor | Role |
|---|---|
| `query/errors.py` | výjimka `QueryError` pro syntaktické a sémantické chyby dotazu |
| `query/lexer.py` | rozdělení textu dotazu na lexikální tokeny (`WORD`, `PHRASE`, `MINUS`, `OR`, `EOF`) |
| `query/nodes.py` | datové třídy uzlů stromu dotazu (`Term`, `Phrase`, `Not`, `And`, `Or`) |
| `query/parser.py` | rekurzivní sestup, normalizace slov přes předaný `tokenize` a validace stromu |
| `query/evaluator.py` | množinové a poziční vyhodnocení stromu nad rozhraním `IndexLike` |
| `query/terms.py` | extrakce jedinečných kladných termů pro ranking a zvýraznění |
| `query/search.py` | veřejné fasádní API (`search`, `QueryResult`) pro zbytek aplikace |

## 3. Gramatika a operátory

Dotazovací jazyk podporuje slova, přesné fráze, negaci, implicitní konjunkci a disjunkci. Priorita operátorů je pevná: **NOT (`-`) > AND (mezera) > OR**. Závorky jazyk nepodporuje.

```text
query    := or_expr
or_expr  := and_expr ( "OR" and_expr )*
and_expr := unary+                      # implicitní AND
unary    := "-" primary | primary
primary  := WORD | PHRASE
```

| Konstrukce | Příklad | Význam |
|---|---|---|
| Jedno slovo | `python` | dokumenty obsahující normalizovaný term `python` |
| Implicitní `AND` | `python generator` | dokumenty obsahující oba termy (v libovolném pořadí) |
| Operátor `OR` | `python OR java` | dokumenty obsahující alespoň jednu z větví (musí být velkými písmeny `OR`) |
| Negace `-` | `python -java` | dokumenty obsahující `python`, které neobsahují `java` |
| Fráze | `"python generator"` | dokumenty, kde slova následují těsně za sebou na pozicích $p, p+1, \dots$ |
| Negace fráze | `-"python generator"` | dokumenty, které neobsahují danou přesnou frázi |

## 4. Rozhodnutí

### Dělení práce mezi `lexer.py` a `parser.py`

- **Lexer** pracuje nad surovým textem dotazu a vrací vlastní typ `LexToken(kind, value, pos)` (nezaměňovat s `models.Token`, který patří indexu). Nic nenormalizuje ani nedělí slova podle interpunkce.
- Díky tomu rozliší klíčové slovo `OR` (jen velkými písmeny mimo uvozovky) od běžného slova `"OR"` v uvozovkách nebo `or` malými písmeny, a pomlčku `-` jako negaci pouze tehdy, když stojí těsně před termem nebo frází (`-(?=[^\s-])`). Pomlčka uvnitř slova (např. `e-mail`) zůstává součástí `WORD`.
- **Parser** teprve při tvorbě listových uzlů `Term` a `Phrase` zavolá předanou funkci `tokenize`. Tím je zaručeno, že se dotaz normalizuje naprosto shodně jako dokumenty při indexaci (malá písmena, odstranění diakritiky, dělení na podtržítku či pomlčce).

### Automatický převod složeného slova na frázi

Pokud uživatel zadá slovo bez uvozovek, které se po zavolání `tokenize` rozpadne na více tokenů (např. `e-mail` → `["e", "mail"]` nebo `2x_a` → `["2x", "a"]`), parser z něj automaticky vytvoří uzel `Phrase(("e", "mail"))`. Hledání pak vyžaduje oba tokeny těsně vedle sebe, což odpovídá očekávání uživatele.

### Zákaz čistě negativních větví

Každá větev `OR` i celý dotaz musí obsahovat alespoň jeden kladný term nebo frázi. Dotazy typu `-java`, `-java -python` nebo `python OR -java` vyhodí `QueryError`. Vyhodnocení samotné negace by vyžadovalo znát doplněk vůči množině všech dokumentů v indexu, což rozhraní `IndexLike` záměrně neposkytuje (pracuje jen nad posting listy konkrétních termů).

### Oddělení od indexu přes `Protocol`

`evaluator.py` neimportuje konkrétní třídu `InvertedIndex` z části 2, ale definuje protokol `IndexLike` s jedinou metodou `get_postings(term)`. Modul tak závisí jen na abstraktním rozhraní a lze ho snadno testovat s obyčejným slovníkem nebo mock objektem.

### Vyhodnocení frází a optimalizace průniků

- Při vyhodnocení `Phrase` se nejprve udělá průnik množin `doc_id` všech slov fráze. Pouze pro dokumenty, které obsahují všechna slova, se následně ověřuje návaznost pozic: množina možných začátků `starts` z prvního slova se postupně protíná s `{pos - offset}` pro každé další slovo. Jakmile je `starts` prázdná, kontrola dokumentu okamžitě končí.
- Při vyhodnocení `And` se nejprve protnou všechny kladné části (`positives`) a teprve od výsledku se odečtou negované části (`negatives`), přičemž při vyprázdnění průběžné množiny se vyhodnocení předčasně ukončí.

### Extrakce kladných termů (`terms.py`)

Funkce `positive_terms(node)` projde strom dotazu do hloubky a sesbírá všechny normalizované termy z uzlů `Term` a `Phrase` (rozložené na jednotlivá slova) bez duplicit a se zachováním pořadí z dotazu. Podstromy pod uzlem `Not` se přeskakují, protože dokumenty s negovanými slovy ve výsledcích nejsou a nemá smysl podle nich počítat skóre BM25 ani je zvýrazňovat ve výřezu.

## 5. API

| Funkce / třída | Co dělá |
|---|---|
| `search(text, index, tokenize)` | hlavní vstupní bod; zparsuje dotaz, vyhodnotí ho a vrátí `QueryResult(doc_ids, terms)` |
| `QueryResult(doc_ids, terms)` | neměnný (`frozen`) výsledek: množina vyhovujících `doc_id` a `tuple` hledaných termů |
| `parse_query(text, tokenize)` | převede text dotazu na validovaný AST strom (`Node`), při chybě vyhodí `QueryError` |
| `evaluate(node, index)` | vyhodnotí AST nad `IndexLike` a vrátí `set` vyhovujících `doc_id` |
| `positive_terms(node)` | vrátí `list[str]` jedinečných kladných termů v pořadí výskytu v dotazu |
| `lex(text)` | rozdělí dotaz na `list[LexToken]` ukončený tokenem `Kind.EOF` |

## 6. Napojení na ostatní části

| Co dotazovací vrstva potřebuje / nabízí | Protistrana |
|---|---|
| `SearchEngineError` z `models.py` | předek výjimky `QueryError` |
| `tokenize` z `text_ui/text.py` | předává se z `service.py` jako `Callable[[str], Sequence[Token]]` |
| `get_postings(term)` z `index/inverted_index.py` | volá `evaluator.py` přes protokol `IndexLike` |
| `QueryResult.doc_ids` a `QueryResult.terms` | předává `service.py` do rankingu (`BM25`, část 4) a generátoru výřezů (`make_snippet`, část 1a) |

## 7. Chyby a jejich ošetření

Všechny chyby dotazu vyvolávají výjimku `QueryError`, která dědí z `SearchEngineError`, takže ji CLI i GUI zachytí jednotně s ostatními chybami aplikace.

| Situace | Kde vzniká | Chybová situace |
|---|---|---|
| prázdný dotaz nebo jen mezery | `parser.py` | dotaz neobsahuje žádný token před `EOF` |
| neuzavřené uvozovky (`"python`) | `lexer.py` | uvozovka bez párového ukončení s uvedením pozice |
| osamocená nebo zdvojená pomlčka (`-`, `--a`, `a - b`) | `lexer.py` | `-` nenásleduje bezprostředně term nebo fráze |
| prázdná fráze (`""`, `"   "`) | `parser.py` | uvozovky neobsahují žádný indexovatelný znak |
| slovo bez hledatelných znaků (`---`, `...`) | `parser.py` | `tokenize` vrátí pro token prázdný seznam |
| neúplný operátor (`OR a`, `a OR`, `a -`) | `parser.py` | `OR` nestojí mezi dvěma výrazy nebo za `-` chybí operand |
| čistě negativní dotaz nebo větev (`-a`, `a OR -b`) | `parser.py` / `evaluator.py` | větev neobsahuje žádný kladný term |

## 8. Testy

| Soubor | Co ověřuje |
|---|---|
| `tests/test_query_lexer.py` | rozpoznání slov, frází, negace `-`, klíčového slova `OR` vs. `"OR"`, pomlčky uvnitř slova, chyby uvozovek a pomlček |
| `tests/test_query_parser.py` | priorita `NOT > AND > OR`, implicitní `AND`, rozpad složeného slova na frázi, validace čistě negativních větví, syntaktické chyby |
| `tests/test_query_evaluator.py` | vyhodnocení `Term`, `Phrase` (včetně pořadí a mezer mezi slovy), `And`, `Or`, `Not` a neznámých termů |
| `tests/test_query_terms.py` | extrakce kladných termů, rozklad frází, odstranění duplicit, zachování pořadí a vynechání negovaných termů |
| `tests/test_query_search.py` | integrační průchod `search()` od textového dotazu po `QueryResult` |
| `tests/test_query_errors.py` | dědičnost `QueryError` ze `SearchEngineError` |

Spuštění všech testů dotazovací vrstvy: `uv run pytest tests/test_query_*.py -q`.

## 9. Známá omezení

- Jazyk nepodporuje kulaté závorky pro změnu priority operátorů (`(a OR b) AND c`); složitější podmínky je nutné rozepsat do disjunktní normální formy (`a c OR b c`).
- Negace `-` se podle gramatiky vztahuje pouze na jeden term nebo jednu frázi (`primary`), nikoli na celý podvýraz.
- `search()` vrací množinu `doc_ids` bez seřazení — o výpočet relevance (BM25) a pořadí výsledků se stará až následující vrstva rankingu.