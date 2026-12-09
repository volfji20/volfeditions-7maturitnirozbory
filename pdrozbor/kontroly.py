"""Strojové kontroly bez modelu: osnova, délka, citáty proti textu díla, pravopis, ukázky a opravy z redakce."""
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

UVOZOVKY = str.maketrans({"„": '"', "“": '"', "”": '"', "‚": "'", "‘": "'", "’": "'", "«": '"', "»": '"',
                          "–": "-", "—": "-", "…": "...", " ": " "})
CITAT = re.compile(r"„([^“”\n]{12,600})[“”]")
ZAKAZANE_FRAZE = ("nadčasové dílo", "dodnes oslovuje", "nelze opomenout", "je třeba zmínit", "v neposlední řadě",
                  "bezesporu", "stojí za zmínku", "As an AI", "jako jazykový model")


def normalizuj(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(UVOZOVKY)
    # Lomítko odděluje verše v citátu („…milé, / vy prosté…“), v textu díla je na jeho místě konec řádku.
    text = re.sub(r"[*_#>/|]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _mapa(text: str) -> tuple[str, list[int]]:
    """Normalizovaný text a pro každý jeho znak pozice v původním textu (pro vyříznutí ukázky)."""
    out, pozice = [], []
    mezera = True
    for i, ch in enumerate(unicodedata.normalize("NFC", text)):
        ch = ch.translate(UVOZOVKY)
        for c in ch:
            if c in "*_#>/|" or c.isspace():
                if not mezera:
                    out.append(" ")
                    pozice.append(i)
                    mezera = True
                continue
            out.append(c.lower())
            pozice.append(i)
            mezera = False
    return "".join(out), pozice


class Text:
    """Text díla připravený k hledání citátů a vyřezávání ukázek."""

    def __init__(self, text: str):
        self.puvodni = unicodedata.normalize("NFC", text)
        self.norm, self.pozice = _mapa(self.puvodni)

    def obsahuje(self, citat: str) -> bool:
        n = normalizuj(citat)
        if not n:
            return True
        if n in self.norm:
            return True
        # Citát může vynechávat část textu (…) nebo končit jinou interpunkcí: stačí, když jsou nalezené všechny kusy.
        kusy = [k.strip(" .,;:!?-\"'") for k in re.split(r"\.\.\.|\[\.\.\.\]|\(\.\.\.\)", n)]
        kusy = [k for k in kusy if len(k) >= 8]
        return bool(kusy) and all(k in self.norm for k in kusy)

    def vyrizni(self, zacatek: str, konec: str, max_znaku: int = 6000) -> str | None:
        z, k = normalizuj(zacatek).strip(" .,;:"), normalizuj(konec).strip(" .,;:")
        if not z or not k:
            return None
        start = self.norm.find(z)
        while start >= 0:
            stop = self.norm.find(k, start + len(z) // 2)
            if stop >= 0 and stop - start <= max_znaku:
                a = self.pozice[start]
                b = self.pozice[min(stop + len(k) - 1, len(self.pozice) - 1)] + 1
                # Dotáhne do konce věty nebo verše, aby ukázka nekončila uprostřed interpunkce.
                while b < len(self.puvodni) and self.puvodni[b] in ".,;:!?“”\"'’)»—–…":
                    b += 1
                # Ukázka začíná a končí celým veršem nebo řádkem, když je řádek krátký (poezie, replika).
                while a > 0 and self.puvodni[a - 1] in "„\"'(«":
                    a -= 1
                zac_radku = self.puvodni.rfind("\n", 0, a) + 1
                if a - zac_radku <= 80:
                    a = zac_radku
                kon_radku = self.puvodni.find("\n", b)
                kon_radku = len(self.puvodni) if kon_radku < 0 else kon_radku
                if kon_radku - b <= 80:
                    b = kon_radku
                return self.puvodni[a:b].strip()
            start = self.norm.find(z, start + 1)
        return None


def citaty(markdown: str) -> list[str]:
    return [m.group(1) for m in CITAT.finditer(markdown)]


def overit_citaty(markdown: str, text: Text) -> list[str]:
    """Citáty v uvozovkách, které v textu díla nejsou. Krátké citáty (pod 4 slova) se nekontrolují."""
    return [c for c in citaty(markdown) if len(c.split()) >= 4 and not text.obsahuje(c)]


def nadpisy(markdown: str, uroven: str = "##") -> list[str]:
    return [r.strip() for r in markdown.splitlines() if r.startswith(uroven + " ")]


def chybejici_nadpisy(markdown: str, osnova: list[str]) -> list[str]:
    mam = {n.lower() for n in nadpisy(markdown)}
    return [n for n in osnova if n.lower() not in mam]


def slova(markdown: str) -> int:
    return len(re.findall(r"\w+", markdown))


def odstran_obal(text: str) -> str:
    """Model občas zabalí odpověď do ```markdown … ``` nebo napíše úvodní větu před první nadpis."""
    text = text.strip()
    text = re.sub(r"^```(?:markdown|md)?\s*\n", "", text)
    text = re.sub(r"\n```\s*$", "", text)
    prvni = re.search(r"^#{2,3} ", text, flags=re.M)
    if prvni and prvni.start() > 0 and len(text[:prvni.start()]) < 400:
        text = text[prvni.start():]
    return text.strip() + "\n"


@lru_cache(maxsize=1)
def _slovnik(cesta: str):
    from spylls.hunspell import Dictionary
    return Dictionary.from_files(cesta)


def neznama_slova(markdown: str, slovnik: Path, vlastni: set[str] = frozenset()) -> list[str]:
    """Slova, která slovník nezná (jen malá písmena, jména a názvy se nekontrolují). Vrací seřazené podle četnosti."""
    try:
        d = _slovnik(str(slovnik))
    except Exception:
        return []
    cetnost: dict[str, int] = {}
    for slovo in re.findall(r"(?<![\w-])[a-záčďéěíňóřšťúůýž]{3,}(?![\w-])", markdown):
        if slovo in vlastni:
            continue
        cetnost[slovo] = cetnost.get(slovo, 0) + 1
    nezname = [s for s in cetnost if not d.lookup(s)]
    return sorted(nezname, key=lambda s: -cetnost[s])


def zakazane_fraze(markdown: str) -> list[str]:
    nizke = markdown.lower()
    return [f for f in ZAKAZANE_FRAZE if f.lower() in nizke]


@dataclass
class VysledekOprav:
    pouzito: list[dict] = field(default_factory=list)
    nenalezeno: list[dict] = field(default_factory=list)


def aplikuj_opravy(casti: dict[str, str], nalezy: list[dict]) -> VysledekOprav:
    """Dosadí opravy redakce. Úsek se nahradí jen tehdy, když je ve všech částech dohromady právě jednou."""
    vysledek = VysledekOprav()
    for nalez in nalezy:
        najdi = nalez.get("najdi", "")
        if len(najdi) < 5:
            vysledek.nenalezeno.append(nalez)
            continue
        vyskyty = [(k, t.count(najdi)) for k, t in casti.items() if najdi in t]
        if len(vyskyty) == 1 and vyskyty[0][1] == 1:
            klic = vyskyty[0][0]
            casti[klic] = casti[klic].replace(najdi, nalez.get("nahrad", ""), 1)
            casti[klic] = re.sub(r"[ \t]{2,}", " ", casti[klic]).replace(" ,", ",").replace(" .", ".")
            vysledek.pouzito.append(nalez)
        else:
            vysledek.nenalezeno.append(nalez)
    return vysledek
