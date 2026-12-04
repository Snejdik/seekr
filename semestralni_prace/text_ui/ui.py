"""Příkazová řádka: index, search, update.

Modul jen zpracuje argumenty, zavolá service.py a vypíše výsledek. Žádná
logika hledání tu není. Chyby projektu (SearchEngineError) zachytí na jednom
místě v main().
"""

from __future__ import annotations

import argparse  # knihovna pro zpracování argumentů cli
import os
import sys  # umožňuje pracovat s proměnnými prostředí
from collections.abc import Sequence  # Sequence = typová anotace pro posloupnost hodnot
from pathlib import Path  # pohodlná práce se souborovými cestami

from ..models import SearchEngineError, Snippet
from . import service

_HIGHLIGHT = "\033[1;33m"  # ANSI KÓD - nastaví tučně žluté zvýraznění textu v terminálu
_RESET = "\033[0m"  # vrátí text na původní vzhled
SORT_LABELS = {
    "relevance": "relevance",
    "count": "počet výskytů",
    "name": "název",
    "date": "datum změny",
    "size": "velikost",
    "length": "délka dokumentu",
}  # srozumitelnější popisky pro uživatele místo technických názvů


# POMOCNÉ FUNKCE


def display_path(path: str) -> str:
    """Cesta pro výpis: relativní k aktuální složce, jinak celá (s lomítky)."""
    p = Path(path)
    try:
        return p.relative_to(Path.cwd()).as_posix()
    except ValueError:
        return p.as_posix()  # sjednotí zápis lomítek na /


# pokud je mimo aktuální složku, zobrazí se celá cesta


def render_snippet(snippet: Snippet, color: bool) -> str:
    """Text výřezu; s barvou obalí nalezená slova ANSI kódy."""
    if not color or not snippet.highlights:
        return snippet.text
    parts: list[str] = []
    pos = 0
    for start, end in sorted(snippet.highlights):
        if start < pos:  # překryv by rozbil výpis
            continue
        parts.append(snippet.text[pos:start])
        parts.append(f"{_HIGHLIGHT}{snippet.text[start:end]}{_RESET}")
        pos = end
    parts.append(snippet.text[pos:])
    return "".join(parts)


def _use_color(no_color: bool) -> bool:
    """Rozhoduje se, jestli se při výpisu použijí barvy.
    Barvy se použijí, když uživatel nezadal --no-color,
    není nastavena systémová proměnná NO_COLOR,
    výstup směřuje do terminálu, nikoliv do souboru"""
    return not no_color and "NO_COLOR" not in os.environ and sys.stdout.isatty()


def _use_utf8() -> None:
    """Výstup vždy v UTF-8, aby diakritika nespadla na Windows při přesměrování."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _print_skipped(skipped: list[tuple[str, str]]) -> None:
    """Vypisuje soubory, které program při zpracování přeskočil."""
    if not skipped:
        return
    print(f"Přeskočeno souborů: {len(skipped)}", file=sys.stderr)
    for path, reason in skipped:
        print(f"  {display_path(path)}: {reason}", file=sys.stderr)


def _positive_int(value: str) -> int:
    """Kontroluje, jestli zadaná hodnota představuje kladné celé číslo."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' není celé číslo") from None
    if number < 1:
        raise argparse.ArgumentTypeError("číslo musí být kladné")
    return number


# PŘÍKAZY


def _cmd_index(args: argparse.Namespace) -> int:
    """Slouží k vytvoření indexu dokumentů."""
    report = service.index_folder(args.folder, args.index)
    print(f"{report.indexed} documents indexed")
    print(f"{report.unique_words} unique words")
    print(f"Index created in {report.seconds:.2f} seconds")
    _print_skipped(report.skipped)
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    """Zajišťuje vyhledávání dokumentů."""
    results = service.search(
        args.query, args.index, args.limit, args.sort, args.descending
    )
    if not results:
        print("Nic nenalezeno.")
        return 0
    if args.sort != service.DEFAULT_SORT:
        print(f"Řazeno podle: {SORT_LABELS[args.sort]}")
    color = _use_color(args.no_color)
    for number, result in enumerate(results, start=1):
        print(f"{number}. {display_path(result.path)} score: {result.score:.2f}")
        if result.snippet is not None:
            print(f"   {render_snippet(result.snippet, color)}")
    return 0


