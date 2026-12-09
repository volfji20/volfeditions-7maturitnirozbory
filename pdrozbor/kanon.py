"""Kánon: díla, autoři, kontexty, směry a žánry a jejich vazby.

Z vazeb vychází, které kapitoly jsou sdílené: modul kontextu, směru, autora a žánru se napíše jednou a vloží do
všech rozborů, které na něj odkazují. Společné kapitoly (úvod o maturitě, slovník pojmů) jsou ve všech knihách.
"""
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DRUHY = {"lyrika", "epika", "drama", "lyrickoepický"}
FORMY = {"verš", "próza", "verš i próza"}
TYPY_MODULU = ("kontext", "smer", "autor", "zanr")
SPOLECNE = ("uvod", "slovnik")
# Rok, od kterého je dílo volné: autor zemřel před více než 70 lety (počítá se od 1. ledna následujícího roku).
ROK = 2026


class KanonError(Exception):
    pass


@dataclass(frozen=True)
class Modul:
    """Sdílená kapitola. klic je např. "autor/macha"."""
    typ: str
    id: str
    nazev: str
    rozsah: str = ""
    extra: dict = field(default_factory=dict, hash=False, compare=False)

    @property
    def klic(self) -> str:
        return f"{self.typ}/{self.id}"


@dataclass
class Dilo:
    id: str
    nazev: str
    autor: str
    rok: str
    druh: str
    zanr: str
    forma: str
    smer: str
    kontext: str
    zdroj: str = ""
    wiki: str = ""

    @property
    def zdroj_typ(self) -> str:
        return self.zdroj.split(":", 1)[0] if self.zdroj else ""

    @property
    def zdroj_hodnota(self) -> str:
        return self.zdroj.split(":", 1)[1] if ":" in self.zdroj else ""

    @property
    def verse(self) -> bool:
        return self.forma != "próza"

    def moduly(self) -> list[str]:
        return [f"kontext/{self.kontext}", f"smer/{self.smer}", f"autor/{self.autor}", f"zanr/{self.zanr}"]


@dataclass
class Kanon:
    dila: dict[str, Dilo]
    autori: dict[str, dict]
    kontexty: dict[str, dict]
    smery: dict[str, dict]
    zanry: dict[str, dict]

    def modul(self, klic: str) -> Modul:
        typ, mid = klic.split("/", 1)
        if typ == "spolecne":
            nazvy = {"uvod": "Jak s rozborem pracovat a jak probíhá ústní zkouška", "slovnik": "Slovník literárních pojmů"}
            return Modul(typ, mid, nazvy[mid])
        zdroj = {"kontext": self.kontexty, "smer": self.smery, "autor": self.autori, "zanr": self.zanry}[typ]
        data = zdroj[mid]
        return Modul(typ, mid, data.get("nazev") or data.get("jmeno"), data.get("rozsah", ""), data)

    def moduly_pro(self, dila: list[Dilo]) -> list[str]:
        """Všechny moduly, které vybraná díla potřebují, včetně společných, bez opakování."""
        klice = [f"spolecne/{s}" for s in SPOLECNE]
        for dilo in dila:
            for klic in dilo.moduly():
                if klic not in klice:
                    klice.append(klic)
        return klice

    def sdileni(self) -> dict[str, list[str]]:
        """Kolik děl každý modul používá (pro přehled úspory)."""
        out: dict[str, list[str]] = {}
        for dilo in self.dila.values():
            for klic in dilo.moduly():
                out.setdefault(klic, []).append(dilo.id)
        return out

    def autor_umrti(self, dilo: Dilo) -> int:
        return int(self.autori[dilo.autor].get("umrti", 9999))

    def chranene(self, dilo: Dilo) -> bool:
        """Text díla je chráněný autorským právem (bez vlastního překladu ho nelze tisknout v ukázkách)."""
        return self.autor_umrti(dilo) > ROK - 71

    def epocha(self, dilo: Dilo) -> str:
        return self.smery[dilo.smer]["epocha"]


def _load(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def load(slozka: Path) -> Kanon:
    autori = _load(slozka / "autori.toml")
    kontexty = _load(slozka / "kontexty.toml")
    smery = _load(slozka / "smery.toml")
    zanry = _load(slozka / "zanry.toml")
    dila = {}
    for did, d in _load(slozka / "dila.toml").items():
        dila[str(did)] = Dilo(id=str(did), **d)
    kanon = Kanon(dila, autori, kontexty, smery, zanry)
    chyby = over(kanon)
    if chyby:
        raise KanonError("Kánon má chyby:\n- " + "\n- ".join(chyby))
    return kanon


def over(kanon: Kanon) -> list[str]:
    chyby = []
    for d in kanon.dila.values():
        for pole, slovnik in (("autor", kanon.autori), ("kontext", kanon.kontexty), ("smer", kanon.smery),
                              ("zanr", kanon.zanry)):
            if getattr(d, pole) not in slovnik:
                chyby.append(f"{d.id}: neznámý {pole} '{getattr(d, pole)}'")
        if d.druh not in DRUHY:
            chyby.append(f"{d.id}: neznámý druh '{d.druh}'")
        if d.forma not in FORMY:
            chyby.append(f"{d.id}: neznámá forma '{d.forma}'")
        if d.zdroj and d.zdroj_typ not in ("wikizdroje", "preklad"):
            chyby.append(f"{d.id}: neznámý zdroj '{d.zdroj}'")
        if d.zdroj_typ == "wikizdroje" and d.autor in kanon.autori and kanon.chranene(d):
            chyby.append(f"{d.id}: wikizdroje u chráněného díla")
    for sid, s in kanon.smery.items():
        if s.get("epocha") not in ("starovek", "stredovek", "novovek", "19", "20a", "20b"):
            chyby.append(f"směr {sid}: neznámá epocha '{s.get('epocha')}'")
    return chyby
