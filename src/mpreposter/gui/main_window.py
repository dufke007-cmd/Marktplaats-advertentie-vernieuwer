"""Hoofdscherm: overzicht van alle advertenties met filters en acties."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMainWindow, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from .. import APP_NAME, __version__
from ..backup import full_backup
from ..core import Archive
from ..marktplaats.links import ad_url
from ..models import price_label
from ..relist import Relister, RelistError
from ..status import Action, AdStatus, Overview, all_overviews
from .ad_dialog import AdDialog
from .common import ask, inform, open_folder, open_url, status_colors, warn
from .import_dialog import ImportDialog
from .relist_dialog import RelistDialog
from .settings_dialog import SettingsDialog

FILTERS = [
    ("all", "Alle"),
    ("expiring", "Bijna verlopen"),
    ("expired", "Verlopen"),
    ("active", "Actief"),
    ("pending", "Klaargezet"),
    ("relisted", "Eerder opnieuw geplaatst"),
    ("attention", "Aandacht nodig"),
    ("done", "Verkocht / archief"),
]

EXPIRY_FILTERS = [("Verloopt: alles", None), ("binnen 1 dag", 1), ("binnen 3 dagen", 3),
                  ("binnen 7 dagen", 7), ("binnen 14 dagen", 14)]

COLUMNS = ["", "Advertentie", "Categorie", "Prijs", "Status", "Verloopt", "Verlengd", "Actie"]


def matches_filter(o: Overview, key: str) -> bool:
    if key == "all":
        return o.status not in (AdStatus.SOLD, AdStatus.ARCHIVED)
    if key == "expiring":
        return o.status == AdStatus.EXPIRING
    if key == "expired":
        return o.status == AdStatus.EXPIRED
    if key == "active":
        return o.status in (AdStatus.ACTIVE, AdStatus.EXPIRING)
    if key == "pending":
        return o.status == AdStatus.PENDING
    if key == "relisted":
        return o.times_relisted > 0
    if key == "attention":
        return o.needs_attention
    if key == "done":
        return o.status in (AdStatus.SOLD, AdStatus.ARCHIVED)
    return True


class MainWindow(QMainWindow):
    def __init__(self, archive: Archive):
        super().__init__()
        self.archive = archive
        self.relister = Relister(archive)
        self.overviews: list[Overview] = []
        self.visible: list[Overview] = []
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1320, 820)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        top = QHBoxLayout()
        heading = QLabel("Mijn advertenties")
        heading.setProperty("heading", True)
        top.addWidget(heading)
        top.addStretch()
        import_button = QPushButton("＋ Advertenties importeren")
        import_button.setProperty("primary", True)
        import_button.clicked.connect(self.import_ads)
        top.addWidget(import_button)
        layout.addLayout(top)

        filters = QHBoxLayout()
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.filter_buttons: dict[str, QPushButton] = {}
        for key, label in FILTERS:
            button = QPushButton(label)
            button.setCheckable(True)
            button.setProperty("filter", True)
            button.clicked.connect(self.apply_filters)
            self.filter_group.addButton(button)
            self.filter_buttons[key] = button
            filters.addWidget(button)
        self.filter_buttons["all"].setChecked(True)
        filters.addStretch()
        layout.addLayout(filters)

        search_row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Zoek op titel…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filters)
        self.category_filter = QComboBox()
        self.category_filter.currentIndexChanged.connect(self.apply_filters)
        self.expiry_filter = QComboBox()
        for label, days in EXPIRY_FILTERS:
            self.expiry_filter.addItem(label, days)
        self.expiry_filter.currentIndexChanged.connect(self.apply_filters)
        search_row.addWidget(self.search, 2)
        search_row.addWidget(self.category_filter, 1)
        search_row.addWidget(self.expiry_filter)
        layout.addLayout(search_row)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(68)
        self.table.setIconSize(QSize(60, 60))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(lambda row, _col: self.view_ad(self.visible[row].ad.id))
        self.table.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.selection_label = QLabel()
        self.selection_label.setProperty("hint", True)
        actions.addWidget(self.selection_label)
        actions.addStretch()
        self.view_button = QPushButton("Bekijken / bewerken")
        self.view_button.clicked.connect(lambda: self.view_ad(self.selected()[0].ad.id))
        self.duplicate_button = QPushButton("Dupliceren")
        self.duplicate_button.clicked.connect(self.duplicate)
        self.renewed_button = QPushButton("Verlengd ✓")
        self.renewed_button.setToolTip("Heb je de advertentie op Marktplaats verlengd? Leg het hier vast.")
        self.renewed_button.clicked.connect(self.mark_renewed)
        self.sold_button = QPushButton("Verkocht")
        self.sold_button.clicked.connect(self.mark_sold)
        self.relist_button = QPushButton("Opnieuw klaarzetten")
        self.relist_button.setProperty("primary", True)
        self.relist_button.clicked.connect(lambda: self.relist([o.ad.id for o in self.selected()]))
        for b in (self.view_button, self.duplicate_button, self.renewed_button, self.sold_button, self.relist_button):
            actions.addWidget(b)
        layout.addLayout(actions)

        bottom = QHBoxLayout()
        prepared_folder = QPushButton("Map 'Klaargezet' openen")
        prepared_folder.clicked.connect(lambda: open_folder(self.archive.paths.prepared))
        backup_button = QPushButton("Back-up maken")
        backup_button.clicked.connect(self.make_backup)
        settings_button = QPushButton("Instellingen")
        settings_button.clicked.connect(self.open_settings)
        bottom.addWidget(prepared_folder)
        bottom.addWidget(backup_button)
        bottom.addWidget(settings_button)
        bottom.addStretch()
        self.data_label = QLabel(f"Gegevens: {self.archive.paths.root}")
        self.data_label.setProperty("hint", True)
        bottom.addWidget(self.data_label)
        layout.addLayout(bottom)

        self.refresh()

    # ------------------------------------------------------------ gegevens
    def refresh(self) -> None:
        self.overviews = all_overviews(self.archive)
        counts = {key: sum(1 for o in self.overviews if matches_filter(o, key)) for key, _ in FILTERS}
        for key, label in FILTERS:
            self.filter_buttons[key].setText(f"{label} ({counts[key]})")
        current = self.category_filter.currentData()
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("Alle categorieën", None)
        for cat in sorted({o.ad.category_path for o in self.overviews if o.ad.category_path}):
            self.category_filter.addItem(cat, cat)
        index = self.category_filter.findData(current)
        self.category_filter.setCurrentIndex(index if index >= 0 else 0)
        self.category_filter.blockSignals(False)
        self.apply_filters()

    def apply_filters(self) -> None:
        key = next((k for k, b in self.filter_buttons.items() if b.isChecked()), "all")
        text = self.search.text().strip().lower()
        category = self.category_filter.currentData()
        within = self.expiry_filter.currentData()
        rows = []
        for o in self.overviews:
            if not matches_filter(o, key):
                continue
            if text and text not in o.ad.title.lower():
                continue
            if category and o.ad.category_path != category:
                continue
            if within is not None and (o.days_left is None or o.days_left < 0 or o.days_left > within):
                continue
            rows.append(o)
        order = {AdStatus.EXPIRED: 0, AdStatus.EXPIRING: 1, AdStatus.PENDING: 2, AdStatus.ACTIVE: 3,
                 AdStatus.CONCEPT: 4, AdStatus.SOLD: 5, AdStatus.ARCHIVED: 6}
        rows.sort(key=lambda o: (order[o.status], o.days_left if o.days_left is not None else 9999,
                                 o.ad.title.lower()))
        self.visible = rows
        self._fill_table()

    def _fill_table(self) -> None:
        self.table.setRowCount(0)
        for row, o in enumerate(self.visible):
            self.table.insertRow(row)
            thumb_item = QTableWidgetItem()
            if o.photos:
                thumb = self.archive.photos.thumbnail_for(o.photos[0])
                if thumb:
                    thumb_item.setIcon(QIcon(QPixmap(str(thumb))))
            self.table.setItem(row, 0, thumb_item)
            title = o.ad.title + (f"\n⚠ {', '.join(o.attention)}" if o.attention else "")
            title_item = QTableWidgetItem(title)
            title_item.setToolTip(o.ad.title)
            self.table.setItem(row, 1, title_item)
            self.table.setItem(row, 2, QTableWidgetItem(o.ad.category_path))
            self.table.setItem(row, 3, QTableWidgetItem(price_label(o.ad.price_cents, o.ad.price_type)))
            status_item = QTableWidgetItem(o.status.value)
            fg, bg = status_colors(o.status)
            status_item.setForeground(fg)
            status_item.setBackground(bg)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 4, status_item)
            self.table.setItem(row, 5, QTableWidgetItem(o.expires_label))
            self.table.setItem(row, 6, QTableWidgetItem(o.renewals_label))
            button = QPushButton(o.action.value)
            if o.action in (Action.RELIST, Action.CONFIRM, Action.RENEW, Action.PREPARE):
                button.setProperty("primary", True)
            button.clicked.connect(lambda _=False, ov=o: self.run_action(ov))
            self.table.setCellWidget(row, 7, button)
        self._update_buttons()

    def selected(self) -> list[Overview]:
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        return [self.visible[r] for r in rows if r < len(self.visible)]

    def _update_buttons(self) -> None:
        selection = self.selected()
        n = len(selection)
        self.selection_label.setText(f"{n} geselecteerd" if n else "Selecteer één of meer advertenties "
                                     "(Ctrl of Shift ingedrukt houden voor meerdere).")
        self.view_button.setEnabled(n == 1)
        self.duplicate_button.setEnabled(n == 1)
        self.renewed_button.setEnabled(n >= 1)
        self.sold_button.setEnabled(n >= 1)
        self.relist_button.setEnabled(n >= 1)
        self.relist_button.setText(f"Opnieuw klaarzetten ({n})" if n > 1 else "Opnieuw klaarzetten")

    # -------------------------------------------------------------- acties
    def run_action(self, o: Overview) -> None:
        if o.action in (Action.CONFIRM, Action.RELIST, Action.PREPARE):
            self.relist([o.ad.id])
        elif o.action == Action.RENEW:
            self.renew_flow(o)
        elif o.action == Action.LAST_PERIOD:
            inform(self, "Laatste periode",
                   f"„{o.ad.title}” is al {o.renewals} keer verlengd; verlengen kan niet meer.\n\n"
                   "Zodra hij verlopen is, staat hij bij 'Verlopen' en zet je hem met één klik opnieuw klaar. "
                   "Alles staat veilig in het archief.")
        else:
            self.view_ad(o.ad.id)

    def renew_flow(self, o: Overview) -> None:
        if o.current and o.current.mp_item_id:
            open_url(o.current.url or ad_url(o.current.mp_item_id))
        if ask(self, "Verlengen",
               f"Verleng „{o.ad.title}” op Marktplaats (de advertentie is in je browser geopend; "
               "kies daar 'Advertentie verlengen').\n\nHeb je hem verlengd?",
               yes="Ja, verlengd", no="Nog niet"):
            try:
                self.relister.mark_renewed(o.ad.id)
            except RelistError as exc:
                warn(self, "Verlengen", str(exc))
            self.refresh()

    def import_ads(self) -> None:
        dialog = ImportDialog(self.archive.paths, self)
        dialog.exec()
        self.refresh()

    def view_ad(self, ad_id: int) -> None:
        AdDialog(self.archive, ad_id, self).exec()
        self.refresh()

    def duplicate(self) -> None:
        o = self.selected()[0]
        copy = self.relister.duplicate(o.ad.id)
        self.refresh()
        self.view_ad(copy.id)

    def mark_renewed(self) -> None:
        problems = []
        for o in self.selected():
            try:
                self.relister.mark_renewed(o.ad.id)
            except RelistError as exc:
                problems.append(f"• {o.ad.title}: {exc}")
        if problems:
            warn(self, "Verlengd", "\n".join(problems))
        self.refresh()

    def mark_sold(self) -> None:
        selection = self.selected()
        if ask(self, "Verkocht", f"{len(selection)} advertentie(s) markeren als verkocht?\n"
               "Ze blijven bewaard in het archief (filter 'Verkocht / archief')."):
            for o in selection:
                self.relister.mark_sold(o.ad.id)
            self.refresh()

    def relist(self, ad_ids: list[int]) -> None:
        if not ad_ids:
            return
        dialog = RelistDialog(self.archive, ad_ids, self)
        if dialog.prepare_all():
            dialog.exec()
        self.refresh()

    def make_backup(self) -> None:
        target = full_backup(self.archive.db, self.archive.paths)
        if ask(self, "Back-up gemaakt", f"De back-up is opgeslagen:\n{target}\n\nMap openen?"):
            open_folder(target.parent)

    def open_settings(self) -> None:
        if SettingsDialog(self.archive, self).exec():
            self.refresh()
