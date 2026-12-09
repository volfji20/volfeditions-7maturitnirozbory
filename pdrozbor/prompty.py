"""Zadání pro writera (Gemini) a osnovy. Osnovy jsou data: podle nich se píše (writer i ručně) a kontroluje.

Struktura rozboru kopíruje pracovní list ústní zkoušky (I. analýza uměleckého textu, II. literárněhistorický
kontext). Rozsah je záměrně střídmý: dílo asi 1 100 slov, sdílené kapitoly 150–300 slov.
"""
from pdrozbor.kanon import Dilo, Kanon, Modul

SYSTEM = """Jsi zkušený středoškolský češtinář a autor učebnic literatury. Píšeš stručný, ale úplný studijní text \
pro maturanty k ústní zkoušce z českého jazyka a literatury. Text vyjde jako e-kniha.

PRAVDIVOST
- Fakta (data, jména, názvy, děj, postavy) uváděj jen ta, kterými si jsi jistý nebo je dokládají podklady. Když si \
nejsi jistý, údaj vynech. Nevymýšlej adaptace, ocenění, citáty ani výroky autora.
- Podklady z Wikipedie slouží jen k ověření, nepřebírej jejich formulace.
- Interpretaci uváděj jako výklad („lze číst jako“).
- Doslovné citace díla v uvozovkách „…“ jen tehdy, když je máš doslova v přiloženém textu díla; opiš je přesně. \
Verše v citátu odděluj „ / “. Jinak parafrázuj bez uvozovek.
- Piš úsporně: žádné opakování mezi kapitolami, žádné úvody a shrnutí kapitol.

ODBORNOST
- Terminologie české školní literární teorie (téma, motiv, časoprostor, kompozice, vypravěč er-/ich-forma, \
lyrický subjekt, přímá/nepřímá/polopřímá/nevlastní přímá řeč, vnitřní monolog, rým, metrum, tropy a figury).
- Každý jazykový prostředek dolož příkladem z díla a jeho funkcí. Nepleť si pojmy.

STYL A ROZSAH
- Stručně a věcně: co student potřebuje u zkoušky, nic navíc. Krátké odstavce, odrážky tam, kde jde o výčet. \
Klíčové pojmy tučně, názvy děl kurzívou. Žádné výplňové fráze („nadčasové dílo“, „nelze opomenout“…).
- Typografie: „…“, pomlčka – s mezerami, „19. století“.

FORMÁT (Markdown)
- Přesně nadpisy ze zadání (## a případně ###), ve stejném pořadí. Nic před prvním nadpisem ani za posledním.
- Tip k maturitě jako „> **Tip k maturitě:** …“ (nejvýše dva). Tabulka jen tam, kde ji zadání chce. Žádné HTML."""


# ---------- osnovy ----------

def nadpis_modulu(modul: Modul) -> str:
    return {"kontext": "Doba", "smer": "Literární směr", "autor": "Autor", "zanr": "Teorie"}.get(
        modul.typ, "") + (f": {modul.nazev}" if modul.typ != "spolecne" else "")


def osnova_modulu(modul: Modul) -> list[str]:
    if modul.typ == "spolecne":
        return ["## Jak probíhá ústní zkouška", "## Jak s touto knihou pracovat"] if modul.id == "uvod" \
            else ["## Slovník literárních pojmů"]
    return [f"## {nadpis_modulu(modul)}"]


PODNADPISY = {
    "kontext": ["Politika a společnost", "Kultura a myšlení", "Doba v literatuře"],
    "smer": ["Vymezení a znaky", "Představitelé", "Jak směr poznat ve výňatku"],
    "autor": ["Život", "Tvorba", "Témata a styl"],
    "zanr": [],
}


def nadpis_vypravece(dilo: Dilo) -> str:
    return {"epika": "## Vypravěč a promluvy", "lyrika": "## Lyrický subjekt",
            "lyrickoepický": "## Vypravěč, lyrický subjekt a promluvy",
            "drama": "## Dramatická výstavba a promluvy"}[dilo.druh]


def ukazka_vhodna(dilo: Dilo, ma_text: bool) -> bool:
    """Ukázka není povinná: jen když je text díla a výňatek dává smysl (poezie, drama, kratší próza)."""
    return ma_text and (dilo.verse or dilo.druh == "drama" or dilo.zanr in ("novela", "povidky", "pohadka"))


