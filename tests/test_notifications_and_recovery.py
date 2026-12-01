"""Tests for notification history, duplicate occurrence prevention, and startup recovery."""

from datetime import datetime, timedelta, timezone
import pytest

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import NotificationStatus, RecurrenceRule
from app.database.exceptions import DuplicateOccurrenceError
from app.services.reminder_service import ReminderService


@pytest.fixture
def service(tmp_path):
    db_file = tmp_path / "test_notifications.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    return ReminderService(conn)


def test_unique_occurrence_prevents_duplicate_events(service):
    now = datetime.now(timezone.utc)
    rem = service.create_reminder(
        title="Check Oven",
        scheduled_at=now + timedelta(hours=1),
    )

    occ_id = f"occ_{rem.id}_20261012_1000"

    # First event succeeds
    event1 = service.record_notification_event(
        reminder_id=rem.id,
        occurrence_id=occ_id,
        scheduled_time=now,
        triggered_at=now,
        status=NotificationStatus.TRIGGERED,
    )
    assert event1.id is not None
    assert event1.occurrence_id == occ_id

    # Duplicate attempt with ignore_duplicate=False raises DuplicateOccurrenceError
    with pytest.raises(DuplicateOccurrenceError):
        service.record_notification_event(
            reminder_id=rem.id,
            occurrence_id=occ_id,
            scheduled_time=now,
            triggered_at=now,
            ignore_duplicate=False,
        )

    # Duplicate attempt with ignore_duplicate=True returns existing without raising
    event_dupe = service.record_notification_event(
        reminder_id=rem.id,
        occurrence_id=occ_id,
        scheduled_time=now,
        triggered_at=now,
        ignore_duplicate=True,
    )
    assert event_dupe.id == event1.id


def test_startup_recovery_handles_missed_reminders(service):
    past_time = datetime(2026, 10, 10, 8, 0, 0, tzinfo=timezone.utc)
    
    # 1. Past one-time reminder
    rem_once = service.create_reminder(
        title="Missed Doctor Appointment",
        scheduled_at=past_time,
        recurrence_rule=RecurrenceRule.NONE,
        allow_past=True,
    )

    # 2. Past recurring reminder
    rem_daily = service.create_reminder(
        title="Missed Daily Vitamins",
        scheduled_at=past_time,
        recurrence_rule=RecurrenceRule.DAILY,
        allow_past=True,
    )

    # Simulate app opening on Oct 12 at 12:00
    now_simulated = datetime(2026, 10, 12, 12, 0, 0, tzinfo=timezone.utc)

    # Verify query detects both as missed
    missed = service.get_missed_reminders(as_of=now_simulated)
    assert len(missed) == 2

    # Execute recovery routine
    summary = service.recover_missed_reminders(as_of=now_simulated)
    assert len(summary) == 2

    # Verify notification history recorded MISSED entries
    hist_once = service.get_notification_history(rem_once.id)
    assert any(h.status == NotificationStatus.MISSED for h in hist_once)

    hist_daily = service.get_notification_history(rem_daily.id)
    assert any(h.status == NotificationStatus.MISSED for h in hist_daily)

    # Verify recurring reminder advanced its next_occurrence past now_simulated
    updated_daily = service.get_reminder(rem_daily.id)
    assert updated_daily.next_occurrence > now_simulated
    assert updated_daily.next_occurrence == datetime(2026, 10, 13, 8, 0, 0, tzinfo=timezone.utc)
