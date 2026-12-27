"""Vydání: z hotových rozborů obálka, EPUB (s EPUBCheck) a přehled vysledek-rozboru.xlsx."""
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from pdrozbor import epub, generovani, obalka, sestaveni, zdroje
from pdrozbor.generovani import Prostredi
from pdrozbor.kanon import Dilo
from pdrozbor.store import read_json


def _jmeno_souboru(dilo: Dilo, autor: str, kratce: str | None = None) -> str:
    """Název souboru s příjmením; `kratce` z autori.toml přebíjí poslední slovo jména (Dumas, Cervantes…)."""
    prijmeni = kratce or autor.split()[-1]
    zaklad = f"{dilo.nazev} ({prijmeni}) – maturitní rozbor"
    return re.sub(r'[\\/:*?"<>|]', "", zaklad)


def zdroj_citaci(env: Prostredi, dilo: Dilo) -> str:
    info = zdroje.info_zdroje(env.cfg, dilo)
    if info.get("typ") == "preklad":
        return ("Citace a ukázky z díla jsou z překladu Volf Editions. U zkoušky můžete dostat výňatek z jiného "
                "překladu; rozbor platí i pro něj.")
    if info.get("typ") == "wikizdroje":
        return "Citace a ukázky z díla podle volně dostupného textu na Wikizdrojích (cs.wikisource.org)."
    if not env.kanon.chranene(dilo):
        return ("Kniha neobsahuje doslovné ukázky z textu díla (běžné české překlady jsou chráněné autorským právem); "
                "klíčové pasáže jsou popsány a rozebrány vlastními slovy.")
    return ("Dílo je chráněno autorským právem, proto kniha neobsahuje ukázky z jeho textu; klíčové pasáže jsou "
            "popsány a rozebrány vlastními slovy.")


def popis_rozboru(nazev: str, autor: str, ukazka: dict | None) -> str:
    """Popis do EPUBu a obchodu. Ukázku slibuje, jen když ji kniha má (stejná podmínka jako sestaveni.kapitoly)."""
    s_ukazkou = "ukázka se vzorovým rozborem, " if ukazka and ukazka.get("text") else ""
    return (f"Kompletní maturitní rozbor díla {nazev} ({autor}): literárněhistorický kontext, podrobný obsah, "
            f"rozbor podle pracovního listu ústní zkoušky, {s_ukazkou}otázky zkoušejících a tahák.")


def vydej(env: Prostredi, dilo: Dilo, log=print) -> dict:
    cfg = env.cfg
    autor = env.kanon.autori[dilo.autor]["jmeno"]
    ukazka = read_json(env.dilo_dir(dilo) / "ukazka.json", {})
    jmeno = _jmeno_souboru(dilo, autor, env.kanon.autori[dilo.autor].get("kratce"))
    cover = cfg.vystup / "obalky" / f"{dilo.id}.jpg"
    vejde = obalka.vysad(cfg, dilo.nazev, autor, env.kanon.epocha(dilo), cover)
    kapitoly = [(k.nazev, sestaveni.na_html(k.markdown)) for k in sestaveni.kapitoly(env, dilo)]
    v = cfg.raw["vydavatel"]
    info = epub.Info(
        nazev=dilo.nazev, autor=autor, titul=f"{dilo.nazev} – maturitní rozbor", jazyk="cs",
        vydavatel=v["nazev"], autor_rozboru=v["autor_rozboru"], web=v["web"], rok=v["rok"], identifikator=epub.stale_uuid(dilo.id),
        popis=popis_rozboru(dilo.nazev, autor, ukazka),
        zdroj_citaci=zdroj_citaci(env, dilo))
    out = cfg.vystup / "epub" / f"{jmeno}.epub"
    epub.make_epub(info, kapitoly, cover, out)
    ok, zprava = epub.epubcheck(out, cfg.cesta("epubcheck"))
    log(f"  {'✓' if ok else '!'} {out.name}" + ("" if ok else f"\n{zprava}"))
    return {"epub": out, "epubcheck": ok, "epubcheck_zprava": "" if ok else zprava, "obalka_vejde": vejde}


def prehled(env: Prostredi, dila: list[Dilo], vydane: dict[str, dict], path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Rozbory"
    ws.append(["Dílo", "Autor", "Zdroj textu", "Stav", "Slov", "Ukázka", "Ke kontrole", "Neznámá slova", "EPUB"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for dilo in dila:
        autor = env.kanon.autori[dilo.autor]["jmeno"]
        stav = read_json(env.dilo_dir(dilo) / "stav.json")
        v = vydane.get(dilo.id, {})
        if stav is None:
            ws.append([dilo.nazev, autor, dilo.zdroj_typ or "bez textu", "nenapsáno"])
            continue
        prob = generovani.problemy(stav)
        if v and not v.get("epubcheck", True):
            prob.append("EPUBCheck: " + v.get("epubcheck_zprava", "")[:200])
        if v and not v.get("obalka_vejde", True):
            prob.append("název se nevešel na obálku")
        ws.append([dilo.nazev, autor, dilo.zdroj_typ or "bez textu", "ke kontrole" if prob else "hotovo",
                   stav.get("slov"), stav.get("ukazka"), "; ".join(prob),
                   ", ".join(stav.get("nezname_slova", [])[:20]), v.get("epub").name if v.get("epub") else ""])
    ws2 = wb.create_sheet("Moduly")
    ws2.append(["Modul", "Použit v dílech", "Slov", "Ke kontrole", "Neznámá slova"])
    for c in ws2[1]:
        c.font = Font(bold=True)
    sdileni = env.kanon.sdileni()
    for klic in env.kanon.moduly_pro(dila):
        if not env.modul_path(klic).exists():
            ws2.append([klic, len(sdileni.get(klic, [])) or "všechna", "", "nenapsáno"])
            continue
        stav = generovani.dokonci_modul(env, klic)
        ws2.append([klic, len(sdileni.get(klic, [])) or "všechna", stav["slov"], "; ".join(generovani.problemy(stav)),
                    ", ".join(stav["nezname_slova"][:15])])
    for sheet in (ws, ws2):
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = min(60, max(10, max(
                len(str(c.value or "")) for c in col) + 2))
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
