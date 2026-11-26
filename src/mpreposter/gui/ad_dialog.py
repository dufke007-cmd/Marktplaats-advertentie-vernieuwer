"""Venster "Advertentie bekijken / bewerken", met fotobeheer en geschiedenis."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QDate, QLocale, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ..core import Archive
from ..marktplaats.links import ad_url
from ..models import PRICE_TYPES, ListingStatus
from ..photos import PhotoError
from ..relist import Relister
from .common import ask, local_date, open_folder, open_url, warn

LISTING_STATUS_LABELS = {
    ListingStatus.PENDING: "Klaargezet",
    ListingStatus.ACTIVE: "Actief",
    ListingStatus.ENDED: "Afgesloten",
    ListingStatus.CANCELLED: "Geannuleerd",
}
IMAGE_FILTER = "Foto's (*.jpg *.jpeg *.png *.webp *.bmp)"


class PhotoList(QListWidget):
    """Fotogalerij: slepen om de volgorde te wijzigen, foto's uit Verkenner erin slepen om toe te voegen."""

    def __init__(self, on_files_dropped, parent=None):
        super().__init__(parent)
        self.on_files_dropped = on_files_dropped
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(130, 130))
        self.setGridSize(QSize(150, 170))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Snap)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAcceptDrops(True)
        self.setWordWrap(True)

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls() and event.source() is None:
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls() and event.source() is None:
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls() and event.source() is None:
            files = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
            self.on_files_dropped(files)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class AdDialog(QDialog):
    def __init__(self, archive: Archive, ad_id: int, parent=None):
        super().__init__(parent)
        self.archive = archive
        self.relister = Relister(archive)
        self.ad = archive.db.get_ad(ad_id)
        self.changed = False
        self.setWindowTitle(f"Advertentie: {self.ad.title}")
        self.resize(1180, 820)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        tabs.addTab(self._build_edit_tab(), "Advertentie")
        tabs.addTab(self._build_history_tab(), "Plaatsingen en geschiedenis")

        buttons = QHBoxLayout()
        open_button = QPushButton("Open op Marktplaats")
        open_button.clicked.connect(self._open_current)
        buttons.addWidget(open_button)
        buttons.addStretch()
        save = QPushButton("Opslaan")
        save.setProperty("primary", True)
        save.clicked.connect(self._save)
        cancel = QPushButton("Sluiten zonder opslaan")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        self._load_photos()

    # ---------------------------------------------------------- tabblad 1
    def _build_edit_tab(self) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)

        form_box = QGroupBox("Gegevens")
        form = QFormLayout(form_box)
        self.title_edit = QLineEdit(self.ad.title)
        self.title_count = QLabel()
        self.title_edit.textChanged.connect(self._update_counts)
        title_row = QHBoxLayout()
        title_row.addWidget(self.title_edit)
        title_row.addWidget(self.title_count)
        form.addRow("Titel", title_row)

        self.price_type = QComboBox()
        for key, label in PRICE_TYPES.items():
            self.price_type.addItem(label, key)
        index = self.price_type.findData(self.ad.price_type)
        if index < 0:
            self.price_type.addItem(self.ad.price_type, self.ad.price_type)
            index = self.price_type.count() - 1
        self.price_type.setCurrentIndex(index)
        self.price = QDoubleSpinBox()
        self.price.setLocale(QLocale("nl_NL"))  # € 29,00
        self.price.setRange(0, 1_000_000)
        self.price.setDecimals(2)
        self.price.setPrefix("€ ")
        self.price.setSpecialValueText("geen prijs")
        self.price.setValue((self.ad.price_cents or 0) / 100)
        price_row = QHBoxLayout()
        price_row.addWidget(self.price_type)
        price_row.addWidget(self.price)
        form.addRow("Prijs", price_row)

        self.parent_category = QLineEdit(self.ad.parent_category_name)
        self.category = QLineEdit(self.ad.category_name)
        cat_row = QHBoxLayout()
        cat_row.addWidget(self.parent_category)
        cat_row.addWidget(QLabel(">"))
        cat_row.addWidget(self.category)
        form.addRow("Categorie", cat_row)
        self.delivery = QLineEdit(self.ad.delivery)
        form.addRow("Levering", self.delivery)

        self.attributes = QTableWidget(0, 2)
        self.attributes.setHorizontalHeaderLabels(["Kenmerk", "Waarde"])
        self.attributes.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.attributes.verticalHeader().setVisible(False)
        self.attributes.setMaximumHeight(170)
        for label, value in self.ad.attributes:
            self._add_attribute_row(label, value)
        attr_buttons = QHBoxLayout()
        add_attr = QPushButton("Kenmerk toevoegen")
        add_attr.clicked.connect(lambda: self._add_attribute_row("", ""))
        del_attr = QPushButton("Kenmerk verwijderen")
        del_attr.clicked.connect(lambda: self.attributes.removeRow(self.attributes.currentRow()))
        attr_buttons.addWidget(add_attr)
        attr_buttons.addWidget(del_attr)
        attr_buttons.addStretch()
        attr_box = QVBoxLayout()
        attr_box.addWidget(self.attributes)
        attr_box.addLayout(attr_buttons)
        form.addRow("Kenmerken", attr_box)

        self.description = QPlainTextEdit(self.ad.description)
        self.description.textChanged.connect(self._update_counts)
        self.description_count = QLabel()
        desc_box = QVBoxLayout()
        desc_box.addWidget(self.description)
        desc_box.addWidget(self.description_count)
        form.addRow("Omschrijving", desc_box)

        self.notes = QPlainTextEdit(self.ad.notes)
        self.notes.setPlaceholderText("Eigen notities (worden niet op Marktplaats geplaatst)")
        self.notes.setMaximumHeight(70)
        form.addRow("Notities", self.notes)
        grid.addWidget(form_box, 0, 0)

        photo_box = QGroupBox("Foto's (sleep om de volgorde te wijzigen)")
        photo_layout = QVBoxLayout(photo_box)
        self.photo_list = PhotoList(self._add_photo_files)
        self.photo_list.itemDoubleClicked.connect(self._open_photo)
        self.photo_list.model().rowsMoved.connect(self._renumber_photos)
        photo_layout.addWidget(self.photo_list)
        self.photo_info = QLabel()
        self.photo_info.setProperty("hint", True)
        photo_layout.addWidget(self.photo_info)
        photo_buttons = QHBoxLayout()
        add_photos = QPushButton("Foto's toevoegen…")
        add_photos.clicked.connect(self._choose_photos)
        remove_photos = QPushButton("Verwijderen")
        remove_photos.clicked.connect(self._remove_photos)
        open_photo = QPushButton("Groot bekijken")
        open_photo.clicked.connect(lambda: self._open_photo(self.photo_list.currentItem()))
        for b in (add_photos, remove_photos, open_photo):
            photo_buttons.addWidget(b)
        photo_layout.addLayout(photo_buttons)
        grid.addWidget(photo_box, 0, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        self._update_counts()
        return page

    def _add_attribute_row(self, label: str, value: str) -> None:
        row = self.attributes.rowCount()
        self.attributes.insertRow(row)
        self.attributes.setItem(row, 0, QTableWidgetItem(label))
        self.attributes.setItem(row, 1, QTableWidgetItem(value))

    def _update_counts(self) -> None:
        limit = self.archive.settings.title_max_chars
        n = len(self.title_edit.text())
        self.title_count.setText(f"{n}/{limit}")
        self.title_count.setStyleSheet("color: #b71c1c; font-weight: 600;" if n > limit else "color: #546e7a;")
        self.description_count.setText(f"{len(self.description.toPlainText())} tekens")
        self.description_count.setProperty("hint", True)

    # -------------------------------------------------------------- foto's
    def _load_photos(self) -> None:
        self.photo_list.clear()
        for photo in self.archive.db.get_ad_photos(self.ad.id):
            self._append_photo_item(photo)
        self._renumber_photos()

    def _append_photo_item(self, photo) -> None:
        item = QListWidgetItem()
        thumb = self.archive.photos.thumbnail_for(photo)
        if thumb:
            item.setIcon(QIcon(QPixmap(str(thumb))))
        else:
            item.setText("ontbreekt!")
        item.setData(Qt.ItemDataRole.UserRole, photo.id)
        item.setToolTip(f"{photo.width}×{photo.height} px, {photo.size_bytes // 1024} kB, bron: {photo.source}")
        self.photo_list.addItem(item)

    def _renumber_photos(self, *args) -> None:
        missing = 0
        for row in range(self.photo_list.count()):
            item = self.photo_list.item(row)
            photo = self.archive.db.get_photo(item.data(Qt.ItemDataRole.UserRole))
            exists = self.archive.photos.exists(photo)
            missing += 0 if exists else 1
            item.setText(f"{row + 1:02d}" + ("" if exists else " — ontbreekt!"))
        text = f"{self.photo_list.count()} foto's."
        if missing:
            text += f" Let op: {missing} bestand(en) ontbreken in het archief."
        text += " Dubbelklik om groot te bekijken."
        self.photo_info.setText(text)

    def _choose_photos(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Foto's toevoegen", "", IMAGE_FILTER)
        self._add_photo_files([Path(f) for f in files])

    def _add_photo_files(self, files: list[Path]) -> None:
        present = {self.photo_list.item(r).data(Qt.ItemDataRole.UserRole) for r in range(self.photo_list.count())}
        problems = []
        for file in files:
            try:
                photo = self.archive.photos.add_file(file)
            except (OSError, PhotoError) as exc:
                problems.append(f"{file.name}: {exc}")
                continue
            if photo.id in present:
                problems.append(f"{file.name}: deze foto zit al in de advertentie.")
                continue
            similar = [p for p, _ in self.archive.photos.find_similar(photo) if p.id in present]
            if similar:
                problems.append(f"{file.name}: lijkt sterk op een foto die al in de advertentie zit (toch toegevoegd).")
            self._append_photo_item(photo)
            present.add(photo.id)
        self._renumber_photos()
        if problems:
            warn(self, "Foto's toevoegen", "\n".join(problems))

    def _remove_photos(self) -> None:
        items = self.photo_list.selectedItems()
        if not items:
            return
        if ask(self, "Foto's verwijderen", f"{len(items)} foto('s) uit deze advertentie halen?\n"
               "De bestanden blijven bewaard in het fotoarchief."):
            for item in items:
                self.photo_list.takeItem(self.photo_list.row(item))
            self._renumber_photos()

    def _open_photo(self, item) -> None:
        if item is None:
            return
        photo = self.archive.db.get_photo(item.data(Qt.ItemDataRole.UserRole))
        path = self.archive.photos.path_for(photo)
        if path.exists():
            open_folder(path)

    # ---------------------------------------------------------- tabblad 2
    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("Plaatsingen op Marktplaats"))
        self.listings = QTableWidget(0, 7)
        self.listings.setHorizontalHeaderLabels(["Advertentienummer", "Status", "Geplaatst", "Verloopt",
                                                 "Verlengd", "Herkomst", "Opmerking"])
        self.listings.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.listings.horizontalHeader().setStretchLastSection(True)
        self.listings.verticalHeader().setVisible(False)
        self.listings.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.listings.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.listings)

        dates_box = QGroupBox("Verloopdatum van de huidige plaatsing corrigeren")
        dates = QHBoxLayout(dates_box)
        self.expiry_edit = QDateEdit()
        self.expiry_edit.setCalendarPopup(True)
        self.expiry_edit.setDisplayFormat("dd-MM-yyyy")
        self.renewals_edit = QSpinBox()
        self.renewals_edit.setRange(0, 20)
        apply_dates = QPushButton("Toepassen")
        apply_dates.clicked.connect(self._apply_dates)
        dates.addWidget(QLabel("Verloopt op"))
        dates.addWidget(self.expiry_edit)
        dates.addWidget(QLabel("Aantal keer verlengd"))
        dates.addWidget(self.renewals_edit)
        dates.addWidget(apply_dates)
        dates.addStretch()
        self.dates_box = dates_box
        layout.addWidget(dates_box)

        layout.addWidget(QLabel("Geschiedenis"))
        self.events = QListWidget()
        layout.addWidget(self.events)
        self._load_history()
        return page

    def _current_listing(self):
        return next((l for l in reversed(self.archive.db.listings_for_ad(self.ad.id))
                     if l.status == ListingStatus.ACTIVE), None)

    def _load_history(self) -> None:
        listings = self.archive.db.listings_for_ad(self.ad.id)
        self.listings.setRowCount(0)
        for listing in listings:
            row = self.listings.rowCount()
            self.listings.insertRow(row)
            values = [listing.mp_item_id or "—", LISTING_STATUS_LABELS[listing.status], local_date(listing.placed_at),
                      local_date(listing.expires_at), str(listing.renewals),
                      "opnieuw geplaatst" if listing.origin == "relist" else "geïmporteerd", listing.end_reason]
            for col, value in enumerate(values):
                self.listings.setItem(row, col, QTableWidgetItem(value))
        current = self._current_listing()
        self.dates_box.setEnabled(current is not None)
        if current and current.expires_at:
            local = current.expires_at.astimezone()
            self.expiry_edit.setDate(QDate(local.year, local.month, local.day))
            self.renewals_edit.setValue(current.renewals)
        self.events.clear()
        for event in reversed(self.archive.db.events_for_ad(self.ad.id)):
            self.events.addItem(f"{local_date(event.created_at, with_time=True)}  —  {event.message}")
        for revision in reversed(self.archive.db.revisions(self.ad.id)):
            self.events.addItem(f"{local_date(revision['created_at'], with_time=True)}  —  versie opgeslagen "
                                f"({revision['reason']})")

    def _apply_dates(self) -> None:
        current = self._current_listing()
        if current is None:
            return
        qdate = self.expiry_edit.date()
        # Einde van de gekozen dag in de lokale tijdzone, opgeslagen als UTC.
        end_of_day = datetime(qdate.year(), qdate.month(), qdate.day(), 23, 59).astimezone()
        expires = end_of_day.astimezone(timezone.utc)
        self.relister.set_listing_dates(current.id, expires, self.renewals_edit.value())
        self.changed = True
        self._load_history()

    def _open_current(self) -> None:
        current = self._current_listing()
        if current and current.mp_item_id:
            open_url(current.url or ad_url(current.mp_item_id))
        else:
            warn(self, "Open op Marktplaats", "Deze advertentie staat volgens het archief niet online.")

    # ------------------------------------------------------------- opslaan
    def _save(self) -> None:
        ad = self.ad
        ad.title = self.title_edit.text().strip()
        ad.price_type = self.price_type.currentData()
        value = self.price.value()
        ad.price_cents = round(value * 100) if value > 0 else None
        ad.parent_category_name = self.parent_category.text().strip()
        ad.category_name = self.category.text().strip()
        ad.delivery = self.delivery.text().strip()
        attributes = []
        for row in range(self.attributes.rowCount()):
            label = (self.attributes.item(row, 0).text() if self.attributes.item(row, 0) else "").strip()
            val = (self.attributes.item(row, 1).text() if self.attributes.item(row, 1) else "").strip()
            if label or val:
                attributes.append((label, val))
        ad.attributes = attributes
        ad.description = self.description.toPlainText().strip()
        ad.notes = self.notes.toPlainText().strip()
        if not ad.title:
            warn(self, "Opslaan", "De titel mag niet leeg zijn.")
            return
        photo_ids = [self.photo_list.item(r).data(Qt.ItemDataRole.UserRole) for r in range(self.photo_list.count())]
        db = self.archive.db
        self.archive.snapshot("voor-bewerken")
        with db.transaction():
            changed = db.update_ad(ad, reason="bewerkt")
            if photo_ids != [p.id for p in db.get_ad_photos(ad.id)]:
                db.set_ad_photos(ad.id, photo_ids)
                db.log("fotos", f"Foto's gewijzigd ({len(photo_ids)} foto's)", ad_id=ad.id)
                changed = True
            if changed:
                db.log("bewerkt", "Advertentie bewerkt", ad_id=ad.id)
        self.changed = self.changed or changed
        self.accept()
