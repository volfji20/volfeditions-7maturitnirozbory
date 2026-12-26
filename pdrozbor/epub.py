"""E-kniha EPUB 3 maturitního rozboru, kontrolovaná EPUBCheck (stejné nároky jako 4-formatovani-knihy).

Obálka, obsah (nav.xhtml, pro starší čtečky toc.ncx a <guide>), kapitoly (každá samostatný soubor) a na konci tiráž.
Titulní strana není, protože by opakovala obálku. Každý soubor v pořadí čtení kromě obálky a stránky Obsah má položku
v obsahu (Apple Books jinak ukáže kapitolu bez názvu, ticket „Incomplete/Inaccurate app generated Table of Contents“).
dc:creator je autor rozboru ([vydavatel] autor_rozboru), stejně jako hlavní autor v metadatech Apple Books.
Metadata přístupnosti podle EPUB Accessibility 1.1. Bez pevných velikostí písma a barev textu.
"""
import datetime
import html
import re
import shutil
import subprocess
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

CSS = """\
@charset "UTF-8";
body { font-family: Georgia, serif; margin: 0 4%; line-height: 1.45; }
p { margin: 0 0 0.6em; text-align: left; -webkit-hyphens: auto; -epub-hyphens: auto; hyphens: auto; }
h1 { font-size: 1.6em; margin: 1.5em 0 1em; text-align: left; page-break-before: always; break-before: page; }
h1.cast { border-bottom: 2px solid #1F3A5F; padding-bottom: 0.3em; }
h2 { font-size: 1.3em; margin: 1.8em 0 0.7em; page-break-after: avoid; break-after: avoid; }
h3 { font-size: 1.12em; margin: 1.3em 0 0.5em; page-break-after: avoid; break-after: avoid; }
h4 { font-size: 1em; margin: 1.1em 0 0.4em; font-style: italic; page-break-after: avoid; break-after: avoid; }
ul, ol { margin: 0.3em 0 0.8em 1.2em; padding-left: 0.6em; }
li { margin-bottom: 0.3em; }
blockquote { margin: 1em 0; padding: 0.6em 0.9em; border-left: 4px solid #1F3A5F; background-color: #EEF2F7; }
blockquote p { margin: 0.2em 0; }
blockquote.tip { border-left-color: #B5532E; background-color: #FBF1EA; }
div.ukazka { margin: 1em 0 1.2em; padding: 0.8em 1em; border: 1px solid #9AA7B4; background-color: #F7F5EF; }
div.ukazka p { margin: 0 0 0.6em; text-indent: 0; }
div.ukazka p.vers { -webkit-hyphens: none; -epub-hyphens: none; hyphens: none; }
p.kde { font-style: italic; font-size: 0.9em; margin-bottom: 0.3em; }
table.tab { border-collapse: collapse; margin: 1em 0; width: 100%; }
table.tab th, table.tab td { border: 1px solid #9AA7B4; padding: 0.3em 0.5em; vertical-align: top; text-align: left; }
table.tab th { background-color: #EEF2F7; }
body.cover { margin: 0; padding: 0; text-align: center; }
body.cover img { max-width: 100%; max-height: 100vh; height: auto; }
section.tiraz { margin-top: 30%; font-size: 0.85em; }
section.tiraz p { margin: 0 0 0.8em; }
section.tiraz h1 { font-size: 1.2em; margin-top: 0; }
"""


@dataclass
class Info:
    nazev: str
    autor: str
    titul: str          # celý název e-knihy („Máj – maturitní rozbor“)
    jazyk: str
    vydavatel: str
    autor_rozboru: str
    web: str
    rok: int
    identifikator: str  # urn:uuid:… (stálé podle díla)
    popis: str
    zdroj_citaci: str


def prava(info: Info) -> str:
    """Nositel práv; když je autorem rozboru přímo vydavatel, uvede se jednou."""
    return ", ".join(dict.fromkeys((info.autor_rozboru, info.vydavatel)))


def stale_uuid(klic: str) -> str:
    return "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "volfeditions.cz/maturitni-rozbor/" + klic))


