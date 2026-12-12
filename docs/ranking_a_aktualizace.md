# Část 4: ranking a aktualizace indexu

Tento dokument popisuje část 4 projektu: výpočet relevance dokumentů pomocí algoritmu BM25, detekci změn souborů a inkrementální aktualizaci obráceného indexu. Kód je ve složce `semestralni_prace/ranking/`.

## 1. Co tato část dělá

Ranking řeší pořadí dokumentů, které už vyhověly dotazu. Aktualizace potom udržuje index v souladu se soubory na disku, aniž by bylo potřeba znovu indexovat celou složku.

```
search  QueryResult(doc_ids, terms) -> service._rank -> rank_documents
        -> SearchResult(path, score) -> řazení a výpis

update  soubory na disku + metadata v indexu -> classify_file
        -> ADDED / MODIFIED / DELETED / UNCHANGED
        -> update_index -> UpdateSummary -> save_index v service.py
```

Část 4 sama nezpracovává text dotazu a neřeší výpis do CLI nebo GUI. Používá rozhraní indexu a textové vrstvy, zatímco ukládání indexu a další řazení výsledků zůstává v `service.py`.

## 2. Soubory

| Soubor | Role |
|---|---|
| `ranking/bm25.py` | výpočet IDF a skóre BM25, vytvoření a seřazení výsledků podle relevance |
| `ranking/change_detector.py` | porovnání aktuálních souborů s metadaty uloženými v indexu |
| `ranking/index_updater.py` | provedení změn v indexu, přeskočení vadných souborů a sestavení souhrnu |
| `ranking/changes.py` | výčet `ChangeStatus` a datová třída `UpdateSummary` |
| `ranking/errors.py` | výjimka `RankingError` pro chyby rankingu a aktualizace |

## 3. bm25.py: hodnocení relevance

### Princip BM25

BM25 přiřadí dokumentu číselné skóre podle výskytů hledaných termínů. Skóre jednoho dokumentu je součet příspěvků jednotlivých termínů dotazu:

```
IDF = ln(1 + (N - df + 0.5) / (df + 0.5))

BM25 = Σ IDF × (tf × (k1 + 1)) /
       (tf + k1 × (1 - b + b × |D| / avgdl))
```

| Značka | Význam |
|---|---|
| `N` | počet všech dokumentů v indexu |
| `df` | počet dokumentů obsahujících daný termín |
| `tf` | počet výskytů termínu v hodnoceném dokumentu |
| `|D|` | počet tokenů v hodnoceném dokumentu |
| `avgdl` | průměrný počet tokenů na dokument v celém indexu |

Algoritmus kombinuje tři jevy:

- **Vzácnost termínu (IDF):** termín, který je jen v několika dokumentech, má větší váhu než slovo obsažené téměř všude.
- **Četnost termínu (TF):** opakovaný výskyt slova skóre zvýší, ale jeho další vliv se postupně snižuje. Dvacet výskytů proto nedá dvacetkrát vyšší příspěvek než jeden výskyt.
- **Normalizace délky:** dlouhý dokument nemá získat vyšší skóre jen proto, že obsahuje více textu. Délka dokumentu se porovnává s průměrnou délkou kolekce.

Skóre není pravděpodobnost a nemá pevný rozsah. Slouží hlavně k porovnání dokumentů nalezených pro stejný dotaz.

### Parametry a mezní případy

Výchozí parametry jsou `k1 = 1.5` a `b = 0.75`.

- `k1` reguluje nasycení vlivu četnosti termínu. Záporná hodnota není povolena.
- `b` reguluje vliv délky dokumentu a musí být v intervalu `<0.0, 1.0>`. Při `b = 0` se délka nezohledňuje, při `b = 1` je normalizace plná.
- Neplatné parametry vyvolají `RankingError`.
- Prázdný dotaz, prázdný index, nulová délka dokumentu nebo nulová průměrná délka vedou ke skóre `0.0`, takže nedochází k dělení nulou.
- Termín, který v dokumentu není, se přeskočí a do skóre přispěje nulou.

### Řazení

`rank_documents()` spočítá skóre všech kandidátů a vrátí seznam `SearchResult(path, score)`. Řadí sestupně podle skóre a při shodě vzestupně podle cesty:

```
(-result.score, result.path)
```

