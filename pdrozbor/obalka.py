"""Obálka edice Maturitní rozbor v písmu, paletách a s logem obálek Volf Editions (../3-obalka): pás „Maturitní
rozbor“ nahoře, autor, název, jedna společná kresba pro všechna díla (otevřený sešit, zvýrazňovač, hrnek kávy),
řádek s obsahem rozboru a logo. Kresba je jednoduchá linka (styl `linka`), převedená do vektorů stejným kódem jako
v 3-obalka, takže dostane barvu tuše z palety. Paleta podle epochy díla, vždy světlá.

Kresba vznikla jednou v 3-obalka (viz pdrozbor.kresby) do data/kresby/spolecna-kresba/. Text nikdy nekreslí model.
"""
import html
import importlib.util
from pathlib import Path
from string import Template

from PIL import Image

from pdrozbor.config import Config
from pdrozbor.store import read_json

SABLONA = Path(__file__).with_name("obalka.html")
# Palety obálek Volf Editions (../3-obalka/config.toml [palettes]), světlé podoby, přiřazené epochám.
PALETY = {
    "starovek": ("#EFE4CE", "#33281E", "#8F683D"),   # historie
    "stredovek": ("#F1E6D6", "#3A1F1A", "#8E2A24"),  # shakespeare
    "novovek": ("#DFBB74", "#2B1410", "#7A2018"),    # drama
    "19": ("#F4F0E8", "#1A1A1A", "#2F4A5E"),         # román
    "20a": ("#B7C5AB", "#1A1F1A", "#5A3A4A"),        # román psychologický
    "20b": ("#E6EDEF", "#1C2E3A", "#B5532E"),        # verne
}
# Kresba se vejde do pole pod názvem (šířka a výška jako podíl obálky).
ART_MAX_WIDTH, ART_MAX_HEIGHT = 0.74, 0.33
KRESBA = "spolecna-kresba"


def _art_modul(cfg: Config):
    """Převod kresby do vektorů z 3-obalka (pdobalka/art.py), načtený přímo ze souboru."""
    path = cfg.cesta("font").parents[2] / "pdobalka" / "art.py"
    spec = importlib.util.spec_from_file_location("pdobalka_art", path)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def kresba(cfg: Config) -> Path | None:
    """Společná kresba edice; bez ní je obálka bez obrázku."""
    slozka = cfg.data / "kresby" / KRESBA
    stav = read_json(slozka / "stav.json", {})
    prijata = stav.get("accepted")
    return slozka / prijata if prijata and (slozka / prijata).exists() else None


def html_obalky(cfg: Config, nazev: str, autor: str, epocha: str, art: Path | None) -> str:
    """Autor díla stojí pod názvem; autor rozboru ([vydavatel] autor_rozboru) dole, shodně s metadaty obchodu."""
    o = cfg.raw["obalka"]
    w, h = o["sirka"], o["vyska"]
    paper, ink, accent = PALETY[epocha]
    art_block, aw, ah = "", 0, 0
    if art:
        svg, ratio = _art_modul(cfg).vectorize_cached(art)
        aw, ah = ART_MAX_WIDTH * w, ART_MAX_WIDTH * w / ratio
        k = min(1.0, ART_MAX_HEIGHT * h / ah)
        aw, ah = round(aw * k), round(ah * k)
        art_block = f'<div class="art">{svg}</div>'
    return Template(SABLONA.read_text(encoding="utf-8")).substitute(
        width=w, height=h, paper=paper, ink=ink, accent=accent, rule=max(3, w // 320),
        font=cfg.cesta("font").as_uri(), logo=cfg.cesta("logo").as_uri(),
        author=html.escape(autor), title=html.escape(nazev),
        rozbor_autor=html.escape(cfg.raw["vydavatel"]["autor_rozboru"]), rozbor_size=round(w * 0.036), art_block=art_block, art_width=aw, art_height=ah,
        title_size=round(w * 0.085), title_min=round(w * 0.045), author_size=round(w * 0.042),
        author_min=round(w * 0.03), edice_size=round(w * 0.088), edice_min=round(w * 0.06),
        ucel_size=round(w * 0.034), obsah_size=round(w * 0.03),
    )


def vysad(cfg: Config, nazev: str, autor: str, epocha: str, out: Path) -> bool:
    """Vysází obálku do JPEG. Vrací False, když se název nebo autor nevešel ani v nejmenší velikosti."""
    from playwright.sync_api import sync_playwright

    o = cfg.raw["obalka"]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = out.with_suffix(".html")
    tmp_html.write_text(html_obalky(cfg, nazev, autor, epocha, kresba(cfg)), encoding="utf-8")
    png = out.with_suffix(".png")
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome")
        except Exception:
            browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": o["sirka"], "height": o["vyska"]})
        page.goto(tmp_html.as_uri())
        page.wait_for_function("window.coverReady === true", timeout=30000)
        fits = page.evaluate("window.coverFits")
        page.screenshot(path=str(png), full_page=False)
        browser.close()
    Image.open(png).convert("RGB").save(out, "JPEG", quality=o["kvalita"], optimize=True)
    png.unlink()
    tmp_html.unlink()
    return bool(fits)