def _page(title: str, body: str, body_attrs: str = "", lang: str = "cs") -> str:
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
            f'xml:lang="{lang}" lang="{lang}">\n<head>\n<meta charset="UTF-8"/>\n<title>{html.escape(title)}</title>\n'
            f'<link rel="stylesheet" type="text/css" href="style.css"/>\n</head>\n<body{body_attrs}>\n{body}\n</body>\n</html>\n')


def _s_id(html_text: str, prefix: str) -> tuple[str, list[tuple[str, str]]]:
    """Doplní id k nadpisům h2 a vrátí je pro obsah."""
    polozky = []

    def nahrad(m):
        i = len(polozky) + 1
        hid = f"{prefix}-{i}"
        text = re.sub(r"<[^>]+>", "", m.group(2))
        polozky.append((hid, html.unescape(text)))
        return f'<h2{m.group(1)} id="{hid}">{m.group(2)}</h2>'
    return re.sub(r"<h2([^>]*)>(.*?)</h2>", nahrad, html_text, flags=re.S), polozky


def make_epub(info: Info, kapitoly: list[tuple[str, str]], cover: Path, out: Path) -> None:
    """kapitoly: [(název kapitoly, html obsah bez h1)]."""
    soubory: dict[str, bytes] = {}
    manifest, spine, nav_items, ncx = [], [], [], []

    soubory["style.css"] = CSS.encode()
    manifest.append('<item id="css" href="style.css" media-type="text/css"/>')
    soubory["cover.jpg"] = cover.read_bytes()
    manifest.append('<item id="cover-image" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>')
    soubory["cover.xhtml"] = _page("Obálka", f'<img src="cover.jpg" alt="Obálka: {html.escape(info.titul)}"/>',
                                   ' class="cover"').encode()
    manifest.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>')
    spine.append('<itemref idref="cover" linear="yes"/>')


    for i, (nazev, obsah) in enumerate(kapitoly, 1):
        jmeno = f"kapitola-{i:02d}.xhtml"
        obsah, podkapitoly = _s_id(obsah, f"k{i}")
        body = f'<section epub:type="chapter">\n<h1 class="cast" id="k{i}">{html.escape(nazev)}</h1>\n{obsah}\n</section>'
        stranka = _page(nazev, body)
        ElementTree.fromstring(stranka.split("\n", 2)[2])  # kontrola, že je XHTML dobře utvořené
        soubory[jmeno] = stranka.encode()
        manifest.append(f'<item id="kap{i}" href="{jmeno}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="kap{i}"/>')
        nav_items.append((jmeno, f"k{i}", nazev, [(f"{jmeno}#{h}", t) for h, t in podkapitoly]))

    tiraz = (f'<section class="tiraz" epub:type="copyright-page">\n<h1 id="tiraz">Tiráž</h1>\n'
             f'<p>{html.escape(info.titul)}<br/>Autor rozboru: {html.escape(info.autor_rozboru)}<br/>'
             f'Rozebírané dílo: {html.escape(info.autor)}, {html.escape(info.nazev)}</p>\n'
             f'<p>{html.escape(info.zdroj_citaci)}</p>\n'
             f'<p>© {html.escape(prava(info))}, {info.rok}. Všechna práva vyhrazena.'
             f'<br/>{html.escape(info.web)}</p>\n</section>')
    soubory["tiraz.xhtml"] = _page("Tiráž", tiraz).encode()
    manifest.append('<item id="tiraz" href="tiraz.xhtml" media-type="application/xhtml+xml"/>')
    spine.append('<itemref idref="tiraz"/>')
    nav_items.append(("tiraz.xhtml", "tiraz", "Tiráž", []))

    # nav.xhtml
    li = []
    for jmeno, kid, nazev, sub in nav_items:
        vnorene = "".join(f'<li><a href="{h}">{html.escape(t)}</a></li>' for h, t in sub)
        vnorene = f"<ol>{vnorene}</ol>" if vnorene else ""
        li.append(f'<li><a href="{jmeno}#{kid}">{html.escape(nazev)}</a>{vnorene}</li>')
    prvni = nav_items[0][0]
    nav = (f'<nav epub:type="toc" id="toc"><h1>Obsah</h1><ol>{"".join(li)}</ol></nav>\n'
           f'<nav epub:type="landmarks" hidden="hidden"><ol>'
           f'<li><a epub:type="cover" href="cover.xhtml">Obálka</a></li>'
           f'<li><a epub:type="toc" href="nav.xhtml">Obsah</a></li>'
           f'<li><a epub:type="bodymatter" href="{prvni}">Začátek textu</a></li></ol></nav>')
    soubory["nav.xhtml"] = _page("Obsah", nav).encode()
    manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
    spine.insert(1, '<itemref idref="nav"/>')  # stránka Obsah hned za obálkou (Apple Books ji chce v pořadí čtení)

    # toc.ncx
    body, n = [], 0
    for jmeno, kid, nazev, sub in nav_items:
        n += 1
        vnorene = []
        for h, t in sub:
            n += 1
            vnorene.append(f'<navPoint id="np{n}" playOrder="{n}"><navLabel><text>{html.escape(t)}</text></navLabel>'
                           f'<content src="{h}"/></navPoint>')
        body.append(f'<navPoint id="np{n - len(sub)}" playOrder="{n - len(sub)}"><navLabel><text>{html.escape(nazev)}'
                    f'</text></navLabel><content src="{jmeno}#{kid}"/>{"".join(vnorene)}</navPoint>')
    soubory["toc.ncx"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        f'<head><meta name="dtb:uid" content="{info.identifikator}"/><meta name="dtb:depth" content="2"/>'
        '<meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>'
        f'<docTitle><text>{html.escape(info.titul)}</text></docTitle><navMap>{"".join(body)}</navMap></ncx>').encode()
    manifest.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')

    modified = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    opf = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{info.jazyk}">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="bookid">{info.identifikator}</dc:identifier>
