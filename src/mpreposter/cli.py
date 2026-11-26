"""Eenvoudige opdrachtregel, voor testen en voor gevorderden.

    mpreposter-cli import "https://link.marktplaats.nl/m1234567890 ..."
    mpreposter-cli lijst
    mpreposter-cli backup
"""

from __future__ import annotations

import argparse
import sys

from .backup import full_backup
from .core import Archive
from .importer import Importer
from .models import price_label
from .paths import AppPaths
from .status import all_overviews


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mpreposter-cli", description="Marktplaats Reposter (opdrachtregel)")
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="advertenties importeren via links of opgeslagen pagina's")
    imp.add_argument("bronnen", nargs="+", help="links/tekst, of paden naar opgeslagen .html-pagina's")
    sub.add_parser("lijst", help="alle advertenties met status tonen")
    sub.add_parser("backup", help="volledige back-up maken")
    args = parser.parse_args(argv)

    archive = Archive(AppPaths.default())
    try:
        if args.command == "import":
            importer = Importer(archive)
            pages = [b for b in args.bronnen if b.lower().endswith((".html", ".htm"))]
            text = "\n".join(b for b in args.bronnen if b not in pages)
            outcomes = importer.import_text(text, progress=lambda d, t, m: print(f"[{d}/{t}] {m}")) if text else []
            outcomes += [importer.import_saved_page(p) for p in pages]
            for outcome in outcomes:
                print(outcome.summary)
            return 0 if all(o.ok for o in outcomes) else 1
        if args.command == "lijst":
            for o in all_overviews(archive):
                print(f"{o.ad.id:4d}  {o.status.value:15s} {o.expires_label:15s} "
                      f"{price_label(o.ad.price_cents, o.ad.price_type):>10s}  {o.ad.title}")
            return 0
        if args.command == "backup":
            print(full_backup(archive.db, archive.paths))
            return 0
    finally:
        archive.close()
    return 1


if __name__ == "__main__":
    sys.exit(main())
