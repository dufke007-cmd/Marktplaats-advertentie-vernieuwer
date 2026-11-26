"""Opnieuw klaarzetten, bevestigen en de bescherming tegen dubbel publiceren.

Werkwijze (de app plaatst nooit zelf; dat doe je via "Plaats advertentie" op Marktplaats):

1. ``prepare``: maakt een map met de foto's (01.jpg, 02.jpg, ...) en de teksten, en zet
   de advertentie op "Klaargezet".
2. Jij plaatst de advertentie op Marktplaats.
3. ``confirm``: je plakt de link van de nieuwe advertentie; de oude plaatsing wordt
   afgesloten als "vervangen".

Beveiligingen tegen dubbel plaatsen:

* zolang een advertentie klaargezet is, kan hij niet nóg een keer klaargezet worden
  (opnieuw klaarzetten ververst alleen de map);
* is de vorige plaatsing volgens het archief nog actief, dan moet je eerst bevestigen
  dat de oude advertentie verlopen of verwijderd is;
* een advertentienummer kan maar één keer in het archief voorkomen;
* plak je per ongeluk de link van de oude advertentie, dan wordt dat herkend.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .core import Archive
from .marktplaats.fetcher import FetchError, NotFoundError
from .marktplaats.links import ad_url, extract_item_ids
from .marktplaats.parser import ParseError, parse_listing_page
from .models import Ad, Listing, ListingStatus, Photo, price_label, utcnow
from .photos import PhotoError
from .rules import Settings


class RelistError(Exception):
    """Klaarzetten of bevestigen kan niet; de melding is voor de gebruiker bedoeld."""


class NeedsConfirmation(RelistError):
    """De vorige plaatsing is volgens het archief nog actief."""

    def __init__(self, listing: Listing):
        until = listing.expires_at.astimezone().strftime("%d-%m-%Y") if listing.expires_at else "onbekend"
        super().__init__(
            f"De vorige advertentie ({listing.mp_item_id}) is volgens het archief nog actief tot {until}. "
            "Twee identieke advertenties tegelijk online is niet toegestaan. "
            "Is de oude advertentie al verlopen of heb je hem verwijderd?"
        )
        self.listing = listing


@dataclass
class PreparedAd:
    ad: Ad
    listing: Listing
    folder: Path
    photo_files: list[Path]
    text_file: Path
    fields: list[tuple[str, str]]
    warnings: list[str] = field(default_factory=list)
    old_listing: Listing | None = None


def validate(ad: Ad, photos: list[Photo], missing: int, settings: Settings) -> tuple[list[str], list[str]]:
    """Controle vóór het klaarzetten: (fouten die het klaarzetten blokkeren, waarschuwingen)."""
    errors: list[str] = []
    warnings: list[str] = []
    if not ad.title.strip():
        errors.append("De titel ontbreekt.")
    if not ad.description.strip():
        errors.append("De omschrijving ontbreekt.")
    if len(ad.title) > settings.title_max_chars:
        warnings.append(f"De titel is {len(ad.title)} tekens; Marktplaats staat mogelijk maximaal "
                        f"{settings.title_max_chars} toe. Controleer dit bij het plaatsen.")
    if ad.price_type == "FIXED" and ad.price_cents is None:
        errors.append("Er is een vaste prijs gekozen, maar de prijs ontbreekt.")
    if not ad.category_path:
        warnings.append("De categorie is onbekend; kies hem zelf bij het plaatsen.")
    if not photos:
        warnings.append("Er zijn geen foto's.")
    if missing:
        warnings.append(f"{missing} foto('s) ontbreken in het archief en worden overgeslagen.")
    if len(photos) - missing > settings.max_photos:
        warnings.append(f"Er zijn meer dan {settings.max_photos} foto's; Marktplaats accepteert er mogelijk "
                        f"maar {settings.max_photos}. De eerste {settings.max_photos} staan vooraan in de map.")
    return errors, warnings


def ad_fields(ad: Ad) -> list[tuple[str, str]]:
    """De velden in de volgorde waarin je ze op Marktplaats invult."""
    fields: list[tuple[str, str]] = [("Titel", ad.title)]
    if ad.category_path:
        fields.append(("Categorie", ad.category_path))
    fields.append(("Prijs", price_label(ad.price_cents, ad.price_type)))
    for label, value in ad.attributes:
        fields.append((label, value))
    if ad.delivery:
        fields.append(("Levering", ad.delivery))
    fields.append(("Omschrijving", ad.description))
    return fields


def _safe_folder_name(title: str, ad_id: int) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title)
    name = " ".join(name.split())[:60].rstrip(" .") or "advertentie"
    return f"{name} ({ad_id})"


class Relister:
    def __init__(self, archive: Archive):
        self.archive = archive

    # ----------------------------------------------------------- helpers
    def _current_and_pending(self, ad_id: int) -> tuple[Listing | None, Listing | None]:
        listings = self.archive.db.listings_for_ad(ad_id)
        current = next((l for l in reversed(listings) if l.status == ListingStatus.ACTIVE), None)
        pending = next((l for l in reversed(listings) if l.status == ListingStatus.PENDING), None)
        return current, pending

    def _write_folder(self, ad: Ad, photos: list[Photo]) -> tuple[Path, list[Path], Path]:
        prepared_root = self.archive.paths.prepared.resolve()
        folder = (prepared_root / _safe_folder_name(ad.title, ad.id)).resolve()
        if prepared_root not in folder.parents:
            raise RelistError("Ongeldige mapnaam.")
        for old in prepared_root.glob(f"* ({ad.id})"):
            if old.is_dir() and old.resolve().parent == prepared_root:
                shutil.rmtree(old)
        folder.mkdir(parents=True)
        files = []
        number = 0
        for photo in photos:
            if not self.archive.photos.exists(photo):
                continue
            number += 1
            try:
                files.append(self.archive.photos.export_for_upload(photo, folder / f"{number:02d}.jpg"))
            except PhotoError:
                number -= 1
        text_file = folder / "advertentie.txt"
        lines = []
        for label, value in ad_fields(ad):
            if label == "Omschrijving":
                lines += ["", "Omschrijving:", value]
            else:
                lines.append(f"{label}: {value}")
        text_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return folder, files, text_file

    # ----------------------------------------------------------- acties
    def prepare(self, ad_id: int, *, old_confirmed_ended: bool = False,
                now: datetime | None = None) -> PreparedAd:
        now = now or utcnow()
        db = self.archive.db
        settings = self.archive.settings
        ad = db.get_ad(ad_id)
        if ad.sold:
            raise RelistError("Deze advertentie is gemarkeerd als verkocht.")
        if ad.archived:
            raise RelistError("Deze advertentie is gearchiveerd.")
        photos = db.get_ad_photos(ad_id)
        missing = sum(1 for p in photos if not self.archive.photos.exists(p))
        errors, warnings = validate(ad, photos, missing, settings)
        if errors:
            raise RelistError("Klaarzetten kan nog niet: " + " ".join(errors))

        current, pending = self._current_and_pending(ad_id)
        if pending is None and current is not None:
            still_active = current.expires_at is None or current.expires_at > now
            if still_active and not old_confirmed_ended:
                raise NeedsConfirmation(current)

        folder, files, text_file = self._write_folder(ad, photos)
        if pending is not None:
            db.log("klaargezet", "Klaargezette map ververst", ad_id=ad_id, listing_id=pending.id)
            old = db.get_listing(pending.replaces_listing_id) if pending.replaces_listing_id else None
            return PreparedAd(ad, pending, folder, files, text_file, ad_fields(ad), warnings, old)

        self.archive.snapshot("voor-klaarzetten")
        with db.transaction():
            listing = db.add_listing(Listing(
                ad_id=ad_id, status=ListingStatus.PENDING, origin="relist",
                replaces_listing_id=current.id if current else None,
            ))
            db.log("klaargezet", f"Klaargezet om opnieuw te plaatsen ({len(files)} foto's)",
                   ad_id=ad_id, listing_id=listing.id, folder=str(folder),
                   old_confirmed_ended=old_confirmed_ended)
        return PreparedAd(ad, listing, folder, files, text_file, ad_fields(ad), warnings, current)

    def confirm(self, listing_id: int, pasted: str, now: datetime | None = None) -> Listing:
        """Legt de nieuwe plaatsing vast met de link (of het nummer) van de nieuwe advertentie."""
        now = now or utcnow()
        db = self.archive.db
        listing = db.get_listing(listing_id)
        if listing.status != ListingStatus.PENDING:
            raise RelistError("Deze advertentie staat niet (meer) klaar om bevestigd te worden.")
        ids = extract_item_ids(pasted)
        if not ids:
            raise RelistError("Geen advertentienummer gevonden. Plak de link van de nieuwe advertentie.")
        if len(ids) > 1:
            raise RelistError("Er staan meerdere advertentienummers in wat je plakte. Plak alleen de nieuwe link.")
        new_id = ids[0]
        existing = db.find_listing_by_item(new_id)
        if existing:
            if existing.id == listing.replaces_listing_id or existing.ad_id == listing.ad_id:
                raise RelistError(f"{new_id} is de oude advertentie. Plak de link van de NIEUWE advertentie.")
            raise RelistError(f"Advertentienummer {new_id} staat al in het archief (bij advertentie "
                              f"nr. {existing.ad_id}). Controleer of je de juiste link plakte.")
        settings = self.archive.settings
        self.archive.snapshot("voor-bevestigen")
        with db.transaction():
            listing.status = ListingStatus.ACTIVE
            listing.mp_item_id = new_id
            listing.url = ad_url(new_id)
            listing.placed_at = now
            listing.expires_at = now + timedelta(days=settings.period_days)
            listing.renewals = 0
            db.update_listing(listing)
            if listing.replaces_listing_id:
                old = db.get_listing(listing.replaces_listing_id)
                if old.status == ListingStatus.ACTIVE:
                    old.status = ListingStatus.ENDED
                    old.ended_at = now
                    old.end_reason = f"vervangen door {new_id}"
                    db.update_listing(old)
            db.log("geplaatst", f"Opnieuw geplaatst als {new_id}", ad_id=listing.ad_id, listing_id=listing.id,
                   item_id=new_id)
        return db.get_listing(listing.id)

    def cancel(self, listing_id: int) -> None:
        db = self.archive.db
        listing = db.get_listing(listing_id)
        if listing.status != ListingStatus.PENDING:
            raise RelistError("Deze advertentie is niet klaargezet.")
        listing.status = ListingStatus.CANCELLED
        listing.ended_at = utcnow()
        listing.end_reason = "klaarzetten geannuleerd"
        db.update_listing(listing)
        db.log("geannuleerd", "Klaarzetten geannuleerd", ad_id=listing.ad_id, listing_id=listing.id)
        for folder in self.archive.paths.prepared.glob(f"* ({listing.ad_id})"):
            if folder.is_dir():
                shutil.rmtree(folder)

    def mark_renewed(self, ad_id: int, now: datetime | None = None) -> Listing:
        now = now or utcnow()
        db = self.archive.db
        settings = self.archive.settings
        current, _ = self._current_and_pending(ad_id)
        if current is None:
            raise RelistError("Er is geen actieve plaatsing om te verlengen.")
        if current.renewals >= settings.max_renewals:
            raise RelistError(
                f"Volgens het archief is deze advertentie al {current.renewals} keer verlengd (maximum "
                f"{settings.max_renewals}). Klopt dat niet, pas dan het aantal aan bij de advertentie."
            )
        base = current.expires_at if current.expires_at and current.expires_at > now else now
        current.expires_at = base + timedelta(days=settings.period_days)
        current.renewals += 1
        db.update_listing(current)
        db.log("verlengd", f"Verlengd ({current.renewals}/{settings.max_renewals}), verloopt "
                           f"{current.expires_at.astimezone().strftime('%d-%m-%Y')}",
               ad_id=ad_id, listing_id=current.id)
        return current

    def set_listing_dates(self, listing_id: int, expires_at: datetime, renewals: int) -> None:
        db = self.archive.db
        listing = db.get_listing(listing_id)
        listing.expires_at = expires_at
        listing.renewals = max(0, renewals)
        db.update_listing(listing)
        db.log("aangepast", f"Verloopdatum aangepast naar {expires_at.astimezone().strftime('%d-%m-%Y')}, "
                            f"{listing.renewals}x verlengd", ad_id=listing.ad_id, listing_id=listing.id)

    def mark_sold(self, ad_id: int) -> None:
        db = self.archive.db
        now = utcnow()
        with db.transaction():
            ad = db.get_ad(ad_id)
            ad.sold = True
            db.update_ad(ad, reason="verkocht")
            for listing in db.listings_for_ad(ad_id):
                if listing.status == ListingStatus.ACTIVE:
                    listing.status, listing.ended_at, listing.end_reason = ListingStatus.ENDED, now, "verkocht"
                    db.update_listing(listing)
                elif listing.status == ListingStatus.PENDING:
                    listing.status, listing.ended_at, listing.end_reason = ListingStatus.CANCELLED, now, "verkocht"
                    db.update_listing(listing)
            db.log("verkocht", "Gemarkeerd als verkocht", ad_id=ad_id)

    def mark_offline(self, ad_id: int, reason: str = "offline gehaald") -> None:
        """De huidige plaatsing staat niet meer online (verlopen of verwijderd)."""
        db = self.archive.db
        current, _ = self._current_and_pending(ad_id)
        if current is None:
            raise RelistError("Er is geen actieve plaatsing.")
        current.status, current.ended_at, current.end_reason = ListingStatus.ENDED, utcnow(), reason
        db.update_listing(current)
        db.log("offline", f"Plaatsing {current.mp_item_id} afgesloten: {reason}", ad_id=ad_id,
               listing_id=current.id)

    def duplicate(self, ad_id: int) -> Ad:
        """Kopie van een advertentie (zelfde tekst en foto's), bijvoorbeeld voor een vergelijkbaar artikel."""
        db = self.archive.db
        with db.transaction():
            original = db.get_ad(ad_id)
            copy = Ad(**{**original.content_snapshot(), "attributes": list(original.attributes)})
            copy.title = f"{original.title} (kopie)"
            copy.sold = copy.archived = False
            copy = db.add_ad(copy, reason=f"gedupliceerd van nr. {ad_id}")
            db.set_ad_photos(copy.id, [p.id for p in db.get_ad_photos(ad_id)])
            db.log("gedupliceerd", f"Kopie gemaakt van advertentie nr. {ad_id}", ad_id=copy.id)
        return copy

    def check_online(self, listing: Listing) -> bool | None:
        """Staat deze plaatsing nog online? True/False, of None als het niet te bepalen is."""
        if not listing.mp_item_id:
            return None
        try:
            page = self.archive.fetcher.get_page(ad_url(listing.mp_item_id))
            parsed = parse_listing_page(page.text)
        except NotFoundError:
            return False
        except ParseError:
            return False
        except FetchError:
            return None
        return parsed.item_id == listing.mp_item_id
