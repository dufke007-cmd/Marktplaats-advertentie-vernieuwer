import pytest

from mpreposter.marktplaats.links import ad_url, extract_item_ids
from mpreposter.marktplaats.parser import ParseError, parse_listing_page

from conftest import FakeAd, make_page

ANDROID_SHARE = """Wollen trui heren XL groen
€ 29,00
https://link.marktplaats.nl/m1234567890?utm_source=android_social&utm_content=vip&utm_medium=android_social&utm_campaign=socialbuttons

Viscose blouse dames 44 beige
€ 35,00
https://link.marktplaats.nl/m1234567891?utm_source=android_social&utm_content=vip

Blauwe ribbeltrui maat 54
€ 29,00
https://link.marktplaats.nl/m1234567892?utm_source=android_social
"""


def test_extracts_ids_from_android_share_text():
    assert extract_item_ids(ANDROID_SHARE) == ["m1234567890", "m1234567891", "m1234567892"]


def test_extracts_from_full_urls_bare_ids_and_dedupes():
    text = ("https://www.marktplaats.nl/v/kleding-heren/truien/m1234567890-wollen-trui\n"
            "m1234567890 nog een keer, en M2000000001\n"
            "https://www.example.com/m1234567890 hoort er niet bij")
    assert extract_item_ids(text) == ["m1234567890", "m2000000001"]


def test_ignores_prices_and_words():
    assert extract_item_ids("€ 29,00 maat 54 m2 groot") == []


def test_ad_url():
    assert ad_url("M1234567890") == "https://www.marktplaats.nl/m1234567890"


def test_parse_multiple_photos_attributes_and_description():
    ad = FakeAd("m1000000001", "Blouse met panterprint",
                description_html="• Merk: Test<br />• Maat: 44<br /><br />Fijne blouse &amp; zacht&#x27;",
                image_ids=[f"aaaa000{i}-0000-4000-8000-00000000000{i}" for i in range(1, 6)])
    parsed = parse_listing_page(make_page(ad))
    assert parsed.item_id == "m1000000001"
    assert parsed.title == "Blouse met panterprint"
    assert parsed.description == "• Merk: Test\n• Maat: 44\n\nFijne blouse & zacht'"
    assert parsed.price_cents == 2500 and parsed.price_type == "FIXED"
    assert parsed.parent_category_name == "Kleding | Dames" and parsed.category_name == "Blouses en Tunieken"
    assert parsed.attributes == [("Conditie", "Zo goed als nieuw"), ("Maat", "Maat 40 (L)"), ("Merk", "Testmerk")]
    assert parsed.delivery == "Ophalen of Verzenden"
    assert len(parsed.images) == 5
    assert parsed.images[0].url.startswith("https://images.marktplaats.com/")
    assert parsed.images[0].url.endswith("$_87.jpg")  # grootste beschikbare formaat
    assert parsed.placed_at.isoformat() == "2026-11-20T10:00:00+00:00"
    assert parsed.url == ad.url
    assert parsed.warnings == []
    # de "Lees meer"-knop hoort niet bij de omschrijving
    assert "Lees meer" not in parsed.description


def test_parse_long_description_keeps_everything():
    lines = [f"Regel {i}: " + "x" * 80 for i in range(120)]
    ad = FakeAd("m1000000002", "Lange tekst", description_html="<br />".join(lines))
    parsed = parse_listing_page(make_page(ad))
    assert parsed.description.split("\n") == lines
    assert len(parsed.description) > 10_000


def test_parse_special_attributes_and_price_types():
    ad = FakeAd("m1000000003", "Ruilen kan", price_cents=None, price_type="EXCHANGE",
                attributes=[("Conditie", "Gebruikt"), ("Materiaal", "Wol & zijde <100%>"), ("Kleur", "Groen / Blauw")])
    parsed = parse_listing_page(make_page(ad))
    assert parsed.price_type == "EXCHANGE" and parsed.price_cents is None
    assert ("Materiaal", "Wol & zijde <100%>") in parsed.attributes


def test_parse_without_photos_warns():
    parsed = parse_listing_page(make_page(FakeAd("m1000000004", "Geen foto", image_ids=[])))
    assert parsed.images == []
    assert any("geen foto" in w.lower() for w in parsed.warnings)


def test_parse_falls_back_to_short_description_with_warning():
    ad = FakeAd("m1000000005", "Zonder blok", include_description_block=False)
    parsed = parse_listing_page(make_page(ad))
    assert parsed.description.startswith("Mooie trui.")
    assert any("ingekort" in w for w in parsed.warnings)


def test_not_an_ad_page():
    with pytest.raises(ParseError):
        parse_listing_page("<html><body>Deze advertentie bestaat niet meer</body></html>")
