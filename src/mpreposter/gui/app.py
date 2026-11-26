"""Start van de app."""

from __future__ import annotations

import logging
import sys
import traceback

from PySide6.QtCore import QLocale
from PySide6.QtWidgets import QApplication, QMessageBox

from .. import APP_NAME
from ..core import Archive
from ..paths import AppPaths
from .common import STYLE_SHEET
from .main_window import MainWindow


def _install_error_handler(paths: AppPaths) -> None:
    log_file = paths.root / "foutmeldingen.log"
    logging.basicConfig(filename=log_file, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    def handler(exc_type, exc, tb):
        logging.error("Onverwachte fout:\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle("Er ging iets mis")
        box.setText(f"Er is een onverwachte fout opgetreden:\n\n{exc}\n\n"
                    f"Je gegevens zijn veilig. Details staan in:\n{log_file}")
        box.exec()

    sys.excepthook = handler


def main() -> int:
    QLocale.setDefault(QLocale("nl_NL"))
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE_SHEET)
    paths = AppPaths.default()
    _install_error_handler(paths)
    archive = Archive(paths)
    window = MainWindow(archive)
    window.show()
    code = app.exec()
    archive.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
