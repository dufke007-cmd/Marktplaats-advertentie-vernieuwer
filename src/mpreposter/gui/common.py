"""Gedeelde hulpmiddelen voor de vensters."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QMessageBox, QWidget

from ..status import AdStatus

STATUS_COLORS: dict[AdStatus, tuple[str, str]] = {
    # (tekstkleur, achtergrond)
    AdStatus.ACTIVE: ("#1b5e20", "#e8f5e9"),
    AdStatus.EXPIRING: ("#8a4b00", "#fff3e0"),
    AdStatus.EXPIRED: ("#b71c1c", "#ffebee"),
    AdStatus.PENDING: ("#0d47a1", "#e3f2fd"),
    AdStatus.CONCEPT: ("#455a64", "#eceff1"),
    AdStatus.SOLD: ("#4a148c", "#f3e5f5"),
    AdStatus.ARCHIVED: ("#616161", "#f5f5f5"),
}

STYLE_SHEET = """
QWidget { font-size: 10.5pt; }
QPushButton { padding: 6px 12px; border-radius: 6px; border: 1px solid #b0bec5; background: #ffffff; }
QPushButton:hover { background: #eef4f8; }
QPushButton:disabled { color: #9e9e9e; background: #f5f5f5; }
QPushButton[primary="true"] { background: #00796b; color: white; border: 1px solid #00695c; font-weight: 600; }
QPushButton[primary="true"]:hover { background: #00897b; }
QPushButton[filter="true"] { border-radius: 14px; padding: 4px 12px; }
QPushButton[filter="true"]:checked { background: #00796b; color: white; border-color: #00695c; }
QTableWidget { gridline-color: #eceff1; selection-background-color: #b2dfdb; selection-color: black; }
QHeaderView::section { background: #f5f7f8; padding: 6px; border: none; border-bottom: 1px solid #cfd8dc;
                       font-weight: 600; }
QLabel[hint="true"] { color: #546e7a; }
QLabel[heading="true"] { font-size: 15pt; font-weight: 600; }
QLabel[step="true"] { font-weight: 600; color: #00695c; margin-top: 8px; }
QFrame[warning="true"] { background: #fff8e1; border: 1px solid #ffe082; border-radius: 6px; }
"""


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


def open_folder(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def copy_text(text: str) -> None:
    QGuiApplication.clipboard().setText(text)


def local_date(dt: datetime | None, with_time: bool = False) -> str:
    if dt is None:
        return "—"
    return dt.astimezone().strftime("%d-%m-%Y %H:%M" if with_time else "%d-%m-%Y")


def ask(parent: QWidget | None, title: str, text: str, yes: str = "Ja", no: str = "Nee") -> bool:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    yes_button = box.addButton(yes, QMessageBox.ButtonRole.YesRole)
    box.addButton(no, QMessageBox.ButtonRole.NoRole)
    box.exec()
    return box.clickedButton() is yes_button


def inform(parent: QWidget | None, title: str, text: str) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle(title)
    box.setText(text)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def warn(parent: QWidget | None, title: str, text: str) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(title)
    box.setText(text)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def status_colors(status: AdStatus) -> tuple[QColor, QColor]:
    fg, bg = STATUS_COLORS.get(status, ("#000000", "#ffffff"))
    return QColor(fg), QColor(bg)
