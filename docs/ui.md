# Část 1b: service, CLI a GUI

Tento dokument popisuje druhou polovinu části 1: společnou logiku (`service.py`), příkazovou řádku a okno. Práce s textem (čtení, tokenizace, výřez) je v dokumentu `cast-1-text.md`. Návod k použití (příkazy, přepínače, syntaxe dotazu) je v `README.md`.

## 1. Co tato část dělá

Spojuje textovou vrstvu s indexem (část 2), dotazy (část 3) a rankingem a aktualizací (část 4) a nabízí uživateli dvě rozhraní.

Tok dat u jednotlivých příkazů:

```
index   složka -> collect_files -> read_text + fingerprint -> tokenize
               -> InvertedIndex.add_document -> save_index

search  dotaz -> load_index -> query.search (strom dotazu) -> BM25 + řazení
               -> make_snippet (jen u zobrazených výsledků) -> výpis

update  složka -> collect_files -> update_index (část 4) -> save_index,
               jen když se něco změnilo
```

Rozhraní (`ui.py`, `gui.py`) volají jen `service.py`. Žádná logika hledání v nich není, takže CLI a GUI sdílejí totéž.

## 2. Soubory

| Soubor | Role |
|---|---|
| `text_ui/service.py` | společná logika pro CLI a GUI |
| `text_ui/ui.py` | příkazová řádka (`argparse`) |
| `text_ui/gui.py` | okno v Tkinteru |
| `semestralni_prace/__main__.py` | vstup pro `python -m semestralni_prace` |

Datové třídy `IndexReport`, `SearchResult` a `Snippet` a výjimky z `models.py` jsou popsané v `cast-1-text.md`.

## 3. service.py: společná logika

### Konstanty

| Název | Význam |
|---|---|
| `DEFAULT_INDEX` | `seekr_index.json` v aktuální složce |
| `EXTENSION` | `.txt`, indexují se jen tyto soubory |
| `SNIPPET_WIDTH` | 160, šířka výřezu |
| `SORT_MODES`, `DEFAULT_SORT` | režimy řazení a výchozí `relevance` |

### Veřejné funkce

| Funkce | Co dělá |
|---|---|
| `collect_files(folder)` | seřazený seznam `.txt` souborů včetně podsložek, s absolutními cestami. Neexistující složka → `FolderNotFoundError`. |
| `index_folder(folder, index_path)` | vytvoří index od nuly. Pro každý soubor zavolá `fingerprint` a `read_text`, vadné přeskočí a zapíše do `report.skipped` s důvodem, ostatní tokenizuje a přidá do indexu. Index uloží a vrátí `IndexReport`. |
| `search(query, index_path, limit, sort_by, descending)` | načte index, vyhodnotí dotaz (část 3), spočítá BM25 (část 4), seřadí a u prvních `limit` výsledků doplní výřez. Vrací seznam `SearchResult`. |
| `update_folder(folder, index_path)` | načte index, zavolá `update_index` (část 4) a uloží index jen tehdy, když se něco změnilo. Vrací `UpdateReport` (souhrn změn, přeskočené nové soubory, čas). |

Pomocné: `_rank` (překlad `doc_id` na cesty a sestavení údajů pro BM25), `_sort_results` (řazení), `_snippet` (výřez ze souboru, `None`, když soubor zmizel).

### Řazení

Výchozí je relevance (BM25). Zadání zakazuje řadit jen podle názvu nebo počtu shod, proto jsou ostatní režimy volitelné.

| `sort_by` | Klíč | Přirozený směr |
|---|---|---|
| `relevance` | skóre BM25 | sestupně |
| `count` | počet výskytů hledaných slov | sestupně |
| `name` | název souboru | vzestupně |
| `date` | čas změny | sestupně |
| `size` | velikost souboru | sestupně |
| `length` | počet slov v dokumentu | sestupně |

Řazení jsou **dvě stabilní po sobě**: nejdřív podle cesty, potom podle klíče (`reverse` zachovává stabilitu). Při shodě klíče tak vždy rozhoduje cesta vzestupně a výsledek nezávisí na pořadí v indexu. `SearchResult.score` zůstává vždy skóre BM25, i když je řazení jiné.

### Rozhodnutí

- **Soubor indexu** je mimo indexovanou složku, aby se nezaindexoval sám.
- **Cesty v indexu jsou absolutní** (`resolve()`), takže `update` funguje odkudkoli a výřez se vždy najde. Cena: index není přenosný na jiný počítač.
- **Výřez se čte jen u zobrazených výsledků**, ne u všech nalezených.
- **Chyby nepřekládá**, jen je vyhazuje. Vypisuje je rozhraní.
- **Předběžná kontrola nových souborů v `update_folder`** je dočasné obejití, aby vadný nový soubor neshodil aktualizaci. Po opravě v části 4 se odstraní.

## 4. ui.py: příkazová řádka

| Prvek | Význam |
|---|---|
| `build_parser()` | `argparse` s příkazy `index`, `search`, `update`, `gui` |
| `main(argv)` | zpracuje argumenty, zavolá obsluhu příkazu, zachytí `SearchEngineError`. Vrací 0 (úspěch), 1 (chyba projektu); chybné argumenty končí kódem 2 přes `argparse`. |
| `_cmd_index`, `_cmd_search`, `_cmd_update`, `_cmd_gui` | obsluha příkazů: zavolá jednu funkci ze `service.py` a vypíše výsledek |
| `render_snippet(snippet, color)` | text výřezu, s barvou obalí nalezená slova ANSI kódy |
| `display_path(path)` | cesta pro výpis, relativní k aktuální složce, jinak celá |
| `SORT_LABELS` | české názvy režimů řazení (používá i GUI) |

