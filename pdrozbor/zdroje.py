"""Zdroje: text díla (pro citace a ukázky) a podklady z Wikipedie (pro ověření faktů).

Text díla:
- wikizdroje: stránka díla na cs.wikisource.org a její podstránky v pořadí, v jakém je stránka uvádí;
- preklad: hotový český překlad Volf Editions (text.txt z kroku 2.5-preklad).

Podklady: výtah z článků české Wikipedie o díle, autorovi, směru a kontextu. Slouží jen k ověření faktů, model je
nesmí přepisovat. Stažená data jsou nedůvěryhodný text: ukládají se jako data a nikdy se nespouštějí.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

from pdrozbor.config import Config
from pdrozbor.kanon import Dilo, Kanon
from pdrozbor.store import read_json, write_json, write_text

USER_AGENT = "maturita-rozbory/0.1 (python-urllib; educational text research)"
WIKISOURCE = "https://cs.wikisource.org/w/api.php"
WIKIPEDIA = "https://cs.wikipedia.org/w/api.php"
PAUZA = 1.2
MAX_PODKLAD_ZNAKU = 45000
# Prvky stránky Wikizdrojů, které nejsou textem díla (záhlaví, navigace, poznámky editora).
NETEXT = ("header", "interwiki", "navigace", "noprint", "mw-editsection", "reference", "references", "licence", "metadata",
          "ws-noexport", "mw-heading-edit", "catlinks")

_posledni = [0.0]


def _api(url: str, **params) -> dict:
    params["format"] = "json"
    full = url + "?" + urllib.parse.urlencode(params)
    for pokus in range(6):
        wait = PAUZA - (time.monotonic() - _posledni[0])
        if wait > 0:
            time.sleep(wait)
        _posledni[0] = time.monotonic()
        try:
            req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503, 504):
                time.sleep(min(10 * 2 ** pokus, 120))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(min(10 * 2 ** pokus, 120))
    raise RuntimeError(f"API neodpovídá: {full[:200]}")


# ---------- text díla ----------

def _html_na_text(html: str) -> str:
    # Za <br /> následuje ve zdroji ještě konec řádku, jinak by byl mezi verši prázdný řádek.
    html = re.sub(r"(<br\s*/?>)\s*", r"\1", html)
    soup = BeautifulSoup(html, "html.parser")
    for el in soup.find_all(True):
        if el.attrs is None:
            continue
        cls = " ".join(el.get("class", [])) + " " + (el.get("id") or "")
        skryte = "display:none" in (el.get("style") or "").replace(" ", "")
        if skryte or any(n in cls.lower() for n in NETEXT) or el.name in ("table", "style", "script", "sup"):
            el.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    radky = []
    for el in soup.find_all(["h2", "h3", "h4", "p", "div", "dd", "li", "pre"]):
        if el.find(["p", "div", "dd", "li", "pre", "h2", "h3", "h4"]):
            continue  # vezme se jen nejvnitřnější blok
        text = el.get_text()
        text = re.sub(r"[ \t ]+", " ", text)
        text = "\n".join(r.strip() for r in text.split("\n")).strip()
        if not text:
            continue
        if el.name in ("h2", "h3", "h4"):
            text = "## " + text
        radky.append(text)
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(radky))


def _podstranky(stranka: str) -> list[str]:
    """Podstránky v pořadí, v jakém na ně odkazuje hlavní stránka díla."""
    data = _api(WIKISOURCE, action="parse", page=stranka, prop="wikitext", redirects=1)
    wikitext = data["parse"]["wikitext"]["*"]
    title = data["parse"]["title"]
    out = []
    for m in re.finditer(r"\[\[([^\]|#]+)", wikitext):
        cil = m.group(1).strip()
        if cil.startswith("/"):
            cil = title + cil.rstrip("/")
        if cil.startswith(title + "/") and cil not in out:
            out.append(cil)
    return out


def stahni_wikizdroje(stranka: str) -> tuple[str, list[str]]:
    casti = _podstranky(stranka) or [stranka]
    texty, urls = [], []
    for cast in casti:
        data = _api(WIKISOURCE, action="parse", page=cast, prop="text", redirects=1)
        nazev = cast.split("/", 1)[1] if "/" in cast else ""
        text = _html_na_text(data["parse"]["text"]["*"])
        if nazev and not text.startswith("## "):
            text = f"## {nazev}\n\n{text}"
        texty.append(text)
        urls.append("https://cs.wikisource.org/wiki/" + urllib.parse.quote(cast.replace(" ", "_")))
    return "\n\n".join(texty), urls


def nacti_preklad(cfg: Config, kniha: str) -> str:
    path = cfg.cesta("preklady") / kniha / "text.txt"
    if not path.exists():
        raise FileNotFoundError(f"Překlad {kniha} nemá text.txt ({path}).")
    text = path.read_text(encoding="utf-8")
    # Značky kurzívy a tučného písma z překladu se pro citace nehodí.
    text = re.sub(r"(?<![\w*])\*\*(.+?)\*\*(?![\w*])", r"\1", text)
    text = re.sub(r"(?<![\w_])_(.+?)_(?![\w_])", r"\1", text, flags=re.S)
    return text


def text_dila(cfg: Config, dilo: Dilo, log=print) -> str | None:
    """Text díla z cache v data/zdroje, případně ho stáhne. None = dílo nemá zdroj."""
    slozka = cfg.data / "zdroje" / dilo.id
    path = slozka / "text.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    if not dilo.zdroj:
        return None
    if dilo.zdroj_typ == "wikizdroje":
        log(f"  stahuji {dilo.id} z Wikizdrojů")
        text, urls = stahni_wikizdroje(dilo.zdroj_hodnota)
        info = {"typ": "wikizdroje", "stranka": dilo.zdroj_hodnota, "url": urls,
                "popis": f"text podle Wikizdrojů (cs.wikisource.org, stránka „{dilo.zdroj_hodnota}“)"}
    else:
        text = nacti_preklad(cfg, dilo.zdroj_hodnota)
        info = {"typ": "preklad", "kniha": dilo.zdroj_hodnota, "popis": "překlad Volf Editions"}
    info.update({"znaku": len(text), "stazeno": date.today().isoformat()})
    write_text(path, text)
    write_json(slozka / "zdroj.json", info)
    return text


def info_zdroje(cfg: Config, dilo: Dilo) -> dict:
    return read_json(cfg.data / "zdroje" / dilo.id / "zdroj.json", {})


# ---------- podklady z Wikipedie ----------

def _wiki_extrakt(nazev: str) -> tuple[str, str] | None:
    data = _api(WIKIPEDIA, action="query", prop="extracts", explaintext=1, titles=nazev, redirects=1)
    for page in data["query"]["pages"].values():
        if "missing" in page or not page.get("extract"):
            return None
        return page["title"], page["extract"]
    return None


def _wiki_hledej(dotaz: str, pocet: int = 1) -> list[str]:
    data = _api(WIKIPEDIA, action="query", list="search", srsearch=dotaz, srlimit=pocet)
    return [h["title"] for h in data["query"]["search"]]


def _orez(text: str) -> str:
    # Odstraní seznamy literatury a odkazů na konci článku, ty pro ověření faktů nic nepřinesou.
    text = re.split(r"\n== (Odkazy|Reference|Literatura|Externí odkazy|Poznámky) ==", text)[0]
    return text[:MAX_PODKLAD_ZNAKU]


MAX_PODKLADU_CELKEM = 30000


def podklady(cfg: Config, klic: str, dotazy: list[str], log=print, presne: list[str] = ()) -> list[dict]:
    """Články Wikipedie k modulu nebo dílu. Výsledek je v data/podklady/<klic>.json, stahuje se jen jednou."""
    path = cfg.data / "podklady" / f"{klic}.json"
    hotove = read_json(path)
    if hotove is not None:
        return hotove
    out, videne = [], set()
    # Přesné názvy článků z kánonu (wiki = [...]) se nehledají fulltextem, aby se nepřimíchal nesouvisející článek.
    for dotaz in list(presne) + list(dotazy):
        if not dotaz:
            continue
        try:
            nalez = _wiki_extrakt(dotaz)
            if nalez is None and dotaz not in presne and not out:
                tituly = _wiki_hledej(dotaz)
                nalez = _wiki_extrakt(tituly[0]) if tituly else None
        except Exception as error:  # podklady jsou pomocné, chybějící článek běh nezastaví
            log(f"  ! podklady {klic} ({dotaz}): {error}")
            continue
        if nalez and nalez[0] not in videne:
            videne.add(nalez[0])
            out.append({"nazev": nalez[0], "url": "https://cs.wikipedia.org/wiki/" +
                        urllib.parse.quote(nalez[0].replace(" ", "_")), "text": _orez(nalez[1])})
    # Celková délka podkladů je omezená, každý další článek dostane jen zbytek.
    zbyva = MAX_PODKLADU_CELKEM
    for p in out:
        p["text"] = p["text"][:max(zbyva, 0)]
        zbyva -= len(p["text"])
    out = [p for p in out if p["text"]]
    write_json(path, out)
    log(f"  podklady {klic}: {', '.join(p['nazev'] for p in out) or 'nic nenalezeno'}")
    return out


def presne_modulu(kanon: Kanon, klic: str) -> list[str]:
    typ, mid = klic.split("/", 1)
    zdroj = {"kontext": kanon.kontexty, "smer": kanon.smery, "zanr": kanon.zanry}.get(typ)
    if not zdroj:
        return []
    wiki = zdroj[mid].get("wiki", [])
    return [wiki] if isinstance(wiki, str) else list(wiki)


def dotazy_modulu(kanon: Kanon, klic: str) -> list[str]:
    typ, mid = klic.split("/", 1)
    if typ == "autor":
        a = kanon.autori[mid]
        return [a.get("wiki") or a["jmeno"]]
    if typ == "smer":
        return [kanon.smery[mid]["nazev"]]
    if typ == "kontext":
        return [kanon.kontexty[mid]["nazev"]]
    if typ == "zanr":
        return [kanon.zanry[mid]["nazev"].split(" (")[0]]
    return []


def dotazy_dila(kanon: Kanon, dilo: Dilo) -> list[str]:
    prijmeni = kanon.autori[dilo.autor]["jmeno"].split()[-1]
    return [dilo.wiki or f"{dilo.nazev} {prijmeni}"]


def format_podklady(seznam: list[dict]) -> str:
    if not seznam:
        return "(žádné podklady z Wikipedie nejsou k dispozici; piš jen to, čím si jsi jistý)"
    return "\n\n".join(f"### {p['nazev']} ({p['url']})\n{p['text']}" for p in seznam)
