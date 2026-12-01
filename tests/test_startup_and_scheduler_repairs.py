"""Regression tests for startup failure, dashboard signal handling, and occurrence lifecycle."""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
import pytest
from PySide6.QtWidgets import QApplication

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import NotificationStatus, Priority, RecurrenceRule, ReminderStatus
from app.notifications.service import NotificationResult, NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.reminder_service import ReminderService
from app.settings.user_settings import UserSettings
from app.ui.screens.dashboard import DashboardView
from app.utils.single_instance import SingleInstanceChecker


@pytest.fixture
def repair_env(tmp_path):
    """Fixture providing isolated database, service, settings, and mock notifications."""
    db_file = tmp_path / "test_repairs.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()

    service = ReminderService(conn)
    settings = UserSettings(settings_file=tmp_path / "test_settings.json")
    notif_svc = NotificationService()
    notif_svc.show_notification = MagicMock(return_value=NotificationResult(
        success=True, mechanism="mock_toast", timestamp=datetime.now(timezone.utc)
    ))

    yield conn, service, settings, notif_svc
    conn.close()


def test_dashboard_repeated_refresh_no_duplicate_signals(qtbot, repair_env):
    """Verify that repeatedly refreshing DashboardView does not crash and does not duplicate slots."""
    conn, service, settings, _ = repair_env

    now = datetime.now(timezone.utc)
    rem = service.create_reminder(
        title="Hero Test Reminder",
        scheduled_at=now + timedelta(hours=2),
        priority=Priority.HIGH,
    )

    dashboard = DashboardView(service)
    qtbot.addWidget(dashboard)
    dashboard.show()

    # Initial refresh
    dashboard.refresh_data()
    assert dashboard.current_next_reminder is not None
    assert dashboard.current_next_reminder.id == rem.id
    assert not dashboard.hero_complete_btn.isHidden()

    # Repeated refreshes (previously crashed with TypeError on receivers)
    for _ in range(5):
        dashboard.refresh_data()

    # Track how many times complete_reminder is called
    complete_count = 0
    original_complete = service.complete_reminder

    def tracking_complete(reminder_id):
        nonlocal complete_count
        complete_count += 1
        return original_complete(reminder_id)

    service.complete_reminder = tracking_complete

    # Click hero complete button ONCE
    dashboard.hero_complete_btn.click()
    assert complete_count == 1

    # Verify reminder is now completed
    updated_rem = service.get_reminder(rem.id)
    assert updated_rem.status == ReminderStatus.COMPLETED

    # Refresh again now that no pending reminders remain
    dashboard.refresh_data()
    assert dashboard.current_next_reminder is None
    assert dashboard.hero_complete_btn.isHidden() is True
    assert dashboard.hero_snooze_btn.isHidden() is True


def test_scheduler_no_repeated_database_unique_warnings(repair_env, caplog):
    """Verify that reminders already recorded in notification_history do not generate retry loops or warnings."""
    conn, service, settings, notif_svc = repair_env
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notif_svc,
        settings=settings,
    )

    past_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    rem = service.create_reminder(
        title="Already Notified Task",
        scheduled_at=past_time,
        recurrence_rule=RecurrenceRule.NONE,
        allow_past=True,
    )

    # First tick: delivers notification and records occurrence in notification_history
    first_results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(first_results) == 1
    assert first_results[0][0].id == rem.id

    # Subsequent ticks: must NOT re-evaluate the same occurrence or log UNIQUE constraint warnings
    caplog.clear()
    for _ in range(4):
        subsequent_results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
        assert len(subsequent_results) == 0

    # Ensure no UNIQUE constraint warnings or rollbacks were logged
    for record in caplog.records:
        assert "UNIQUE constraint failed" not in record.message
        assert "Transaction rolled back" not in record.message


def test_paused_notifications_delivered_after_unpausing(repair_env):
    """Verify that reminders held while paused are successfully delivered once unpaused."""
    conn, service, settings, notif_svc = repair_env
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notif_svc,
        settings=settings,
    )

    past_time = datetime.now(timezone.utc) - timedelta(minutes=2)
    rem = service.create_reminder(
        title="Held Then Delivered",
        scheduled_at=past_time,
        allow_past=True,
    )

    # Pause notifications
    scheduler.pause_notifications()
    assert scheduler.is_paused is True

    # Check while paused -> held
    held_results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(held_results) == 1
    assert held_results[0][1].mechanism == "held_paused"

    # Verify notification_history does NOT mark it as triggered/delivered yet
    hist = service.get_notification_history(rem.id)
    assert len(hist) == 0

    # Resume notifications
    scheduler.resume_notifications()
    assert scheduler.is_paused is False

    # Check after unpause -> delivered!
    delivered_results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(delivered_results) == 1
    assert delivered_results[0][1].success is True
    assert delivered_results[0][1].mechanism == "mock_toast"

    # Verify notification_history now contains the delivered event
    hist_after = service.get_notification_history(rem.id)
    assert len(hist_after) == 1
    assert hist_after[0].status == NotificationStatus.DELIVERED


def test_single_instance_cleanup():
    """Verify SingleInstanceChecker cleanup releases socket correctly."""
    checker1 = SingleInstanceChecker()
    bound1 = checker1.check_or_bind()
    assert bound1 is True

    # Secondary checker detects first instance
    checker2 = SingleInstanceChecker()
    bound2 = checker2.check_or_bind()
    assert bound2 is False

    # Cleanup first instance
    checker1.cleanup()

    # Third checker can now acquire the lock cleanly
    checker3 = SingleInstanceChecker()
    bound3 = checker3.check_or_bind()
    assert bound3 is True
    checker3.cleanup()