Podrobnosti:

- Výpis po `index` a řádek výsledku (`1. cesta score: 8.41`) mají tvar ze zadání.
- Barvy se používají jen v terminálu. Ne při přesměrování, při `--no-color` nebo při nastavené proměnné `NO_COLOR`.
- Výstup se přepne do UTF-8, aby diakritika nespadla na Windows při přesměrování.
- Přeskočené soubory se vypisují na chybový výstup (`stderr`), výsledky na standardní výstup.
- Tkinter se importuje až v příkazu `gui`, takže ostatní příkazy fungují i bez něj.

## 5. gui.py: okno v Tkinteru

Tkinter je ve standardní knihovně, takže nepřidává závislost do `pyproject.toml` a `uv.lock`.

| Prvek | Význam |
|---|---|
| `snippet_segments(snippet)` | rozdělí výřez na úseky `(text, je_zvýrazněný)`. Čistá funkce, jde testovat bez okna. |
| `result_segments(results)` | výsledky jako úseky `(text, značka)` pro widget `Text` (značky `title`, `score`, `snippet`, `hit`) |
| `SearchWindow` | okno: složka s tlačítky, dotaz, řazení a směr, plocha s výsledky, stavový řádek |
| `RESULT_LIMIT` | 20, nejvýše tolik výsledků okno zobrazí |
| `DIRECTIONS` | převod názvu směru na `None` / `True` / `False` |
| `run(index_path)` | otevře okno. Pokud to nejde (například chybí displej), vyhodí `SearchEngineError`. |

Okno volá `service.index_folder`, `service.update_folder` a `service.search`. Chyby projektu zobrazí červeně ve stavovém řádku. Akce běží ve stejném vlákně, takže při indexaci okno na chvíli nereaguje.

## 6. Napojení na ostatní části

| Odkud | Co `service.py` používá |
|---|---|
| Část 1 (textová vrstva) | `read_text`, `fingerprint`, `tokenize`, `make_snippet` |
| Část 2 (index) | `InvertedIndex` (`add_document(info, tokens)`, `get_postings`, `get_info`, `get_doc_id`, `doc_length`, `doc_count`, `avg_doc_length`, `vocab_size`), `load_index`, `save_index` |
| Část 3 (dotazy) | `query.search.search(text, index, tokenize)` → `QueryResult(doc_ids, terms)` |
| Část 4 (ranking, update) | `rank_documents` (BM25), `update_index` → `UpdateSummary` |

`service.py` je jediné místo, které závisí na částech 2 až 4. Když se změní jejich rozhraní, upravuje se jen tady.

## 7. Chyby a jejich ošetření

| Situace | Výjimka | Chování |
|---|---|---|
| složka neexistuje | `FolderNotFoundError` (`service.py`) | `Chyba: ...`, kód 1 |
| vadný dotaz | `QueryError` (část 3) | `Chyba: ...`, kód 1 |
| chybějící nebo poškozený index | `IndexFileError` a potomci (část 2) | `Chyba: ...`, kód 1 |
| neplatný `limit` nebo `sort_by` | `ValueError` | CLI ji nepustí díky `argparse` |
| okno nejde otevřít | `SearchEngineError` | `Chyba: ...`, kód 1 |
| vadný soubor při indexaci nebo aktualizaci | `FileReadError` | soubor se přeskočí, vypíše se do `skipped` s důvodem |

`main()` v `ui.py` zachytává jedinou třídu `SearchEngineError`, ze které dědí všechny chyby projektu.

## 8. Testy

| Soubor | Co ověřuje |
|---|---|
| `tests/test_service.py` | `collect_files`, indexace včetně vadných souborů, hledání (AND, OR, negace, fráze, diakritika), řazení všech režimů, chybové stavy, aktualizace |
| `tests/test_cli.py` | CLI přes `main()` a spuštění přes `python -m` |
| `tests/test_gui.py` | čisté funkce a okno (bez displeje se testy okna přeskočí) |

Testy používají dočasné složky (`tmp_path`). Spuštění: `uv run pytest tests/test_service.py tests/test_cli.py tests/test_gui.py -q`.

## 9. Známá omezení

- Hledání je bez stemmingu a více slov v dotazu znamená implicitní AND (část 3).
- Indexují se jen `.txt`.
- Index má absolutní cesty a není přenosný na jiný počítač.
- Výřez se čte z původního souboru. Když se soubor po indexaci změnil, výřez nemusí obsahovat shodu, a když zmizel, je výsledek bez výřezu.
- Dotaz tvořený jedním slovem s mínusem (`search "-java"`) vezme `argparse` jako přepínač. Obejde se zápisem `search -- "-java"`, ale takový dotaz je stejně neplatný (jen negace).
- GUI při indexaci a aktualizaci chvíli nereaguje a zobrazí nejvýše 20 výsledků.
- Předběžná kontrola nových souborů v `update_folder` je dočasné obejití závislé na části 4.