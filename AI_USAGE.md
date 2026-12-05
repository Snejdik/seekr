# Jaké AI nástroje jsme používali?

- Část 1 (práce s textem, CLI a GUI, Miloš Bínek): Claude (Anthropic), webové rozhraní claude.ai, model Claude Sonnet 5.5
- Část 2 (index a persistence, Jakub Šnejda): Claude Code, modely Claude Sonnet 5.5 a Claude Haiku 5.5.

# Jak nám AI pomohlo?
Část 1: Na úvod AI skvěle navrhlo management řízení projektu a jeho rovnocenné rozdělení částí. Ze začátku jsme s AI navrhli soubor models.py, který obsahoval dataclassy a výjimky, ze kterých mohli čerpat ostatní. Pak jsme postupně dělali textovou část. AI nám doporučila kódování utf-8-sig ze standardní knihovny, které při čtení odstraní BOM a ochrání první slovo souboru před neviditelným znakem navíc. AI mi také pomohlo s brainstormingem a postupným zpracováním textu (normalizace a tokenizace). Při tvorbě service.py udělalo AI skvělou strukturu, podle které jsme byli schopni propojit všechny logické části celého týmu a jeho výstup pak zobrazit v CLI a GUI.  

Část 2: Kód i texty jsme dělali po krocích. Společně jsme navrhovali a brainstormovali architekturu a hledali, jak ji vyřešit. AI mi vysvětlilo, jak funguje obrácený index a proč ho v projektu použít. S jeho pomocí jsem navrhl formát dat: číslo dokumentu jako `doc_id`, JSON se značkou verze a zápis přes dočasný soubor. Pomohlo mi tomu porozumět a dovedlo mě k cíli. Ještě před vytvořením pull requestu mě AI upozornilo na chybu při ukládání: když se zápis nepodaří (třeba neexistuje složka nebo je plný disk), `save_index` vyhodil obyčejnou chybu a CLI by spadlo. Opravili jsme to vlastní výjimkou a testem.

# Praktický příklad:

Při psaní mazání dokumentu z indexu (`remove_document`) mi AI vysvětlilo, že nestačí smazat záznam o dokumentu. Ve slovníku slov by zůstala slova, která už nepatří žádnému dokumentu, a index by se plnil prázdnými záznamy. Funkce proto smaže dokument i všechna slova, která po něm zůstala prázdná, a slova sdílená s jiným dokumentem nechá. Obojí hlídá test.

Požadavky k textové části „nejdřív normalizace, pak tokenizace“. AI navrhla odchylku: slova se hledají v originálním textu a normalizují po jednom. Ověřili jsme to experimentem: u textu s rozloženou diakritikou (NFD) by normalizace celého textu zvýraznila špatné místo, zatímco náš postup zůstává správně. Rozhodnutí je zdokumentované v docstringu text.py i v dokumentaci a pokrývá ho test test_tokenize_decomposed_text_is_not_split a test_iter_tokens_offsets_point_into_original_text.

# Kdy AI halucinovalo?
Část 1: Chyba v kódu: make_snippet zvýraznil useknuté slovo na konci výřezu (např. "ků"). Zjistili jsme to v Test test_highlights_stay_inside_snippet a vyřešili jsme to tak, že jsme zajistili, aby se zvýraznila slova, která se vejdou celá.

Část 2: V testu načtení indexu ze souboru AI nejdřív přidalo třetí dokument a až potom kontrolovalo průměrnou délku dokumentů. Test spadl (vyšlo `1.67` místo `2.5`). Chyba byla v testu, ne v kódu. Pytest ji našel hned a AI test opravilo.
