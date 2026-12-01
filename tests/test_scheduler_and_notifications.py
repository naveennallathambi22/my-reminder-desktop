"""Unit and integration tests for Windows notifications, background scheduler, and startup manager."""

import platform
import sys
from datetime import datetime, timedelta, timezone
import pytest

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import Priority, RecurrenceRule, NotificationStatus
from app.notifications.service import NotificationResult, NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.reminder_service import ReminderService
from app.services.startup import WindowsStartupManager
from app.settings.user_settings import UserSettings
from app.utils.single_instance import SingleInstanceChecker


@pytest.fixture
def env(tmp_path):
    db_file = tmp_path / "scheduler_test.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    service = ReminderService(conn)
    settings = UserSettings(settings_file=tmp_path / "settings.json")
    notif_svc = NotificationService()
    return conn, service, settings, notif_svc, db_file


def test_notification_service_dispatch(env):
    """Verify that NotificationService dispatches a notification and returns a valid result."""
    _, _, _, notif_svc, _ = env
    result = notif_svc.show_notification(
        title="Unit Test Title",
        message="This is a test notification payload.",
        priority="HIGH",
        sound_enabled=False,
    )

    assert isinstance(result, NotificationResult)
    assert result.success is True
    assert result.mechanism in ("windows_toast", "system_tray")
    assert result.timestamp is not None


def test_scheduler_evaluates_due_reminders(env):
    """Test that ReminderScheduler evaluates due reminders and records DELIVERED events."""
    conn, service, settings, notif_svc, _ = env
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notif_svc,
        settings=settings,
        tick_interval_seconds=1,
    )

    # Create a reminder due in the past
    past_due = datetime.now(timezone.utc) - timedelta(seconds=10)
    rem = service.create_reminder(
        title="Due Task",
        description="Must be triggered",
        scheduled_at=past_due,
        allow_past=True,
    )

    # Run check
    results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(results) == 1
    rem_out, notif_res = results[0]
    assert rem_out.id == rem.id
    assert notif_res.success is True

    # Verify history recorded
    hist = service.get_notification_history(rem.id)
    assert len(hist) == 1
    assert hist[0].status == NotificationStatus.DELIVERED


def test_simultaneous_reminders_handling(env):
    """Test that multiple reminders scheduled for the exact same second are all handled."""
    conn, service, settings, notif_svc, _ = env
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notif_svc,
        settings=settings,
    )

    same_time = datetime.now(timezone.utc) - timedelta(seconds=5)
    r1 = service.create_reminder(title="Task A", scheduled_at=same_time, allow_past=True)
    r2 = service.create_reminder(title="Task B", scheduled_at=same_time, allow_past=True)
    r3 = service.create_reminder(title="Task C", scheduled_at=same_time, allow_past=True)

    results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(results) == 3
    result_ids = {r.id for r, _ in results}
    assert result_ids == {r1.id, r2.id, r3.id}


def test_duplicate_occurrence_prevention(env):
    """Verify that the scheduler does not trigger the same occurrence more than once."""
    conn, service, settings, notif_svc, _ = env
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notif_svc,
        settings=settings,
    )

    past_time = datetime.now(timezone.utc) - timedelta(seconds=15)
    rem = service.create_reminder(title="Single Alert", scheduled_at=past_time, allow_past=True)

    # First evaluation triggers delivery
    first_run = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(first_run) == 1

    # Second evaluation immediately after must NOT trigger duplicate delivery
    second_run = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(second_run) == 0


def test_pause_and_resume_notifications(env):
    """Verify that pausing notifications holds alerts, and resuming releases them."""
    conn, service, settings, notif_svc, _ = env
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notif_svc,
        settings=settings,
    )

    past_time = datetime.now(timezone.utc) - timedelta(seconds=5)
    rem = service.create_reminder(title="Held Alert", scheduled_at=past_time, allow_past=True)

    # Pause notifications
    scheduler.pause_notifications()
    assert scheduler.is_paused is True

    # When paused, evaluation reports held
    paused_run = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(paused_run) == 1
    assert paused_run[0][1].mechanism == "held_paused"

    # Resume notifications
    scheduler.resume_notifications()
    assert scheduler.is_paused is False


def test_schedule_real_test_notification_future(env):
    """Verify scheduling a real test notification 15s in the future."""
    conn, service, settings, notif_svc, _ = env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    test_rem = scheduler.schedule_test_notification(seconds=15, title="15s Test", message="Check test alert")
    assert test_rem.id is not None
    assert test_rem.category == "Test"

    # Check that it is not yet due now
    due_now = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(due_now) == 0

    # Advance time 16s into the future
    simulated_future = datetime.now(timezone.utc) + timedelta(seconds=16)
    due_future = scheduler.check_due_reminders(as_of=simulated_future)
    assert len(due_future) == 1
    assert due_future[0][0].id == test_rem.id


def test_windows_startup_manager_reversibility():
    """Verify that WindowsStartupManager can enable and cleanly disable without residuals."""
    if not WindowsStartupManager.is_supported():
        pytest.skip("WindowsStartupManager requires Windows platform.")

    # Test enable
    enabled = WindowsStartupManager.enable(minimized=True)
    assert enabled is True
    assert WindowsStartupManager.is_enabled() is True

    # Test disable
    disabled = WindowsStartupManager.disable()
    assert disabled is True
    assert WindowsStartupManager.is_enabled() is False


def test_single_instance_checker():
    """Verify that single instance checker binds socket correctly."""
    checker = SingleInstanceChecker()
    # First bind should succeed
    is_primary = checker.check_or_bind()
    assert is_primary is True
