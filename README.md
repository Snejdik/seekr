# Seekr

Frayerska semestralni prace.

## Instalace

Potrebujes [uv](https://docs.astral.sh/uv/). Pak:

```bash
git clone https://github.com/Snejdik/seekr.git
cd seekr
uv sync
uv run pre-commit install
```

`pre-commit install` staci udelat jednou. Pri kazdem `git commit` se pak
automaticky spusti `ruff` a `pytest`.

## Spuštění

Všechny příkazy se spouští z kořene projektu (složka s `pyproject.toml`):

```powershell
uv run python -m semestralni_prace <příkaz> [argumenty]
```

Nápovědu zobrazí:

```powershell
uv run python -m semestralni_prace --help
uv run python -m semestralni_prace search --help
```

## Prikazy

| Co | Prikaz |
| --- | --- |
| Testy | `uv run pytest` |
| Kontrola kodu | `uv run ruff check .` |
| Formatovani | `uv run ruff format .` |
| Pridat knihovnu | `uv add <balicek>` |
| Pridat vyvojovy nastroj | `uv add --dev <balicek>` |

Po `uv add` commitni `pyproject.toml` i `uv.lock`.

## Příkazy pokračování

Všechny čtyři příkazy (index, search, update, gui) mají přepínač `--index CESTA`, který určuje soubor s indexem (výchozí je `seekr_index.json` v aktuální složce). U všech příkazů musí být stejný, jinak se hledá v jiném indexu, než který byl vytvořen.

### `index` – vytvoření indexu

```powershell
uv run python -m semestralni_prace index <složka> [--index CESTA]
```

Projde složku včetně podsložek, zaindexuje všechny soubory s příponou `.txt` a uloží index. Prázdné, binární a nečitelné soubory přeskočí a vypíše je na standardní chybový výstup.

Příklad výstupu:

```
3 documents indexed
17 unique words
Index created in 0.01 seconds
Přeskočeno souborů: 2
  tests/data/prazdny.txt: soubor je prázdný
  tests/data/binarni.txt: binární soubor (obsahuje nulové bajty)
```

### `search` – vyhledávání

```powershell
uv run python -m semestralni_prace search "<dotaz>" [--index CESTA] [--limit N] [--sort REŽIM] [--asc | --desc] [--no-color]
```

| Přepínač | Význam |
|---|---|
| `--index CESTA` | soubor s indexem (výchozí `seekr_index.json`) |
| `--limit N` | počet zobrazených výsledků, kladné celé číslo (výchozí 10) |
| `--sort REŽIM` | řazení výsledků, viz tabulka níže (výchozí `relevance`) |
| `--asc` / `--desc` | vzestupně / sestupně, nelze zadat zároveň (výchozí je přirozený směr režimu) |
| `--no-color` | vypne barevné zvýraznění nalezených slov |

Příklad výstupu:

```
1. testdata/python.txt score: 0.42
   Python supports generators and iterators. Python is great.
2. testdata/java.txt score: 0.21
   Java is a language, not python.
```

Nalezená slova se v terminálu zvýrazní tučnou žlutou. Barvy se nepoužijí, pokud je zadáno `--no-color`, je nastavena proměnná prostředí `NO_COLOR`, nebo výstup nesměřuje do terminálu (například při přesměrování do souboru).

### `update` – aktualizace indexu

```powershell
uv run python -m semestralni_prace update <složka> [--index CESTA]
```

Porovná soubory na disku s indexem a upraví ho. Index se uloží, jen když se něco změnilo. Výpis označuje změny:

```
Aktualizace dokončena za 0.01 s
přidáno: 1, změněno: 1, smazáno: 1, beze změny: 1
+ testdata/nove.txt
~ testdata/java.txt
- testdata/kun.txt
```

Změnu souboru poznává nejdřív podle velikosti a času změny, a pokud se liší, ověří ji ještě otiskem SHA-256, takže pouhé „dotčení“ souboru se nepočítá jako změna.

Nové soubory, které nejdou přečíst (prázdné, binární, nečitelné), se přeskočí a vypíšou na standardní chybový výstup stejně jako u `index`.

### `gui` – okno aplikace

```powershell
uv run python -m semestralni_prace gui [--index CESTA]
```

Otevře okno v Tkinteru (součást standardní knihovny Pythonu, nepřidává žádnou závislost). Okno volá stejné funkce ze `service.py` jako příkazová řádka.

| Prvek | Co dělá |
|---|---|
| Složka, `Vybrat…` | složka s `.txt` soubory (výběr přes dialog) |
| `Indexovat` | vytvoří index od nuly, přeskočené soubory vypíše do plochy s výsledky |
| `Aktualizovat` | aktualizuje index podle změn na disku, vypíše přidané (`+`), změněné (`~`) a smazané (`-`) soubory |
| Dotaz, `Hledat` | dotaz se stejnou syntaxí jako v CLI, hledat jde i klávesou Enter |
| Řazení, Směr | stejné režimy jako `--sort` a `--asc` / `--desc` (výchozí relevance a přirozený směr) |
| Plocha s výsledky | cesta, skóre BM25 a výřez, nalezená slova jsou zvýrazněná žlutě |
| Stavový řádek | počet výsledků, souhrn indexace, chyby červeně (například vadný dotaz nebo chybějící index) |

Okno zobrazí nejvýše 20 výsledků. Tkinter se načítá až při příkazu `gui`, takže ostatní příkazy fungují i bez něj. Na Linuxu může být potřeba balíček `python3-tk`, jinak program vypíše chybu a skončí s kódem `1`.

## Syntaxe dotazu

| Zápis | Význam |
|---|---|
| `python generators` | obě slova musí být v dokumentu (implicitní AND) |
| `python OR java` | aspoň jedno ze slov |
| `python -java` | obsahuje `python`, ale neobsahuje `java` |
| `"přesná fráze"` | slova hned za sebou v tomto pořadí |
| `python -"a b"` | negace fráze |

Pravidla:

- Priorita operátorů je negace, potom AND, potom OR.
- `OR` je operátor jen velkými písmeny. V uvozovkách (`"OR"`) nebo malými písmeny je to obyčejné slovo.
- Pomlčka je negace jen tehdy, když bezprostředně předchází slovu nebo frázi. Uvnitř slova (`e-mail`) je to běžný znak a slovo se bere jako fráze.
- Velikost písmen a diakritika se ignorují, takže `KŮŇ` najde `kůň`.
- Každá větev dotazu musí obsahovat aspoň jedno kladné slovo. Samotná negace (`-java`) je chyba.
- V PowerShellu dávej dotaz s uvozovkami do apostrofů: `search '"přesná fráze"'`.
- Hledá se jen v obsahu dokumentů, název souboru se do indexu nedostává.

## Řazení výsledků

| `--sort` | řazení podle | přirozený směr |
|---|---|---|
| `relevance` | skóre BM25 | sestupně |
| `count` | počet výskytů hledaných slov | sestupně |
| `name` | název souboru | vzestupně |
| `date` | čas poslední změny souboru | sestupně |
| `size` | velikost souboru | sestupně |
| `length` | počet slov v dokumentu | sestupně |

Při shodě klíče rozhoduje cesta k souboru vzestupně. Zobrazené skóre je vždy skóre BM25 bez ohledu na zvolené řazení. Při jiném řazení než `relevance` program navíc vypíše řádek `Řazeno podle: …`.

## Návratové kódy a chyby

| Kód | Situace |
|---|---|
| `0` | úspěch (včetně hledání bez výsledků) |
| `1` | chyba projektu, například vadný dotaz, neexistující složka nebo chybějící index. Zpráva začíná `Chyba:` a jde na standardní chybový výstup |
| `2` | neplatné argumenty příkazové řádky (zajišťuje `argparse`) |

Všechny chyby projektu dědí z `SearchEngineError`, kterou CLI zachytává na jednom místě.


## Struktura

```
semestralni_prace/   zdrojovy kod (podbalicky text_ui, index, query, ranking)
tests/               testy
pyproject.toml       zavislosti a nastaveni
```

### Jak to funguje

1. **Indexace:** `text.py` přečte soubor, text se rozdělí na slova, ta se převedou na malá písmena bez diakritiky a uloží se do invertovaného indexu (slovo → dokumenty a pozice).
2. **Dotaz:** `lexer.py` a `parser.py` převedou text dotazu na strom. Slova dotazu se normalizují stejnou funkcí jako dokumenty. `evaluator.py` strom vyhodnotí nad posting listy a vrátí množinu vyhovujících dokumentů.
3. **Ranking:** `bm25.py` spočítá relevanci každého nalezeného dokumentu.
4. **Výpis:** `service.py` výsledky seřadí, doplní výřezy z původních souborů a `ui.py` je vypíše v terminálu, nebo `gui.py` v okně.

### Rozhodnutí

- Soubor indexu je ve výchozím stavu `seekr_index.json` v aktuální složce, tedy mimo indexovanou složku, takže se nezaindexuje sám.
- Indexují se jen soubory `.txt` včetně podsložek, ve kódování UTF-8 (BOM se ignoruje). Soubory v UTF-16 skončí jako binární kvůli nulovým bajtům.
- Cesty v indexu jsou absolutní, takže `update` funguje odkudkoli a výřez se vždy najde.
- Rozhraní (`ui.py` a `gui.py`) neobsahuje žádnou logiku hledání, jen zpracuje vstup, zavolá `service.py` a zobrazí výsledek.
- GUI je v Tkinteru, protože je ve standardní knihovně a nepřidává závislost do `pyproject.toml` a `uv.lock`. Okno je v samostatném `gui.py`, aby se Tkinter načítal jen tehdy, když se opravdu spustí.

## Vývoj

### Testy

```powershell
uv run pytest tests -q
```

Testy pokrývají jednotlivé části i celý program včetně spuštění přes `python -m`. Testy okna se na počítači bez displeje samy přeskočí.

### Lint a formátování

Projekt používá [ruff](https://docs.astral.sh/ruff/) a pre-commit hooky (ruff check, ruff format, pytest). Před commitem je dobré pustit ručně:

```powershell
uv run ruff check
uv run pytest tests -q
```

### Git

Změny se vyvíjejí ve feature větvích (například `feature/text-ui`). Soubory s indexem (`seekr_index.json`, `demo_index.json`) do repozitáře nepatří a měly by být v `.gitignore`.

## Známá omezení

- Filtrovat výsledky podle vlastností souboru (složka, název, datum, velikost) nelze, podle nich se dá jen řadit.
- GUI při indexaci a aktualizaci na chvíli přestane reagovat, dokud operace neskončí.

# Rozdělení týmu
1. Miloš Bínek - Textová vrstva, CLI a GUI
2. Jakub Šnejda - Index a persistence
3. Tomáš Palounek - Dotazovací jazyk
4. Dominik Padyšák - Ranking a aktualizace indexu