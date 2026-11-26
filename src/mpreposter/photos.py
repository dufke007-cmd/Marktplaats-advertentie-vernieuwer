"""Lokaal fotoarchief.

Elke foto wordt één keer opgeslagen onder zijn eigen vingerafdruk (SHA-256).
Dezelfde foto twee keer toevoegen levert dus geen dubbel bestand op, en
bestanden worden nooit overschreven. Daarnaast krijgt elke foto een
perceptuele hash (dHash), waarmee ook "dezelfde foto in een ander formaat"
herkend wordt.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

from PIL import Image, ImageOps

from .db import Database
from .models import Photo
from .paths import AppPaths

FORMAT_EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "BMP": "bmp", "GIF": "gif", "MPO": "jpg"}
THUMB_SIZE = 320
MAX_UPLOAD_BYTES = 8 * 1024 * 1024


class PhotoError(Exception):
    pass


def dhash(image: Image.Image, size: int = 8) -> str:
    """Perceptuele 'verschil-hash' van 64 bits, als hex-tekst."""
    gray = ImageOps.exif_transpose(image).convert("L").resize((size + 1, size), Image.LANCZOS)
    pixels = list(gray.tobytes())  # één byte per pixel (grijswaarde)
    bits = 0
    for row in range(size):
        for col in range(size):
            left = pixels[row * (size + 1) + col]
            right = pixels[row * (size + 1) + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:0{size * size // 4}x}"


def hamming(a: str, b: str) -> int:
    if not a or not b:
        return 64
    return bin(int(a, 16) ^ int(b, 16)).count("1")


class PhotoArchive:
    def __init__(self, db: Database, paths: AppPaths):
        self.db = db
        self.paths = paths

    # ------------------------------------------------------------- opslaan
    def add_bytes(self, data: bytes, source: str = "lokaal", source_url: str = "") -> Photo:
        sha = hashlib.sha256(data).hexdigest()
        existing = self.db.get_photo_by_sha(sha)
        if existing and self.path_for(existing).exists():
            return existing
        try:
            with Image.open(io.BytesIO(data)) as probe:
                probe.verify()
            with Image.open(io.BytesIO(data)) as img:
                fmt = img.format or "JPEG"
                oriented = ImageOps.exif_transpose(img)
                width, height = oriented.size
                hash_ = dhash(img)
        except Exception as exc:  # noqa: BLE001 - elke Pillow-fout betekent: geen bruikbare foto
            raise PhotoError(f"Geen geldig fotobestand ({exc})") from exc
        ext = FORMAT_EXT.get(fmt, fmt.lower())
        photo = Photo(sha256=sha, ext=ext, width=width, height=height, size_bytes=len(data), dhash=hash_,
                      source=source, source_url=source_url)
        target = self._file_path(sha, ext)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            tmp = target.with_suffix(target.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
        stored = existing or self.db.add_photo(photo)
        self.thumbnail_for(stored)
        return stored

    def add_file(self, path: Path | str) -> Photo:
        path = Path(path)
        return self.add_bytes(path.read_bytes(), source="lokaal", source_url=str(path))

    # -------------------------------------------------------------- paden
    def _file_path(self, sha: str, ext: str) -> Path:
        return self.paths.photos / sha[:2] / f"{sha}.{ext}"

    def path_for(self, photo: Photo) -> Path:
        return self._file_path(photo.sha256, photo.ext)

    def exists(self, photo: Photo) -> bool:
        return self.path_for(photo).exists()

    def thumbnail_for(self, photo: Photo) -> Path | None:
        """Pad naar een miniatuur; wordt zo nodig (opnieuw) gemaakt."""
        thumb = self.paths.thumbnails / f"{photo.sha256}.jpg"
        if thumb.exists():
            return thumb
        source = self.path_for(photo)
        if not source.exists():
            return None
        thumb.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((THUMB_SIZE, THUMB_SIZE))
            img.save(thumb, "JPEG", quality=85)
        return thumb

    # --------------------------------------------------------- duplicaten
    def find_similar(self, photo: Photo, max_distance: int = 6) -> list[tuple[Photo, int]]:
        """Andere foto's die (vrijwel) hetzelfde beeld tonen, met afstand (0 = identiek)."""
        matches = []
        for other in self.db.all_photos():
            if other.id == photo.id:
                continue
            distance = hamming(photo.dhash, other.dhash)
            if distance <= max_distance:
                matches.append((other, distance))
        return sorted(matches, key=lambda m: m[1])

    # ---------------------------------------------------- klaarzetten
    def export_for_upload(self, photo: Photo, target: Path) -> Path:
        """Maakt een uploadkopie: rechtop gedraaid, JPEG, zonder EXIF/GPS, onder 8 MB.

        Het origineel in het archief blijft onaangeroerd.
        """
        source = self.path_for(photo)
        if not source.exists():
            raise PhotoError(f"Fotobestand ontbreekt in het archief: {source.name}")
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "L"):
                background = Image.new("RGB", img.size, "white")
                if img.mode in ("RGBA", "LA", "P"):
                    rgba = img.convert("RGBA")
                    background.paste(rgba, mask=rgba.split()[-1])
                else:
                    background.paste(img.convert("RGB"))
                img = background
            else:
                img = img.convert("RGB")
            # Nieuw beeld zonder metadata (geen EXIF, geen GPS-locatie).
            clean = Image.new("RGB", img.size)
            clean.paste(img)
            quality = 92
            while True:
                buffer = io.BytesIO()
                clean.save(buffer, "JPEG", quality=quality, optimize=True)
                if buffer.tell() <= MAX_UPLOAD_BYTES or quality <= 60:
                    break
                quality -= 8
            while buffer.tell() > MAX_UPLOAD_BYTES:
                clean = clean.resize((int(clean.width * 0.85), int(clean.height * 0.85)), Image.LANCZOS)
                buffer = io.BytesIO()
                clean.save(buffer, "JPEG", quality=quality, optimize=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(buffer.getvalue())
        return target
