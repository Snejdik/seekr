# Index a persistence

Část 2: obrácený index a jeho ukládání do souboru. Kód je ve složce `semestralni_prace/index/`.

## Co index dělá

Při hledání se program nedívá do souborů, ale do indexu. Je to rejstřík: ke každému slovu si pamatuje, ve kterých dokumentech je a na jakých pozicích.

```
"python" -> {0: [0, 3]}          slovo python je v dokumentu 0 na pozicích 0 a 3
"je"     -> {0: [1], 1: [1]}     slovo je je v dokumentu 0 i 1
```

Soubory se čtou jednou při indexaci, ne při každém dotazu.

## Rozhodnutí

### Proč ukládáme pozice slov

Bez pozic bychom věděli jen to, že slovo v dokumentu někde je. Fráze jako `"python generator"` ale vyžadují, aby slova stála hned za sebou, a to se pozná jen podle pozic. Četnost slova v dokumentu dostaneme zadarmo jako `len(pozice)`.

### Jak vypadá `doc_id`

`doc_id` je celé číslo, které přiděluje index. Cesta zůstává v metadatech.

- Číslo je kratší než cesta a v souboru s indexem zabere míň místa.
- Index číslo nikdy nepoužije znovu, ani po smazání dokumentu (počítadlo `next_id`). Číslo se ukládá do souboru, takže to platí i po načtení.
- Ostatní části pracují s cestami (ranking). Proto má index `get_doc_id(path)` a `get_info(doc_id)`, které převádějí oběma směry.
- Když se přidá soubor se stejnou cestou, starý záznam se nejdřív smaže.

### Metadata dokumentu

Ke každému dokumentu si index pamatuje `FileInfo` (cesta, velikost, čas změny, hash) a počet tokenů. Ranking potřebuje délky a průměrnou délku kolekce (`doc_length`, `avg_doc_length`). Podle velikosti, času změny a hashu pak část 4 pozná, že se soubor změnil.

### Slova každého dokumentu

Index si kromě `postings` drží i opačný směr: `doc_terms` říká, která slova obsahuje který dokument. `remove_document` tak projde jen slova mazaného dokumentu a ne celý slovník. Do souboru se `doc_terms` neukládá, `load_index` ho složí z `postings`, takže formát zůstal ve verzi 1.

### Proč JSON s verzí

- Soubor se dá otevřít a přečíst, takže se snadno ladí.
- Načtení nespouští žádný kód ze souboru. U formátu `pickle` by cizí soubor mohl spustit libovolný kód.
- Součástí souboru je značka formátu (`seekr-index`) a číslo verze. Podle nich poznáme cizí nebo starý soubor a nepokusíme se ho číst.

Příklad souboru:

```json
{
  "format": "seekr-index",
  "version": 1,
  "next_id": 2,
  "documents": {
    "0": {"path": "a.txt", "size": 10, "mtime": 1.5, "sha256": "...", "length": 3},
    "1": {"path": "b.txt", "size": 20, "mtime": 2.5, "sha256": "...", "length": 2}
  },
  "postings": {
    "python": {"0": [0, 2]},
    "je": {"0": [1], "1": [1]},
    "java": {"1": [0]}
  }
}
```

JSON umí mít jako klíč jen text, takže se `doc_id` uloží jako `"0"`. Při načtení se převádí zpět na číslo.

### Atomický zápis

Index se nejdřív zapíše do `index.json.tmp` a pak ho `os.replace` přejmenuje na `index.json`. Přejmenování je jedna operace, takže cílový soubor je vždy celý starý, nebo celý nový. Kdyby program spadl uprostřed zápisu, zůstane starý index nepoškozený. Dočasný soubor je při přejmenování zavřený, což vyžaduje Windows.

Když se zápis nepodaří (plný disk, neexistující složka, chybějící práva), `save_index` smaže dočasný soubor a vyhodí `IndexFileError`. Program tak nespadne s obyčejnou `OSError` a CLI chybu zachytí.

### Bezpečné načtení

Načtení kontroluje soubor krok po kroku. Každý druh problému má vlastní výjimku, všechny dědí od `IndexFileError` a ta od `SearchEngineError`, takže je CLI zachytí jedním `except`.

| Problém | Výjimka |
| --- | --- |
| soubor nejde otevřít | `IndexFileError` |
| soubor je prázdný | `EmptyIndexFileError` |
| není platný JSON nebo UTF-8, nebo má špatnou strukturu | `CorruptIndexFileError` |
| platný JSON, ale není to náš index | `ForeignIndexFileError` |
| náš index v jiné verzi formátu | `UnsupportedIndexVersionError` |

Špatná struktura znamená i špatný typ hodnoty (třeba `"length": "3"`) nebo slovo, které odkazuje na neexistující dokument. Bez téhle kontroly by se soubor načetl a program by spadl až při hledání na `TypeError` nebo `KeyError`.

### Cesty

Index ukládá cestu přesně tak, jak ji dostane v `FileInfo`. `service.py` indexuje absolutní cesty a `fingerprint` je vrací s lomítky `/` (`as_posix()`). Díky tomu `update` funguje z libovolné složky a výřez se vždy najde. Po přesunutí nebo přejmenování složky se cesty v indexu přestanou shodovat a je potřeba spustit `index` znovu.

## API

| Metoda | Co dělá |
| --- | --- |
| `add_document(info, tokens)` | přidá dokument, vrátí jeho `doc_id` |
| `remove_document(doc_id)` | smaže dokument i slova, která po něm zůstala prázdná |
| `get_postings(term)` | vrátí `{doc_id: [pozice]}`, neznámé slovo dá prázdný slovník |
| `doc_count()` | počet dokumentů |
| `vocab_size()` | počet různých slov v indexu |
| `doc_length(doc_id)` | počet tokenů dokumentu |
| `avg_doc_length()` | průměrná délka, prázdný index dá 0.0 |
| `get_info(doc_id)` | `FileInfo` dokumentu |
| `get_doc_id(path)` | `doc_id` podle cesty, nebo `None` |
| `save_index(index, path)` | uloží index do souboru |
| `load_index(path)` | načte index ze souboru |

## Známá omezení

- Načtení kontroluje typy a odkazy, ne smysl hodnot. Záporná délka dokumentu by prošla.
- Zápis i načtení pracují s celým indexem najednou, ne po částech.
- Atomický zápis chrání před pádem programu. Před přejmenováním se nevolá `fsync`, takže při výpadku proudu ve špatnou chvíli by mohl zůstat prázdný soubor.
