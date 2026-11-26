"""Status, verloopdatum en "aandacht nodig" per advertentie."""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass, field
from datetime import datetime

from .core import Archive
from .models import Ad, Listing, ListingStatus, Photo, utcnow
from .rules import Settings


class AdStatus(str, enum.Enum):
    CONCEPT = "Niet geplaatst"
    ACTIVE = "Actief"
    EXPIRING = "Bijna verlopen"
    EXPIRED = "Verlopen"
    PENDING = "Klaargezet"
    SOLD = "Verkocht"
    ARCHIVED = "Gearchiveerd"


class Action(str, enum.Enum):
    CONFIRM = "Plaatsing bevestigen"
    RELIST = "Opnieuw klaarzetten"
    RENEW = "Verlengen"
    LAST_PERIOD = "Laatste periode"
    VIEW = "Bekijken"
    PREPARE = "Klaarzetten"


@dataclass
class Overview:
    ad: Ad
    photos: list[Photo]
    listings: list[Listing]
    status: AdStatus
    action: Action
    current: Listing | None = None
    pending: Listing | None = None
    days_left: int | None = None
    renewals: int = 0
    max_renewals: int = 3
    times_relisted: int = 0
    missing_photos: int = 0
    attention: list[str] = field(default_factory=list)

    @property
    def needs_attention(self) -> bool:
        return bool(self.attention)

    @property
    def expires_label(self) -> str:
        if self.status in (AdStatus.SOLD, AdStatus.ARCHIVED, AdStatus.CONCEPT, AdStatus.PENDING):
            return "—"
        if self.days_left is None:
            return "onbekend"
        if self.days_left < 0:
            return "verlopen"
        if self.days_left == 0:
            return "vandaag"
        if self.days_left == 1:
            return "morgen"
        return f"over {self.days_left} dagen"

    @property
    def renewals_label(self) -> str:
        if self.current is None:
            return ""
        return f"{self.renewals}/{self.max_renewals}"


def days_left(expires_at: datetime | None, now: datetime) -> int | None:
    if expires_at is None:
        return None
    """Hele dagen tot het verlopen; 0 = verloopt vandaag, -1 = al verlopen."""
    seconds = (expires_at - now).total_seconds()
    if seconds <= 0:
        return -1
    return math.floor(seconds / 86400)


def compute(ad: Ad, photos: list[Photo], listings: list[Listing], missing_photos: int,
            settings: Settings, now: datetime | None = None) -> Overview:
    now = now or utcnow()
    pending = next((l for l in reversed(listings) if l.status == ListingStatus.PENDING), None)
    current = next((l for l in reversed(listings) if l.status == ListingStatus.ACTIVE), None)
    relisted = sum(1 for l in listings if l.origin == "relist" and l.status in (ListingStatus.ACTIVE,
                                                                               ListingStatus.ENDED))
    left = days_left(current.expires_at, now) if current else None

    if ad.sold:
        status, action = AdStatus.SOLD, Action.VIEW
    elif ad.archived:
        status, action = AdStatus.ARCHIVED, Action.VIEW
    elif pending:
        status, action = AdStatus.PENDING, Action.CONFIRM
    elif current:
        if left is not None and left < 0:
            status, action = AdStatus.EXPIRED, Action.RELIST
        elif left is not None and left <= settings.warn_days:
            status = AdStatus.EXPIRING
            action = Action.RENEW if current.renewals < settings.max_renewals else Action.LAST_PERIOD
        else:
            status, action = AdStatus.ACTIVE, Action.VIEW
    elif any(l.status == ListingStatus.ENDED for l in listings):
        status, action = AdStatus.EXPIRED, Action.RELIST
    else:
        status, action = AdStatus.CONCEPT, Action.PREPARE

    attention: list[str] = []
    if not photos:
        attention.append("Geen foto's")
    if missing_photos:
        attention.append(f"{missing_photos} foto('s) ontbreken in het archief")
    if not ad.description.strip():
        attention.append("Omschrijving ontbreekt")
    if len(ad.title) > settings.title_max_chars:
        attention.append(f"Titel langer dan {settings.title_max_chars} tekens")
    if len(photos) > settings.max_photos:
        attention.append(f"Meer dan {settings.max_photos} foto's")
    if current and current.expires_at is None:
        attention.append("Verloopdatum onbekend")

    return Overview(
        ad=ad, photos=photos, listings=listings, status=status, action=action, current=current,
        pending=pending, days_left=left, renewals=current.renewals if current else 0,
        max_renewals=settings.max_renewals, times_relisted=relisted, missing_photos=missing_photos,
        attention=attention,
    )


def overview(archive: Archive, ad: Ad, now: datetime | None = None, settings: Settings | None = None) -> Overview:
    photos = archive.db.get_ad_photos(ad.id)
    missing = sum(1 for p in photos if not archive.photos.exists(p))
    return compute(ad, photos, archive.db.listings_for_ad(ad.id), missing, settings or archive.settings, now)


def all_overviews(archive: Archive, now: datetime | None = None) -> list[Overview]:
    settings = archive.settings
    return [overview(archive, ad, now, settings) for ad in archive.db.list_ads()]
