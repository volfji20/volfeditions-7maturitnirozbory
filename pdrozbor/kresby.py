"""Vstupy pro jednu společnou kresbu edice (otevřený sešit, zvýrazňovač, hrnek kávy) v ../3-obalka, styl `linka`.

Všechny obálky používají stejnou kresbu z data/kresby/spolecna-kresba/. Kreslí se jen jednou (asi 0,04 USD):

    .venv/bin/python -m pdrozbor.kresby            # zapíše data/kresby-vstup-spolecna/{dila.json,motivy.jsonl,obalky.jsonl}
    cd ../3-obalka && .venv/bin/python -m pdobalka.dila \\
        ../7-maturitni-rozbory/data/kresby-vstup-spolecna/dila.json \\
        ../7-maturitni-rozbory/data/kresby-vstup-spolecna/motivy.jsonl \\
        ../7-maturitni-rozbory/data/kresby-vstup-spolecna/obalky.jsonl \\
        --styl linka --kreslir gemini --jen-kresby --bez-kontroly --po-jednom --out ../7-maturitni-rozbory/data/kresby

Sazbu obálky dělá pdrozbor.obalka (zdarma, při --jen-vydani).
"""
import json

from pdrozbor import config
from pdrozbor.obalka import KRESBA

MOTIV = ("an open notebook lying flat seen from slightly above, a highlighter pen resting across its pages, "
         "and a simple cup of coffee standing beside it")


def main() -> None:
    cfg = config.load()
    out = cfg.data / "kresby-vstup-spolecna"
    out.mkdir(parents=True, exist_ok=True)
    dila = [{"id": KRESBA, "autor": "Volf Editions", "puvodni_nazev": "Maturitní rozbor", "zanr": "ostatní",
             "popis": "", "poradi": 1,
             "vydani": [{"jazyk": "cs", "kniha": KRESBA, "nazev": "Maturitní rozbor", "autori": ["Volf Editions"]}]}]
    motiv = {"id": KRESBA, "motif": MOTIV, "source_level": 1, "genre": "ostatní",
             "reason": "jednotná kresba edice Maturitní rozbor"}
    obalka = {"id": KRESBA, "rezim": "kresba", "rozvrzeni": "B", "paleta": "ostatní", "tmave": False,
              "ilustrace": "", "duvod": ""}
    (out / "dila.json").write_text(json.dumps(dila, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "motivy.jsonl").write_text(json.dumps(motiv, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "obalky.jsonl").write_text(json.dumps(obalka, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"vstupy společné kresby → {out}")


if __name__ == "__main__":
    main()
