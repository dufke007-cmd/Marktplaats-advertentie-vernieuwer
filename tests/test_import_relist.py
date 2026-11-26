"""Scenario's uit fase 4 van de opdracht."""

from datetime import datetime, timedelta, timezone

import pytest

from mpreposter.importer import Importer, estimate_expiry
from mpreposter.models import ListingStatus
from mpreposter.relist import NeedsConfirmation, Relister, RelistError
from mpreposter.status import Action, AdStatus, all_overviews, overview

from conftest import FakeAd, make_page

NOW = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)


def import_ad(archive, fetcher, ad: FakeAd):
    fetcher.add(ad)
    [outcome] = Importer(archive).import_text(ad.url)
    assert outcome.ok, outcome.messages
    return outcome


def images(n, prefix="bbbb"):
    return [f"{prefix}{i:04d}-0000-4000-8000-{i:012d}" for i in range(1, n + 1)]


# ------------------------------------------------------------------ import
def test_import_single_photo(archive, fetcher):
    outcome = import_ad(archive, fetcher, FakeAd("m2000000001", "Trui met één foto"))
    assert outcome.created and outcome.photos_saved == 1
    ad = archive.db.get_ad(outcome.ad_id)
    assert ad.attributes[0] == ("Conditie", "Zo goed als nieuw")
    assert len(archive.db.get_ad_photos(ad.id)) == 1


def test_import_multiple_photos_keeps_order(archive, fetcher):
    ids = images(12)
    outcome = import_ad(archive, fetcher, FakeAd("m2000000002", "Polo met 12 foto's", image_ids=ids))
    photos = archive.db.get_ad_photos(outcome.ad_id)
    assert len(photos) == 12
    expected = [archive.db.get_photo_by_sha(__import__("hashlib").sha256(fetcher.images[i]).hexdigest()).id
                for i in ids]
    assert [p.id for p in photos] == expected


def test_reimport_does_not_duplicate(archive, fetcher):
    ad = FakeAd("m2000000003", "Blouse", image_ids=images(3))
    first = import_ad(archive, fetcher, ad)
    second = Importer(archive).import_text(f"https://link.marktplaats.nl/{ad.item_id}?utm_source=x")[0]
    assert second.ok and not second.created and not second.updated
    assert len(archive.db.list_ads()) == 1 and len(archive.db.all_photos()) == 3
    assert second.ad_id == first.ad_id


def test_reimport_picks_up_changes(archive, fetcher):
    ad = import_ad(archive, fetcher, FakeAd("m2000000004", "Oude titel"))
    fetcher.add(FakeAd("m2000000004", "Nieuwe titel", price_cents=1999))
    outcome = Importer(archive).import_item("m2000000004")
    assert outcome.updated
    updated = archive.db.get_ad(ad.ad_id)
    assert updated.title == "Nieuwe titel" and updated.price_cents == 1999
    reasons = [r["reason"] for r in archive.db.revisions(ad.ad_id)]
    assert reasons == ["geïmporteerd van Marktplaats", "opnieuw geïmporteerd van Marktplaats"]
    assert archive.db.revisions(ad.ad_id)[0]["snapshot"]["title"] == "Oude titel"  # origineel bewaard


def test_import_ad_that_is_no_longer_online(archive, fetcher):
    outcome = Importer(archive).import_item("m2999999999")
    assert not outcome.ok
    assert "niet meer online" in outcome.messages[0]
    assert archive.db.list_ads() == []


def test_import_with_missing_photos(archive, fetcher):
    ad = FakeAd("m2000000005", "Foto kwijt", image_ids=images(3, "cccc"))
    fetcher.add(ad)
    fetcher.failing_images.add(ad.image_ids[1])
    outcome = Importer(archive).import_item(ad.item_id)
    assert outcome.ok and outcome.photos_saved == 2 and outcome.photos_failed == 1


def test_import_from_saved_page(archive, fetcher, tmp_path):
    ad = FakeAd("m2000000006", "Opgeslagen pagina", image_ids=images(2, "dddd"))
    fetcher.add(ad)
    page = tmp_path / "advertentie.html"
    page.write_text(make_page(ad), encoding="utf-8")
    files = tmp_path / "advertentie_files"
    files.mkdir()
    (files / f"{ad.image_ids[0]}.jpg").write_bytes(fetcher.images[ad.image_ids[0]])
    outcome = Importer(archive).import_saved_page(page)
    assert outcome.ok and outcome.photos_saved == 2
    # foto 1 kwam uit de map, foto 2 is opgehaald
    image_requests = [r for r in fetcher.requests if "/images/" in r]
    assert len(image_requests) == 1 and ad.image_ids[1] in image_requests[0]


