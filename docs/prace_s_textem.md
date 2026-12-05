# Část 1a: textová vrstva

Tento dokument popisuje první polovinu části 1: čtení souborů, normalizaci, tokenizaci a výřez textu. Druhá polovina (`service.py`, příkazová řádka a okno) je v dokumentu `cast-1-ui.md`. Návod k použití je v `README.md`.

## 1. Co textová vrstva dělá

Je to všechno, co se děje s textem před indexem a po vyhledání: bezpečně přečte soubor, rozdělí text na normalizované tokeny a vyřízne kus původního textu kolem shody se zvýrazněním nalezených slov.

```
soubor  -> read_text -> tokenize -> tokeny (slovo, pozice) pro index
dotaz   -> tokenize (stejná normalizace) -> termy pro vyhodnocení dotazu
výsledek -> make_snippet -> výřez a pozice zvýraznění
```

Textová vrstva sama nevolá žádnou jinou část projektu, importuje jen `models.py`.

## 2. Soubory

| Soubor | Role |
|---|---|
| `semestralni_prace/models.py` | sdílené datové třídy a výjimky (používají všechny části) |
| `text_ui/text.py` | čtení souborů, normalizace, tokenizace |
| `text_ui/snippet.py` | výřez textu kolem shody a pozice zvýraznění |

## 3. models.py: datové typy a chyby

Soubor je „smlouva“ mezi částmi projektu. Neimportuje nic z ostatních modulů, takže nevznikají kruhové importy.

| Název | Význam |
|---|---|
| `SearchEngineError` | společný základ všech chyb projektu. CLI chytá jen tuto třídu a chyby ostatních částí z ní také dědí. |
| `FileReadError(path, reason)` | soubor nejde přečíst. Nese cestu (`path`) a důvod (`reason`). |
| `EmptyFileError`, `BinaryFileError`, `UnreadableFileError` | prázdný soubor, binární soubor (nulové bajty), soubor, který nejde otevřít nebo dekódovat jako UTF-8 |
| `Token(term, position)` | normalizované slovo a jeho pořadí v dokumentu od 0. Používá index i kontrola frází. |
| `FileInfo(path, size, mtime, sha256)` | otisk souboru pro metadata indexu a detekci změn (část 4) |
| `Snippet(text, highlights)` | výřez textu a seznam dvojic `(začátek, konec)` slov ke zvýraznění |
| `SearchResult(path, score, snippet)` | jeden výsledek hledání, `snippet` může být `None` |
| `IndexReport` | souhrn indexace: `indexed`, `skipped` (dvojice cesta a důvod), `unique_words`, `seconds` |

Třídy `Token`, `FileInfo`, `Snippet` a `SearchResult` jsou `frozen` (po vytvoření se nemění). `IndexReport` není, protože se v průběhu indexace plní. Seznamy mají výchozí hodnotu přes `field(default_factory=list)`, aby je nesdílely všechny objekty.

## 4. text.py: čtení, normalizace, tokenizace

### Konstanty

| Název | Hodnota | Význam |
|---|---|---|
| `ENCODING` | `"utf-8-sig"` | čte UTF-8 a zahodí BOM (neviditelný znak, který přidává například Poznámkový blok ve Windows), jinak by první slovo souboru začínalo `\ufeff` |
| `_CHUNK` | 1 MB | velikost bloku při počítání hashe |
| `_WORD` | regulární výraz | jedno slovo = jeden nebo více znaků, které jsou písmeno nebo číslice (ne `_`), nebo kombinující diakritické znaménko |

### Funkce

| Funkce | Co dělá |
|---|---|
| `read_text(path)` | přečte soubor jako bajty a postupně zkontroluje: prázdný (jen bílé znaky) → `EmptyFileError`, obsahuje nulový bajt → `BinaryFileError`, nejde dekódovat jako UTF-8 → `UnreadableFileError`. Chybu při otevření (neexistuje, práva, je to složka) převede také na `UnreadableFileError`. Vrací text. |
| `fingerprint(path)` | vrátí `FileInfo`: velikost, čas změny, SHA-256 (počítá po blocích, takže velký soubor nezabere paměť) a cestu zapsanou přes `as_posix()`, takže vypadá stejně na všech systémech |
| `normalize_term(word)` | malá písmena, pak rozklad `NFD` (např. „ů“ na „u“ a kroužek) a vyhození kombinujících znamének. `Žluťoučký` → `zlutoucky`. |
| `iter_tokens(text)` | generátor trojic `(Token, začátek, konec)`. Offsety odkazují do **původního** textu. Pozice se počítají jen u neprázdných termů od 0. |
| `tokenize(text)` | seznam `Token` bez offsetů. Používá ho index a parser dotazů. |

### Rozhodnutí

