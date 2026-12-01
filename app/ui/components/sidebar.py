"""Left navigation sidebar with screen switches, badges, and quick add action."""

from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class NavButton(QPushButton):
    """Sidebar navigation item with active indicator and optional badge."""

    def __init__(self, text: str, screen_key: str, icon_str: str = "", parent=None):
        super().__init__(parent)
        self.screen_key = screen_key
        self.setProperty("class", "NavButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        # Icon / Label
        self.icon_label = QLabel(icon_str, self)
        self.icon_label.setStyleSheet("font-size: 15px;")
        layout.addWidget(self.icon_label)

        self.title_label = QLabel(text, self)
        self.title_label.setStyleSheet("font-size: 13px; font-weight: 500;")
        layout.addWidget(self.title_label)

        layout.addStretch()

        # Badge counter
        self.badge_label = QLabel("", self)
        self.badge_label.setStyleSheet("""
            background-color: #2D3548;
            color: #94A3B8;
            border-radius: 9px;
            padding: 1px 7px;
            font-size: 11px;
            font-weight: bold;
        """)
        self.badge_label.setVisible(False)
        layout.addWidget(self.badge_label)

    def set_badge_count(self, count: int, alert: bool = False):
        if count > 0:
            self.badge_label.setText(str(count))
            if alert:
                self.badge_label.setStyleSheet("""
                    background-color: #991B1B;
                    color: #FFFFFF;
                    border-radius: 9px;
                    padding: 1px 7px;
                    font-size: 11px;
                    font-weight: bold;
                """)
            else:
                self.badge_label.setStyleSheet("""
                    background-color: #2D3548;
                    color: #94A3B8;
                    border-radius: 9px;
                    padding: 1px 7px;
                    font-size: 11px;
                    font-weight: bold;
                """)
            self.badge_label.setVisible(True)
        else:
            self.badge_label.setVisible(False)


class Sidebar(QFrame):
    """Left navigation panel containing application branding and screen links."""

    nav_selected = Signal(str)  # emits screen_key
    add_reminder_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SidebarFrame")
        self.setFixedWidth(240)
        self.buttons = {}
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 20, 14, 20)
        main_layout.setSpacing(6)

        # Brand header
        brand_layout = QHBoxLayout()
        brand_layout.setSpacing(10)

        # Logo icon
        icon_path = Path(__file__).resolve().parent.parent.parent.parent / "assets" / "icons" / "my_reminder.png"
        if not icon_path.exists():
            icon_path = Path(__file__).resolve().parent.parent.parent.parent / "assets" / "icons" / "tiger_reminder.png"
        logo_label = QLabel()
        if icon_path.exists():
            pixmap = QPixmap(str(icon_path)).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_label.setPixmap(pixmap)
        else:
            logo_label.setText("⏰")
            logo_label.setStyleSheet("font-size: 26px;")
        brand_layout.addWidget(logo_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        brand_title = QLabel("My Reminder")
        brand_title.setObjectName("SidebarLogoText")
        brand_sub = QLabel("Desktop Assistant")
        brand_sub.setObjectName("SidebarSubtext")
        title_col.addWidget(brand_title)
        title_col.addWidget(brand_sub)

        brand_layout.addLayout(title_col)
        brand_layout.addStretch()
        main_layout.addLayout(brand_layout)

        main_layout.addSpacing(14)

        # Quick Add Button
        self.add_btn = QPushButton("+ New Reminder", self)
        self.add_btn.setProperty("class", "PrimaryButton")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.clicked.connect(self.add_reminder_clicked.emit)
        main_layout.addWidget(self.add_btn)

        main_layout.addSpacing(16)

        # Navigation Links
        nav_items = [
            ("Dashboard", "dashboard", "📊"),
            ("All Reminders", "all", "📋"),
            ("Today", "today", "📅"),
            ("Upcoming", "upcoming", "⏳"),
            ("Overdue", "overdue", "⚠️"),
            ("Completed", "completed", "✅"),
        ]

        for text, key, icon in nav_items:
            btn = NavButton(text, key, icon, self)
            btn.clicked.connect(lambda checked=False, k=key: self._on_btn_click(k))
            main_layout.addWidget(btn)
            self.buttons[key] = btn

        main_layout.addStretch()

        # Bottom items: Settings, About
        footer_items = [
            ("Settings", "settings", "⚙️"),
            ("About", "about", "ℹ️"),
        ]
        for text, key, icon in footer_items:
            btn = NavButton(text, key, icon, self)
            btn.clicked.connect(lambda checked=False, k=key: self._on_btn_click(k))
            main_layout.addWidget(btn)
            self.buttons[key] = btn

        # Activate default dashboard
        self.set_active("dashboard")

    def _on_btn_click(self, key: str):
        self.set_active(key)
        self.nav_selected.emit(key)

    def set_active(self, active_key: str):
        for key, btn in self.buttons.items():
            is_active = (key == active_key)
            btn.setChecked(is_active)
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def update_badge(self, key: str, count: int, alert: bool = False):
        if key in self.buttons:
            self.buttons[key].set_badge_count(count, alert)
