"""Sestavení knihy ze sdílených modulů a částí rozboru do kapitol (Markdown → XHTML).

Pořadí kapitol:
  Úvod · Dílo v kostce · Literárněhistorický kontext (doba, směr, autor, dílo v kontextu) · Obsah díla ·
  Rozbor díla (s teorií žánru za kapitolou o druhu a žánru) · Ukázka k rozboru · Interpretace a přesahy ·
  U zkoušky · Slovník literárních pojmů
"""
import html
import re
from dataclasses import dataclass

import markdown as md

from pdrozbor.generovani import Prostredi
from pdrozbor.kanon import Dilo
from pdrozbor.store import read_json


@dataclass
class Kapitola:
    nazev: str
    markdown: str
    html: str = ""


def sekce(text: str) -> list[tuple[str, str]]:
    """Rozdělí Markdown na kapitoly ## (nadpis, celý blok včetně nadpisu)."""
    out, nadpis, radky = [], None, []
    for radek in text.splitlines():
        if radek.startswith("## "):
            if nadpis is not None:
                out.append((nadpis, "\n".join(radky).strip() + "\n"))
            nadpis, radky = radek[3:].strip(), [radek]
        elif nadpis is not None:
            radky.append(radek)
    if nadpis is not None:
        out.append((nadpis, "\n".join(radky).strip() + "\n"))
    return out


def _vyber(sekce_: list[tuple[str, str]], *nazvy: str) -> str:
    return "\n".join(t for n, t in sekce_ if any(n.lower().startswith(x.lower()) for x in nazvy))


def _bez(sekce_: list[tuple[str, str]], *nazvy: str) -> list[tuple[str, str]]:
    return [(n, t) for n, t in sekce_ if not any(n.lower().startswith(x.lower()) for x in nazvy)]


def html_ukazky(text: str, verse: bool) -> str:
    bloky = [b.strip() for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    casti = []
    for b in bloky:
        b = re.sub(r"^#{1,4} ", "", b)
        radky = [html.escape(r.strip(), quote=False) for r in b.split("\n")]
        if verse or len(radky) > 1 and all(len(r) < 90 for r in radky):
            casti.append('<p class="vers">' + "<br/>".join(radky) + "</p>")
        else:
            casti.append("<p>" + " ".join(radky) + "</p>")
    return '<div class="ukazka">\n' + "\n".join(casti) + "\n</div>"


def vloz_ukazku(text: str, ukazka: dict | None, verse: bool) -> str:
    """Pod nadpis „### Ukázka…“ vloží doslovný text výňatku z díla."""
    if not ukazka or not ukazka.get("text"):
        return text

    def nahrad(m):
        return (f"{m.group(0)}\n\n<p class=\"kde\">{html.escape(ukazka.get('kde', ''), quote=False)}</p>\n\n"
                f"{html_ukazky(ukazka['text'], verse)}\n")
    return re.sub(r"^### Ukázka[^\n]*$", nahrad, text, count=1, flags=re.M)


def kapitoly(env: Prostredi, dilo: Dilo) -> list[Kapitola]:
    d = env.dilo_dir(dilo)
    rozbor = sekce((d / "rozbor.md").read_text(encoding="utf-8"))
    modul = lambda klic: env.modul_path(klic).read_text(encoding="utf-8")  # noqa: E731
    ukazka = read_json(d / "ukazka.json")

    rozbor_dila = []
    for nazev, text in _bez(rozbor, "Dílo v kostce", "Dílo v kontextu", "Obsah díla", "Ukázka", "Interpretace",
                            "Časté otázky", "Tahák"):
        rozbor_dila.append(text)
        if nazev.lower().startswith("literární druh a žánr"):
            rozbor_dila.append(modul(f"zanr/{dilo.zanr}"))

    out = [
        Kapitola("Úvod", modul("spolecne/uvod")),
        Kapitola("Dílo v kostce", _bez_nadpisu(_vyber(rozbor, "Dílo v kostce"))),
        Kapitola("Literárněhistorický kontext", "\n".join([
            modul(f"kontext/{dilo.kontext}"), modul(f"smer/{dilo.smer}"), modul(f"autor/{dilo.autor}"),
            _vyber(rozbor, "Dílo v kontextu")])),
        Kapitola("Obsah díla", _bez_nadpisu(_vyber(rozbor, "Obsah díla"))),
        Kapitola("Rozbor díla", "\n".join(rozbor_dila)),
    ]
    if ukazka and ukazka.get("text"):
        md = vloz_ukazku(_bez_nadpisu(_vyber(rozbor, "Ukázka")), ukazka, dilo.verse)
        out.append(Kapitola("Ukázka k rozboru", md))
    out += [
        Kapitola("Interpretace", _bez_nadpisu(_vyber(rozbor, "Interpretace"))),
        Kapitola("U zkoušky", _vyber(rozbor, "Časté otázky", "Tahák")),
        Kapitola("Slovník literárních pojmů", _bez_nadpisu(modul("spolecne/slovnik"))),
    ]
    return out


def _bez_nadpisu(text: str) -> str:
    """Odstraní úvodní nadpis ##, když se kryje s názvem kapitoly."""
    return re.sub(r"\A\s*## [^\n]*\n", "", text)


_MD = md.Markdown(extensions=["tables", "sane_lists"], output_format="xhtml")


def na_html(markdown_text: str) -> str:
    _MD.reset()
    vystup = _MD.convert(markdown_text)
    # Jednotná typografie: rovné uvozovky, které model občas nechá v textu, nemění; tabulky dostanou třídu.
    vystup = vystup.replace("<table>", '<table class="tab">')
    vystup = re.sub(r"<blockquote>\s*<p><strong>(Tip|Pozor|Upozornění)",
                    r'<blockquote class="tip"><p><strong>\1', vystup)
    return vystup