Pořadí proto nezávisí na původním pořadí kandidátů. Další režimy řazení (`count`, `name`, `date`, `size`, `length`) přidává až `service.py`. Zobrazené `SearchResult.score` zůstává skóre BM25 i při použití jiného řazení.

## 4. change_detector.py: detekce změn

Index si ke každému dokumentu ukládá `FileInfo(path, size, mtime, sha256)`. Funkce `classify_file()` porovná aktuální soubor s těmito údaji a vrátí stav spolu s aktuálními metadaty.

| Stav | Jak vznikne |
|---|---|
| `ADDED` | cesta souboru zatím není v indexu; novému souboru se spočítá otisk |
| `UNCHANGED` | velikost a `mtime` se shodují se záznamem v indexu |
| `UNCHANGED` | metadata se změnila, ale nový SHA-256 je stejný jako uložený, takže obsah zůstal beze změny |
| `MODIFIED` | metadata se změnila a aktuální SHA-256 je odlišný |
| `DELETED` | cesta je v indexu, ale chybí v seznamu souborů předaném z disku |

### Rozhodnutí

- **Velikost a `mtime` jako rychlá kontrola:** pokud se shodují, není potřeba otevírat soubor a počítat hash.
- **SHA-256 jako rozhodující kontrola obsahu:** pouhé „dotčení“ souboru nebo jiná změna `mtime` bez úpravy obsahu nevede k nové indexaci.
- **Cesty jako identita souboru:** porovnávají se cesty zapsané přes `as_posix()`. Přejmenování nebo přesunutí proto vypadá jako smazání starého souboru a přidání nového.
- **Oddělené funkce:** `classify_file()` řeší jeden soubor, zatímco `detect_changes()` umí porovnat celý seznam a doplnit smazané cesty. `update_index()` záměrně volá `classify_file()` po jednotlivých souborech, aby mohl zachytit chybu jednoho souboru a pokračovat u ostatních.

## 5. index_updater.py: aktualizace indexu

`update_index(index, disk_paths)` provede jen potřebné změny:

1. Z dokumentů v indexu vytvoří mapu `cesta -> FileInfo`.
2. Postupně klasifikuje soubory z `disk_paths`. Chybu čtení jednoho souboru zapíše do `skipped` a nepřeruší celou aktualizaci.
3. Indexované cesty, které na disku chybí, označí jako `DELETED`.
4. Zpracuje změny v seřazeném pořadí podle cesty, takže výsledný souhrn je deterministický.
5. Vrátí `UpdateSummary`; samotné uložení indexu nechává na `service.py`.

| Stav | Změna v indexu |
|---|---|
| `UNCHANGED` | dokument zůstává beze změny a zachovává si původní `doc_id` |
| `ADDED` | soubor se přečte přes `read_text`, tokenizuje a přidá do indexu |
| `MODIFIED` | starý dokument se odstraní a nová verze se přečte a přidá; vznikne nové `doc_id` a staré postingy zmizí |
| `DELETED` | dokument a jeho postingy se odstraní z indexu |

U změněného souboru se starý záznam odstraní ještě před čtením nového obsahu. Když je nová verze prázdná, binární nebo nečitelná, soubor skončí ve `skipped` a starý obsah už nezůstane ve výsledcích vyhledávání.

### UpdateSummary

Neměnná datová třída `UpdateSummary` obsahuje:

| Pole | Význam |
|---|---|
| `added` | cesty úspěšně přidaných dokumentů |
| `modified` | cesty úspěšně nahrazených dokumentů |
| `deleted` | cesty dokumentů odstraněných z indexu |
| `skipped` | dvojice `(cesta, důvod)` souborů, které nešlo zpracovat |
| `unchanged` | počet souborů, které se nemusely znovu indexovat |

`service.update_folder()` uloží index při přidání, změně nebo smazání dokumentu, ale i při neprázdném `skipped`. Poslední případ je potřeba kvůli změněným souborům, u kterých už byl odstraněn jejich starý záznam. Při aktualizaci bez jakékoli změny se soubor indexu neukládá.

## 6. API a napojení na ostatní části

