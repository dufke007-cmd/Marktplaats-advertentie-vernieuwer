"""Het archief als geheel: database, fotoarchief, instellingen en ophalen."""

from __future__ import annotations

from .backup import snapshot
from .db import Database
from .marktplaats.fetcher import Fetcher
from .paths import AppPaths
from .photos import PhotoArchive
from .rules import Settings


class Archive:
    def __init__(self, paths: AppPaths, fetcher: Fetcher | None = None):
        self.paths = paths.ensure()
        existed = self.paths.database.exists()
        self.db = Database(self.paths.database)
        if self.db.needs_migration():
            if existed and self.db.schema_version > 0:
                snapshot(self.db, self.paths, f"voor-database-upgrade-{self.db.schema_version}")
            self.db.migrate()
        self.photos = PhotoArchive(self.db, self.paths)
        self.fetcher = fetcher or Fetcher()

    @property
    def settings(self) -> Settings:
        return Settings.load(self.db)

    def snapshot(self, reason: str) -> None:
        """Momentopname vóór een ingrijpende wijziging (alleen als er al gegevens zijn)."""
        if self.db.conn.execute("SELECT 1 FROM ads LIMIT 1").fetchone():
            snapshot(self.db, self.paths, reason)

    def close(self) -> None:
        self.db.close()
