"""QA and reliability regression test suite for Phase 5 verification."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from unittest.mock import MagicMock
import pytest

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import Priority, RecurrenceRule, NotificationStatus, ReminderStatus
from app.notifications.service import NotificationResult, NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.recurrence import calculate_next_occurrence, get_safe_zoneinfo
from app.services.reminder_service import ReminderService
from app.settings.user_settings import UserSettings


@pytest.fixture
def qa_env(tmp_path):
    db_file = tmp_path / "qa_test.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    service = ReminderService(conn)
    settings = UserSettings(settings_file=tmp_path / "qa_settings.json")
    notif_svc = NotificationService()
    return conn, service, settings, notif_svc, db_file


def test_invalid_timezone_fallback_to_utc():
    """Verify that get_safe_zoneinfo gracefully falls back to UTC for invalid timezones."""
    safe_tz = get_safe_zoneinfo("Mars/Olympus_Mons")
    assert str(safe_tz) == "UTC"

    valid_tz = get_safe_zoneinfo("America/New_York")
    assert str(valid_tz) == "America/New_York"


def test_leap_year_to_non_leap_year_monthly_advancement():
    """Test Feb 29, 2028 (leap year) advancing month by month through 2029."""
    base_leap = datetime(2028, 2, 29, 10, 0, 0, tzinfo=ZoneInfo("UTC"))
    # March 2028 (target day was 29)
    mar_occ = calculate_next_occurrence(base_leap, RecurrenceRule.MONTHLY, target_day_of_month=29)
    assert mar_occ.month == 3
    assert mar_occ.day == 29

    # Feb 2029 (non-leap year) clamping 29 -> 28
    feb_2029_base = datetime(2029, 1, 29, 10, 0, 0, tzinfo=ZoneInfo("UTC"))
    feb_2029_occ = calculate_next_occurrence(feb_2029_base, RecurrenceRule.MONTHLY, target_day_of_month=29)
    assert feb_2029_occ.year == 2029
    assert feb_2029_occ.month == 2
    assert feb_2029_occ.day == 28


def test_year_end_rollover_monthly_recurrence():
    """Test monthly recurrence advancing across December to January year boundary."""
    dec_base = datetime(2026, 12, 31, 15, 0, 0, tzinfo=ZoneInfo("UTC"))
    jan_occ = calculate_next_occurrence(dec_base, RecurrenceRule.MONTHLY, target_day_of_month=31)
    assert jan_occ.year == 2027
    assert jan_occ.month == 1
    assert jan_occ.day == 31


def test_notification_failure_resilience_in_scheduler(qa_env):
    """Test that if notification dispatch fails with an unhandled error, the scheduler records the failure and continues."""
    conn, service, settings, notif_svc, _ = qa_env

    # Mock notification_service to raise an unexpected exception
    mock_notif = MagicMock(spec=NotificationService)
    mock_notif.show_notification.side_effect = RuntimeError("Simulated OS notification bus error")

    scheduler = ReminderScheduler(service=service, notification_service=mock_notif, settings=settings)

    past = datetime.now(timezone.utc) - timedelta(seconds=10)
    rem = service.create_reminder(title="Failing Notification Task", scheduled_at=past, allow_past=True)

    results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(results) == 1
    rem_out, notif_res = results[0]
    assert notif_res.success is False
    assert "Simulated OS notification bus error" in notif_res.error_message

    # Verify history recorded the failure details
    hist = service.get_notification_history(rem.id)
    assert len(hist) == 1
    assert hist[0].status == NotificationStatus.MISSED
    assert "Simulated OS notification bus error" in hist[0].details


def test_high_volume_simultaneous_reminders(qa_env):
    """Verify that 10 simultaneous reminders due at the exact same timestamp are all dispatched."""
    conn, service, settings, notif_svc, _ = qa_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    target_time = datetime.now(timezone.utc) - timedelta(seconds=5)
    created_ids = []
    for i in range(10):
        r = service.create_reminder(
            title=f"Concurrent Reminder #{i+1}",
            scheduled_at=target_time,
            priority=Priority.MEDIUM,
            allow_past=True,
        )
        created_ids.append(r.id)

    results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(results) == 10
    result_ids = [r.id for r, _ in results]
    assert sorted(result_ids) == sorted(created_ids)


def test_database_transaction_rollback_preserves_consistency(qa_env):
    """Verify that failed database operations roll back atomically without partial writes."""
    conn, service, _, _, _ = qa_env

    now = datetime.now(timezone.utc) + timedelta(hours=1)
    rem = service.create_reminder(title="Atomic Check", scheduled_at=now)

    # Attempt an update with invalid fields
    with pytest.raises(Exception):
        with conn.transaction() as c:
            c.execute("UPDATE reminders SET title = 'Corrupted Title' WHERE id = ?", (rem.id,))
            # Force integrity failure by inserting null into not-null column
            c.execute("INSERT INTO reminders (title, scheduled_at, timezone) VALUES (NULL, NULL, NULL)")

    # Verify original title was preserved due to transaction rollback
    fresh = service.get_reminder(rem.id)
    assert fresh.title == "Atomic Check"
