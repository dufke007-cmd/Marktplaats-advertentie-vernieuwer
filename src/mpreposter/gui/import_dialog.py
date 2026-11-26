"""Venster "Advertenties importeren": links plakken of een opgeslagen pagina kiezen."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QPlainTextEdit,
                               QProgressBar, QPushButton, QVBoxLayout)

from ..core import Archive
from ..importer import ImportOutcome, Importer
from ..marktplaats.links import extract_item_ids
from ..paths import AppPaths


class _ImportWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, paths: AppPaths, text: str = "", files: list[Path] | None = None):
        super().__init__()
        self.paths = paths
        self.text = text
        self.files = files or []
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        # Eigen databaseverbinding: SQLite-verbindingen mogen niet tussen threads gedeeld worden.
        archive = Archive(self.paths)
        try:
            importer = Importer(archive)
            outcomes: list[ImportOutcome] = []
            if self.text:
                outcomes += importer.import_text(self.text, progress=self.progress.emit,
                                                 should_stop=lambda: self._stop)
            if self.files:
                archive.snapshot("voor-import")
            for n, file in enumerate(self.files):
                if self._stop:
                    break
                self.progress.emit(n, len(self.files), f"{file.name} inlezen…")
                outcomes.append(importer.import_saved_page(file))
            self.finished.emit(outcomes)
        finally:
            archive.close()


class ImportDialog(QDialog):
    def __init__(self, paths: AppPaths, parent=None):
        super().__init__(parent)
        self.paths = paths
        self.imported_any = False
        self._thread: QThread | None = None
        self._worker: _ImportWorker | None = None
        self.setWindowTitle("Advertenties importeren")
        self.resize(760, 620)
        self.setAcceptDrops(True)

        layout = QVBoxLayout(self)
        heading = QLabel("Advertenties importeren")
        heading.setProperty("heading", True)
        layout.addWidget(heading)
        hint = QLabel(
            "Plak hieronder de links van je advertenties. Je mag de hele gedeelde tekst plakken "
            "(titel, prijs en link); de app haalt er zelf de links uit.\n"
            "Tip: in de Marktplaats-app op je telefoon: Delen → Kopiëren, en stuur het naar jezelf.\n"
            "Werkt ophalen niet? Sla de advertentie in je browser op (Ctrl+S, 'Webpagina, volledig') "
            "en sleep het bestand hierheen."
        )
        hint.setWordWrap(True)
        hint.setProperty("hint", True)
        layout.addWidget(hint)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("https://link.marktplaats.nl/m1234567890 …")
        self.text.textChanged.connect(self._update_count)
        layout.addWidget(self.text, 2)

        self.count_label = QLabel("Nog geen links herkend.")
        layout.addWidget(self.count_label)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        self.status_label = QLabel("")
        self.status_label.setProperty("hint", True)
        layout.addWidget(self.status_label)

        self.results = QListWidget()
        self.results.setWordWrap(True)
        layout.addWidget(self.results, 2)

        buttons = QHBoxLayout()
        self.file_button = QPushButton("Opgeslagen pagina kiezen…")
        self.file_button.clicked.connect(self._choose_files)
        buttons.addWidget(self.file_button)
        buttons.addStretch()
        self.import_button = QPushButton("Importeren")
        self.import_button.setProperty("primary", True)
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self._start_text_import)
        buttons.addWidget(self.import_button)
        self.close_button = QPushButton("Sluiten")
        self.close_button.clicked.connect(self._close)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

    # ------------------------------------------------------------ invoer
    def _update_count(self) -> None:
        count = len(extract_item_ids(self.text.toPlainText()))
        self.count_label.setText(f"{count} advertentie(s) herkend." if count else "Nog geen links herkend.")
        self.import_button.setEnabled(count > 0 and self._thread is None)

    def _choose_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Opgeslagen advertentiepagina's kiezen", "",
                                                "Webpagina's (*.html *.htm)")
        if files:
            self._start([Path(f) for f in files], text="")

    def dragEnterEvent(self, event):  # noqa: N802 (Qt-naam)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        files = [Path(u.toLocalFile()) for u in event.mimeData().urls()
                 if u.toLocalFile().lower().endswith((".html", ".htm"))]
        if files:
            self._start(files, text="")

    # ------------------------------------------------------------ import
    def _start_text_import(self) -> None:
        self._start([], text=self.text.toPlainText())

    def _start(self, files: list[Path], text: str) -> None:
        if self._thread is not None:
            return
        self.results.clear()
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.import_button.setEnabled(False)
        self.file_button.setEnabled(False)
        self.close_button.setText("Stoppen")
        self._thread = QThread(self)
        self._worker = _ImportWorker(self.paths, text=text, files=files)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._thread.start()

    def _on_progress(self, done: int, total: int, message: str) -> None:
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)
        self.status_label.setText(message)

    def _on_finished(self, outcomes: list[ImportOutcome]) -> None:
        for outcome in outcomes:
            self.results.addItem(outcome.summary)
        ok = sum(1 for o in outcomes if o.ok)
        self.imported_any = self.imported_any or any(o.created or o.updated for o in outcomes)
        self.status_label.setText(f"Klaar: {ok} van {len(outcomes)} gelukt.")
        self.progress.setVisible(False)
        self._thread.quit()
        self._thread.wait()
        self._thread = None
        self._worker = None
        self.file_button.setEnabled(True)
        self.close_button.setText("Sluiten")
        self._update_count()

    def _close(self) -> None:
        if self._worker is not None:
            self._worker.stop()
            self.status_label.setText("Stoppen na de huidige advertentie…")
            return
        self.accept()

    def closeEvent(self, event):  # noqa: N802
        if self._thread is not None:
            self._worker.stop()
            event.ignore()
            return
        super().closeEvent(event)

    def keyPressEvent(self, event):  # noqa: N802 - Esc niet laten sluiten tijdens import
        if event.key() == Qt.Key.Key_Escape and self._thread is not None:
            return
        super().keyPressEvent(event)