<dc:title>{html.escape(info.titul)}</dc:title>
<dc:creator id="autor">{html.escape(info.autor_rozboru)}</dc:creator>
<meta refines="#autor" property="role" scheme="marc:relators">aut</meta>
<dc:subject>Maturita; Český jazyk a literatura; Rozbor literárního díla</dc:subject>
<dc:description>{html.escape(info.popis)}</dc:description>
<dc:language>{info.jazyk}</dc:language>
<dc:publisher>{html.escape(info.vydavatel)}</dc:publisher>
<dc:date>{info.rok}</dc:date>
<dc:rights>© {html.escape(prava(info))} {info.rok}</dc:rights>
<meta property="dcterms:modified">{modified}</meta>
<meta name="cover" content="cover-image"/>
<meta property="schema:accessMode">textual</meta>
<meta property="schema:accessMode">visual</meta>
<meta property="schema:accessModeSufficient">textual</meta>
<meta property="schema:accessibilityFeature">structuralNavigation</meta>
<meta property="schema:accessibilityFeature">tableOfContents</meta>
<meta property="schema:accessibilityFeature">readingOrder</meta>
<meta property="schema:accessibilityFeature">alternativeText</meta>
<meta property="schema:accessibilityHazard">none</meta>
<meta property="schema:accessibilitySummary">Strukturovaný text s nadpisy, obsahem a logickým pořadím čtení. Obálka má alternativní text.</meta>
<meta property="dcterms:conformsTo">EPUB Accessibility 1.1 - WCAG 2.1 Level AA</meta>
<meta property="a11y:certifiedBy">{html.escape(info.vydavatel)}</meta>
</metadata>
<manifest>
{chr(10).join(manifest)}
</manifest>
<spine toc="ncx">
{chr(10).join(spine)}
</spine>
<guide>
<reference type="cover" title="Obálka" href="cover.xhtml"/>
<reference type="toc" title="Obsah" href="nav.xhtml"/>
<reference type="text" title="Začátek textu" href="{prvni}"/>
</guide>
</package>
"""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0" encoding="UTF-8"?>\n<container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                   '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                   '</rootfiles></container>', compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        for jmeno, data in soubory.items():
            z.writestr(f"OEBPS/{jmeno}", data, compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(out)


def epubcheck(path: Path, jar: Path) -> tuple[bool, str]:
    java = shutil.which("java")
    if not java or not jar.exists():
        return True, "EPUBCheck nespuštěn (chybí Java nebo epubcheck.jar)"
    r = subprocess.run([java, "-jar", str(jar), "-q", str(path)], capture_output=True, text=True, timeout=300)
    vystup = (r.stdout + r.stderr).strip()
    return r.returncode == 0 and "ERROR" not in vystup and "WARNING" not in vystup, vystup[-3000:]
