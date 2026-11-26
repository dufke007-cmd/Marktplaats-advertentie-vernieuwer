"""Back-ups van de database.

* ``snapshot``: snelle momentopname van de database vóór elke ingrijpende actie
  (import, klaarzetten, bevestigen, verwijderen). De laatste 20 blijven bewaard.
* ``full_backup``: zip met database en alle foto's (handmatig of dagelijks).

Foto's in het archief worden nooit overschreven, dus een database-momentopname
is genoeg om een vergissing terug te draaien.
"""

from __future__ import annotations

import re
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

from .db import Database
from .paths import AppPaths

KEEP_SNAPSHOTS = 20


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _safe(reason: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", reason.lower()).strip("-")[:40] or "backup"


def snapshot(db: Database, paths: AppPaths, reason: str) -> Path:
    folder = paths.backups / "momentopnamen"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{_stamp()}-{_safe(reason)}.sqlite3"
    dest = sqlite3.connect(str(target))
    try:
        db.conn.backup(dest)
    finally:
        dest.close()
    snapshots = sorted(folder.glob("*.sqlite3"))
    for old in snapshots[:-KEEP_SNAPSHOTS]:
        old.unlink(missing_ok=True)
    return target


def full_backup(db: Database, paths: AppPaths, target_dir: Path | None = None) -> Path:
    target_dir = target_dir or (paths.backups / "volledig")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"marktplaats-reposter-backup-{_stamp()}.zip"
    db_copy = snapshot(db, paths, "volledige-backup")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(db_copy, "archief.sqlite3")
        for photo in paths.photos.rglob("*"):
            if photo.is_file() and not photo.name.endswith(".tmp"):
                zf.write(photo, Path("fotos") / photo.relative_to(paths.photos), compress_type=zipfile.ZIP_STORED)
    return target


def restore_snapshot(paths: AppPaths, snapshot_file: Path) -> None:
    """Zet een momentopname terug. De huidige database wordt eerst zelf veiliggesteld.

    Alleen aanroepen terwijl de database niet geopend is.
    """
    current = paths.database
    if current.exists():
        keep = paths.backups / "momentopnamen" / f"{_stamp()}-voor-herstel.sqlite3"
        keep.parent.mkdir(parents=True, exist_ok=True)
        keep.write_bytes(current.read_bytes())
    current.write_bytes(Path(snapshot_file).read_bytes())
