"""Regels en instellingen (standaardwaarden uit rules.json, aanpasbaar via instellingen)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources

from .db import Database


def _load_defaults() -> dict:
    text = resources.files("mpreposter").joinpath("rules.json").read_text(encoding="utf-8")
    data = json.loads(text)
    return {k: v["waarde"] for k, v in data.items() if not k.startswith("_")}


DEFAULTS = _load_defaults()


@dataclass
class Settings:
    title_max_chars: int
    max_photos: int
    period_days: int
    max_renewals: int
    warn_days: int

    @classmethod
    def load(cls, db: Database) -> "Settings":
        def get(key: str) -> int:
            return int(db.get_setting(key, str(DEFAULTS[key])))

        return cls(
            title_max_chars=get("titel_max_tekens"),
            max_photos=get("max_fotos"),
            period_days=get("looptijd_dagen"),
            max_renewals=get("max_verlengingen"),
            warn_days=get("waarschuwen_dagen_vooraf"),
        )

    def save(self, db: Database) -> None:
        db.set_setting("titel_max_tekens", str(self.title_max_chars))
        db.set_setting("max_fotos", str(self.max_photos))
        db.set_setting("looptijd_dagen", str(self.period_days))
        db.set_setting("max_verlengingen", str(self.max_renewals))
        db.set_setting("waarschuwen_dagen_vooraf", str(self.warn_days))
