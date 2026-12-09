"""Řízení generování a dokončení bez modelu.

Soubory (stejné pro writera Gemini i pro text napsaný ručně; co existuje, je hotové a znovu se nepíše):
  data/moduly/<typ>/<id>.md        sdílená kapitola
  data/dila/<id>/rozbor.md         rozbor díla podle prompty.osnova_rozboru
  data/dila/<id>/ukazka.json       {nazev, kde, zacatek, konec}: hranice výňatku v textu díla
  data/dila/<id>/kontrola.json     volitelná redakční kontrola (--kontrola); opravy se dosadí do rozbor.md
  data/dila/<id>/stav.json         výsledky strojových kontrol (dokonci_dilo)
"""
from dataclasses import dataclass
from pathlib import Path

from pdrozbor import kontroly, prompty, zdroje
from pdrozbor.config import Config
from pdrozbor.kanon import Dilo, Kanon
from pdrozbor.llm import Odpoved, Pozadavek
from pdrozbor.store import read_json, write_json, write_text

TOKENU_NA_SLOVO = 2.2


@dataclass
class Prostredi:
    cfg: Config
    kanon: Kanon
    log: callable = print

    def modul_path(self, klic: str, pripona: str = ".md") -> Path:
        typ, mid = klic.split("/", 1)
        return self.cfg.data / "moduly" / typ / f"{mid}{pripona}"

    def dilo_dir(self, dilo: Dilo) -> Path:
        return self.cfg.data / "dila" / dilo.id


def delka_modulu(cfg: Config, klic: str) -> int:
    typ, mid = klic.split("/", 1)
    return cfg.delky[mid if typ == "spolecne" else typ]


def podklady_modulu(env: Prostredi, klic: str) -> str:
    if klic == "spolecne/uvod":
        return (env.cfg.cesta("kanon") / "podklady-uvod.md").read_text(encoding="utf-8")
    if klic.startswith("spolecne/"):
        return ""
    return zdroje.format_podklady(zdroje.podklady(env.cfg, klic, zdroje.dotazy_modulu(env.kanon, klic), env.log,
                                                  zdroje.presne_modulu(env.kanon, klic)))


def podklady_dila(env: Prostredi, dilo: Dilo) -> str:
    return zdroje.format_podklady(zdroje.podklady(env.cfg, f"dilo/{dilo.id}", zdroje.dotazy_dila(env.kanon, dilo),
                                                  env.log))


def text_dila(env: Prostredi, dilo: Dilo) -> str | None:
    return zdroje.text_dila(env.cfg, dilo, env.log)


# ---------- plán ----------

def naplanuj(env: Prostredi, dila: list[Dilo], moduly: list[str], kontrola: bool = False) -> list[Pozadavek]:
    out = []
    for klic in moduly:
        if not env.modul_path(klic).exists():
            modul = env.kanon.modul(klic)
            delka = delka_modulu(env.cfg, klic)
            podklady = podklady_modulu(env, klic)
            zprava = prompty.zadani_modulu(env.kanon, modul, delka)
            if podklady:
                zprava += f"\n\nPODKLADY (jen k ověření faktů)\n{podklady}"
            out.append(Pozadavek(f"modul/{klic}", "writer", prompty.SYSTEM, zprava, prompty.SCHEMA_MODULU,
                                 int(delka * TOKENU_NA_SLOVO)))
    for dilo in dila:
        d = env.dilo_dir(dilo)
        text = text_dila(env, dilo)
        if text and len(text) > env.cfg.beh["max_znaku_textu"]:
            text = text[:env.cfg.beh["max_znaku_textu"]] + "\n\n[… dál text pokračuje, ukázku vyber z této části]"
        if not (d / "rozbor.md").exists():
            delka = env.cfg.delky["rozbor"]
            zadani = prompty.zadani_rozboru(env.kanon, dilo, delka, bool(text))
            out.append(Pozadavek(f"dilo/{dilo.id}", "writer", prompty.SYSTEM,
                                 prompty.vstup_rozboru(env.kanon, dilo, podklady_dila(env, dilo), text, zadani),
                                 prompty.SCHEMA_ROZBORU, int(delka * TOKENU_NA_SLOVO)))
        elif kontrola and not (d / "kontrola.json").exists():
            rozbor = (d / "rozbor.md").read_text(encoding="utf-8")
            zprava = (f"Zkontroluj rozbor díla {dilo.nazev}.\n\n<<<ROZBOR\n{rozbor}\nROZBOR>>>\n\n"
                      + prompty.vstup_rozboru(env.kanon, dilo, podklady_dila(env, dilo), text, ""))
            out.append(Pozadavek(f"kontrola/{dilo.id}", "kontrola", prompty.KONTROLA_SYSTEM, zprava,
                                 prompty.KONTROLA_SCHEMA, 3000))
    return out


# ---------- uložení odpovědí ----------

