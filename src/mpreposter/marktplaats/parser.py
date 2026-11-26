"""Een Marktplaats-advertentiepagina inlezen.

Werkt zowel op een pagina die de app zelf ophaalt (link plakken) als op een
pagina die je in je browser hebt opgeslagen met Ctrl+S.

Bronnen in de pagina:

* ``window.__CONFIG__`` (JSON): nummer, titel, prijs, categorie, foto's,
  levering, plaatsdatum;
* het blok "Kenmerken" (HTML): conditie, maat, merk, kleur, ...;
* het blok "Beschrijving" (HTML): de volledige omschrijving met regelafbrekingen.
  (In de metadata van de pagina staat alleen een ingekorte versie.)

Als Marktplaats de opbouw van de pagina verandert, meldt de parser duidelijk
wat hij niet kon vinden in plaats van stil verkeerde gegevens over te nemen.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser

from ..models import from_iso


class ParseError(Exception):
    """De pagina is geen (leesbare) Marktplaats-advertentie."""


@dataclass
class ParsedImage:
    url: str
    width: int | None = None
    height: int | None = None


@dataclass
class ParsedListing:
    item_id: str
    title: str
    description: str
    price_cents: int | None
    price_type: str
    category_id: int | None
    category_name: str
    parent_category_id: int | None
    parent_category_name: str
    attributes: list[tuple[str, str]]
    delivery: str
    images: list[ParsedImage]
    placed_at: datetime | None
    url: str
    is_reserved: bool = False
    warnings: list[str] = field(default_factory=list)


_CONFIG_RE = re.compile(r"window\.__CONFIG__\s*=\s*")


def _extract_config(html: str) -> dict:
    match = _CONFIG_RE.search(html)
    if not match:
        raise ParseError(
            "Dit lijkt geen Marktplaats-advertentiepagina (de advertentiegegevens zijn niet gevonden). "
            "Mogelijk is de advertentie verwijderd of heeft Marktplaats de pagina veranderd."
        )
    try:
        config, _ = json.JSONDecoder().raw_decode(html[match.end():])
    except json.JSONDecodeError as exc:
        raise ParseError(f"De advertentiegegevens in de pagina zijn niet leesbaar ({exc.msg}).") from exc
    if not isinstance(config, dict) or not isinstance(config.get("listing"), dict):
        raise ParseError("De pagina bevat geen advertentiegegevens (misschien is de advertentie niet meer online).")
    return config


class _BodyParser(HTMLParser):
    """Haalt kenmerken, beschrijving en metadata uit de HTML."""

    def __init__(self, prefer_collapsable: bool = True) -> None:
        super().__init__(convert_charrefs=True)
        # De beschrijving staat in <div data-collapsable="description">; alleen als dat
        # attribuut in de hele pagina ontbreekt, vallen we terug op de CSS-klasse.
        self.prefer_collapsable = prefer_collapsable
        self.attributes: list[tuple[str, str]] = []
        self.description_parts: list[str] = []
        self.found_description = False
        self.og_url = ""
        self.canonical = ""
        self.ld_json_blocks: list[str] = []
        self._desc_depth = 0          # >0 terwijl we in de beschrijving zitten
        self._capture: str | None = None  # 'label' / 'value'
        self._capture_depth = 0
        self._buffer: list[str] = []
        self._pending_label: str | None = None
        self._in_ld_json = False
        self._ld_buffer: list[str] = []

    @staticmethod
    def _has_class(attrs: dict, fragment: str) -> bool:
        return fragment in (attrs.get("class") or "")

    def _is_description_div(self, attrs: dict) -> bool:
        if self.prefer_collapsable:
            return attrs.get("data-collapsable") == "description"
        return self._has_class(attrs, "Description-module-description")

    def handle_starttag(self, tag, attrs_list):
        attrs = dict(attrs_list)
        if tag == "meta" and attrs.get("property") == "og:url":
            self.og_url = attrs.get("content") or ""
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs.get("href") or ""
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._in_ld_json = True
            self._ld_buffer = []
            return

        if self._desc_depth:
            if tag == "br":
                self.description_parts.append("\n")
            elif tag == "div":
                self._desc_depth += 1
            return
        if tag == "div" and not self.found_description and self._is_description_div(attrs):
            self.found_description = True
            self.description_parts = []
            self._desc_depth = 1
            return

        if self._capture:
            if tag == "div":
                self._capture_depth += 1
            elif tag == "br":
                self._buffer.append("\n")
            return
        if tag == "div" and self._has_class(attrs, "Attributes-module-label"):
            self._capture, self._capture_depth, self._buffer = "label", 1, []
        elif tag == "div" and self._has_class(attrs, "Attributes-module-value"):
            self._capture, self._capture_depth, self._buffer = "value", 1, []

    def handle_startendtag(self, tag, attrs_list):
        if tag == "br":
            if self._desc_depth:
                self.description_parts.append("\n")
            elif self._capture:
                self._buffer.append("\n")
            return
        self.handle_starttag(tag, attrs_list)

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld_json:
            self._in_ld_json = False
            self.ld_json_blocks.append("".join(self._ld_buffer))
            return
        if self._desc_depth:
            if tag == "div":
                self._desc_depth -= 1
            elif tag == "p":
                self.description_parts.append("\n")
            return
        if self._capture and tag == "div":
            self._capture_depth -= 1
            if self._capture_depth == 0:
                text = " ".join("".join(self._buffer).split())
                if self._capture == "label":
                    self._pending_label = text
                elif self._pending_label is not None:
                    self.attributes.append((self._pending_label, text))
                    self._pending_label = None
                self._capture = None

    def handle_data(self, data):
        if self._in_ld_json:
            self._ld_buffer.append(data)
        elif self._desc_depth:
            self.description_parts.append(data.replace("\r", "").replace("\n", " "))
        elif self._capture:
            self._buffer.append(data)

    @property
    def description(self) -> str:
        text = "".join(self.description_parts)
        lines = [line.rstrip() for line in text.split("\n")]
        return "\n".join(lines).strip()


def _largest_size_code(sizes: dict) -> str:
    codes = [str(v) for v in (sizes or {}).values() if str(v).isdigit()]
    return max(codes, key=int) if codes else "86"


def _image_url(base: str, size_code: str) -> str:
    url = base.replace("$_#", f"$_{size_code}")
    if url.startswith("//"):
        url = "https:" + url
    return url


def parse_listing_page(html: str) -> ParsedListing:
    config = _extract_config(html)
    listing = config["listing"]
    warnings: list[str] = []

    body = _BodyParser(prefer_collapsable='data-collapsable="description"' in html)
    body.feed(html)
    body.close()

    item_id = str(listing.get("itemId") or "").lower()
    if not re.fullmatch(r"m\d+", item_id):
        raise ParseError("Het advertentienummer ontbreekt in de pagina.")

    title = (listing.get("title") or "").strip()
    if not title:
        raise ParseError("De titel van de advertentie ontbreekt in de pagina.")

    description = body.description
    if not body.found_description:
        product = _ld_product(body.ld_json_blocks)
        description = (product or {}).get("description", "")
        warnings.append(
            "De volledige beschrijving is niet gevonden; de ingekorte versie is overgenomen. Controleer de tekst."
        )

    price = listing.get("priceInfo") or {}
    price_cents = price.get("priceCents")
    price_type = price.get("priceType") or "FIXED"

    category = listing.get("category") or {}

    gallery = listing.get("gallery") or {}
    media = gallery.get("media") or {}
    size_code = _largest_size_code(media.get("imageSizes") or {})
    images: list[ParsedImage] = []
    for image in media.get("images") or []:
        base = image.get("base")
        if base:
            images.append(ParsedImage(_image_url(base, size_code), image.get("originalWidth"),
                                      image.get("originalHeight")))
    if not images:
        for base in gallery.get("imageUrls") or []:
            images.append(ParsedImage(_image_url(base, size_code)))
    if not images:
        warnings.append("Er zijn geen foto's gevonden bij deze advertentie.")

    if not body.attributes:
        warnings.append("Er zijn geen kenmerken (zoals conditie of merk) gevonden.")

    delivery = ((listing.get("shippingInformation") or {}).get("deliveryType") or {}).get("attributeValueLabel") or ""
    placed_at = from_iso((listing.get("stats") or {}).get("since"))
    url = body.og_url or body.canonical or ""

    return ParsedListing(
        item_id=item_id,
        title=title,
        description=description,
        price_cents=price_cents,
        price_type=price_type,
        category_id=category.get("id"),
        category_name=category.get("name") or "",
        parent_category_id=category.get("parentId"),
        parent_category_name=category.get("parentName") or "",
        attributes=body.attributes,
        delivery=delivery,
        images=images,
        placed_at=placed_at,
        url=url,
        is_reserved=bool(listing.get("isReserved")),
        warnings=warnings,
    )


def _ld_product(blocks: list[str]) -> dict | None:
    for block in blocks:
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Product":
            return data
    return None
