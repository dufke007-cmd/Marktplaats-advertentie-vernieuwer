"""De plaatsingsassistent: alles klaar om de advertentie zelf op Marktplaats te plaatsen.

De app plaatst niets zelf (dat staan de voorwaarden van Marktplaats niet toe).
Je kopieert de velden met één klik, sleept de foto's in één keer naar Marktplaats
en klikt daar zelf op "Plaats advertentie".
"""

from __future__ import annotations

from PySide6.QtCore import QMimeData, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDrag, QIcon, QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ..core import Archive
from ..marktplaats.links import PLACE_AD_URL, ad_url
from ..relist import NeedsConfirmation, PreparedAd, Relister, RelistError
from .common import ask, copy_text, inform, open_folder, open_url, warn


class PhotoDragStrip(QListWidget):
    """Toont de klaargezette foto's. Sleep de strook naar Marktplaats om alle foto's tegelijk te uploaden."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.files = []
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setFlow(QListWidget.Flow.LeftToRight)
        self.setWrapping(False)
        self.setIconSize(QSize(84, 84))
        self.setFixedHeight(130)
        self.setDragEnabled(True)
        self.setToolTip("Sleep deze foto's in één keer naar het fotovak op Marktplaats")

    def set_files(self, files) -> None:
        self.files = list(files)
        self.clear()
        for file in self.files:
            item = QListWidgetItem(QIcon(QPixmap(str(file)).scaled(84, 84, Qt.AspectRatioMode.KeepAspectRatio,
                                                                  Qt.TransformationMode.SmoothTransformation)),
                                   file.stem)
            self.addItem(item)

    def startDrag(self, supported_actions):  # noqa: N802
        if not self.files:
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(f)) for f in self.files])  # altijd alle foto's, in volgorde
        drag = QDrag(self)
        drag.setMimeData(mime)
        first = QPixmap(str(self.files[0]))
        if not first.isNull():
            drag.setPixmap(first.scaled(90, 90, Qt.AspectRatioMode.KeepAspectRatio))
        drag.exec(Qt.DropAction.CopyAction)


class RelistDialog(QDialog):
    def __init__(self, archive: Archive, ad_ids: list[int], parent=None):
        super().__init__(parent)
        self.archive = archive
        self.relister = Relister(archive)
        self.ad_ids = list(ad_ids)
        self.index = 0
        self.prepared: dict[int, PreparedAd] = {}
        self.skipped: dict[int, str] = {}
        self.changed = False
        self.setWindowTitle("Opnieuw plaatsen — plaatsingsassistent")
        self.resize(980, 860)

        outer = QVBoxLayout(self)
        self.header = QLabel()
        self.header.setProperty("heading", True)
        self.header.setWordWrap(True)
        outer.addWidget(self.header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        scroll.setWidget(self.body)
        outer.addWidget(scroll, 1)

        nav = QHBoxLayout()
        self.prev_button = QPushButton("← Vorige")
        self.prev_button.clicked.connect(lambda: self._go(self.index - 1))
        self.next_button = QPushButton("Volgende →")
        self.next_button.clicked.connect(lambda: self._go(self.index + 1))
        self.cancel_button = QPushButton("Klaarzetten annuleren")
        self.cancel_button.clicked.connect(self._cancel_current)
        close = QPushButton("Sluiten")
        close.clicked.connect(self.accept)
        nav.addWidget(self.prev_button)
        nav.addWidget(self.next_button)
        nav.addStretch()
        nav.addWidget(self.cancel_button)
        nav.addWidget(close)
        outer.addLayout(nav)

    # --------------------------------------------------------- voorbereiden
    def prepare_all(self) -> bool:
        """Zet alle gekozen advertenties klaar. Geeft False als er niets klaar te zetten viel."""
        for ad_id in self.ad_ids:
            self._prepare_one(ad_id)
        self.ad_ids = [a for a in self.ad_ids if a in self.prepared]
        if self.skipped:
            lines = [f"• {self.archive.db.get_ad(a).title}: {reason}" for a, reason in self.skipped.items()]
            warn(self, "Niet klaargezet", "Deze advertenties zijn niet klaargezet:\n\n" + "\n".join(lines))
        if not self.ad_ids:
            return False
        self._go(0)
        return True

    def _prepare_one(self, ad_id: int) -> None:
        title = self.archive.db.get_ad(ad_id).title
        try:
            self.prepared[ad_id] = self.relister.prepare(ad_id)
            self.changed = True
            return
        except NeedsConfirmation as exc:
            online = self.relister.check_online(exc.listing)
            if online is True:
                extra = ("\n\nDe app heeft net gekeken: de oude advertentie staat NOG ONLINE. "
                         "Verleng hem of verwijder hem eerst op Marktplaats.")
            elif online is False:
                extra = "\n\nDe app heeft net gekeken: de oude advertentie lijkt niet meer online te staan."
            else:
                extra = "\n\nDe app kon niet controleren of de oude advertentie nog online staat."
            question = f"„{title}”\n\n{exc}{extra}\n\nDoorgaan met klaarzetten?"
            if online is True:
                question += " (Alleen als je de oude advertentie nu verwijdert.)"
            if ask(self, "Oude advertentie nog actief?", question, yes="Ja, doorgaan", no="Nee, overslaan"):
                try:
                    self.prepared[ad_id] = self.relister.prepare(ad_id, old_confirmed_ended=True)
                    self.changed = True
                except RelistError as inner:
                    self.skipped[ad_id] = str(inner)
            else:
                self.skipped[ad_id] = "overgeslagen (oude advertentie nog actief)"
        except RelistError as exc:
            self.skipped[ad_id] = str(exc)

    # ------------------------------------------------------------- weergave
    def _go(self, index: int) -> None:
        if not self.ad_ids:
            self.accept()
            return
        self.index = max(0, min(index, len(self.ad_ids) - 1))
        self._render(self.prepared[self.ad_ids[self.index]])
        self.prev_button.setEnabled(self.index > 0)
        self.next_button.setEnabled(self.index < len(self.ad_ids) - 1)

    def _clear_body(self) -> None:
        while self.body_layout.count():
            item = self.body_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _step(self, text: str) -> None:
        label = QLabel(text)
        label.setProperty("step", True)
        label.setWordWrap(True)
        self.body_layout.addWidget(label)

    def _render(self, prepared: PreparedAd) -> None:
        self._clear_body()
        ad = prepared.ad
        self.header.setText(f"Advertentie {self.index + 1} van {len(self.ad_ids)}: {ad.title}")
        confirmed = prepared.listing.status.value != "pending"

        if prepared.warnings:
            frame = QFrame()
            frame.setProperty("warning", True)
            box = QVBoxLayout(frame)
            for w in prepared.warnings:
                label = QLabel("⚠ " + w)
                label.setWordWrap(True)
                box.addWidget(label)
            self.body_layout.addWidget(frame)

        self._step("Stap 1 — Open de plaatspagina van Marktplaats (je bent daar zelf ingelogd)")
        row = QHBoxLayout()
        open_place = QPushButton("Plaatspagina openen")
        open_place.setProperty("primary", True)
        open_place.clicked.connect(lambda: open_url(PLACE_AD_URL))
        row.addWidget(open_place)
        row.addStretch()
        self.body_layout.addLayout(row)

        self._step("Stap 2 — Kopieer de gegevens (klik op 'Kopieer' en plak met Ctrl+V)")
        grid = QGridLayout()
        for r, (label, value) in enumerate(prepared.fields):
            grid.addWidget(QLabel(label), r, 0, Qt.AlignmentFlag.AlignTop)
            if label == "Omschrijving":
                field = QPlainTextEdit(value)
                field.setReadOnly(True)
                field.setMinimumHeight(170)
            else:
                field = QLineEdit(value)
                field.setReadOnly(True)
                field.setCursorPosition(0)
            grid.addWidget(field, r, 1)
            button = QPushButton("Kopieer")
            button.clicked.connect(lambda _=False, v=value, b=button: self._copy(v, b))
            grid.addWidget(button, r, 2, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(1, 1)
        self.body_layout.addLayout(grid)

        self._step(f"Stap 3 — Foto's ({len(prepared.photo_files)}): sleep de strook hieronder in één keer naar "
                   "het fotovak op Marktplaats. Lukt slepen niet? Open de fotomap, selecteer alles (Ctrl+A) "
                   "en sleep vanuit daar.")
        strip = PhotoDragStrip()
        strip.set_files(prepared.photo_files)
        self.body_layout.addWidget(strip)
        row = QHBoxLayout()
        folder_button = QPushButton("Fotomap openen")
        folder_button.clicked.connect(lambda: open_folder(prepared.folder))
        row.addWidget(folder_button)
        row.addStretch()
        self.body_layout.addLayout(row)

        self._step("Stap 4 — Controleer alles op Marktplaats en klik daar zelf op 'Plaats advertentie'. "
                   "Plak daarna hier de link van de NIEUWE advertentie:")
        row = QHBoxLayout()
        link = QLineEdit()
        link.setPlaceholderText("https://link.marktplaats.nl/m… of https://www.marktplaats.nl/v/…")
        confirm = QPushButton("Bevestigen")
        confirm.setProperty("primary", True)
        confirm.clicked.connect(lambda: self._confirm(prepared, link.text()))
        link.returnPressed.connect(confirm.click)
        row.addWidget(link, 1)
        row.addWidget(confirm)
        self.body_layout.addLayout(row)
        if confirmed:
            link.setEnabled(False)
            confirm.setEnabled(False)
            done = QLabel(f"✓ Bevestigd: geplaatst als {prepared.listing.mp_item_id}")
            done.setStyleSheet("color: #1b5e20; font-weight: 600;")
            self.body_layout.addWidget(done)

        if prepared.old_listing and prepared.old_listing.mp_item_id:
            self._step("Stap 5 (optioneel) — Oude advertentie verwijderen op Marktplaats")
            row = QHBoxLayout()
            old = QPushButton(f"Oude advertentie openen ({prepared.old_listing.mp_item_id})")
            old_url = prepared.old_listing.url or ad_url(prepared.old_listing.mp_item_id)
            old.clicked.connect(lambda: open_url(old_url))
            row.addWidget(old)
            row.addStretch()
            self.body_layout.addLayout(row)
        self.body_layout.addStretch()
        self.cancel_button.setEnabled(not confirmed)

    # -------------------------------------------------------------- acties
    def _copy(self, value: str, button: QPushButton) -> None:
        copy_text(value)
        button.setText("Gekopieerd ✓")

        def reset() -> None:
            try:
                button.setText("Kopieer")
            except RuntimeError:  # knop bestaat niet meer (andere advertentie getoond)
                pass

        QTimer.singleShot(1500, reset)

    def _confirm(self, prepared: PreparedAd, text: str) -> None:
        try:
            listing = self.relister.confirm(prepared.listing.id, text)
        except RelistError as exc:
            warn(self, "Bevestigen", str(exc))
            return
        prepared.listing = listing
        self.changed = True
        message = f"Vastgelegd: „{prepared.ad.title}” staat nu online als {listing.mp_item_id}."
        if self.index < len(self.ad_ids) - 1:
            inform(self, "Bevestigd", message + "\n\nDoor naar de volgende advertentie.")
            self._go(self.index + 1)
        else:
            inform(self, "Bevestigd", message + "\n\nAlle advertenties zijn verwerkt.")
            self._render(prepared)

    def _cancel_current(self) -> None:
        ad_id = self.ad_ids[self.index]
        prepared = self.prepared[ad_id]
        if not ask(self, "Klaarzetten annuleren", f"Klaarzetten van „{prepared.ad.title}” annuleren?"):
            return
        try:
            self.relister.cancel(prepared.listing.id)
        except RelistError as exc:
            warn(self, "Annuleren", str(exc))
            return
        self.changed = True
        del self.prepared[ad_id]
        self.ad_ids.remove(ad_id)
        self._go(self.index)
