"""System tray icon and context menu management."""

import logging
from pathlib import Path
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app import __app_name__
from app.scheduler.engine import ReminderScheduler
from app.settings.config import get_asset_path

logger = logging.getLogger(__name__)


class SystemTrayManager(QObject):
    """Manages system tray presence, context menu, and background state."""

    show_window_requested = Signal()
    hide_window_requested = Signal()
    exit_requested = Signal()
    test_notification_requested = Signal()

    def __init__(self, scheduler: ReminderScheduler, parent=None):
        super().__init__(parent)
        self.scheduler = scheduler
        self.tray_icon: QSystemTrayIcon = None
        self._setup_tray()

    def _setup_tray(self):
        icon = QIcon()
        ico_file = get_asset_path("assets/icons/my_reminder.ico")
        png_file = get_asset_path("assets/icons/my_reminder.png")
        if ico_file.exists():
            icon.addFile(str(ico_file))
        if png_file.exists():
            icon.addFile(str(png_file))

        self.tray_icon = QSystemTrayIcon(icon, self)
        self.tray_icon.setToolTip(f"{__app_name__} — Background Assistant")

        # Context menu
        menu = QMenu()

        self.toggle_show_action = QAction(f"Show {__app_name__}", menu)
        self.toggle_show_action.triggered.connect(self.show_window_requested.emit)
        menu.addAction(self.toggle_show_action)

        menu.addSeparator()

        # Pause / Resume toggle
        self.pause_action = QAction("Pause Notifications", menu)
        self.pause_action.setCheckable(True)
        self.pause_action.setChecked(self.scheduler.is_paused)
        self.pause_action.toggled.connect(self._on_pause_toggled)
        menu.addAction(self.pause_action)

        # Quick Test Alert
        self.test_action = QAction("🔔 Schedule Test Alert (15s)", menu)
        self.test_action.triggered.connect(self.test_notification_requested.emit)
        menu.addAction(self.test_action)

        menu.addSeparator()

        exit_action = QAction(f"Exit {__app_name__}", menu)
        exit_action.triggered.connect(self.exit_requested.emit)
        menu.addAction(exit_action)

        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self._on_activated)

    def show(self):
        self.tray_icon.show()

    def hide(self):
        self.tray_icon.hide()

    def show_message(self, title: str, message: str, icon=QSystemTrayIcon.Information, timeout_ms: int = 5000):
        """Display a system tray balloon/toast notification."""
        if self.tray_icon.isVisible():
            self.tray_icon.showMessage(title, message, icon, timeout_ms)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window_requested.emit()

    def _on_pause_toggled(self, checked: bool):
        if checked:
            self.scheduler.pause_notifications()
            self.pause_action.setText("Resume Notifications")
            self.show_message(__app_name__, "Notifications are paused.", timeout_ms=3000)
        else:
            self.scheduler.resume_notifications()
            self.pause_action.setText("Pause Notifications")
            self.show_message(__app_name__, "Notifications are resumed.", timeout_ms=3000)

    def update_pause_state(self, is_paused: bool):
        self.pause_action.blockSignals(True)
        self.pause_action.setChecked(is_paused)
        self.pause_action.setText("Resume Notifications" if is_paused else "Pause Notifications")
        self.pause_action.blockSignals(False)

    def update_window_visibility(self, is_visible: bool):
        self.toggle_show_action.setText(f"Hide {__app_name__}" if is_visible else f"Show {__app_name__}")
