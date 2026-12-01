"""Tests for reminder CRUD operations and database persistence survival."""

from datetime import datetime, timedelta, timezone
import pytest

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import Priority, RecurrenceRule, ReminderStatus
from app.database.exceptions import ReminderNotFoundError
from app.services.reminder_service import ReminderService


@pytest.fixture
def service(tmp_path):
    """Provides a fresh migrated database service."""
    db_file = tmp_path / "test_reminders.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    return ReminderService(conn), db_file


def test_create_and_get_reminder(service):
    svc, _ = service
    now = datetime.now(timezone.utc) + timedelta(hours=2)
    rem = svc.create_reminder(
        title="My Meeting",
        scheduled_at=now,
        description="Discuss roadmap",
        category="Work",
        priority=Priority.HIGH,
        recurrence_rule=RecurrenceRule.NONE,
    )

    assert rem.id is not None
    assert rem.title == "My Meeting"
    assert rem.description == "Discuss roadmap"
    assert rem.priority == Priority.HIGH
    assert rem.status == ReminderStatus.PENDING

    fetched = svc.get_reminder(rem.id)
    assert fetched.id == rem.id
    assert fetched.title == rem.title


def test_data_survives_closing_and_reopening(service):
    svc, db_file = service
    now = datetime.now(timezone.utc) + timedelta(days=1)
    rem = svc.create_reminder(
        title="Persistent Task",
        scheduled_at=now,
        category="Health",
    )
    rem_id = rem.id

    # Simulate application restart: instantiate a completely new DatabaseConnection & Service
    new_conn = DatabaseConnection(db_file)
    new_svc = ReminderService(new_conn)

    reloaded = new_svc.get_reminder(rem_id)
    assert reloaded.id == rem_id
    assert reloaded.title == "Persistent Task"
    assert reloaded.category == "Health"


def test_update_reminder(service):
    svc, _ = service
    now = datetime.now(timezone.utc) + timedelta(hours=3)
    rem = svc.create_reminder(title="Original", scheduled_at=now)

    updated = svc.update_reminder(
        reminder_id=rem.id,
        title="Updated Title",
        priority=Priority.CRITICAL,
        category="Urgent",
    )

    assert updated.title == "Updated Title"
    assert updated.priority == Priority.CRITICAL
    assert updated.category == "Urgent"


def test_delete_reminder(service):
    svc, _ = service
    now = datetime.now(timezone.utc) + timedelta(hours=1)
    rem = svc.create_reminder(title="To Delete", scheduled_at=now)

    deleted = svc.delete_reminder(rem.id)
    assert deleted is True

    with pytest.raises(ReminderNotFoundError):
        svc.get_reminder(rem.id)


def test_complete_one_time_reminder(service):
    svc, _ = service
    now = datetime.now(timezone.utc) + timedelta(hours=1)
    rem = svc.create_reminder(
        title="Single Task",
        scheduled_at=now,
        recurrence_rule=RecurrenceRule.NONE,
    )

    completed = svc.complete_reminder(rem.id)
    assert completed.status == ReminderStatus.COMPLETED
    assert completed.next_occurrence is None


def test_complete_recurring_reminder_advances_schedule(service):
    svc, _ = service
    sched_dt = datetime(2026, 10, 15, 10, 0, 0, tzinfo=timezone.utc)
    rem = svc.create_reminder(
        title="Daily Standup",
        scheduled_at=sched_dt,
        recurrence_rule=RecurrenceRule.DAILY,
        allow_past=True,
    )

    # Complete the Oct 15 occurrence
    as_of = datetime(2026, 10, 15, 10, 5, 0, tzinfo=timezone.utc)
    updated = svc.complete_reminder(rem.id, as_of=as_of)

    # Status should stay PENDING, next_occurrence should advance to Oct 16
    assert updated.status == ReminderStatus.PENDING
    assert updated.next_occurrence.day == 16
    assert updated.next_occurrence.hour == 10


def test_snooze_reminder(service):
    svc, _ = service
    now = datetime(2026, 10, 15, 9, 0, 0, tzinfo=timezone.utc)
    rem = svc.create_reminder(
        title="Snooze Me",
        scheduled_at=now,
        allow_past=True,
    )

    snoozed = svc.snooze_reminder(rem.id, snooze_minutes=30, as_of=now)
    assert snoozed.status == ReminderStatus.SNOOZED
    expected_snooze = now + timedelta(minutes=30)
    assert snoozed.next_occurrence == expected_snooze