def uloz(env: Prostredi, klic: str, odp: Odpoved | Exception) -> None:
    chyby_path = env.cfg.data / "chyby.json"
    chyby = read_json(chyby_path, {})
    if isinstance(odp, Exception):
        chyby[klic] = str(odp)[:500]
        write_json(chyby_path, chyby)
        env.log(f"  ! {klic}: {str(odp)[:200]}")
        return
    druh, zbytek = klic.split("/", 1)
    if druh == "modul":
        write_text(env.modul_path(zbytek), kontroly.odstran_obal(odp.data["text"]))
    elif druh == "dilo":
        d = env.cfg.data / "dila" / zbytek
        write_text(d / "rozbor.md", kontroly.odstran_obal(odp.data["rozbor"]))
        if odp.data["ukazka"].get("zacatek"):
            write_json(d / "ukazka.json", odp.data["ukazka"])
        elif (d / "ukazka.json").exists():
            (d / "ukazka.json").unlink()
    elif druh == "kontrola":
        d = env.cfg.data / "dila" / zbytek
        rozbor = (d / "rozbor.md").read_text(encoding="utf-8")
        write_text(d / "rozbor.puvodni.md", rozbor)
        casti = {"rozbor": rozbor}
        vysledek = kontroly.aplikuj_opravy(casti, odp.data["nalezy"])
        write_text(d / "rozbor.md", casti["rozbor"])
        write_json(d / "kontrola.json", {**odp.data, "dosazeno": len(vysledek.pouzito),
                                         "nedosazeno": vysledek.nenalezeno})
    if chyby.pop(klic, None) is not None:
        write_json(chyby_path, chyby)


# ---------- dokončení bez modelu ----------

def dokonci_modul(env: Prostredi, klic: str) -> dict:
    text = env.modul_path(klic).read_text(encoding="utf-8")
    stav = {
        "chybi_nadpisy": kontroly.chybejici_nadpisy(text, prompty.osnova_modulu(env.kanon.modul(klic))),
        "slov": kontroly.slova(text),
        "kratke": kontroly.slova(text) < 0.7 * delka_modulu(env.cfg, klic),
        "fraze": kontroly.zakazane_fraze(text),
        "nezname_slova": kontroly.neznama_slova(text, env.cfg.cesta("slovnik"))[:30],
    }
    write_json(env.modul_path(klic, ".stav.json"), stav)
    return stav


def dokonci_dilo(env: Prostredi, dilo: Dilo) -> dict:
    d = env.dilo_dir(dilo)
    rozbor = (d / "rozbor.md").read_text(encoding="utf-8")
    text = text_dila(env, dilo)
    stav = {"slov": kontroly.slova(rozbor), "fraze": kontroly.zakazane_fraze(rozbor),
            "nezname_slova": kontroly.neznama_slova(rozbor, env.cfg.cesta("slovnik"))[:40]}
    ukazka = read_json(d / "ukazka.json")
    if text and ukazka:
        t = kontroly.Text(text)
        vyrez = t.vyrizni(ukazka["zacatek"], ukazka["konec"])
        ukazka["text"] = vyrez or ""
        write_json(d / "ukazka.json", ukazka)
        stav["ukazka"] = "ok" if vyrez else "hranice ukázky nejsou v textu díla"
        stav["neoverene_citaty"] = kontroly.overit_citaty(rozbor, t)
    else:
        stav["ukazka"] = "bez ukázky"
        stav["neoverene_citaty"] = []
        stav["citaty_bez_textu"] = [c for c in kontroly.citaty(rozbor) if len(c.split()) >= 4] if not text else []
    ma_ukazku = bool(ukazka)
    stav["chybi_nadpisy"] = kontroly.chybejici_nadpisy(rozbor, prompty.osnova_rozboru(dilo, ma_ukazku))
    stav["kratky"] = stav["slov"] < 0.7 * env.cfg.delky["rozbor"]
    kontrola = read_json(d / "kontrola.json")
    if kontrola:
        stav["hodnoceni"] = kontrola.get("hodnoceni")
        stav["nedosazeno"] = [n for n in kontrola.get("nedosazeno", []) if n.get("zavaznost") == "zásadní"]
    write_json(d / "stav.json", stav)
    return stav


def problemy(stav: dict) -> list[str]:
    p = []
    if stav.get("chybi_nadpisy"):
        p.append("chybí kapitoly: " + ", ".join(stav["chybi_nadpisy"]))
    if stav.get("ukazka") not in (None, "ok", "bez ukázky"):
        p.append(stav["ukazka"])
    if stav.get("neoverene_citaty"):
        p.append(f"{len(stav['neoverene_citaty'])} citátů není v textu díla")
    if stav.get("citaty_bez_textu"):
        p.append(f"{len(stav['citaty_bez_textu'])} citátů u díla bez textu")
    if stav.get("kratky") or stav.get("kratke"):
        p.append(f"krátké ({stav['slov']} slov)")
    if stav.get("hodnoceni") is not None and stav["hodnoceni"] < 7:
        p.append(f"redakce {stav['hodnoceni']}/10")
    if stav.get("nedosazeno"):
        p.append(f"{len(stav['nedosazeno'])} zásadních oprav nešlo dosadit")
    if stav.get("fraze"):
        p.append("fráze: " + ", ".join(stav["fraze"]))
    return p


def hotove_dilo(env: Prostredi, dilo: Dilo) -> bool:
    return (env.dilo_dir(dilo) / "rozbor.md").exists() and all(
        env.modul_path(k).exists() for k in env.kanon.moduly_pro([dilo]))


def spust(env: Prostredi, writer, dila: list[Dilo], kontrola: bool = False) -> None:
    moduly = env.kanon.moduly_pro(dila)
    for kolo in range(1, 4):
        ukoly = naplanuj(env, dila, moduly, kontrola)
        if not ukoly:
            env.log("Vše hotovo.")
            return
        env.log(f"Kolo {kolo}: {len(ukoly)} požadavků (odhad {writer.ledger.odhad(ukoly):.2f} USD)")
        writer.spust(ukoly, lambda k, o: uloz(env, k, o), env.log)
    if naplanuj(env, dila, moduly, kontrola):
        env.log("Něco zbývá (chyby v data/chyby.json). Spusťte znovu.")