- **Diakritika:** index je v malých písmenech a **bez diakritiky**, takže „kun“ najde „kůň“. Dotaz prochází stejnou funkcí `tokenize` (předává ji `service.py` parseru z části 3), takže se normalizuje stejně jako dokumenty. Výjimka: znaky bez rozkladu v NFD (například `ł`, `ø`) zůstávají beze změny.
- **Odchylka od pořadí „nejdřív normalizace, pak tokenizace“:** slova se hledají v originálním textu a normalizují se jednotlivě. Výsledek je stejný, ale známe znakové offsety v původním textu, které potřebuje výřez a zvýraznění. Kdyby se normalizoval celý text najednou, pozice by se posunuly u textu s rozloženou diakritikou (forma NFD, kde je háček nebo kroužek samostatný znak), protože jejich odstranění text zkrátí. U běžného textu (NFC) by to vyšlo stejně, ale na to se spoléhat nechceme.
- **Binární soubor** se pozná podle nulového bajtu. Důsledek: soubory v UTF-16 skončí jako binární.
- **Podtržítko** odděluje slova (`2x_a` → `2x`, `a`), číslice jsou součástí slov.
- **Cesty** se ukládají přes `as_posix()`.

## 5. snippet.py: výřez a zvýraznění

`make_snippet(text, terms, width=160)` vrací `Snippet`.

1. Z textu vybere všechna místa, kde je některý z hledaných termínů (`terms` musí být už normalizované). Použije `iter_tokens`, takže pozice jsou v původním textu.
2. Okno o šířce `width` začíná kousek před první shodou (čtvrtina šířky), nejméně na začátku textu. Když je shoda blízko konce, okno se posune dozadu, aby mělo plnou šířku.
3. Odřádkování se nahradí mezerami **znak za znak**, takže se nezmění délka a pozice zůstanou platné.
4. Na začátek a konec se přidá `...`, pokud text pokračuje.
5. Pozice nalezených slov se přepočítají do souřadnic výřezu (posun o oříznutý začátek a o délku `...`).
6. Zvýrazní se jen slova, která se do výřezu vejdou **celá**. Useknuté slovo na kraji se nezvýrazní.

Bez shody se vrátí začátek textu bez zvýraznění. Při `width < 1` se vyhodí `ValueError` (chyba programátora, ne uživatele).

Funkce samotné zvýraznění neprovádí. Vrací jen pozice a vykreslí je každé rozhraní po svém: CLI barvami v terminálu, GUI značkami (tagy) ve widgetu `Text`.

## 6. Napojení na ostatní části

| Co nabízí textová vrstva | Kdo to používá |
|---|---|
| `Token`, `FileInfo`, `SearchEngineError` z `models.py` | všechny části |
| `tokenize`, `normalize_term` | část 3 normalizuje slova dotazu stejně jako dokumenty (funkci jí předává `service.py`) |
| `read_text`, `fingerprint` | část 4 při detekci změn a aktualizaci, `service.py` při indexaci |
| `make_snippet`, `Snippet` | `service.py` doplňuje výřezy k výsledkům, CLI a GUI je vykreslují |

## 7. Chyby a jejich ošetření

| Situace | Výjimka | Chování |
|---|---|---|
| prázdný soubor nebo jen bílé znaky | `EmptyFileError` | `service.py` soubor při indexaci přeskočí a vypíše důvod |
| binární soubor (nulový bajt) | `BinaryFileError` | přeskočí se |
| soubor nejde otevřít, neexistuje, je to složka, nebo není UTF-8 | `UnreadableFileError` | přeskočí se |
| `width < 1` ve `make_snippet` | `ValueError` | chyba programátora, `service.py` předává pevnou šířku |

Všechny chyby čtení dědí z `FileReadError` a ta ze `SearchEngineError`, takže je zachytí jedno `except`.

## 8. Testy

| Soubor | Co ověřuje |
|---|---|
| `tests/test_text.py` | čtení (normální, diakritika, BOM, prázdný, bílé znaky, binární, UTF-16, ne-UTF-8, neexistující, složka), `fingerprint`, normalizace, tokenizace (interpunkce, podtržítko, rozložená diakritika, velký text) |
| `tests/test_snippet.py` | zvýraznění s diakritikou, krátký text, bez shody, prázdné vstupy, `...` na krajích, shoda na začátku a na konci, odřádkování, neplatná šířka |
| `tests/data/` | sdílená testovací data: běžný, prázdný, binární, nečitelný soubor a soubor s diakritikou |

Soubory, které jde vyrobit za běhu (BOM, UTF-16, jen bílé znaky, velký text), se vytvářejí v dočasné složce (`tmp_path`) a nezabírají místo v repozitáři. Spuštění: `uv run pytest tests/test_text.py tests/test_snippet.py -q`.

## 9. Známá omezení

- Soubor se čte celý do paměti.
- Soubory v UTF-16 se berou jako binární a soubory v jiném kódování než UTF-8 (například cp1250) jako nečitelné.
- Tokenizace nedělá stemming: „generators“ a „generator“ jsou různá slova.
- Výřez může začínat nebo končit uprostřed slova (zvýrazňují se ale jen celá slova).