"""Actionable Reminder Alert Popup Dialog shown when a due reminder triggers."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from app import __app_name__
from app.database.models import Priority, Reminder
from app.settings.config import get_asset_path
from app.ui.theme import PRIORITY_COLORS


class ReminderAlertDialog(QDialog):
    """Persistent, actionable desktop alert popup for due and snoozed reminders."""

    complete_requested = Signal(int)
    snooze_requested = Signal(int, int)
    dismiss_requested = Signal(int)

    SNOOZE_OPTIONS = [
        (5, "Remind in 5 min"),
        (10, "Remind in 10 min"),
        (15, "Remind in 15 min"),
        (30, "Remind in 30 min"),
        (60, "Remind in 1 hour"),
    ]

    def __init__(self, reminder: Reminder, is_missed: bool = False, parent=None):
        super().__init__(parent)
        self.reminder = reminder
        self.is_missed = is_missed
        self._handled = False

        self.setWindowTitle(f"{__app_name__} — Reminder Alert")
        self.setWindowFlags(
            Qt.Window
            | Qt.WindowStaysOnTopHint
            | Qt.WindowTitleHint
            | Qt.WindowCloseButtonHint
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMinimumWidth(460)
        self.setMaximumWidth(540)

        icon_file = get_asset_path("assets/icons/my_reminder.png")
        if icon_file.exists():
            self.setWindowIcon(QIcon(str(icon_file)))

        self._setup_ui()
        self._position_near_top_right()

    def _setup_ui(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #12151D;
                border: 2px solid #FF7A00;
                border-radius: 12px;
            }
            QLabel {
                color: #F8FAFC;
                font-family: "Segoe UI", sans-serif;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        # Header row: Reminder Alert badge + Priority + Category
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        badge_text = "⏰ MISSED REMINDER" if self.is_missed else "🔔 REMINDER DUE"
        alert_badge = QLabel(badge_text)
        alert_badge.setStyleSheet("""
            background-color: #FF7A00;
            color: #FFFFFF;
            border-radius: 6px;
            padding: 3px 9px;
            font-size: 11px;
            font-weight: bold;
            letter-spacing: 0.5px;
        """)
        top_row.addWidget(alert_badge)

        p_val = self.reminder.priority.value if isinstance(self.reminder.priority, Priority) else str(self.reminder.priority)
        p_style = PRIORITY_COLORS.get(p_val, PRIORITY_COLORS["MEDIUM"])
        prio_badge = QLabel(p_val)
        prio_badge.setStyleSheet(f"""
            background-color: {p_style['bg']};
            color: {p_style['text']};
            border: 1px solid {p_style['border']};
            border-radius: 6px;
            padding: 3px 8px;
            font-size: 10px;
            font-weight: bold;
        """)
        top_row.addWidget(prio_badge)

        cat_badge = QLabel(self.reminder.category or "General")
        cat_badge.setStyleSheet("""
            background-color: #242B3C;
            color: #94A3B8;
            border-radius: 6px;
            padding: 3px 8px;
            font-size: 11px;
        """)
        top_row.addWidget(cat_badge)
        top_row.addStretch()
        layout.addLayout(top_row)

        # Main card info: Title, Scheduled time, Description
        info_frame = QFrame()
        info_frame.setStyleSheet("""
            QFrame {
                background-color: #1A1F2C;
                border: 1px solid #282E3E;
                border-radius: 10px;
                padding: 12px;
            }
        """)
        info_layout = QVBoxLayout(info_frame)
        info_layout.setContentsMargins(14, 12, 14, 12)
        info_layout.setSpacing(6)

        title_lbl = QLabel(self.reminder.title)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #F8FAFC; border: none;")
        info_layout.addWidget(title_lbl)

        dt = self.reminder.next_occurrence or self.reminder.scheduled_at
        loc_dt = dt.astimezone() if dt.tzinfo else dt
        time_lbl = QLabel(f"🕒 Scheduled: {loc_dt.strftime('%b %d, %Y at %I:%M %p')}")
        time_lbl.setStyleSheet("font-size: 13px; font-weight: 600; color: #FBBF24; border: none;")
        info_layout.addWidget(time_lbl)

        if self.reminder.description:
            desc_lbl = QLabel(self.reminder.description)
            desc_lbl.setWordWrap(True)
            desc_lbl.setStyleSheet("font-size: 13px; color: #CBD5E1; border: none; margin-top: 4px;")
            info_layout.addWidget(desc_lbl)

        layout.addWidget(info_frame)

        # Snooze / Remind again grid
        snooze_lbl = QLabel("Snooze / Remind me again:")
        snooze_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #94A3B8;")
        layout.addWidget(snooze_lbl)

        snooze_grid = QGridLayout()
        snooze_grid.setSpacing(8)
        self.snooze_buttons = {}
        for idx, (mins, text) in enumerate(self.SNOOZE_OPTIONS):
            btn = QPushButton(text)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #222736;
                    color: #F8FAFC;
                    border: 1px solid #333B4F;
                    border-radius: 8px;
                    padding: 8px 10px;
                    font-size: 12px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background-color: #2D3448;
                    border-color: #FF7A00;
                    color: #FFFFFF;
                }
            """)
            btn.clicked.connect(lambda _=False, m=mins: self._on_snooze(m))
            snooze_grid.addWidget(btn, idx // 3, idx % 3)
            self.snooze_buttons[mins] = btn
        layout.addLayout(snooze_grid)

        # Bottom primary actions: Dismiss | Mark Completed
        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)

        self.dismiss_btn = QPushButton("Dismiss")
        self.dismiss_btn.setCursor(Qt.PointingHandCursor)
        self.dismiss_btn.setStyleSheet("""
            QPushButton {
                background-color: #1E2433;
                color: #94A3B8;
                border: 1px solid #333B4F;
                border-radius: 8px;
                padding: 10px 16px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #282E3E;
                color: #F8FAFC;
            }
        """)
        self.dismiss_btn.clicked.connect(self._on_dismiss)
        actions_row.addWidget(self.dismiss_btn)

        actions_row.addStretch()

        self.complete_btn = QPushButton("✓ Mark Completed")
        self.complete_btn.setCursor(Qt.PointingHandCursor)
        self.complete_btn.setStyleSheet("""
            QPushButton {
                background-color: #059669;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #10B981;
            }
        """)
        self.complete_btn.clicked.connect(self._on_complete)
        actions_row.addWidget(self.complete_btn)

        layout.addLayout(actions_row)

    def _position_near_top_right(self):
        """Position alert cleanly away from the bottom-right Windows toast area."""
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geom = screen.availableGeometry()
        self.adjustSize()
        x = geom.right() - self.width() - 24
        y = geom.top() + 24
        self.move(max(geom.left(), x), max(geom.top(), y))

    def _on_complete(self):
        self._handled = True
        self.complete_requested.emit(self.reminder.id)
        self.accept()

    def _on_snooze(self, minutes: int):
        self._handled = True
        self.snooze_requested.emit(self.reminder.id, minutes)
        self.accept()

    def _on_dismiss(self):
        self._handled = True
        self.dismiss_requested.emit(self.reminder.id)
        self.reject()

    def closeEvent(self, event):
        # Closing via titlebar X behaves like Dismiss without marking completed
        if not self._handled:
            self._handled = True
            self.dismiss_requested.emit(self.reminder.id)
        super().closeEvent(event)
