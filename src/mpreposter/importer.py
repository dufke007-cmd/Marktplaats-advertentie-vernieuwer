"""Advertenties in het archief zetten: via geplakte links of een opgeslagen pagina."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from .core import Archive
from .marktplaats.fetcher import FetchError
from .marktplaats.links import ad_url, extract_item_ids
from .marktplaats.parser import ParsedListing, ParseError, parse_listing_page
from .models import Ad, Listing, ListingStatus, utcnow
from .photos import PhotoError


@dataclass
class ImportOutcome:
    source: str
    ok: bool
    ad_id: int | None = None
    title: str = ""
    created: bool = False
    updated: bool = False
    photos_saved: int = 0
    photos_failed: int = 0
    messages: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if not self.ok:
            return f"✗ {self.source}: " + " ".join(self.messages)
        if self.created:
            what = "toegevoegd"
        elif self.updated:
            what = "bijgewerkt"
        else:
            what = "stond al in het archief (ongewijzigd)"
        text = f"✓ {self.title} — {what}, {self.photos_saved} foto's"
        if self.photos_failed:
            text += f", {self.photos_failed} foto's mislukt"
        if self.messages:
            text += " — " + " ".join(self.messages)
        return text


ProgressCallback = Callable[[int, int, str], None]


def estimate_expiry(placed_at: datetime, period_days: int, now: datetime) -> tuple[datetime, int]:
    """Een advertentie die nu online staat, verloopt in de toekomst.

    Is ``placed_at + looptijd`` al voorbij, dan is hij kennelijk verlengd. We schatten
    dan het aantal verlengingen en de eerstvolgende verloopdatum.
    """
    period = timedelta(days=period_days)
    expires = placed_at + period
    renewals = 0
    while expires <= now:
        expires += period
        renewals += 1
    return expires, renewals


class Importer:
    def __init__(self, archive: Archive):
        self.archive = archive

    # ------------------------------------------------------------ links
    def import_text(self, text: str, progress: ProgressCallback | None = None,
                    should_stop: Callable[[], bool] | None = None) -> list[ImportOutcome]:
        item_ids = extract_item_ids(text)
        if not item_ids:
            return [ImportOutcome(source="geplakte tekst", ok=False,
                                  messages=["Geen Marktplaats-links of advertentienummers gevonden."])]
        self.archive.snapshot("voor-import")
        outcomes = []
        for index, item_id in enumerate(item_ids):
            if should_stop and should_stop():
                break
            if progress:
                progress(index, len(item_ids), f"Advertentie {item_id} ophalen…")
            outcomes.append(self.import_item(item_id))
        if progress:
            progress(len(item_ids), len(item_ids), "Klaar")
        return outcomes

    def import_item(self, item_id: str) -> ImportOutcome:
        try:
            page = self.archive.fetcher.get_page(ad_url(item_id))
            parsed = parse_listing_page(page.text)
        except (FetchError, ParseError) as exc:
            return ImportOutcome(source=item_id, ok=False, messages=[str(exc)])
        if parsed.item_id != item_id.lower():
            return ImportOutcome(source=item_id, ok=False,
                                 messages=[f"Marktplaats toonde een andere advertentie ({parsed.item_id})."])
        images = []
        for image in parsed.images:
            try:
                images.append(self.archive.fetcher.get_image(image.url))
            except FetchError:
                images.append(None)
        return self._store(parsed, images, source=item_id)

    # --------------------------------------------------- opgeslagen pagina
    def import_saved_page(self, html_path: Path | str) -> ImportOutcome:
        """Importeert een pagina die in de browser is opgeslagen (Ctrl+S, 'Webpagina, volledig').

        Foto's worden eerst gezocht in de map met bestanden naast de pagina; lukt dat
        niet, dan worden ze opgehaald.
        """
        html_path = Path(html_path)
        try:
            parsed = parse_listing_page(html_path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ParseError) as exc:
            return ImportOutcome(source=html_path.name, ok=False, messages=[str(exc)])
        files_dir = self._saved_files_dir(html_path)
        images: list[bytes | None] = []
        for image in parsed.images:
            data = self._find_saved_image(files_dir, image.url) if files_dir else None
            if data is None:
                try:
                    data = self.archive.fetcher.get_image(image.url)
                except FetchError:
                    data = None
            images.append(data)
        return self._store(parsed, images, source=html_path.name)

    @staticmethod
    def _saved_files_dir(html_path: Path) -> Path | None:
        for candidate in (html_path.with_name(html_path.stem + "_files"),
                          html_path.with_name(html_path.stem + "_bestanden")):
            if candidate.is_dir():
                return candidate
        return None

    @staticmethod
    def _find_saved_image(files_dir: Path, url: str) -> bytes | None:
        match = re.search(r"/images/([0-9a-f-]{20,})", url)
        if not match:
            return None
        key = match.group(1)
        candidates = sorted((p for p in files_dir.iterdir() if key in p.name and p.is_file()),
                            key=lambda p: p.stat().st_size, reverse=True)
        return candidates[0].read_bytes() if candidates else None

    # ----------------------------------------------------------- opslaan
    def _store(self, parsed: ParsedListing, images: list[bytes | None], source: str) -> ImportOutcome:
        archive = self.archive
        db = archive.db
        settings = archive.settings
        outcome = ImportOutcome(source=source, ok=True, title=parsed.title, messages=list(parsed.warnings))

        photo_ids: list[int] = []
        for data in images:
            if data is None:
                outcome.photos_failed += 1
                continue
            try:
                photo = archive.photos.add_bytes(data, source="marktplaats")
            except PhotoError:
                outcome.photos_failed += 1
                continue
            photo_ids.append(photo.id)
        outcome.photos_saved = len(photo_ids)

        now = utcnow()
        url = parsed.url or ad_url(parsed.item_id)
        with db.transaction():
            existing = db.find_listing_by_item(parsed.item_id)
            if existing:
                ad = db.get_ad(existing.ad_id)
                outcome.ad_id = ad.id
                if existing.status != ListingStatus.ACTIVE:
                    outcome.messages.append("Dit is een eerdere plaatsing; het archief is niet gewijzigd.")
                    return outcome
                self._apply(ad, parsed)
                outcome.updated = db.update_ad(ad, reason="opnieuw geïmporteerd van Marktplaats")
                if photo_ids and not outcome.photos_failed:
                    if [p.id for p in db.get_ad_photos(ad.id)] != photo_ids:
                        db.set_ad_photos(ad.id, photo_ids)
                        outcome.updated = True
                elif outcome.photos_failed:
                    outcome.messages.append("Niet alle foto's konden worden opgehaald; de bestaande foto's zijn behouden.")
                if not existing.url:
                    existing.url = url
                    db.update_listing(existing)
                db.log("import", "Opnieuw geïmporteerd van Marktplaats", ad_id=ad.id, listing_id=existing.id,
                       item_id=parsed.item_id, updated=outcome.updated)
                return outcome

            same_title = db.find_ads_by_title(parsed.title)
            if same_title:
                outcome.messages.append(
                    f"Let op: er staat al een advertentie met dezelfde titel in het archief (nr. {same_title[0].id})."
                )
            ad = Ad(title=parsed.title)
            self._apply(ad, parsed)
            ad = db.add_ad(ad, reason="geïmporteerd van Marktplaats")
            db.set_ad_photos(ad.id, photo_ids)
            placed_at = parsed.placed_at or now
            expires_at, renewals = estimate_expiry(placed_at, settings.period_days, now)
            if renewals:
                outcome.messages.append(
                    f"Verloopdatum geschat op {expires_at.astimezone().strftime('%d-%m-%Y')} "
                    f"(waarschijnlijk {renewals}x verlengd). Pas dit aan als het niet klopt."
                )
            listing = db.add_listing(Listing(
                ad_id=ad.id, status=ListingStatus.ACTIVE, mp_item_id=parsed.item_id, url=url,
                placed_at=placed_at, expires_at=expires_at, renewals=renewals, origin="import",
            ))
            db.log("import", f"Geïmporteerd van Marktplaats ({parsed.item_id}), {len(photo_ids)} foto's",
                   ad_id=ad.id, listing_id=listing.id, item_id=parsed.item_id, source=source)
            outcome.ad_id = ad.id
            outcome.created = True
        return outcome

    @staticmethod
    def _apply(ad: Ad, parsed: ParsedListing) -> None:
        ad.title = parsed.title
        ad.description = parsed.description
        ad.price_cents = parsed.price_cents
        ad.price_type = parsed.price_type
        ad.category_id = parsed.category_id
        ad.category_name = parsed.category_name
        ad.parent_category_id = parsed.parent_category_id
        ad.parent_category_name = parsed.parent_category_name
        ad.attributes = list(parsed.attributes)
        ad.delivery = parsed.delivery
