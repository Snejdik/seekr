"""Okno aplikace v Tkinteru nad service.py.

Okno jen sbírá vstup (složka, dotaz, řazení), volá service.py a vykresluje
výsledky. Žádná logika hledání tu není. Tvorba textu k vykreslení je v čistých
funkcích (snippet_segments, result_segments), které jdou testovat bez okna.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Sequence
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter import font as tkfont

from ..models import SearchEngineError, SearchResult, Snippet
from . import service
from .ui import SORT_LABELS, display_path

RESULT_LIMIT = 20
DIRECTIONS = {"výchozí": None, "sestupně": True, "vzestupně": False}
_SORT_KEYS = {label: key for key, label in SORT_LABELS.items()}
_ERROR_COLOR = "#b00020"
_HIT_BACKGROUND = "#ffe066"


# TEXT K VYKRESLENÍ (BEZ OKNA)


def snippet_segments(snippet: Snippet) -> list[tuple[str, bool]]:
    """Rozdělí výřez na úseky (text, je_zvýrazněný)."""
    segments: list[tuple[str, bool]] = []
    pos = 0
    for start, end in sorted(snippet.highlights):
        if start < pos:  # překryv by rozbil výpis
            continue
        if start > pos:
            segments.append((snippet.text[pos:start], False))
        segments.append((snippet.text[start:end], True))
        pos = end
    if pos < len(snippet.text):
        segments.append((snippet.text[pos:], False))
    return segments


def result_segments(results: Sequence[SearchResult]) -> list[tuple[str, str]]:
    """Výsledky jako úseky (text, značka) pro widget Text.

    Značky: title, score, snippet, hit.
    """
    segments: list[tuple[str, str]] = []
    for number, result in enumerate(results, start=1):
        segments.append((f"{number}. {display_path(result.path)}", "title"))
        segments.append((f"   score: {result.score:.2f}\n", "score"))
        if result.snippet is not None:
            segments.append(("   ", "snippet"))
            for text, is_hit in snippet_segments(result.snippet):
                segments.append((text, "hit" if is_hit else "snippet"))
            segments.append(("\n", "snippet"))
        segments.append(("\n", "snippet"))
    return segments


# OKNO


class SearchWindow(tk.Tk):
    """Hlavní okno grafického rozhraní aplikace Seekr."""

    def __init__(self, index_path: Path | str = service.DEFAULT_INDEX) -> None:
        """Inicializuje okno, nastaví jeho vlastnosti a připraví ovládací prvky."""
        super().__init__()
        self.title("Seekr")
        self.geometry("860x620")
        self.minsize(640, 420)
        self._index_path = Path(index_path)

        self._folder = tk.StringVar()
        self._query = tk.StringVar()
        self._sort = tk.StringVar(value=SORT_LABELS[service.DEFAULT_SORT])
        self._direction = tk.StringVar(value="výchozí")
        self._status = tk.StringVar()

        self._build()
        self._set_status(
            f"Index: {display_path(str(self._index_path.resolve()))}. "
            "Vyber složku a klikni na Indexovat, nebo rovnou hledej."
        )
        self._query_entry.focus_set()

    # STAVBA OKNA

    def _build(self) -> None:
        """Vytvoří a rozmístí všechny grafické prvky hlavního okna aplikace."""
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(3, weight=1)

        ttk.Label(root, text="Složka:").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(root, textvariable=self._folder).grid(
            row=0, column=1, sticky="ew", padx=6, pady=3
        )
        buttons = ttk.Frame(root)
        buttons.grid(row=0, column=2, sticky="e")
        ttk.Button(buttons, text="Vybrat…", command=self._choose_folder).pack(
            side="left"
        )
        ttk.Button(buttons, text="Indexovat", command=self._on_index).pack(
            side="left", padx=4
        )
        ttk.Button(buttons, text="Aktualizovat", command=self._on_update).pack(
            side="left"
        )

        ttk.Label(root, text="Dotaz:").grid(row=1, column=0, sticky="w", pady=3)
        self._query_entry = ttk.Entry(root, textvariable=self._query)
        self._query_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=3)
        self._query_entry.bind("<Return>", lambda _event: self._on_search())
        ttk.Button(root, text="Hledat", command=self._on_search).grid(
            row=1, column=2, sticky="e"
        )

        options = ttk.Frame(root)
        options.grid(row=2, column=0, columnspan=3, sticky="w", pady=(2, 8))
        ttk.Label(options, text="Řazení:").pack(side="left")
        ttk.Combobox(
            options,
            textvariable=self._sort,
            values=list(_SORT_KEYS),
            state="readonly",
            width=16,
        ).pack(side="left", padx=(4, 16))
        ttk.Label(options, text="Směr:").pack(side="left")
        ttk.Combobox(
            options,
            textvariable=self._direction,
            values=list(DIRECTIONS),
            state="readonly",
            width=10,
        ).pack(side="left", padx=4)

        box = ttk.Frame(root)
        box.grid(row=3, column=0, columnspan=3, sticky="nsew")
        self._results = tk.Text(box, wrap="word", state="disabled", padx=10, pady=8)
        scrollbar = ttk.Scrollbar(box, command=self._results.yview)
        scrollbar.pack(side="right", fill="y")
        self._results.pack(side="left", fill="both", expand=True)
        self._results.configure(yscrollcommand=scrollbar.set)

        self._bold = tkfont.nametofont("TkTextFont").copy()
        self._bold.configure(weight="bold")
        self._results.tag_configure("title", font=self._bold)
        self._results.tag_configure("score", foreground="#777777")
        self._results.tag_configure(
            "hit", background=_HIT_BACKGROUND, foreground="#000000"
        )
        self._results.tag_configure("note", foreground="#777777")

        self._default_color = ttk.Style().lookup("TLabel", "foreground") or "black"
        self._status_label = ttk.Label(root, textvariable=self._status, wraplength=800)
        self._status_label.grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 0))

    # POMOCNÉ METODY

    def _set_status(self, message: str, error: bool = False) -> None:
        """Aktualizuje stavovou zprávu a nastaví její barvu podle toho, zda jde o chybu."""
        self._status.set(message)
        self._status_label.configure(
            foreground=_ERROR_COLOR if error else self._default_color
        )

    def _show(self, segments: Sequence[tuple[str, str]]) -> None:
        """Zobrazí výsledné textové segmenty v okně výsledků včetně jejich formátování."""
        self._results.configure(state="normal")
        self._results.delete("1.0", "end")
        for text, tag in segments:
            self._results.insert("end", text, tag)
        self._results.configure(state="disabled")

    def _guarded(self, work) -> None:
        """Spustí akci; chyby projektu ukáže ve stavovém řádku."""
        self._set_status("Probíhá…")
        self.update_idletasks()
        try:
            work()
        except SearchEngineError as exc:
            self._set_status(f"Chyba: {exc}", error=True)

    def _folder_path(self) -> Path | None:
        """Převede seznam přeskočených souborů na textové segmenty pro zobrazení v GUI."""
        value = self._folder.get().strip()
        if not value:
            self._set_status("Nejdřív zadej nebo vyber složku.", error=True)
            return None
        return Path(value)

    @staticmethod
    def _skipped_segments(skipped: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """Převede seznam přeskočených souborů na textové segmenty pro zobrazení v GUI."""
        if not skipped:
            return []
        segments = [(f"Přeskočené soubory ({len(skipped)}):\n", "title")]
        segments += [(f"{display_path(p)}: {r}\n", "note") for p, r in skipped]
        return segments

    # AKCE TLAČÍTEK

    def _choose_folder(self) -> None:
        """Otevře dialog pro výběr složky s dokumenty a uloží vybranou cestu."""
        chosen = filedialog.askdirectory(title="Složka s dokumenty")
        if chosen:
            self._folder.set(chosen)

    def _on_index(self) -> None:
        """Zahájí indexování vybrané složky a zobrazí výsledky operace."""
        folder = self._folder_path()
        if folder is None:
            return

        def work() -> None:

            report = service.index_folder(folder, self._index_path)
            self._show(self._skipped_segments(report.skipped))
            self._set_status(
                f"Zaindexováno {report.indexed} dokumentů, "
                f"{report.unique_words} unikátních slov, {report.seconds:.2f} s."
            )

        self._guarded(work)

    def _on_update(self) -> None:
        """Aktualizuje index podle změn v dokumentech a zobrazí přehled provedených změn."""
        folder = self._folder_path()
        if folder is None:
            return

        def work() -> None:
            report = service.update_folder(folder, self._index_path)
            summary = report.summary
            segments: list[tuple[str, str]] = []
            for sign, paths in (
                ("+", summary.added),
                ("~", summary.modified),
                ("-", summary.deleted),
            ):
                segments += [(f"{sign} {display_path(p)}\n", "snippet") for p in paths]
            segments += self._skipped_segments(report.skipped)
            self._show(segments)
            self._set_status(
                f"Aktualizace: přidáno {len(summary.added)}, změněno "
                f"{len(summary.modified)}, smazáno {len(summary.deleted)}, "
                f"beze změny {summary.unchanged}."
            )

        self._guarded(work)

    def _on_search(self) -> None:
        """Provede vyhledávání podle zadaného dotazu a zobrazí nalezené výsledky."""
        query = self._query.get().strip()
        if not query:
            self._set_status("Zadej dotaz.", error=True)
            return

        def work() -> None:
            results = service.search(
                query,
                self._index_path,
                limit=RESULT_LIMIT,
                sort_by=_SORT_KEYS[self._sort.get()],
                descending=DIRECTIONS[self._direction.get()],
            )
            if not results:
                self._show([("Nic nenalezeno.\n", "note")])
                self._set_status("Nalezeno výsledků: 0")
                return
            self._show(result_segments(results))
            self._set_status(f"Zobrazeno výsledků: {len(results)}")

        self._guarded(work)


def run(index_path: Path | str = service.DEFAULT_INDEX) -> None:
    """Otevře okno a čeká na jeho zavření."""
    try:
        window = SearchWindow(index_path)
    except tk.TclError as exc:
        raise SearchEngineError(f"Okno nelze otevřít: {exc}") from exc
    window.mainloop()
