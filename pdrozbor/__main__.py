"""Příkazová řádka: python -m pdrozbor [volby]. Viz README.md."""
import argparse
import os
import sys
from pathlib import Path

from pdrozbor import config, generovani, kanon as kanon_mod, vydani
from pdrozbor.config import SetupError
from pdrozbor.llm import Gemini, Ledger, StopRun


def _nacti_env(path: Path) -> None:
    if not path.exists():
        return
    for radek in path.read_text(encoding="utf-8").splitlines():
        radek = radek.strip()
        if "=" in radek and not radek.startswith("#"):
            k, v = radek.removeprefix("export ").split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pdrozbor", description="Generátor maturitních rozborů Volf Editions")
    ap.add_argument("--dilo", action="append", default=[], help="id díla z kanon/dila.toml (lze opakovat)")
    ap.add_argument("--vse", action="store_true", help="všechna díla z kánonu")
    ap.add_argument("--max-usd", type=float, help="limit útraty pro tento běh (povinný pro běh s Gemini)")
    ap.add_argument("--kontrola", action="store_true", help="po napsání i redakční kontrola Gemini (levná)")
    ap.add_argument("--offline", action="store_true", help="bez API a zdarma, zástupný text do data-offline/")
    ap.add_argument("--odhad", action="store_true", help="jen spočítá cenu chybějící práce")
    ap.add_argument("--jen-vydani", action="store_true", help="bez modelu: kontroly, obálky, EPUB a přehled")
    ap.add_argument("--stahnout", action="store_true", help="jen stáhne texty děl a podklady (bez modelu)")
    ap.add_argument("--kanon", action="store_true", help="přehled kánonu a sdílených modulů")
    args = ap.parse_args(argv)

    root = Path(__file__).resolve().parent.parent
    _nacti_env(root / ".env")
    _nacti_env(root.parent / "2.5-preklad" / ".env")
    cfg = config.load()
    if args.offline:
        cfg.raw["cesty"]["data"] = "data-offline"
        cfg.raw["cesty"]["vystup"] = "vystup-offline"
        # Stažené texty a podklady jsou zdarma, offline běh je sdílí s ostrými daty.
        for sdilene in ("zdroje", "podklady"):
            (root / "data" / sdilene).mkdir(parents=True, exist_ok=True)
            odkaz = cfg.data / sdilene
            if not odkaz.exists():
                odkaz.parent.mkdir(parents=True, exist_ok=True)
                odkaz.symlink_to(root / "data" / sdilene, target_is_directory=True)
    k = kanon_mod.load(cfg.cesta("kanon"))

    if args.kanon:
        sdileni = k.sdileni()
        print(f"{len(k.dila)} děl; sdílené moduly:")
        for typ in kanon_mod.TYPY_MODULU:
            klice = [x for x in sdileni if x.startswith(typ + "/")]
            print(f"  {typ:8} {len(klice):3} modulů pro {sum(len(sdileni[x]) for x in klice)} použití")
        return 0

    if args.vse:
        dila = list(k.dila.values())
    elif args.dilo:
        nezname = [d for d in args.dilo if d not in k.dila]
        if nezname:
            print("Neznámá díla: " + ", ".join(nezname), file=sys.stderr)
            return 2
        dila = [k.dila[d] for d in args.dilo]
    else:
        ap.error("vyberte --dilo ID nebo --vse")

    env = generovani.Prostredi(cfg, k)
    ledger = Ledger(cfg.data / "naklady.json", cfg, args.max_usd)

    if args.stahnout:
        for d in dila:
            generovani.text_dila(env, d)
            generovani.podklady_dila(env, d)
        for klic in k.moduly_pro(dila):
            generovani.podklady_modulu(env, klic)
        return 0

    if args.odhad:
        ukoly = generovani.naplanuj(env, dila, k.moduly_pro(dila), args.kontrola)
        hotovych = sum(1 for d in dila if generovani.hotove_dilo(env, d))
        print(f"Hotových rozborů {hotovych}/{len(dila)}, chybí {len(ukoly)} požadavků na writera; "
              f"odhad {ledger.odhad(ukoly):.2f} USD (Flex).")
        return 0

    if not args.jen_vydani:
        if args.offline:
            from pdrozbor.offline import OfflineWriter
            writer = OfflineWriter(ledger)
        else:
            if args.max_usd is None:
                ap.error("běh s Gemini potřebuje --max-usd (nebo zkuste --offline)")
            writer = Gemini(cfg, ledger)
        try:
            generovani.spust(env, writer, dila, args.kontrola)
        except StopRun as error:
            print(f"Běh zastaven: {error}", file=sys.stderr)
        print(f"Utraceno v tomto běhu: {ledger.run_usd:.2f} USD (celkem {ledger.data['celkem_usd']:.2f} USD)")

    vydane = {}
    for d in dila:
        if generovani.hotove_dilo(env, d):
            generovani.dokonci_dilo(env, d)
            vydane[d.id] = vydani.vydej(env, d)
    vydani.prehled(env, dila, vydane, cfg.vystup / "vysledek-rozboru.xlsx")
    print(f"Vydáno {len(vydane)} e-knih do {cfg.vystup / 'epub'}; přehled ve vysledek-rozboru.xlsx")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (SetupError, kanon_mod.KanonError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
