"""Waar de app zijn gegevens bewaart.

Standaard in ``%LOCALAPPDATA%\\MarktplaatsReposter`` op Windows. Met de
omgevingsvariabele ``MPREPOSTER_HOME`` kan een andere map gekozen worden
(handig voor tests of om de gegevens op een andere schijf te zetten).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def default_root() -> Path:
    override = os.environ.get("MPREPOSTER_HOME")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "MarktplaatsReposter"


@dataclass(frozen=True)
class AppPaths:
    root: Path

    @property
    def database(self) -> Path:
        return self.root / "archief.sqlite3"

    @property
    def photos(self) -> Path:
        return self.root / "fotos"

    @property
    def thumbnails(self) -> Path:
        return self.root / "miniaturen"

    @property
    def prepared(self) -> Path:
        """Map met klaargezette advertenties (genummerde foto's + tekst)."""
        return self.root / "Klaargezet"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    def ensure(self) -> "AppPaths":
        for p in (self.root, self.photos, self.thumbnails, self.prepared, self.backups):
            p.mkdir(parents=True, exist_ok=True)
        return self

    @classmethod
    def default(cls) -> "AppPaths":
        return cls(default_root()).ensure()
