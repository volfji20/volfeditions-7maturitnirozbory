"""Načtení config.toml. Cesty jsou relativní ke složce projektu."""
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SetupError(Exception):
    """Chybí nastavení, klíč nebo soubor. Běh nemá smysl spouštět."""


@dataclass
class Config:
    raw: dict
    root: Path

    def cesta(self, klic: str) -> Path:
        return (self.root / self.raw["cesty"][klic]).resolve()

    @property
    def modely(self) -> dict:
        return self.raw["modely"]

    @property
    def beh(self) -> dict:
        return self.raw["beh"]

    @property
    def delky(self) -> dict:
        return self.raw["delky"]

    @property
    def data(self) -> Path:
        return self.cesta("data")

    @property
    def vystup(self) -> Path:
        return self.cesta("vystup")


def load(path: Path | None = None) -> Config:
    path = path or ROOT / "config.toml"
    with open(path, "rb") as f:
        return Config(tomllib.load(f), path.parent.resolve())
