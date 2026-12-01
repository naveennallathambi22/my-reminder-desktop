"""UI and service integration tests for PySide6 application."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
from PySide6.QtCore import Qt, QDate, QTime

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import Priority, RecurrenceRule, ReminderStatus
from app.services.reminder_service import ReminderService
from app.settings.user_settings import UserSettings
from app.ui.components.action_dialogs import RescheduleDialog, SnoozeDialog
from app.ui.components.reminder_dialog import ReminderDialog
from app.ui.main_window import MainWindow
from app.ui.screens.dashboard import DashboardView
from app.ui.screens.reminder_list_view import ReminderListView
from app.ui.screens.settings_view import SettingsView


@pytest.fixture
def app_env(tmp_path):
    """Provides isolated database, settings, and service."""
    db_file = tmp_path / "ui_test.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    service = ReminderService(conn)
    settings = UserSettings(settings_file=tmp_path / "settings.json")
    return conn, service, settings, db_file


def test_main_window_screen_navigation(qtbot, app_env):
    conn, service, settings, _ = app_env
    window = MainWindow(service=service, settings=settings, db_conn=conn)
    qtbot.addWidget(window)
    window.show()

    # Verify default screen is dashboard (index 0)
    assert window.stack.currentIndex() == 0

    # Test navigating through sidebar buttons
    for key in ["all", "today", "upcoming", "overdue", "completed", "settings", "about", "dashboard"]:
        window._switch_screen(key)
        expected_idx = window.screen_map[key]
        assert window.stack.currentIndex() == expected_idx


def test_create_reminder_via_dialog(qtbot, app_env):
    conn, service, settings, _ = app_env
    dlg = ReminderDialog(service=service, default_category="Work")
    qtbot.addWidget(dlg)

    dlg.title_input.setText("Submit Report")
    dlg.desc_input.setPlainText("Quarterly budget report")
    dlg.category_combo.setCurrentText("Work")

    # Set schedule 2 hours ahead
    now = datetime.now() + timedelta(hours=2)
    dlg.date_picker.setDate(QDate(now.year, now.month, now.day))
    dlg.time_picker.setTime(QTime(now.hour, now.minute, now.second))

    # Click save
    dlg._save_reminder()

    assert dlg.saved_reminder is not None
    assert dlg.saved_reminder.title == "Submit Report"
    assert dlg.saved_reminder.category == "Work"

    # Verify persisted in database
    reminders = service.list_reminders()
    assert len(reminders) == 1
    assert reminders[0].title == "Submit Report"


def test_edit_reminder_via_dialog(qtbot, app_env):
    conn, service, settings, _ = app_env
    now = datetime.now(timezone.utc) + timedelta(hours=1)
    rem = service.create_reminder(title="Original Task", scheduled_at=now)

    dlg = ReminderDialog(service=service, reminder=rem)
    qtbot.addWidget(dlg)

    # Edit fields
    dlg.title_input.setText("Updated Task Title")
    dlg.desc_input.setPlainText("Added extra notes")
    dlg._save_reminder()

    updated = service.get_reminder(rem.id)
    assert updated.title == "Updated Task Title"
    assert updated.description == "Added extra notes"


def test_complete_and_snooze_via_action_dialogs(qtbot, app_env):
    conn, service, settings, _ = app_env
    now = datetime.now(timezone.utc) + timedelta(hours=2)
    rem = service.create_reminder(title="Dentist Visit", scheduled_at=now)

    # Test Snooze
    snooze_dlg = SnoozeDialog(reminder=rem, service=service, default_minutes=30)
    qtbot.addWidget(snooze_dlg)
    snooze_dlg._apply_snooze()

    snoozed_rem = service.get_reminder(rem.id)
    assert snoozed_rem.status == ReminderStatus.SNOOZED

    # Test Reschedule
    resched_dlg = RescheduleDialog(reminder=snoozed_rem, service=service)
    qtbot.addWidget(resched_dlg)
    resched_dlg.date_picker.setDate(QDate(2026, 11, 20))
    resched_dlg.time_picker.setTime(QTime(14, 0))
    resched_dlg._apply_reschedule()

    rescheduled_rem = service.get_reminder(rem.id)
    assert rescheduled_rem.scheduled_at.year == 2026
    assert rescheduled_rem.scheduled_at.month == 11
    assert rescheduled_rem.scheduled_at.day == 20

    # Test Complete
    service.complete_reminder(rem.id)
    completed_rem = service.get_reminder(rem.id)
    assert completed_rem.status == ReminderStatus.COMPLETED


def test_search_and_filtering_in_list_view(qtbot, app_env):
    conn, service, settings, _ = app_env
    now = datetime.now(timezone.utc) + timedelta(hours=1)

    service.create_reminder(title="Grocery Shopping", category="Personal", priority=Priority.LOW, scheduled_at=now)
    service.create_reminder(title="Client Pitch", category="Work", priority=Priority.CRITICAL, scheduled_at=now + timedelta(hours=2))
    service.create_reminder(title="Gym Workout", category="Health", priority=Priority.MEDIUM, scheduled_at=now + timedelta(hours=3))

    list_view = ReminderListView(service=service, view_type="all")
    qtbot.addWidget(list_view)
    list_view.refresh_data()

    assert len(list_view.all_items) == 3

    # Test search filtering
    list_view.search_input.setText("grocery")
    # Only 1 card rendered
    cards = [list_view.cards_layout.itemAt(i).widget() for i in range(list_view.cards_layout.count()) if list_view.cards_layout.itemAt(i).widget()]
    assert len(cards) == 1
    assert cards[0].reminder.title == "Grocery Shopping"

    # Reset search
    list_view.search_input.clear()

    # Test category filtering
    cat_idx = list_view.category_filter.findData("Work")
    list_view.category_filter.setCurrentIndex(cat_idx)
    cards = [list_view.cards_layout.itemAt(i).widget() for i in range(list_view.cards_layout.count()) if list_view.cards_layout.itemAt(i).widget()]
    assert len(cards) == 1
    assert cards[0].reminder.title == "Client Pitch"


def test_settings_theme_toggle_and_backup(qtbot, app_env):
    conn, service, settings, db_file = app_env
    settings_view = SettingsView(settings=settings, db_conn=conn)
    qtbot.addWidget(settings_view)

    # Change theme
    theme_idx = settings_view.theme_combo.findData("Light")
    settings_view.theme_combo.setCurrentIndex(theme_idx)
    assert settings.get("theme") == "Light"

    # Toggle sound
    settings_view.sound_check.setChecked(False)
    assert settings.get("sound_enabled") is False

    # Test Backup from Settings
    backup_path = settings_view.backup_mgr.create_backup(db_file.parent / "settings_test_backup.sqlite")
    assert backup_path.exists()
    assert backup_path.stat().st_size > 0

