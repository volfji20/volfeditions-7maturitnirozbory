"""Náhradní writer bez sítě: zástupný text se správnou osnovou. Pro testy a zkoušku celého toku zdarma."""
import re

from pdrozbor.llm import Odpoved, Pozadavek


def _odpoved(p: Pozadavek) -> dict:
    if p.role == "kontrola":
        return {"nalezy": [], "hodnoceni": 8}
    nadpisy = re.findall(r"^(## [^\n]+)$", p.zprava, flags=re.M)
    nadpisy += [f"## {n}" for n in re.findall(r"nadpis „## ([^“]+)“", p.zprava)]
    bloky = [f"{n}\n\n" + "Zástupný text offline režimu. " * 25 for n in nadpisy if not n.startswith("## Ukázka")]
    ukazka = {"nazev": "", "kde": "", "zacatek": "", "konec": ""}
    if "## Ukázka k rozboru" in nadpisy and "TEXT DÍLA" in p.zprava:
        text = p.zprava.split("TEXT DÍLA\n<<<\n", 1)[1]
        radky = [r for r in text.splitlines() if len(r.split()) >= 4]
        a = len(radky) // 3
        ukazka = {"nazev": "zástupná", "kde": "offline", "zacatek": " ".join(radky[a].split()[:6]),
                  "konec": " ".join(radky[a + 8].split()[-6:])}
        bloky.insert(-3, "## Ukázka k rozboru\n\n### Ukázka: zástupná\n\n#### Zasazení a téma\n\nText.\n")
    if p.klic.startswith("modul/"):
        return {"text": "\n".join(bloky)}
    return {"rozbor": "\n".join(bloky), "ukazka": ukazka}


class OfflineWriter:
    def __init__(self, ledger):
        self.ledger = ledger

    def spust(self, pozadavky: list[Pozadavek], ulozit, log=print) -> None:
        for p in pozadavky:
            ulozit(p.klic, Odpoved(_odpoved(p)))
            log(f"  ✓ {p.klic} (offline)")
