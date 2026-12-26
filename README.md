# pdrozbor: maturitní rozbory Volf Editions

Systém vydává maturitní rozbory literárních děl jako EPUB s jednotnou obálkou. Rozbor kopíruje pracovní list ústní zkoušky z češtiny (I. analýza uměleckého textu, II. literárněhistorický kontext) a je záměrně stručný: rozbor díla kolem 900 slov, sdílené kapitoly 100–250 slov, kniha celkem kolem 2 500 slov. Každá informace je v knize jen jednou.

Části, které jsou pro více děl stejné, se píšou jen jednou a do knih se vkládají:

| Sdílený modul | Počet | Pro kolik děl | Příklad |
|---|---|---|---|
| Úvod o ústní zkoušce, slovník pojmů | 2 | všechna | stejné v každé knize |
| Historický a společenský kontext doby | 22 | 149 | *První republika* pro R.U.R., Bílou nemoc, Válku s mloky… |
| Literární směr | 33 | 149 | *Český romantismus* pro Máj, Kytici, Babičku… |
| Autor | 113 | 149 | *Karel Čapek* pro sedm Čapkových děl |
| Teorie druhu a žánru | 16 | 149 | *Román* pro 66 děl |

Vazby jsou v `kanon/`. Přidat dílo = přidat záznam do `kanon/dila.toml`.

## Kdo text píše

Text může napsat **writer Gemini** (`gemini-3.8-flash`, služba Flex za poloviční cenu, jedno volání na dílo a jedno na modul), nebo může vzniknout **ručně** (případně jiným modelem mimo systém). Oba způsoby zapisují stejné soubory a procházejí stejnými strojovými kontrolami a sestavením:

```
data/moduly/<typ>/<id>.md      sdílená kapitola (nadpis podle prompty.osnova_modulu)
data/dila/<dílo>/rozbor.md     rozbor díla (nadpisy podle prompty.osnova_rozboru)
data/dila/<dílo>/ukazka.json   nepovinné: {"nazev", "kde", "zacatek", "konec"}, první a poslední slova výňatku v textu díla
```

Co existuje, je hotové a writer to znovu nepíše. Nový text = smazat soubor a spustit běh.

## Spuštění

```bash
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python -m pdrozbor --kanon                         # přehled kánonu a sdílení
.venv/bin/python -m pdrozbor --offline --dilo maj            # celý tok zdarma se zástupným textem
.venv/bin/python -m pdrozbor --odhad --vse                   # cena chybějící práce s Gemini
.venv/bin/python -m pdrozbor --dilo maj --max-usd 1          # writer Gemini pro jedno dílo
.venv/bin/python -m pdrozbor --vse --max-usd 20 --kontrola   # vše chybějící, s redakční kontrolou
.venv/bin/python -m pdrozbor --vse --jen-vydani              # bez modelu: kontroly, obálky, EPUB, přehled
```

Klíč `GOOGLE_API_KEY` se čte z `.env` této složky nebo z `../2.5-preklad/.env`. Běh s Gemini se bez `--max-usd` nespustí a kolo, které by limit přesáhlo, se neodešle.

| Volba | Význam |
|---|---|
| `--dilo ID` / `--vse` | Které rozbory (id z `kanon/dila.toml`). |
| `--max-usd` | Limit útraty běhu. |
| `--kontrola` | Po napsání ještě levná redakční kontrola Gemini; opravy „najdi → nahraď“ se dosadí do `rozbor.md` (původní text zůstane v `rozbor.puvodni.md`). |
| `--offline` | Bez API, zástupný text do `data-offline/`, `vystup-offline/`. |
| `--odhad` | Cena chybějících požadavků. |
| `--jen-vydani` | Jen strojové kontroly, obálky, EPUB a přehled. |
| `--stahnout` | Jen stáhne texty děl a podklady z Wikipedie. |

## Jak to funguje

```
kánon → zdroje (text díla, Wikipedie) → writer: moduly + rozbor díla (1 volání na dílo)
      → [kontrola] → strojové kontroly → sestavení knihy → obálka → EPUB (EPUBCheck) → přehled
```

