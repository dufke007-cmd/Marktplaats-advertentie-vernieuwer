"""Gegevensmodellen van het archief."""

from __future__ import annotations

import enum
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def to_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def from_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


PRICE_TYPES: dict[str, str] = {
    "FIXED": "Vraagprijs",
    "MIN_BID": "Bieden vanaf",
    "FAST_BID": "Bieden",
    "BID_FROM": "Bieden vanaf",
    "SEE_DESCRIPTION": "Zie omschrijving",
    "ON_REQUEST": "Op aanvraag",
    "NOTK": "N.o.t.k.",
    "EXCHANGE": "Ruilen",
    "FREE": "Gratis",
    "RESERVED": "Gereserveerd",
}


def price_label(price_cents: int | None, price_type: str) -> str:
    label = PRICE_TYPES.get(price_type, price_type or "")
    if price_cents is None or price_type in {"FREE", "EXCHANGE", "SEE_DESCRIPTION", "ON_REQUEST", "NOTK"}:
        return label
    euros = f"€ {price_cents / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if price_type == "FIXED":
        return euros
    return f"{label} {euros}"


@dataclass
class Ad:
    """De 'stamkaart' van een advertentie: alles wat je opnieuw wilt gebruiken."""

    title: str
    description: str = ""
    price_cents: int | None = None
    price_type: str = "FIXED"
    category_id: int | None = None
    category_name: str = ""
    parent_category_id: int | None = None
    parent_category_name: str = ""
    attributes: list[tuple[str, str]] = field(default_factory=list)
    delivery: str = ""
    notes: str = ""
    sold: bool = False
    archived: bool = False
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def category_path(self) -> str:
        parts = [p for p in (self.parent_category_name, self.category_name) if p]
        return " > ".join(parts)

    def content_snapshot(self) -> dict:
        """De inhoud die bij een revisie wordt vastgelegd."""
        data = asdict(self)
        for key in ("id", "created_at", "updated_at"):
            data.pop(key, None)
        data["attributes"] = [list(a) for a in self.attributes]
        return data

    def attributes_json(self) -> str:
        return json.dumps([list(a) for a in self.attributes], ensure_ascii=False)


@dataclass
class Photo:
    sha256: str
    ext: str
    width: int
    height: int
    size_bytes: int
    dhash: str = ""
    source: str = "lokaal"  # 'marktplaats' of 'lokaal'
    source_url: str = ""
    id: int | None = None
    created_at: datetime | None = None


class ListingStatus(str, enum.Enum):
    PENDING = "pending"      # klaargezet, wacht op bevestiging met nieuwe link
    ACTIVE = "active"        # geplaatst op Marktplaats
    ENDED = "ended"          # vervangen, verlopen, verwijderd of verkocht
    CANCELLED = "cancelled"  # klaarzetten geannuleerd


@dataclass
class Listing:
    """Eén plaatsing van een advertentie op Marktplaats."""

    ad_id: int
    status: ListingStatus
    mp_item_id: str | None = None
    url: str = ""
    placed_at: datetime | None = None
    expires_at: datetime | None = None
    renewals: int = 0
    origin: str = "import"  # 'import' of 'relist'
    replaces_listing_id: int | None = None
    ended_at: datetime | None = None
    end_reason: str = ""
    id: int | None = None
    created_at: datetime | None = None


@dataclass
class Event:
    type: str
    message: str
    ad_id: int | None = None
    listing_id: int | None = None
    details: dict = field(default_factory=dict)
    id: int | None = None
    created_at: datetime | None = None
