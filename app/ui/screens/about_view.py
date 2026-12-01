"""About view displaying system architecture, diagnostics, and keyboard shortcuts."""

import platform
import sqlite3
import sys
from pathlib import Path

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app import __app_name__, __version__
from app.settings.config import get_db_path, get_logs_dir


class AboutView(QWidget):
    """About view displaying application diagnostics and metadata."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(20)

        # Header card with logo
        header_card = QFrame()
        header_card.setProperty("class", "CardFrame")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(24, 20, 24, 20)
        header_layout.setSpacing(20)

        icon_path = Path(__file__).resolve().parent.parent.parent.parent / "assets" / "icons" / "my_reminder.png"
        if not icon_path.exists():
            icon_path = Path(__file__).resolve().parent.parent.parent.parent / "assets" / "icons" / "tiger_reminder.png"
        logo_lbl = QLabel()
        if icon_path.exists():
            pixmap = QPixmap(str(icon_path)).scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_lbl.setPixmap(pixmap)
        else:
            logo_lbl.setText("⏰")
            logo_lbl.setStyleSheet("font-size: 54px;")
        header_layout.addWidget(logo_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(4)

        app_title = QLabel(f"{__app_name__}")
        app_title.setStyleSheet("font-size: 22px; font-weight: bold; color: #FF7A00;")
        info_col.addWidget(app_title)

        version_lbl = QLabel(f"Version {__version__} • Native Windows 11 Desktop Edition")
        version_lbl.setStyleSheet("font-size: 13px; color: #94A3B8;")
        info_col.addWidget(version_lbl)

        desc_lbl = QLabel(
            "An intelligent, resilient task alert and desktop reminder application designed "
            "for distraction-free productivity on Windows 11."
        )
        desc_lbl.setStyleSheet("font-size: 12px; color: #64748B;")
        desc_lbl.setWordWrap(True)
        info_col.addWidget(desc_lbl)

        header_layout.addLayout(info_col, 1)
        main_layout.addWidget(header_card)

        # Diagnostics & Tech Stack
        tech_card = QFrame()
        tech_card.setProperty("class", "CardFrame")
        tech_layout = QVBoxLayout(tech_card)
        tech_layout.setContentsMargins(20, 16, 20, 16)
        tech_layout.setSpacing(10)

        tech_title = QLabel("System Environment & Runtime Diagnostics")
        tech_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #F8FAFC;")
        tech_layout.addWidget(tech_title)

        diag_items = [
            ("Operating System", f"{platform.system()} {platform.release()} (Build {platform.version()})"),
            ("Python Interpreter", f"{platform.python_version()} ({platform.architecture()[0]})"),
            ("UI Framework", f"PySide6 v{pyside_version} (Qt 6.12)"),
            ("Embedded Database", f"SQLite v{sqlite3.sqlite_version} (WAL Mode enabled)"),
            ("Database Storage", str(get_db_path())),
            ("Logs Directory", str(get_logs_dir())),
        ]

        for label, val in diag_items:
            row = QHBoxLayout()
            lbl = QLabel(f"{label}:")
            lbl.setStyleSheet("color: #94A3B8; font-weight: 500; font-size: 12px; min-width: 150px;")
            val_lbl = QLabel(val)
            val_lbl.setStyleSheet("color: #F8FAFC; font-size: 12px;")
            val_lbl.setWordWrap(True)
            row.addWidget(lbl)
            row.addWidget(val_lbl, 1)
            tech_layout.addLayout(row)

        main_layout.addWidget(tech_card)

        # Shortcuts Guide
        shortcuts_card = QFrame()
        shortcuts_card.setProperty("class", "CardFrame")
        sc_layout = QVBoxLayout(shortcuts_card)
        sc_layout.setContentsMargins(20, 16, 20, 16)
        sc_layout.setSpacing(8)

        sc_title = QLabel("Productivity Keyboard Shortcuts")
        sc_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #F8FAFC;")
        sc_layout.addWidget(sc_title)

        shortcuts = [
            ("Ctrl + N", "Open Add Reminder dialog"),
            ("Ctrl + R / F5", "Refresh all views and metrics"),
            ("Esc", "Close active dialog or cancel"),
        ]

        for key, desc in shortcuts:
            row = QHBoxLayout()
            k_lbl = QLabel(key)
            k_lbl.setStyleSheet("""
                background-color: #242B3C;
                color: #FF7A00;
                font-family: monospace;
                font-size: 11px;
                font-weight: bold;
                padding: 2px 8px;
                border-radius: 4px;
                min-width: 90px;
            """)
            d_lbl = QLabel(desc)
            d_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
            row.addWidget(k_lbl)
            row.addWidget(d_lbl, 1)
            sc_layout.addLayout(row)

        main_layout.addWidget(shortcuts_card)
        main_layout.addStretch()