def osnova_rozboru(dilo: Dilo, ma_ukazku: bool = False) -> list[str]:
    n = ["## Dílo v kostce", "## Dílo v kontextu doby a autorovy tvorby", "## Obsah díla",
         "## Téma a motivy", "## Časoprostor a kompozice", "## Literární druh a žánr", nadpis_vypravece(dilo)]
    if dilo.druh != "lyrika":
        n.append("## Postavy")
    if dilo.verse:
        n.append("## Veršová výstavba")
    n.append("## Jazykové prostředky")
    if ma_ukazku:
        n.append("## Ukázka k rozboru")
    return n + ["## Interpretace", "## Časté otázky", "## Tahák"]


PODKAPITOLY_UKAZKY = ["Zasazení a téma", "Výstavba a promluvy", "Jazykové prostředky"]

# ---------- zadání modulů ----------


def zadani_modulu(kanon: Kanon, modul: Modul, delka: int) -> str:
    dila = [d for d in kanon.dila.values() if f"{modul.typ}/{modul.id}" in d.moduly()]
    seznam = "; ".join(f"{d.nazev} ({kanon.autori[d.autor]['jmeno']})" for d in dila)
    sdilena = (f"Kapitola je sdílená a vloží se beze změny do rozborů těchto děl: {seznam}. Nepiš o žádném z nich "
               "podrobně, musí platit pro všechna; jako příklady je zmínit můžeš.")
    nadpis = osnova_modulu(modul)[0]
    pod = ", ".join(PODNADPISY.get(modul.typ, []))
    if modul.typ == "kontext":
        co = f"historický a společenský kontext doby {modul.nazev} ({modul.extra['obdobi']}). Rozsah: {modul.rozsah}"
    elif modul.typ == "smer":
        co = (f"literární směr {modul.nazev}. Rozsah: {modul.rozsah} U představitelů jméno, roky života a 1–2 díla "
              "s rokem.")
    elif modul.typ == "autor":
        co = (f"autor {modul.nazev} ({modul.extra.get('zivot', '')}). V části Tvorba uveď hlavní díla s roky, "
              "včetně všech výše jmenovaných.")
    elif modul.typ == "zanr":
        co = (f"teorie: {modul.nazev} (literární druh {modul.extra['druh']}). Rozsah: {modul.rozsah} Přesné "
              "definice, jak je student řekne u zkoušky, bez podnadpisů.")
    elif modul.id == "uvod":
        return (f"Napiš úvodní kapitolu e-knihy, společnou pro celou edici. Nadpisy: {', '.join(osnova_modulu(modul))}. "
                "V první kapitole stručně seznam četby, losování, pracovní list a jeho části, čas, hodnocení; drž se "
                "jen ověřených podkladů a kde se pravidla liší podle školy, napiš to. Ve druhé, jak je kniha členěná "
                f"a jak se z ní učit (několik odrážek). Asi {delka} slov.")
    else:
        return ("Napiš kapitolu „## Slovník literárních pojmů“: abecední slovník asi 50 nejdůležitějších pojmů "
                "k ústní zkoušce (teorie, druhy a žánry, kompozice, vypravěč a promluvy, verš, tropy a figury). Heslo "
                "jako odrážka „- **pojem** – definice; krátký příklad“. Příklady jen jisté (známé verše přesně). "
                f"Asi {delka} slov.")
    return (f"Napiš kapitolu: {co}\n{sdilena}\n\nStruktura: nadpis „{nadpis}“"
            + (f", pod ním podkapitoly ### {pod}" if pod else "") + f". Asi {delka} slov.")


# ---------- zadání rozboru díla ----------

def karta(kanon: Kanon, dilo: Dilo) -> str:
    a = kanon.autori[dilo.autor]
    return (f"Dílo: {dilo.nazev}\nAutor: {a['jmeno']} ({a.get('zivot', '')})\nVznik a vydání: {dilo.rok}\n"
            f"Literární druh: {dilo.druh}\nŽánr: {kanon.zanry[dilo.zanr]['nazev']}\nForma: {dilo.forma}\n"
            f"Literární směr (samostatná kapitola v knize): {kanon.smery[dilo.smer]['nazev']}\n"
            f"Historický kontext (samostatná kapitola v knize): {kanon.kontexty[dilo.kontext]['nazev']}")


