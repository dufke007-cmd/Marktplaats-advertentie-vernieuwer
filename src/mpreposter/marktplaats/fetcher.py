"""Pagina's en foto's van je eigen advertenties ophalen.

Uitgangspunten (zie docs/fase-1-haalbaarheidsanalyse.md):

* alleen pagina's die jij zelf aanwijst (link plakken), één pagina per advertentie;
* zonder inloggen: je account is niet betrokken;
* de app maakt zich eerlijk bekend als "MarktplaatsReposter" en doet zich niet voor als browser;
* rustig tempo: minimaal enkele seconden tussen verzoeken;
* wordt de app geweigerd (bijvoorbeeld door een beveiliging of CAPTCHA), dan stopt hij
  en meldt dat; er wordt niets omzeild. Je kunt dan de pagina zelf opslaan (Ctrl+S)
  en het bestand in de app slepen.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from .. import __version__

USER_AGENT = f"MarktplaatsReposter/{__version__} (persoonlijk advertentie-archief)"
MAX_PAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BYTES = 25 * 1024 * 1024


class FetchError(Exception):
    """Ophalen is mislukt; de melding is geschikt om aan de gebruiker te tonen."""


class NotFoundError(FetchError):
    pass


class BlockedError(FetchError):
    pass


@dataclass
class FetchResult:
    url: str
    status: int
    content: bytes
    content_type: str

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class Fetcher:
    def __init__(self, min_interval: float = 2.0, timeout: float = 30.0):
        self.min_interval = min_interval
        self.timeout = timeout
        self._last_request = 0.0

    def _wait_turn(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def get(self, url: str, max_bytes: int = MAX_PAGE_BYTES, accept: str = "text/html") -> FetchResult:
        self._wait_turn()
        request = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "nl-NL,nl;q=0.9",
        })
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                content = response.read(max_bytes + 1)
                if len(content) > max_bytes:
                    raise FetchError("Het bestand is onverwacht groot en is niet opgehaald.")
                return FetchResult(response.geturl(), response.status, content,
                                   response.headers.get("Content-Type", ""))
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                raise NotFoundError("Advertentie niet gevonden: hij is verwijderd of niet meer online.") from exc
            if exc.code in (401, 403, 429):
                raise BlockedError(
                    "Marktplaats weigert het ophalen op dit moment (code %d). Er wordt niets omzeild. "
                    "Probeer het later nog eens, of open de advertentie in je browser, sla de pagina op "
                    "met Ctrl+S en sleep het bestand in de app." % exc.code
                ) from exc
            raise FetchError(f"Marktplaats gaf een fout (code {exc.code}).") from exc
        except urllib.error.URLError as exc:
            raise FetchError(f"Geen verbinding met Marktplaats ({exc.reason}). Controleer je internet.") from exc
        except TimeoutError as exc:
            raise FetchError("Marktplaats reageert niet (time-out). Probeer het later opnieuw.") from exc

    def get_page(self, url: str) -> FetchResult:
        return self.get(url)

    def get_image(self, url: str) -> bytes:
        result = self.get(url, max_bytes=MAX_IMAGE_BYTES, accept="image/*")
        if not result.content_type.startswith("image/"):
            raise FetchError("De foto kon niet worden opgehaald (geen afbeelding ontvangen).")
        return result.content
