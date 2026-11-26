"""Testhulpmiddelen: nagemaakte Marktplaats-pagina's (zelfde opbouw als de echte, fictieve inhoud)."""

from __future__ import annotations

import html as html_lib
import io
import json
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from PIL import Image

from mpreposter.core import Archive
from mpreposter.marktplaats.fetcher import FetchError, FetchResult, NotFoundError
from mpreposter.paths import AppPaths


def jpeg_bytes(seed: int, size=(900, 1600), exif_gps: bool = False) -> bytes:
    """Een unieke testfoto (verloop + blokje, zodat de perceptuele hash per seed verschilt)."""
    img = Image.new("RGB", size, ((seed * 53) % 256, (seed * 97) % 256, (seed * 31) % 256))
    for x in range(0, size[0], 7):
        for y in range(0, size[1], 50):
            img.putpixel((x, y), (255, 255, 255))
    block = Image.new("RGB", (size[0] // 3, size[1] // 3), ((seed * 17) % 256, 20, 200))
    img.paste(block, ((seed * 37) % (size[0] // 2), (seed * 59) % (size[1] // 2)))
    for bit in range(32):  # zaadnummer in de pixels: verschillende zaden geven altijd verschillende bestanden
        colour = (0, 0, 0) if (seed >> bit) & 1 else (255, 255, 0)
        for dx in range(8):
            for dy in range(8):
                img.putpixel((bit * 8 + dx, dy), colour)
    buffer = io.BytesIO()
    if exif_gps:
        exif = Image.Exif()
        exif[0x010F] = "TestCamera"  # Make
        exif[0x8825] = {1: "N", 2: (52.0, 22.0, 0.0)}  # GPSInfo
        img.save(buffer, "JPEG", exif=exif)
    else:
        img.save(buffer, "JPEG")
    return buffer.getvalue()


@dataclass
class FakeAd:
    item_id: str
    title: str
    description_html: str = "Mooie trui.<br />Nauwelijks gedragen."
    price_cents: int | None = 2500
    price_type: str = "FIXED"
    category_id: int = 628
    category_name: str = "Blouses en Tunieken"
    parent_id: int = 621
    parent_name: str = "Kleding | Dames"
    attributes: list[tuple[str, str]] = field(default_factory=lambda: [("Conditie", "Zo goed als nieuw"),
                                                                      ("Maat", "Maat 40 (L)"),
                                                                      ("Merk", "Testmerk")])
    image_ids: list[str] = field(default_factory=lambda: ["aaaa0001-0000-4000-8000-000000000001"])
    since: str = "2026-11-20T10:00:00Z"
    delivery: str = "Ophalen of Verzenden"
    include_description_block: bool = True
    reserved: bool = False

    @property
    def url(self) -> str:
        return f"https://www.marktplaats.nl/v/kleding-dames/blouses-en-tunieken/{self.item_id}-test"

    def image_url(self, image_id: str, size: str = "87") -> str:
        return f"https://images.marktplaats.com/api/v1/hz-mp-pro-listing/images/{image_id}?rule=ecg_mp_eps$_{size}.jpg"


def make_page(ad: FakeAd) -> str:
    config = {
        "listing": {
            "itemId": ad.item_id,
            "title": ad.title,
            "adType": "RegularFree",
            "priceInfo": {"priceCents": ad.price_cents, "priceType": ad.price_type},
            "seller": {"name": "Testverkoper", "id": 1},
            "gallery": {
                "imageUrls": [f"//images.marktplaats.com/api/v1/hz-mp-pro-listing/images/{i}?rule=ecg_mp_eps$_#.jpg"
                              for i in ad.image_ids],
                "media": {
                    "imageSizes": {"XL": "84", "M": "82", "XXXL": "86", "XXXXL": "87", "XXS": "14"},
                    "images": [{"mediaId": f"media-{n}",
                                "base": f"//images.marktplaats.com/api/v1/hz-mp-pro-listing/images/{i}?rule=ecg_mp_eps$_#.jpg",
                                "originalHeight": 1600, "originalWidth": 900}
                               for n, i in enumerate(ad.image_ids)],
                },
            },
            "shippingInformation": {"deliveryType": {"attributeLabel": "Levering",
                                                     "attributeValueLabel": ad.delivery}},
            "stats": {"favoritedCount": 1, "viewCount": 10, "since": ad.since},
            "category": {"id": ad.category_id, "name": ad.category_name, "fullName": ad.category_name,
                         "parentId": ad.parent_id, "parentName": ad.parent_name},
            "isReserved": ad.reserved,
        },
        "withCarValueChecker": False,
    }
    config_js = json.dumps(config, ensure_ascii=False).replace("/", "\\u002F")
    attrs = "".join(
        f'<div class="Attributes-module-item"><div class="Attributes-module-label">{html_lib.escape(k)}</div>'
        f'<div class="Attributes-module-value">{html_lib.escape(v)}</div></div>'
        for k, v in ad.attributes
    )
    short_desc = html_lib.escape(html_lib.unescape(ad.description_html.replace("<br />", ""))[:150])
    description_block = (
        '<div class="hz-Page-section Description-module-root" data-collapse-target="description">'
        '<h2 class="Description-module-title">Beschrijving</h2><div class="Description-module-description">'
        f'<div data-collapsable="description">{ad.description_html}</div>'
        '<button class="Description-module-toggle">Lees meer</button></div></div>'
        if ad.include_description_block else ""
    )
    product = {"@type": "Product", "name": ad.title, "description": html_lib.unescape(short_desc)}
    return f"""<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8"/>
<title>{html_lib.escape(ad.title)} ({ad.item_id}) — Marktplaats</title>
<meta property="og:url" content="{ad.url}"/>
<meta name="description" content="{short_desc}"/>
<script type="application/ld+json">{json.dumps(product, ensure_ascii=False)}</script>
</head><body>
<div class="Attributes-module-root"><h2 class="Attributes-module-title">Kenmerken</h2>
<div class="Attributes-module-list">{attrs}</div></div>
{description_block}
<script>window.__CONFIG__ = {config_js};</script>
<script>window.__HEADER_CONFIG__ = {{"isSticky":true}};</script>
</body></html>"""


class FakeFetcher:
    """Vervangt het echte ophalen: geen internet nodig in de tests."""

    def __init__(self):
        self.pages: dict[str, str] = {}
        self.images: dict[str, bytes] = {}
        self.requests: list[str] = []
        self.failing_images: set[str] = set()

    def add(self, ad: FakeAd, seed_start: int = 1) -> FakeAd:
        self.pages[ad.item_id] = make_page(ad)
        for n, image_id in enumerate(ad.image_ids):
            self.images.setdefault(image_id, jpeg_bytes(zlib.crc32(image_id.encode())))
        return ad

    def remove(self, item_id: str) -> None:
        self.pages.pop(item_id, None)

    def get_page(self, url: str) -> FetchResult:
        self.requests.append(url)
        item_id = url.rstrip("/").rsplit("/", 1)[-1].split("-")[0]
        if item_id not in self.pages:
            raise NotFoundError("Advertentie niet gevonden: hij is verwijderd of niet meer online.")
        return FetchResult(url, 200, self.pages[item_id].encode("utf-8"), "text/html")

    def get_image(self, url: str) -> bytes:
        self.requests.append(url)
        image_id = url.split("/images/")[1].split("?")[0]
        if image_id in self.failing_images or image_id not in self.images:
            raise FetchError("Foto niet beschikbaar")
        return self.images[image_id]


@pytest.fixture
def fetcher() -> FakeFetcher:
    return FakeFetcher()


@pytest.fixture
def archive(tmp_path: Path, fetcher: FakeFetcher) -> Archive:
    arch = Archive(AppPaths(tmp_path / "data"), fetcher=fetcher)
    yield arch
    arch.close()
