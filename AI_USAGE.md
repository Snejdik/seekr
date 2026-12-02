# Jaké AI nástroje jsme používali?

Část 2 (index a persistence, Jakub Šnejda): Claude Code, modely Claude Sonnet 5.5 a Claude Haiku 5.5.

# Jak nám AI pomohlo?

Část 2: Kód i texty jsme dělali po krocích. Společně jsme navrhovali a brainstormovali architekturu a hledali, jak ji vyřešit. AI mi vysvětlilo, jak funguje obrácený index a proč ho v projektu použít. S jeho pomocí jsem navrhl formát dat: číslo dokumentu jako `doc_id`, JSON se značkou verze a zápis přes dočasný soubor. Pomohlo mi tomu porozumět a dovedlo mě k cíli. Ještě před vytvořením pull requestu mě AI upozornilo na chybu při ukládání: když se zápis nepodaří (třeba neexistuje složka nebo je plný disk), `save_index` vyhodil obyčejnou chybu a CLI by spadlo. Opravili jsme to vlastní výjimkou a testem.

# Praktický příklad:

Při psaní mazání dokumentu z indexu (`remove_document`) mi AI vysvětlilo, že nestačí smazat záznam o dokumentu. Ve slovníku slov by zůstala slova, která už nepatří žádnému dokumentu, a index by se plnil prázdnými záznamy. Funkce proto smaže dokument i všechna slova, která po něm zůstala prázdná, a slova sdílená s jiným dokumentem nechá. Obojí hlídá test.

# Kdy AI halucinovalo?

Část 2: V testu načtení indexu ze souboru AI nejdřív přidalo třetí dokument a až potom kontrolovalo průměrnou délku dokumentů. Test spadl (vyšlo `1.67` místo `2.5`). Chyba byla v testu, ne v kódu. Pytest ji našel hned a AI test opravilo.
