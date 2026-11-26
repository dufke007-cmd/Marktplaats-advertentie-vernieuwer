"""Instellingen: looptijd, verlengingen, waarschuwingen en limieten."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QSpinBox, QVBoxLayout

from ..core import Archive


class SettingsDialog(QDialog):
    def __init__(self, archive: Archive, parent=None):
        super().__init__(parent)
        self.archive = archive
        self.setWindowTitle("Instellingen")
        settings = archive.settings
        layout = QVBoxLayout(self)
        form = QFormLayout()

        def spin(value: int, low: int, high: int, suffix: str = "") -> QSpinBox:
            box = QSpinBox()
            box.setRange(low, high)
            box.setValue(value)
            box.setSuffix(suffix)
            return box

        self.period = spin(settings.period_days, 1, 365, " dagen")
        self.renewals = spin(settings.max_renewals, 0, 20, " keer")
        self.warn = spin(settings.warn_days, 0, 60, " dagen vooraf")
        self.title_max = spin(settings.title_max_chars, 10, 500, " tekens")
        self.max_photos = spin(settings.max_photos, 1, 200, " foto's")
        form.addRow("Looptijd van een advertentie", self.period)
        form.addRow("Maximaal aantal keer verlengen", self.renewals)
        form.addRow("'Bijna verlopen' vanaf", self.warn)
        form.addRow("Waarschuwen als titel langer is dan", self.title_max)
        form.addRow("Waarschuwen bij meer dan", self.max_photos)
        layout.addLayout(form)
        note = QLabel("Standaard: 28 dagen looptijd en maximaal 3 keer verlengen. De titel- en fotolimiet "
                      "zijn niet officieel bevestigd door Marktplaats; pas ze aan als Marktplaats andere "
                      "grenzen hanteert.")
        note.setWordWrap(True)
        note.setProperty("hint", True)
        layout.addWidget(note)
        buttons = QDialogButtonBox()
        buttons.addButton("Opslaan", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Annuleren", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        settings = self.archive.settings
        settings.period_days = self.period.value()
        settings.max_renewals = self.renewals.value()
        settings.warn_days = self.warn.value()
        settings.title_max_chars = self.title_max.value()
        settings.max_photos = self.max_photos.value()
        settings.save(self.archive.db)
        self.accept()
