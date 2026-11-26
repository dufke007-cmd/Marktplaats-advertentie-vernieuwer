"""Rooktest van de vensters (zonder scherm, met het 'offscreen'-platform van Qt)."""

import os
from datetime import timedelta

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from mpreposter.importer import Importer  # noqa: E402
from mpreposter.models import ListingStatus, utcnow  # noqa: E402

from conftest import FakeAd  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield app


def test_windows_open_and_relist_flow(qapp, archive, fetcher):
    from mpreposter.gui.ad_dialog import AdDialog
    from mpreposter.gui.import_dialog import ImportDialog
    from mpreposter.gui.main_window import MainWindow
    from mpreposter.gui.relist_dialog import RelistDialog

    for n in range(3):
        fetcher.add(FakeAd(f"m300000000{n}", f"Testtrui {n}",
                           image_ids=[f"cafe{n}{i:03d}-0000-4000-8000-000000000000" for i in range(3)]))
    Importer(archive).import_text(" ".join(f"m300000000{n}" for n in range(3)))
    listing = archive.db.listings_for_ad(1)[0]
    listing.expires_at = utcnow() - timedelta(days=1)
    archive.db.update_listing(listing)

    window = MainWindow(archive)
    window.show()
    qapp.processEvents()
    assert window.table.rowCount() == 3
    assert window.filter_buttons["expired"].text() == "Verlopen (1)"

    dialog = AdDialog(archive, 2, window)
    assert dialog.photo_list.count() == 3
    dialog.title_edit.setText("Testtrui 1 aangepast")
    dialog._save()
    assert archive.db.get_ad(2).title == "Testtrui 1 aangepast"

    relist = RelistDialog(archive, [1], window)
    assert relist.prepare_all()
    assert relist.header.text().startswith("Advertentie 1 van 1")
    prepared = relist.prepared[1]
    assert prepared.listing.status == ListingStatus.PENDING
    assert [f.name for f in prepared.photo_files] == ["01.jpg", "02.jpg", "03.jpg"]
    # (Bevestigen toont een meldingsvenster; de logica daarachter is getest in test_import_relist.py.)

    window.refresh()
    assert window.filter_buttons["pending"].text() == "Klaargezet (1)"

    importer = ImportDialog(archive.paths, window)
    importer.text.setPlainText("https://link.marktplaats.nl/m1234567890?utm_source=android_social")
    assert importer.count_label.text() == "1 advertentie(s) herkend."
