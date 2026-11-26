"""Advertentienummers herkennen in geplakte tekst.

Werkt met alle gangbare vormen, bijvoorbeeld:

* deel-links uit de app: ``https://link.marktplaats.nl/m1234567890?utm_source=...``
* gewone links: ``https://www.marktplaats.nl/v/kleding-heren/truien/m1234567890-wollen-trui``
* alleen het nummer: ``m1234567890``

Je mag dus gerust de hele gedeelde tekst (titel, prijs en link) plakken.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

PLACE_AD_URL = "https://www.marktplaats.nl/plaats"

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_ITEM_IN_PATH_RE = re.compile(r"(?:^|/)(m\d{6,12})(?=$|[-/?#])", re.IGNORECASE)
_BARE_ITEM_RE = re.compile(r"(?<![\w/.-])(m\d{8,12})(?![\w-])", re.IGNORECASE)


def _is_marktplaats_host(host: str) -> bool:
    host = host.lower().split(":")[0]
    return host == "marktplaats.nl" or host.endswith(".marktplaats.nl")


def extract_item_ids(text: str) -> list[str]:
    """Alle advertentienummers in de tekst, in volgorde, zonder dubbele."""
    found: list[str] = []

    def add(item_id: str) -> None:
        item_id = item_id.lower()
        if item_id not in found:
            found.append(item_id)

    remaining = text
    for match in _URL_RE.finditer(text):
        url = match.group(0)
        parsed = urlparse(url)
        if _is_marktplaats_host(parsed.netloc):
            item = _ITEM_IN_PATH_RE.search(parsed.path)
            if item:
                add(item.group(1))
        remaining = remaining.replace(url, " ")
    for match in _BARE_ITEM_RE.finditer(remaining):
        add(match.group(1))
    return found


def ad_url(item_id: str) -> str:
    """Korte link naar een advertentie; Marktplaats stuurt door naar de volledige pagina."""
    return f"https://www.marktplaats.nl/{item_id.lower()}"