def test_estimate_expiry_for_renewed_ad():
    placed = NOW - timedelta(days=60)
    expires, renewals = estimate_expiry(placed, 28, NOW)
    assert renewals == 2 and expires == placed + timedelta(days=84)


def test_paste_without_links(archive):
    [outcome] = Importer(archive).import_text("alleen wat tekst € 29")
    assert not outcome.ok


# ------------------------------------------------------------------ status
def _expire(archive, ad_id, days_from_now, renewals=0):
    listing = archive.db.listings_for_ad(ad_id)[-1]
    listing.expires_at = NOW + timedelta(days=days_from_now)
    listing.renewals = renewals
    archive.db.update_listing(listing)


def test_status_active_expiring_expired(archive, fetcher):
    a = import_ad(archive, fetcher, FakeAd("m2000000010", "A")).ad_id
    b = import_ad(archive, fetcher, FakeAd("m2000000011", "B")).ad_id
    c = import_ad(archive, fetcher, FakeAd("m2000000012", "C")).ad_id
    d = import_ad(archive, fetcher, FakeAd("m2000000013", "D")).ad_id
    _expire(archive, a, 14)
    _expire(archive, b, 3, renewals=1)
    _expire(archive, c, -1)
    _expire(archive, d, 2, renewals=3)
    by_id = {o.ad.id: o for o in all_overviews(archive, now=NOW)}
    assert (by_id[a].status, by_id[a].action) == (AdStatus.ACTIVE, Action.VIEW)
    assert (by_id[b].status, by_id[b].action, by_id[b].expires_label) == (AdStatus.EXPIRING, Action.RENEW,
                                                                         "over 3 dagen")
    assert (by_id[c].status, by_id[c].action) == (AdStatus.EXPIRED, Action.RELIST)
    assert (by_id[d].status, by_id[d].action) == (AdStatus.EXPIRING, Action.LAST_PERIOD)