def _cmd_update(args: argparse.Namespace) -> int:
    """Slouží k aktualizaci již vytvořeného indexu podle aktuálního stavu souborů na disku."""
    report = service.update_folder(args.folder, args.index)
    summary = report.summary
    print(f"Aktualizace dokončena za {report.seconds:.2f} s")
    print(
        f"přidáno: {len(summary.added)}, změněno: {len(summary.modified)}, "
        f"smazáno: {len(summary.deleted)}, beze změny: {summary.unchanged}"
    )
    for sign, paths in (
        ("+", summary.added),
        ("~", summary.modified),
        ("-", summary.deleted),
    ):
        for path in paths:
            print(f"{sign} {display_path(path)}")
    _print_skipped(report.skipped)
    return 0


def _cmd_gui(args: argparse.Namespace) -> int:
    """Spustí grafické uživatelské rozhraní programu."""
    try:
        from . import gui  # Tkinter se načte až tady, CLI funguje i bez něj
    except ImportError:
        print(
            "Chyba: Tkinter není k dispozici (na Linuxu balíček python3-tk).",
            file=sys.stderr,
        )
        return 1
    gui.run(args.index)
    return 0


# ARGUMENTY A VSTUPNÍ BOD


def build_parser() -> argparse.ArgumentParser:
    """Tato funkce vytváří parser, který určuje, jaké příkazy a argumenty může uživatel zadávat."""
    parser = argparse.ArgumentParser(
        prog="python -m semestralni_prace",
        description="Lokální vyhledávač dokumentů.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add_index_option(sub: argparse.ArgumentParser) -> None:
        """Vytváří argument --index, který určuje umístění souboru s indexem.
        Pokud uživatel žádnou cestu nezadá, použije se výchozí cesta service.DEFAULT_INDEX."""
        sub.add_argument(
            "--index",
            type=Path,
            default=service.DEFAULT_INDEX,
            help=f"soubor s indexem (výchozí: {service.DEFAULT_INDEX})",
        )

    index = commands.add_parser("index", help="zaindexuje složku s dokumenty")
    index.add_argument("folder", type=Path, help="složka s .txt soubory")
    add_index_option(index)
    index.set_defaults(handler=_cmd_index)

    search = commands.add_parser("search", help="vyhledá dokumenty podle dotazu")
    search.add_argument("query", help="dotaz, např. 'python -java' nebo '\"a b\"'")
    add_index_option(search)
    search.add_argument(
        "--limit", type=_positive_int, default=10, help="počet výsledků (výchozí 10)"
    )
    search.add_argument(
        "--sort",
        choices=service.SORT_MODES,
        default=service.DEFAULT_SORT,
        help="řazení výsledků (výchozí relevance)",
    )
    direction = search.add_mutually_exclusive_group()
    direction.add_argument(
        "--asc",
        dest="descending",
        action="store_const",
        const=False,
        default=None,
        help="vzestupně",
    )
    direction.add_argument(
        "--desc",
        dest="descending",
        action="store_const",
        const=True,
        default=None,
        help="sestupně",
    )
    search.add_argument("--no-color", action="store_true", help="bez zvýraznění")
    search.set_defaults(handler=_cmd_search)

    update = commands.add_parser("update", help="aktualizuje index podle změn na disku")
    update.add_argument("folder", type=Path, help="složka s .txt soubory")
    add_index_option(update)
    update.set_defaults(handler=_cmd_update)

    gui = commands.add_parser("gui", help="otevře okno aplikace")
    add_index_option(gui)
    gui.set_defaults(handler=_cmd_gui)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Spustí příkaz. Vrací 0 při úspěchu a 1 při chybě projektu."""
    _use_utf8()
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except SearchEngineError as exc:
        print(f"Chyba: {exc}", file=sys.stderr)
        return 1
