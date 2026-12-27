from pathlib import Path

import pytest

from pdrozbor import kanon, kontroly, prompty, sestaveni, vydani
from pdrozbor.config import ROOT

MAJ = """## Máj (Mácha)/1

Byl pozdní večer — první máj —
večerní máj — byl lásky čas.
Hrdliččin zval ku lásce hlas,
kde borový zaváněl háj.

O lásce šeptal tichý mech;
květoucí strom lhal lásky žel."""


def test_kanon_je_konzistentni():
    k = kanon.load(ROOT / "kanon")
    assert len(k.dila) > 100
    assert kanon.over(k) == []
    # každý modul je sdílený aspoň jedním dílem a společné moduly jsou ve všech knihách
    assert all(k.sdileni().values())
    assert k.moduly_pro([k.dila["maj"]])[:2] == ["spolecne/uvod", "spolecne/slovnik"]


def test_chranene_dilo():
    k = kanon.load(ROOT / "kanon")
    assert k.chranene(k.dila["spalovac-mrtvol"])
    assert not k.chranene(k.dila["maj"])


def test_citat_se_najde_i_s_jinymi_uvozovkami_a_mezerami():
    t = kontroly.Text(MAJ)
    assert t.obsahuje("Byl pozdní večer – první máj – večerní máj")
    assert t.obsahuje("Hrdliččin zval ku lásce hlas … lhal lásky žel")
    assert not t.obsahuje("Byl pozdní večer – první červen – večerní máj")
    assert t.obsahuje("večerní máj — byl lásky čas. / Hrdliččin zval ku lásce hlas")


def test_ukazka_se_vyrizne_doslova_od_zacatku_verse():
    t = kontroly.Text(MAJ)
    u = t.vyrizni("večer — první máj", "tichý mech;")
    assert u.startswith("Byl pozdní večer — první máj —")
    assert u.endswith("O lásce šeptal tichý mech;")
    assert "\n" in u  # verše zůstanou po řádcích


def test_neovereny_citat():
    t = kontroly.Text(MAJ)
    text = "Mácha píše: „Byl pozdní večer — první máj —“ a také „Bylo krásné jarní ráno u jezera“."
    assert kontroly.overit_citaty(text, t) == ["Bylo krásné jarní ráno u jezera"]


def test_opravy_se_dosadi_jen_jednoznacne():
    casti = {"1": "Mácha zemřel roku 1837 v Litoměřicích.", "2": "opakuje se. opakuje se."}
    v = kontroly.aplikuj_opravy(casti, [
        {"najdi": "roku 1837", "nahrad": "roku 1836", "zavaznost": "zásadní"},
        {"najdi": "opakuje se", "nahrad": "x", "zavaznost": "drobná"},
    ])
    assert casti["1"] == "Mácha zemřel roku 1836 v Litoměřicích."
    assert len(v.pouzito) == 1 and len(v.nenalezeno) == 1


def test_odstran_obal():
    assert kontroly.odstran_obal("Zde je text:\n```markdown\n## A\n\nb\n```").startswith("## A")


def test_osnova_podle_druhu():
    k = kanon.load(ROOT / "kanon")
    assert "## Veršová výstavba" in prompty.osnova_rozboru(k.dila["maj"], True)
    assert "## Ukázka k rozboru" in prompty.osnova_rozboru(k.dila["maj"], True)
    assert "## Veršová výstavba" not in prompty.osnova_rozboru(k.dila["spalovac-mrtvol"])
    assert "## Ukázka k rozboru" not in prompty.osnova_rozboru(k.dila["spalovac-mrtvol"])
    assert "## Lyrický subjekt" in prompty.osnova_rozboru(k.dila["kvety-zla"])
    assert "## Postavy" not in prompty.osnova_rozboru(k.dila["kvety-zla"])
    # ukázka jen tam, kde je text a výňatek dává smysl
    assert prompty.ukazka_vhodna(k.dila["maj"], True)
    assert not prompty.ukazka_vhodna(k.dila["babicka"], True)
    assert not prompty.ukazka_vhodna(k.dila["maj"], False)


def test_ukazka_se_vlozi_pod_nadpis():
    md = "### Ukázka: Večer\n\n#### Zasazení do kontextu díla\n\nText."
    out = sestaveni.vloz_ukazku(md, {"text": "Byl pozdní večer —\nprvní máj", "kde": "1. zpěv"}, True)
    assert '<div class="ukazka">' in out and "<br/>" in out
    html = sestaveni.na_html(out)
    assert "<h4>Zasazení do kontextu díla</h4>" in html


def test_sekce():
    s = sestaveni.sekce("## A\n\na\n\n### a1\n\n## B\n\nb")
    assert [n for n, _ in s] == ["A", "B"]


def test_popis_slibuje_ukazku_jen_kdyz_ji_kniha_ma():
    s_ni = vydani.popis_rozboru("Máj", "Karel Hynek Mácha", {"text": "Byl pozdní večer", "kde": "1. zpěv"})
    assert "zkoušky, ukázka se vzorovým rozborem, otázky zkoušejících a tahák." in s_ni
    for bez in (None, {}, {"text": ""}, {"kde": "1. zpěv"}):
        popis = vydani.popis_rozboru("Romeo, Julie a tma", "Jan Otčenášek", bez)
        assert "ukázk" not in popis
        assert "zkoušky, otázky zkoušejících a tahák." in popis