def test_mark_renewed_respects_maximum(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000014", "Verlengen")).ad_id
    _expire(archive, ad_id, 2)
    relister = Relister(archive)
    for expected in (1, 2, 3):
        listing = relister.mark_renewed(ad_id, now=NOW)
        assert listing.renewals == expected
    assert listing.expires_at == NOW + timedelta(days=2 + 3 * 28)
    with pytest.raises(RelistError, match="3 keer verlengd"):
        relister.mark_renewed(ad_id, now=NOW)


# ------------------------------------------------------------- klaarzetten
def test_prepare_expired_ad_creates_numbered_folder(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000020", "Verlopen blouse", image_ids=images(4, "eeee"))).ad_id
    _expire(archive, ad_id, -2)
    prepared = Relister(archive).prepare(ad_id, now=NOW)
    assert [f.name for f in prepared.photo_files] == ["01.jpg", "02.jpg", "03.jpg", "04.jpg"]
    text = prepared.text_file.read_text(encoding="utf-8")
    assert "Titel: Verlopen blouse" in text and "Conditie: Zo goed als nieuw" in text
    assert prepared.listing.status == ListingStatus.PENDING
    assert overview(archive, archive.db.get_ad(ad_id), now=NOW).status == AdStatus.PENDING
    fields = dict(prepared.fields)
    assert fields["Prijs"] == "€ 25,00" and fields["Categorie"] == "Kleding | Dames > Blouses en Tunieken"


def test_prepare_twice_does_not_create_second_pending(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000021", "Twee keer")).ad_id
    _expire(archive, ad_id, -1)
    relister = Relister(archive)
    first = relister.prepare(ad_id, now=NOW)
    second = relister.prepare(ad_id, now=NOW)
    assert first.listing.id == second.listing.id
    pending = [l for l in archive.db.listings_for_ad(ad_id) if l.status == ListingStatus.PENDING]
    assert len(pending) == 1
    assert len(list(archive.paths.prepared.iterdir())) == 1


def test_prepare_active_ad_requires_confirmation(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000022", "Nog actief")).ad_id
    _expire(archive, ad_id, 10)
    relister = Relister(archive)
    with pytest.raises(NeedsConfirmation):
        relister.prepare(ad_id, now=NOW)
    prepared = relister.prepare(ad_id, old_confirmed_ended=True, now=NOW)
    assert prepared.old_listing.mp_item_id == "m2000000022"


def test_confirm_with_new_link_replaces_old_listing(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000023", "Herplaatsen")).ad_id
    _expire(archive, ad_id, -1)
    relister = Relister(archive)
    prepared = relister.prepare(ad_id, now=NOW)
    with pytest.raises(RelistError, match="oude advertentie"):
        relister.confirm(prepared.listing.id, "https://link.marktplaats.nl/m2000000023", now=NOW)
    with pytest.raises(RelistError, match="Geen advertentienummer"):
        relister.confirm(prepared.listing.id, "klaar!", now=NOW)
    new = relister.confirm(prepared.listing.id, "Nieuwe: https://link.marktplaats.nl/m2000000099?utm=1", now=NOW)
    assert new.status == ListingStatus.ACTIVE and new.mp_item_id == "m2000000099"
    assert new.expires_at == NOW + timedelta(days=28)
    old = archive.db.find_listing_by_item("m2000000023")
    assert old.status == ListingStatus.ENDED and "vervangen" in old.end_reason
    ov = overview(archive, archive.db.get_ad(ad_id), now=NOW)
    assert ov.status == AdStatus.ACTIVE and ov.times_relisted == 1  # "eerder opnieuw geplaatst"
    with pytest.raises(RelistError):
        relister.confirm(prepared.listing.id, "m2000000100", now=NOW)  # al bevestigd


def test_new_item_id_cannot_belong_to_another_ad(archive, fetcher):
    a = import_ad(archive, fetcher, FakeAd("m2000000030", "Eerste")).ad_id
    b = import_ad(archive, fetcher, FakeAd("m2000000031", "Tweede")).ad_id
    _expire(archive, b, -1)
    prepared = Relister(archive).prepare(b, now=NOW)
    with pytest.raises(RelistError, match="staat al in het archief"):
        Relister(archive).confirm(prepared.listing.id, "m2000000030", now=NOW)
    assert a != b


def test_relist_previously_relisted_ad_again(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000040", "Vaker herplaatst")).ad_id
    relister = Relister(archive)
    for n, new_id in enumerate(["m2000000041", "m2000000042"], start=1):
        _expire(archive, ad_id, -1)
        prepared = relister.prepare(ad_id, now=NOW)
        relister.confirm(prepared.listing.id, new_id, now=NOW)
        assert overview(archive, archive.db.get_ad(ad_id), now=NOW).times_relisted == n
    statuses = [(l.mp_item_id, l.status) for l in archive.db.listings_for_ad(ad_id)]
    assert statuses == [("m2000000040", ListingStatus.ENDED), ("m2000000041", ListingStatus.ENDED),
                        ("m2000000042", ListingStatus.ACTIVE)]


def test_prepare_with_missing_photo_files_skips_them(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000050", "Ontbrekend bestand", image_ids=images(3, "ffff"))).ad_id
    _expire(archive, ad_id, -1)
    photos = archive.db.get_ad_photos(ad_id)
    archive.photos.path_for(photos[1]).unlink()
    ov = overview(archive, archive.db.get_ad(ad_id), now=NOW)
    assert ov.needs_attention and ov.missing_photos == 1
    prepared = Relister(archive).prepare(ad_id, now=NOW)
    assert [f.name for f in prepared.photo_files] == ["01.jpg", "02.jpg"]
    assert any("ontbreken" in w for w in prepared.warnings)


def test_cancel_prepare(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000060", "Annuleren")).ad_id
    _expire(archive, ad_id, -1)
    relister = Relister(archive)
    prepared = relister.prepare(ad_id, now=NOW)
    relister.cancel(prepared.listing.id)
    assert not prepared.folder.exists()
    assert overview(archive, archive.db.get_ad(ad_id), now=NOW).status == AdStatus.EXPIRED


def test_sold_ad_cannot_be_prepared(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000070", "Verkocht")).ad_id
    relister = Relister(archive)
    relister.mark_sold(ad_id)
    with pytest.raises(RelistError, match="verkocht"):
        relister.prepare(ad_id, now=NOW)
    assert overview(archive, archive.db.get_ad(ad_id), now=NOW).status == AdStatus.SOLD


def test_duplicate_ad_shares_photos(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000080", "Origineel", image_ids=images(2, "abab"))).ad_id
    copy = Relister(archive).duplicate(ad_id)
    assert copy.title == "Origineel (kopie)"
    assert [p.id for p in archive.db.get_ad_photos(copy.id)] == [p.id for p in archive.db.get_ad_photos(ad_id)]
    assert len(archive.db.all_photos()) == 2
    assert overview(archive, copy, now=NOW).status == AdStatus.CONCEPT


def test_check_online(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000090", "Online?")).ad_id
    listing = archive.db.listings_for_ad(ad_id)[0]
    relister = Relister(archive)
    assert relister.check_online(listing) is True
    fetcher.remove("m2000000090")
    assert relister.check_online(listing) is False


def test_snapshots_are_made(archive, fetcher):
    ad_id = import_ad(archive, fetcher, FakeAd("m2000000095", "Backup")).ad_id
    _expire(archive, ad_id, -1)
    Relister(archive).prepare(ad_id, now=NOW)
    snapshots = list((archive.paths.backups / "momentopnamen").glob("*.sqlite3"))
    assert any("voor-klaarzetten" in s.name for s in snapshots)