def zadani_rozboru(kanon: Kanon, dilo: Dilo, delka: int, ma_text: bool) -> str:
    ukazka = ukazka_vhodna(dilo, ma_text)
    osnova = osnova_rozboru(dilo, ukazka)
    if ma_text:
        citace = "Text díla máš níže. Doslovné citace ber jen z něj (nejvýš krátké, přesně opsané)."
    elif kanon.chranene(dilo):
        citace = "Text díla nemáš a dílo je chráněné autorským právem: NEPOUŽÍVEJ doslovné citace z díla."
    else:
        citace = "Text díla nemáš: nepoužívej doslovné citace."
    if ukazka:
        citace += (" Vyber jednu krátkou pasáž na výňatek k ústní zkoušce (100–250 slov, u poezie celé strofy). "
                   "Do pole ukazka vrať prvních a posledních 6–10 slov pasáže přesně z textu, název a umístění. "
                   "Výňatek do Markdownu neopisuj, vloží se automaticky pod nadpis „### Ukázka: název“; pod ním "
                   "napiš podkapitoly #### " + ", #### ".join(PODKAPITOLY_UKAZKY) + " (celkem do 250 slov).")
    else:
        citace += " Ukázku nepiš a pole ukazka nech prázdné."
    return f"""Napiš stručný maturitní rozbor díla *{dilo.nazev}* ({kanon.autori[dilo.autor]['jmeno']}).
Kapitoly o době, literárním směru, autorovi a teorii žánru jsou v knize zvlášť; neopakuj je. Nic neopakuj ani mezi
vlastními kapitolami: každá informace jen jednou.
{citace}

Nadpisy (přesně tyto, v tomto pořadí):
{chr(10).join(osnova)}

- Dílo v kostce: jen tabulka (Údaj | Hodnota): Autor, Název, Vznik a vydání, Literární druh, Žánr, Literární \
směr, Téma, Hlavní postavy, Místo a čas děje.
- Dílo v kontextu doby a autorovy tvorby: 2–4 věty.
- Obsah díla: děj po částech se všemi důležitými jmény a událostmi (250–450 slov).
- Ostatní kapitoly rozboru krátce: odstavec nebo několik odrážek; postavy 1–2 věty na postavu.
- Jazykové prostředky: jedna věta o jazyce a stylu, pak 6–8 odrážek „**název** – příklad – funkce“.
- Interpretace: výklad díla a 2 srovnání s jinými díly (do 120 slov).
- Časté otázky: 4 otázky tučně, každá s odpovědí v 1–2 větách.
- Tahák: 8–10 hutných odrážek.
Celkem asi {delka} slov."""


SCHEMA_ROZBORU = {
    "type": "object",
    "properties": {
        "rozbor": {"type": "string"},
        "ukazka": {"type": "object", "properties": {
            "nazev": {"type": "string"}, "kde": {"type": "string"},
            "zacatek": {"type": "string"}, "konec": {"type": "string"}},
            "required": ["nazev", "kde", "zacatek", "konec"], "additionalProperties": False},
    },
    "required": ["rozbor", "ukazka"],
    "additionalProperties": False,
}

SCHEMA_MODULU = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"],
                 "additionalProperties": False}


def vstup_rozboru(kanon: Kanon, dilo: Dilo, podklady: str, text: str | None, zadani: str) -> str:
    casti = [zadani, f"KARTA DÍLA\n{karta(kanon, dilo)}", f"PODKLADY Z WIKIPEDIE (jen k ověření faktů)\n{podklady}"]
    if text:
        casti.append(f"TEXT DÍLA\n<<<\n{text}\n>>>")
    return "\n\n".join(casti)


# ---------- volitelná kontrola ----------

KONTROLA_SYSTEM = """Jsi přísný odborný redaktor učebnic literatury. Kontroluješ studijní text pro maturanty. \
Hledej věcné chyby (data, jména, děj, autorství, vymyšlené adaptace), chybné termíny a příklady, citáty, které \
v přiloženém textu díla nejsou, a jazykové chyby. Pro každý nález vrať: najdi (přesný úsek z textu, 10–300 znaků, \
v textu jen jednou), nahrad (opravené znění; u neověřitelného faktu obecnější formulace nebo prázdný řetězec), typ, \
zavaznost (zásadní/drobná) a zduvodneni (jedna věta). Interpretaci označenou jako výklad neopravuj. Nejvýš 25 \
nálezů. hodnoceni 1–10."""

KONTROLA_SCHEMA = {
    "type": "object",
    "properties": {
        "nalezy": {"type": "array", "items": {"type": "object", "properties": {
            "najdi": {"type": "string"}, "nahrad": {"type": "string"},
            "typ": {"type": "string", "enum": ["fakt", "citat", "termin", "logika", "jazyk"]},
            "zavaznost": {"type": "string", "enum": ["zásadní", "drobná"]},
            "zduvodneni": {"type": "string"}},
            "required": ["najdi", "nahrad", "typ", "zavaznost", "zduvodneni"], "additionalProperties": False}},
        "hodnoceni": {"type": "integer"},
    },
    "required": ["nalezy", "hodnoceni"],
    "additionalProperties": False,
}
