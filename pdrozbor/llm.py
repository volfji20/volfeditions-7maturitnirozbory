"""Volání Gemini (writer a volitelná kontrola) přes Interactions API ve službě Flex, účtování a rozpočet.

Stejný způsob volání jako ../2.5-preklad/pdpreklad/llm.py. Flex stojí polovinu, odpověď může trvat minuty.
Každá odpověď se hned uloží, takže přerušený běh naváže a nic se neplatí dvakrát.
"""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

from pdrozbor.config import Config, SetupError
from pdrozbor.store import read_json, write_json

FLEX_TIMEOUT_MS = 900_000
ZNAKU_NA_TOKEN = 3.5
ODHAD_MYSLENI = 3000


class StopRun(Exception):
    """Pokračovat nemá smysl (rozpočet, kvóta, klíč). Hotová práce zůstává na disku."""


class BudgetExceeded(StopRun):
    pass


@dataclass
class Pozadavek:
    klic: str
    role: str            # writer | kontrola
    system: str
    zprava: str
    schema: dict
    odhad_vystupu: int = 8000

    def odhad_vstupu(self) -> int:
        return int((len(self.system) + len(self.zprava)) / ZNAKU_NA_TOKEN)


@dataclass
class Odpoved:
    data: dict
    usage: dict = field(default_factory=dict)
    usd: float = 0.0


def _ceny(entry: dict, den: date) -> dict:
    zmena = entry.get("zmena")
    return zmena if zmena and den >= date.fromisoformat(zmena["od"]) else entry


class Ledger:
    """Útrata do data/naklady.json. Limit platí pro aktuální běh, součet přežije restart."""

    def __init__(self, path: Path, cfg: Config, limit_usd: float | None):
        self.path = path
        self.cfg = cfg
        self.limit_usd = limit_usd
        self.run_usd = 0.0
        self._lock = threading.Lock()
        self.data = read_json(path, {"celkem_usd": 0.0, "kroky": {}})

    def _cena(self, model: str) -> dict:
        return _ceny(self.cfg.raw["ceny"][model], date.today())

    def sleva(self) -> float:
        return self.cfg.beh["sleva_flex"] if self.cfg.beh.get("sluzba") == "flex" else 1.0

    def odhad(self, pozadavky: list[Pozadavek]) -> float:
        usd = 0.0
        for p in pozadavky:
            c = self._cena(self.cfg.modely[p.role]["model"])
            usd += (p.odhad_vstupu() * c["vstup"] + (p.odhad_vystupu + ODHAD_MYSLENI) * c["vystup"]) / 1e6
        return usd * self.sleva()

    def check(self, dalsi: float = 0.0) -> None:
        if self.limit_usd is not None and self.run_usd + dalsi > self.limit_usd:
            raise BudgetExceeded(
                f"Limit {self.limit_usd:.2f} USD: utraceno {self.run_usd:.2f}, další krok by stál asi {dalsi:.2f} USD.")

    def zapis(self, klic: str, model: str, usage: dict) -> float:
        c = self._cena(model)
        usd = (usage["vstup"] * c["vstup"] + (usage["vystup"] + usage["mysleni"]) * c["vystup"]) * self.sleva() / 1e6
        with self._lock:
            self.run_usd += usd
            self.data["celkem_usd"] += usd
            krok = self.data["kroky"].setdefault(klic.split("/")[0], {"usd": 0.0, "pozadavku": 0})
            krok["usd"] += usd
            krok["pozadavku"] += 1
            write_json(self.path, self.data)
        return usd


def _attr(obj, name: str) -> int:
    return getattr(obj, name, 0) or 0


class Gemini:
    def __init__(self, cfg: Config, ledger: Ledger, client=None, sleep=time.sleep):
        self.cfg = cfg
        self.ledger = ledger
        self.sleep = sleep
        if client is None:
            if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
                raise SetupError("Chybí GOOGLE_API_KEY (.env). Bez klíče jde systém vyzkoušet s volbou --offline.")
            from google import genai
            from google.genai import types
            client = genai.Client(http_options=types.HttpOptions(timeout=FLEX_TIMEOUT_MS))
        self.client = client

    def _jedno(self, p: Pozadavek) -> Odpoved:
        role = self.cfg.modely[p.role]
        generation = {"temperature": role["temperature"], "max_output_tokens": role["max_output_tokens"]}
        if role.get("thinking"):
            generation["thinking_level"] = role["thinking"]
        sluzba = self.cfg.beh.get("sluzba")
        tier = {"service_tier": sluzba} if sluzba else {}
        posledni = None
        for pokus in range(self.cfg.beh["pokusu_o_volani"]):
            try:
                interaction = self.client.interactions.create(
                    model=role["model"], input=p.zprava, system_instruction=p.system,
                    response_format={"type": "text", "mime_type": "application/json", "schema": p.schema},
                    generation_config=generation, store=False, **tier)
            except Exception as error:  # síť, přetížení, kvóta: zkusí se znovu s pauzou
                kod = getattr(error, "status_code", None) or getattr(error, "code", 0) or 0
                if kod in (400, 401, 403, 404):
                    raise StopRun(f"Gemini odmítlo požadavek: {str(error)[:300]}") from error
                posledni = error
                self.sleep(min(2 ** pokus * 10, 300))
                continue
            u = getattr(interaction, "usage", None)
            usage = {"vstup": _attr(u, "total_input_tokens"), "vystup": _attr(u, "total_output_tokens"),
                     "mysleni": _attr(u, "total_thought_tokens")}
            usd = self.ledger.zapis(p.klic, role["model"], usage)
            stav = str(getattr(interaction, "status", "completed")).lower()
            if "incomplete" in stav or "failed" in stav:
                raise RuntimeError(f"odpověď {stav}: {str(getattr(interaction, 'errors', ''))[:200]}")
            return Odpoved(json.loads(interaction.output_text), usage, usd)
        raise RuntimeError(f"Gemini neodpovídá: {str(posledni)[:300]}")

    def spust(self, pozadavky: list[Pozadavek], ulozit: Callable[[str, Odpoved | Exception], None],
              log=print) -> None:
        if not pozadavky:
            return
        self.ledger.check(self.ledger.odhad(pozadavky))
        with ThreadPoolExecutor(self.cfg.beh["soubezne"]) as pool:
            futures = {pool.submit(self._jedno, p): p for p in pozadavky}
            for fut in as_completed(futures):
                p = futures[fut]
                try:
                    odp = fut.result()
                except StopRun:
                    raise
                except Exception as error:  # jedno volání selhalo, ostatní pokračují
                    ulozit(p.klic, error)
                    continue
                ulozit(p.klic, odp)
                log(f"  ✓ {p.klic}  {odp.usd:.3f} USD")