| Funkce / třída | Co dělá |
|---|---|
| `compute_idf(total_docs, docs_with_term)` | spočítá IDF jednoho termínu; pro prázdný index nebo nulový výskyt vrátí `0.0` |
| `bm25_score(...)` | spočítá skóre jednoho dokumentu vůči zadaným termínům |
| `rank_documents(...)` | vytvoří `SearchResult` pro kandidáty a seřadí je podle relevance a cesty |
| `classify_file(path, indexed_files)` | určí stav jednoho souboru a vrátí jeho aktuální `FileInfo` |
| `detect_changes(disk_paths, indexed_files)` | porovná celou skupinu souborů a doplní smazané cesty |
| `update_index(index, disk_paths)` | provede inkrementální aktualizaci a vrátí `UpdateSummary` |
| `ChangeStatus` | výčet stavů `ADDED`, `MODIFIED`, `DELETED`, `UNCHANGED` |
| `RankingError` | chyba rankingu nebo aktualizace, dědí ze `SearchEngineError` |

| Co část 4 používá / nabízí | Protistrana |
|---|---|
| `SearchResult`, `FileInfo`, `FileReadError`, `SearchEngineError` | sdílené `models.py` |
| `fingerprint()` pro velikost, `mtime` a SHA-256 | `text_ui/text.py` |
| `read_text()` a `tokenize()` pro nový obsah dokumentu | `text_ui/text.py` |
| `InvertedIndex`, zejména `add_document`, `remove_document`, `get_doc_id` | část 2, index |
| počty výskytů, délky dokumentů a průměrnou délku pro BM25 | sestavuje `service._rank()` z indexu a posting listů |
| `rank_documents()` a `update_index()` | volá `text_ui/service.py` pro CLI i GUI |

## 7. Chyby a jejich ošetření

| Situace | Výjimka / výsledek | Chování |
|---|---|---|
| záporné `k1` | `RankingError` | výpočet skóre se odmítne |
| `b` mimo `<0.0, 1.0>` | `RankingError` | výpočet skóre se odmítne |
| prázdný dotaz nebo index, nulové délky | skóre `0.0` | žádná výjimka ani dělení nulou |
| nový nebo změněný soubor nejde přečíst | `FileReadError` a její potomci | soubor se zapíše do `skipped` s důvodem a aktualizace pokračuje |
| otisk souboru nejde spočítat během detekce | `FileReadError` | soubor se přeskočí a ostatní soubory se zpracují |
| metadata už indexovaného souboru nejde přečíst | `RankingError` | chybu zachytí společná obsluha aplikace přes `SearchEngineError` |

Oddělení souborů do `skipped` znamená, že jeden vadný dokument nezabrání aktualizaci platných dokumentů. `RankingError` naopak označuje chybu výpočtu nebo metadat, kterou řeší vyšší vrstva aplikace.

## 8. Testy

| Soubor | Co ověřuje |
|---|---|
| `tests/test_bm25.py` | porovnání s ručně spočítanými hodnotami BM25, pořadí dokumentů, řazení při shodě, neplatné parametry a mezní případy |
| `tests/test_change_detector.py` | všechny čtyři stavy souborů, stejný obsah při změněném `mtime` a chybu při čtení metadat |
| `tests/test_index_updater.py` | první indexaci, opakovanou aktualizaci bez změn, přidané/změněné/smazané dokumenty, zachování ID nezměněných dokumentů, odstranění starých postingů a přeskočení souboru, který zmizel během detekce |
| `tests/test_service.py` | napojení rankingu a aktualizace na index, persistence, vyhledávání a ostatní režimy řazení |
| `tests/test_cli.py` | výpis změn a přeskočených souborů přes příkazovou řádku |

Spuštění jednotkových testů části 4:

```
uv run pytest tests/test_bm25.py tests/test_change_detector.py tests/test_index_updater.py -q
```

## 9. Známá omezení

- Přejmenování nebo přesunutí souboru se projeví jako `DELETED` + `ADDED`, takže dokument dostane nové `doc_id`.
- Pokud se změní obsah souboru, ale zůstane zachována jeho velikost i přesná hodnota `mtime`, rychlá kontrola soubor označí jako nezměněný a SHA-256 se nepočítá.
- Když se změní pouze `mtime` a obsah zůstane stejný, nová hodnota `mtime` se neukládá do indexu. Při další aktualizaci se proto hash stejného souboru počítá znovu.
- Aktualizace vždy projde seznam souborů ve složce, i když obsah znovu indexuje jen u přidaných a změněných dokumentů.
- BM25 hodnotí jen dokumenty, které už vyhověly dotazu; nemění logiku dotazu a nedoplňuje dokumenty, které vyhodnocení dotazu odfiltrovalo.