- **Text díla.** Volná česká díla z Wikizdrojů (`wikizdroje:` v kánonu), světová díla z vlastních překladů v `../2.5-preklad/vystup/cs/knihy` (`preklad:`). Writer dostane text celý (nejvýš 800 tis. znaků) a citovat smí jen z něj. Chráněná díla bez textu (Hrabal, Kundera, Remarque…) mají místo ukázky popsanou klíčovou pasáž a žádné doslovné citace.
- **Ukázka není povinná.** Writer ji píše jen u poezie, dramatu a kratší prózy, a jen když má text díla (`prompty.ukazka_vhodna`). Do knihy se vkládá doslova z textu díla podle `zacatek` a `konec` v `ukazka.json`, nikdy z textu writera. Bez `ukazka.json` kniha kapitolu Ukázka nemá.
- **Podklady.** Články české Wikipedie (nejvýš 30 tis. znaků) jen k ověření faktů; úvod o zkoušce stojí na `kanon/podklady-uvod.md`.
- **Strojové kontroly** (`stav.json`): chybějící kapitoly podle osnovy, délka, ukázka nalezená v textu, citáty v uvozovkách proti textu díla (verše oddělené „ / “ se porovnávají jako řádky), citáty u díla bez textu, prázdné fráze, neznámá slova podle slovníku Hunspell. Co neprojde, má v přehledu stav `ke kontrole`.
- **Kniha** (`pdrozbor/sestaveni.py`): Úvod · Dílo v kostce · Literárněhistorický kontext (doba, směr, autor, dílo v kontextu) · Obsah díla · Rozbor díla (s teorií žánru) · [Ukázka k rozboru] · Interpretace · U zkoušky (časté otázky, tahák) · Slovník pojmů.
- **Obálka** (`pdrozbor/obalka.html`): písmo, palety a logo obálek Volf Editions z `../3-obalka`. Nahoře barevný pás „MATURITNÍ ROZBOR“ s podtitulem „Rozbor díla k ústní maturitní zkoušce“, pod ním název díla a menší kurzívou autor díla, jedna společná perokresba pro celou edici (otevřený sešit, zvýrazňovač, hrnek kávy), pod ní autor rozboru (VOLF EDITIONS, `[vydavatel] autor_rozboru` v `config.toml`) a dole řádek s obsahem rozboru. Barva podle epochy díla. Autor rozboru na obálce a v `dc:creator` musí odpovídat hlavnímu autorovi v Apple Books: obálka jen s autorem díla dostala ticket „Incorrect Authors“ (3. 12. 2026).
- **EPUB 3** s metadaty přístupnosti, kontrola EPUBCheck z `../4-formatovani-knihy/nastroje`. Pořadí čtení: obálka, Obsah, kapitoly, tiráž; každý soubor kromě obálky a Obsahu má položku v obsahu (Apple jinak hlásí „untitled chapter“).
- **Ruční rozbor** (bez modelu): `data/dila/<dílo>/rozbor.md` podle osnovy a volitelně `ukazka.json` (hranice výňatku), pak `--jen-vydani --dilo <dílo>`. Tak vznikl *Miláček* (3. 12. 2026), s ukázkou i u románu.

Cena s Gemini: zhruba 0,05–0,10 USD na rozbor (vstup je hlavně text díla) a pod 0,01 USD na modul, celý kánon kolem 10 USD (Flex, ceník do 31. 12. 2026; od 2027 dvojnásobek).

## Obálky: kresba

Všechny obálky mají stejnou kresbu v `data/kresby/spolecna-kresba/`. Nakreslil ji jednou systém `../3-obalka` (Gemini, asi 0,04 USD); znovu ji není třeba kreslit. Postup je v `pdrozbor/kresby.py`. Sazbu obálek dělá `--jen-vydani` (zdarma).

## Výstup

```
vystup/epub/<Název (Autor) – maturitní rozbor>.epub
vystup/obalky/<dílo>.jpg            1600 × 2400 px
vystup/vysledek-rozboru.xlsx        stav každého rozboru a modulu
data/naklady.json, data/chyby.json  útrata a nepovedená volání
data/archiv-opus-2026-11-27/        první dlouhý pilot (Claude Opus), jen pro srovnání
```

Oprava modulu se po `--jen-vydani` propíše do všech knih, které ho používají.

## Testy

```bash
.venv/bin/python -m pytest
```
