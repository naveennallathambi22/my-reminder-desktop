"""Main desktop application window combining sidebar, views, system tray, and shortcuts."""

import logging
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QWidget,
)

from app import __app_name__
from app.database.connection import DatabaseConnection
from app.notifications.service import NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.reminder_service import ReminderService
from app.settings.config import get_asset_path
from app.settings.user_settings import UserSettings
from app.ui.components.reminder_alert_popup import ReminderAlertDialog
from app.ui.components.reminder_dialog import ReminderDialog
from app.ui.components.sidebar import Sidebar
from app.ui.components.system_tray import SystemTrayManager
from app.ui.screens.about_view import AboutView
from app.ui.screens.dashboard import DashboardView
from app.ui.screens.reminder_list_view import ReminderListView
from app.ui.screens.settings_view import SettingsView
from app.ui.theme import get_stylesheet

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """Primary application window for My Reminder."""

    _refresh_requested = Signal()
    _toast_action_requested = Signal(int, str, int)
    _due_alert_requested = Signal(int, bool)

    def __init__(
        self,
        service: ReminderService,
        settings: UserSettings,
        db_conn: DatabaseConnection,
        scheduler: Optional[ReminderScheduler] = None,
        notification_service: Optional[NotificationService] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.service = service
        self.settings = settings
        self.db_conn = db_conn
        self.scheduler = scheduler
        self.notification_service = notification_service
        self._active_alerts: Dict[int, ReminderAlertDialog] = {}

        self._refresh_requested.connect(self.refresh_all, Qt.QueuedConnection)
        self._toast_action_requested.connect(self._execute_toast_action, Qt.QueuedConnection)
        self._due_alert_requested.connect(self._show_reminder_alert_popup, Qt.QueuedConnection)

        self.setWindowTitle(f"{__app_name__}")
        self.setMinimumSize(1020, 680)
        self.resize(1100, 720)

        # Set Application Icon
        app_icon = QIcon()
        ico_file = get_asset_path("assets/icons/my_reminder.ico")
        png_file = get_asset_path("assets/icons/my_reminder.png")
        if ico_file.exists():
            app_icon.addFile(str(ico_file))
        if png_file.exists():
            app_icon.addFile(str(png_file))
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)

        self._has_shown_tray_bubble = False
        self._setup_ui()
        self._setup_tray()
        self._setup_shortcuts()
        self._setup_toast_callbacks()

        self.apply_theme(self.settings.get("theme", "Dark"))
        self.refresh_all()

    def _setup_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. Left Navigation Sidebar
        self.sidebar = Sidebar(self)
        self.sidebar.nav_selected.connect(self._switch_screen)
        self.sidebar.add_reminder_clicked.connect(self.open_add_reminder_dialog)
        main_layout.addWidget(self.sidebar)

        # 2. Central Stacked Content Area
        self.stack = QStackedWidget(self)
        main_layout.addWidget(self.stack, 1)

        # Instantiate Screens
        self.dashboard_view = DashboardView(self.service, self)
        self.dashboard_view.navigate_requested.connect(self._navigate_from_dashboard)
        self.dashboard_view.add_reminder_requested.connect(self.open_add_reminder_dialog)
        self.dashboard_view.refresh_needed.connect(self.refresh_all)

        self.all_view = ReminderListView(self.service, view_type="all", parent=self)
        self.all_view.add_reminder_requested.connect(self.open_add_reminder_dialog)
        self.all_view.refresh_needed.connect(self.refresh_all)

        self.today_view = ReminderListView(self.service, view_type="today", parent=self)
        self.today_view.add_reminder_requested.connect(self.open_add_reminder_dialog)
        self.today_view.refresh_needed.connect(self.refresh_all)

        self.upcoming_view = ReminderListView(self.service, view_type="upcoming", parent=self)
        self.upcoming_view.add_reminder_requested.connect(self.open_add_reminder_dialog)
        self.upcoming_view.refresh_needed.connect(self.refresh_all)

        self.overdue_view = ReminderListView(self.service, view_type="overdue", parent=self)
        self.overdue_view.add_reminder_requested.connect(self.open_add_reminder_dialog)
        self.overdue_view.refresh_needed.connect(self.refresh_all)

        self.completed_view = ReminderListView(self.service, view_type="completed", parent=self)
        self.completed_view.add_reminder_requested.connect(self.open_add_reminder_dialog)
        self.completed_view.refresh_needed.connect(self.refresh_all)

        self.settings_view = SettingsView(
            settings=self.settings,
            db_conn=self.db_conn,
            scheduler=self.scheduler,
            notification_service=self.notification_service,
            parent=self,
        )
        self.settings_view.theme_changed.connect(self.apply_theme)
        self.settings_view.refresh_needed.connect(self.refresh_all)

        self.about_view = AboutView(self)

        # Add to stack and map keys
        self.screen_map: Dict[str, int] = {
            "dashboard": self.stack.addWidget(self.dashboard_view),
            "all": self.stack.addWidget(self.all_view),
            "today": self.stack.addWidget(self.today_view),
            "upcoming": self.stack.addWidget(self.upcoming_view),
            "overdue": self.stack.addWidget(self.overdue_view),
            "completed": self.stack.addWidget(self.completed_view),
            "settings": self.stack.addWidget(self.settings_view),
            "about": self.stack.addWidget(self.about_view),
        }

        self.stack.setCurrentIndex(0)

    def _setup_tray(self):
        """Configure system tray integration."""
        if self.scheduler:
            self.tray = SystemTrayManager(self.scheduler, self)
            self.tray.show_window_requested.connect(self.restore_and_activate)
            self.tray.exit_requested.connect(self.force_exit)
            self.tray.test_notification_requested.connect(self._schedule_test_alert_from_tray)
            self.tray.show()

            # Attach tray callback as fallback for NotificationService
            if self.notification_service:
                self.notification_service.tray_callback = self.tray.show_message

    def _setup_shortcuts(self):
        # Ctrl+N -> New Reminder
        new_sc = QShortcut(QKeySequence("Ctrl+N"), self)
        new_sc.activated.connect(self.open_add_reminder_dialog)

        # Ctrl+R or F5 -> Refresh
        ref_sc = QShortcut(QKeySequence("Ctrl+R"), self)
        ref_sc.activated.connect(self.refresh_all)

        f5_sc = QShortcut(QKeySequence("F5"), self)
        f5_sc.activated.connect(self.refresh_all)

    def request_refresh(self):
        """Thread-safe trigger to refresh UI views on the Qt main thread."""
        self._refresh_requested.emit()

    def request_due_alert(self, reminder_id: int, is_missed: bool = False):
        """Thread-safe trigger to show the interactive reminder alert popup on the Qt main thread."""
        self._due_alert_requested.emit(reminder_id, is_missed)

    def _close_active_alert(self, reminder_id: int):
        """Close any open ReminderAlertDialog for reminder_id without emitting dismiss."""
        dlg = self._active_alerts.pop(reminder_id, None)
        if dlg is not None:
            dlg._handled = True
            dlg.close()
            dlg.deleteLater()

    def _show_reminder_alert_popup(self, reminder_id: int, is_missed: bool = False, force: bool = False):
        """Display the persistent interactive alert popup for a due reminder."""
        if not force and not self.settings.get("show_alert_popup", True):
            return
        try:
            rem = self.service.get_reminder(reminder_id)
        except Exception:
            return

        from app.database.models import ReminderStatus
        if rem.status not in (ReminderStatus.PENDING, ReminderStatus.SNOOZED):
            return

        existing = self._active_alerts.get(reminder_id)
        if existing is not None and existing.isVisible():
            existing.raise_()
            existing.activateWindow()
            return

        dlg = ReminderAlertDialog(rem, is_missed=is_missed)
        dlg.complete_requested.connect(lambda rid: self._execute_toast_action(rid, "complete", 0))
        dlg.snooze_requested.connect(lambda rid, mins: self._execute_toast_action(rid, "snooze", mins))
        dlg.dismiss_requested.connect(lambda rid: self._execute_toast_action(rid, "dismiss", 0))
        dlg.finished.connect(lambda _res, rid=reminder_id: self._active_alerts.pop(rid, None))
        self._active_alerts[reminder_id] = dlg
        dlg.show()
        dlg.raise_()

    def _execute_toast_action(self, reminder_id: int, action: str, param: int = 10):
        """Execute interactive toast button actions safely on the Qt main thread."""
        logger.info("Handling toast action '%s' (param=%s) for reminder %d", action, param, reminder_id)
        try:
            if action == "open":
                self._show_reminder_alert_popup(reminder_id, is_missed=False, force=True)
                self.restore_and_activate()
                return
            if action == "complete":
                self.service.complete_reminder(reminder_id)
                self._close_active_alert(reminder_id)
            elif action == "snooze":
                self.service.snooze_reminder(reminder_id, snooze_minutes=param or 10)
                self._close_active_alert(reminder_id)
            elif action == "dismiss":
                self.service.dismiss_reminder(reminder_id)
                self._close_active_alert(reminder_id)
            self.refresh_all()
        except Exception as e:
            logger.error("Error executing toast action: %s", e)

    def _setup_toast_callbacks(self):
        """Route interactive toast button actions safely to the Qt main thread."""
        if self.notification_service:
            def handle_toast_action(reminder_id: int, action: str, param: int = 10):
                self._toast_action_requested.emit(reminder_id, action, int(param or 0))

            self.notification_service.set_action_callback(handle_toast_action)

    def _switch_screen(self, key: str):
        if key in self.screen_map:
            self.stack.setCurrentIndex(self.screen_map[key])
            current_widget = self.stack.currentWidget()
            if hasattr(current_widget, "refresh_data"):
                current_widget.refresh_data()

    def _navigate_from_dashboard(self, screen_key: str):
        self.sidebar.set_active(screen_key)
        self._switch_screen(screen_key)

    def open_add_reminder_dialog(self):
        """Open modal dialog to create a new reminder."""
        default_cat = self.settings.get("default_category", "General")
        dlg = ReminderDialog(self.service, default_category=default_cat, parent=self)
        if dlg.exec():
            self.refresh_all()

    def _schedule_test_alert_from_tray(self):
        if self.scheduler:
            self.scheduler.schedule_test_notification(
                seconds=15,
                title="Tray Scheduled Test Alert",
                message="15 seconds elapsed! Background scheduler is actively monitoring.",
            )
            if hasattr(self, "tray"):
                self.tray.show_message("My Reminder", "Test notification scheduled in 15 seconds.", timeout_ms=3000)
            self.refresh_all()

    def restore_and_activate(self):
        """Bring window to foreground and activate."""
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def force_exit(self):
        """Completely exit the application and shut down scheduler."""
        logger.info("Exit requested from system tray.")
        if self.scheduler:
            self.scheduler.shutdown()
        if hasattr(self, "tray"):
            self.tray.hide()
        self.close()

    def closeEvent(self, event: QCloseEvent):
        """Handle window close event: minimize to system tray if enabled."""
        close_to_tray = self.settings.get("close_to_tray", True)
        if close_to_tray and hasattr(self, "tray") and self.tray.tray_icon.isVisible():
            event.ignore()
            self.hide()
            if not self._has_shown_tray_bubble:
                self.tray.show_message(
                    "My Reminder",
                    "Application is minimized to the system tray and will continue monitoring reminders.",
                    timeout_ms=4000,
                )
                self._has_shown_tray_bubble = True
        else:
            if self.scheduler:
                self.scheduler.shutdown()
            if hasattr(self, "tray"):
                self.tray.hide()
            event.accept()

    def refresh_all(self):
        """Refresh current screen data and update sidebar badge counts."""
        from datetime import datetime, timezone
        from app.database.models import ReminderStatus

        # 1. Update badges
        now_utc = datetime.now(timezone.utc)
        today_local = datetime.now().date()
        all_reminders = self.service.list_reminders(limit=1000)

        today_cnt = 0
        overdue_cnt = 0

        for r in all_reminders:
            if r.status == ReminderStatus.COMPLETED:
                continue
            dt = r.next_occurrence or r.scheduled_at
            loc_dt = dt.astimezone() if dt.tzinfo else dt
            if loc_dt.date() == today_local:
                today_cnt += 1
            cmp_dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            if cmp_dt < now_utc:
                overdue_cnt += 1

        self.sidebar.update_badge("today", today_cnt)
        self.sidebar.update_badge("overdue", overdue_cnt, alert=True)

        # 2. Refresh active screen
        cur = self.stack.currentWidget()
        if hasattr(cur, "refresh_data"):
            cur.refresh_data()

    def apply_theme(self, theme_name: str):
        """Set application stylesheet."""
        qss = get_stylesheet(theme_name)
        self.setStyleSheet(qss)
