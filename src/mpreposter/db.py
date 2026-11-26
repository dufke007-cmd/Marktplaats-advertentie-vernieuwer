"""SQLite-opslag van het archief, met eenvoudige schema-migraties."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .models import Ad, Event, Listing, ListingStatus, Photo, from_iso, to_iso, utcnow

MIGRATIONS: list[str] = [
    # 1: basis-schema
    """
    CREATE TABLE ads (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        price_cents INTEGER,
        price_type TEXT NOT NULL DEFAULT 'FIXED',
        category_id INTEGER,
        category_name TEXT NOT NULL DEFAULT '',
        parent_category_id INTEGER,
        parent_category_name TEXT NOT NULL DEFAULT '',
        attributes_json TEXT NOT NULL DEFAULT '[]',
        delivery TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        sold INTEGER NOT NULL DEFAULT 0,
        archived INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE ad_revisions (
        id INTEGER PRIMARY KEY,
        ad_id INTEGER NOT NULL REFERENCES ads(id),
        created_at TEXT NOT NULL,
        reason TEXT NOT NULL,
        snapshot_json TEXT NOT NULL
    );
    CREATE TABLE photos (
        id INTEGER PRIMARY KEY,
        sha256 TEXT NOT NULL UNIQUE,
        ext TEXT NOT NULL,
        width INTEGER NOT NULL,
        height INTEGER NOT NULL,
        size_bytes INTEGER NOT NULL,
        dhash TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT 'lokaal',
        source_url TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE ad_photos (
        ad_id INTEGER NOT NULL REFERENCES ads(id),
        photo_id INTEGER NOT NULL REFERENCES photos(id),
        position INTEGER NOT NULL,
        PRIMARY KEY (ad_id, photo_id)
    );
    CREATE TABLE listings (
        id INTEGER PRIMARY KEY,
        ad_id INTEGER NOT NULL REFERENCES ads(id),
        status TEXT NOT NULL,
        mp_item_id TEXT UNIQUE,
        url TEXT NOT NULL DEFAULT '',
        placed_at TEXT,
        expires_at TEXT,
        renewals INTEGER NOT NULL DEFAULT 0,
        origin TEXT NOT NULL DEFAULT 'import',
        replaces_listing_id INTEGER REFERENCES listings(id),
        ended_at TEXT,
        end_reason TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE INDEX listings_ad ON listings(ad_id);
    CREATE TABLE events (
        id INTEGER PRIMARY KEY,
        ad_id INTEGER REFERENCES ads(id),
        listing_id INTEGER REFERENCES listings(id),
        created_at TEXT NOT NULL,
        type TEXT NOT NULL,
        message TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}'
    );
    CREATE INDEX events_ad ON events(ad_id);
    CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """,
]


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path) if str(path) != ":memory:" else path
        # isolation_level=None: autocommit; transacties beheren we zelf via transaction().
        self.conn = sqlite3.connect(str(path), isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._tx_depth = 0

    # ------------------------------------------------------------------ schema
    @property
    def schema_version(self) -> int:
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def needs_migration(self) -> bool:
        return self.schema_version < len(MIGRATIONS)

    def migrate(self) -> None:
        version = self.schema_version
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            # Eén migratie = één transactie: lukt hij niet, dan blijft de database ongewijzigd.
            self.conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Alles-of-niets: bij een fout wordt niets opgeslagen."""
        if self._tx_depth == 0:
            self.conn.execute("BEGIN")
        self._tx_depth += 1
        try:
            yield
        except BaseException:
            self._tx_depth -= 1
            if self._tx_depth == 0:
                self.conn.execute("ROLLBACK")
            raise
        else:
            self._tx_depth -= 1
            if self._tx_depth == 0:
                self.conn.execute("COMMIT")

    def _commit(self) -> None:
        """Autocommit-modus: losse opdrachten worden direct opgeslagen."""

    # --------------------------------------------------------------------- ads
    @staticmethod
    def _row_to_ad(row: sqlite3.Row) -> Ad:
        return Ad(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            price_cents=row["price_cents"],
            price_type=row["price_type"],
            category_id=row["category_id"],
            category_name=row["category_name"],
            parent_category_id=row["parent_category_id"],
            parent_category_name=row["parent_category_name"],
            attributes=[tuple(a) for a in json.loads(row["attributes_json"])],
            delivery=row["delivery"],
            notes=row["notes"],
            sold=bool(row["sold"]),
            archived=bool(row["archived"]),
            created_at=from_iso(row["created_at"]),
            updated_at=from_iso(row["updated_at"]),
        )

    def add_ad(self, ad: Ad, reason: str = "aangemaakt") -> Ad:
        now = to_iso(utcnow())
        cur = self.conn.execute(
            """INSERT INTO ads (title, description, price_cents, price_type, category_id, category_name,
                   parent_category_id, parent_category_name, attributes_json, delivery, notes, sold, archived,
                   created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ad.title, ad.description, ad.price_cents, ad.price_type, ad.category_id, ad.category_name,
             ad.parent_category_id, ad.parent_category_name, ad.attributes_json(), ad.delivery, ad.notes,
             int(ad.sold), int(ad.archived), now, now),
        )
        ad.id = cur.lastrowid
        self._add_revision(ad, reason)
        self._commit()
        return self.get_ad(ad.id)

    def update_ad(self, ad: Ad, reason: str = "gewijzigd") -> bool:
        """Slaat wijzigingen op. Geeft False terug als er niets veranderd is."""
        old = self.get_ad(ad.id)
        if old.content_snapshot() == ad.content_snapshot():
            return False
        self.conn.execute(
            """UPDATE ads SET title=?, description=?, price_cents=?, price_type=?, category_id=?, category_name=?,
                   parent_category_id=?, parent_category_name=?, attributes_json=?, delivery=?, notes=?, sold=?,
                   archived=?, updated_at=? WHERE id=?""",
            (ad.title, ad.description, ad.price_cents, ad.price_type, ad.category_id, ad.category_name,
             ad.parent_category_id, ad.parent_category_name, ad.attributes_json(), ad.delivery, ad.notes,
             int(ad.sold), int(ad.archived), to_iso(utcnow()), ad.id),
        )
        self._add_revision(ad, reason)
        self._commit()
        return True

    def _add_revision(self, ad: Ad, reason: str) -> None:
        self.conn.execute(
            "INSERT INTO ad_revisions (ad_id, created_at, reason, snapshot_json) VALUES (?,?,?,?)",
            (ad.id, to_iso(utcnow()), reason, json.dumps(ad.content_snapshot(), ensure_ascii=False)),
        )

    def revisions(self, ad_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM ad_revisions WHERE ad_id=? ORDER BY id", (ad_id,)
        ).fetchall()
        return [
            {"id": r["id"], "created_at": from_iso(r["created_at"]), "reason": r["reason"],
             "snapshot": json.loads(r["snapshot_json"])}
            for r in rows
        ]

    def get_ad(self, ad_id: int) -> Ad:
        row = self.conn.execute("SELECT * FROM ads WHERE id=?", (ad_id,)).fetchone()
        if row is None:
            raise KeyError(f"Advertentie {ad_id} bestaat niet")
        return self._row_to_ad(row)

    def list_ads(self) -> list[Ad]:
        rows = self.conn.execute("SELECT * FROM ads ORDER BY id").fetchall()
        return [self._row_to_ad(r) for r in rows]

    def find_ads_by_title(self, title: str) -> list[Ad]:
        rows = self.conn.execute(
            "SELECT * FROM ads WHERE lower(trim(title)) = lower(trim(?))", (title,)
        ).fetchall()
        return [self._row_to_ad(r) for r in rows]

    # ------------------------------------------------------------------ photos
    @staticmethod
    def _row_to_photo(row: sqlite3.Row) -> Photo:
        return Photo(
            id=row["id"], sha256=row["sha256"], ext=row["ext"], width=row["width"], height=row["height"],
            size_bytes=row["size_bytes"], dhash=row["dhash"], source=row["source"],
            source_url=row["source_url"], created_at=from_iso(row["created_at"]),
        )

    def add_photo(self, photo: Photo) -> Photo:
        existing = self.get_photo_by_sha(photo.sha256)
        if existing:
            return existing
        cur = self.conn.execute(
            """INSERT INTO photos (sha256, ext, width, height, size_bytes, dhash, source, source_url, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (photo.sha256, photo.ext, photo.width, photo.height, photo.size_bytes, photo.dhash,
             photo.source, photo.source_url, to_iso(utcnow())),
        )
        self._commit()
        return self.get_photo(cur.lastrowid)

    def get_photo(self, photo_id: int) -> Photo:
        row = self.conn.execute("SELECT * FROM photos WHERE id=?", (photo_id,)).fetchone()
        if row is None:
            raise KeyError(f"Foto {photo_id} bestaat niet")
        return self._row_to_photo(row)

    def get_photo_by_sha(self, sha256: str) -> Photo | None:
        row = self.conn.execute("SELECT * FROM photos WHERE sha256=?", (sha256,)).fetchone()
        return self._row_to_photo(row) if row else None

    def all_photos(self) -> list[Photo]:
        return [self._row_to_photo(r) for r in self.conn.execute("SELECT * FROM photos ORDER BY id")]

    def set_ad_photos(self, ad_id: int, photo_ids: list[int]) -> None:
        """Legt de foto's van een advertentie vast, in deze volgorde."""
        seen: set[int] = set()
        ordered = [p for p in photo_ids if not (p in seen or seen.add(p))]
        with self.transaction():
            self.conn.execute("DELETE FROM ad_photos WHERE ad_id=?", (ad_id,))
            self.conn.executemany(
                "INSERT INTO ad_photos (ad_id, photo_id, position) VALUES (?,?,?)",
                [(ad_id, pid, pos) for pos, pid in enumerate(ordered)],
            )

    def get_ad_photos(self, ad_id: int) -> list[Photo]:
        rows = self.conn.execute(
            """SELECT p.* FROM photos p JOIN ad_photos ap ON ap.photo_id = p.id
               WHERE ap.ad_id=? ORDER BY ap.position""",
            (ad_id,),
        ).fetchall()
        return [self._row_to_photo(r) for r in rows]

    def ads_using_photo(self, photo_id: int) -> list[int]:
        return [r[0] for r in self.conn.execute("SELECT ad_id FROM ad_photos WHERE photo_id=?", (photo_id,))]

    # ---------------------------------------------------------------- listings
    @staticmethod
    def _row_to_listing(row: sqlite3.Row) -> Listing:
        return Listing(
            id=row["id"], ad_id=row["ad_id"], status=ListingStatus(row["status"]),
            mp_item_id=row["mp_item_id"], url=row["url"], placed_at=from_iso(row["placed_at"]),
            expires_at=from_iso(row["expires_at"]), renewals=row["renewals"], origin=row["origin"],
            replaces_listing_id=row["replaces_listing_id"], ended_at=from_iso(row["ended_at"]),
            end_reason=row["end_reason"], created_at=from_iso(row["created_at"]),
        )

    def add_listing(self, listing: Listing) -> Listing:
        cur = self.conn.execute(
            """INSERT INTO listings (ad_id, status, mp_item_id, url, placed_at, expires_at, renewals, origin,
                   replaces_listing_id, ended_at, end_reason, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (listing.ad_id, listing.status.value, listing.mp_item_id, listing.url, to_iso(listing.placed_at),
             to_iso(listing.expires_at), listing.renewals, listing.origin, listing.replaces_listing_id,
             to_iso(listing.ended_at), listing.end_reason, to_iso(utcnow())),
        )
        self._commit()
        return self.get_listing(cur.lastrowid)

    def update_listing(self, listing: Listing) -> None:
        self.conn.execute(
            """UPDATE listings SET status=?, mp_item_id=?, url=?, placed_at=?, expires_at=?, renewals=?, origin=?,
                   replaces_listing_id=?, ended_at=?, end_reason=? WHERE id=?""",
            (listing.status.value, listing.mp_item_id, listing.url, to_iso(listing.placed_at),
             to_iso(listing.expires_at), listing.renewals, listing.origin, listing.replaces_listing_id,
             to_iso(listing.ended_at), listing.end_reason, listing.id),
        )
        self._commit()

    def get_listing(self, listing_id: int) -> Listing:
        row = self.conn.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
        if row is None:
            raise KeyError(f"Plaatsing {listing_id} bestaat niet")
        return self._row_to_listing(row)

    def listings_for_ad(self, ad_id: int) -> list[Listing]:
        rows = self.conn.execute("SELECT * FROM listings WHERE ad_id=? ORDER BY id", (ad_id,)).fetchall()
        return [self._row_to_listing(r) for r in rows]

    def all_listings(self) -> list[Listing]:
        return [self._row_to_listing(r) for r in self.conn.execute("SELECT * FROM listings ORDER BY id")]

    def find_listing_by_item(self, mp_item_id: str) -> Listing | None:
        row = self.conn.execute("SELECT * FROM listings WHERE mp_item_id=?", (mp_item_id,)).fetchone()
        return self._row_to_listing(row) if row else None

    # ------------------------------------------------------------------ events
    def log(self, type: str, message: str, ad_id: int | None = None, listing_id: int | None = None,
            **details) -> None:
        self.conn.execute(
            "INSERT INTO events (ad_id, listing_id, created_at, type, message, details_json) VALUES (?,?,?,?,?,?)",
            (ad_id, listing_id, to_iso(utcnow()), type, message, json.dumps(details, ensure_ascii=False)),
        )
        self._commit()

    def events_for_ad(self, ad_id: int) -> list[Event]:
        rows = self.conn.execute("SELECT * FROM events WHERE ad_id=? ORDER BY id", (ad_id,)).fetchall()
        return [
            Event(id=r["id"], ad_id=r["ad_id"], listing_id=r["listing_id"], created_at=from_iso(r["created_at"]),
                  type=r["type"], message=r["message"], details=json.loads(r["details_json"]))
            for r in rows
        ]

    # ---------------------------------------------------------------- settings
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self._commit()
