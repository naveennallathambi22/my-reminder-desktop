"""Tests for input validation and constraint enforcement."""

from datetime import datetime, timedelta, timezone
import pytest

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import Priority, RecurrenceRule
from app.database.exceptions import ValidationError, ReminderNotFoundError
from app.services.reminder_service import ReminderService


@pytest.fixture
def service(tmp_path):
    db_file = tmp_path / "test_val.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    return ReminderService(conn)


def test_reject_empty_title(service):
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    with pytest.raises(ValidationError, match="cannot be empty"):
        service.create_reminder(title="", scheduled_at=future)

    with pytest.raises(ValidationError, match="cannot be empty"):
        service.create_reminder(title="   ", scheduled_at=future)


def test_reject_oversized_title(service):
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    long_title = "A" * 300
    with pytest.raises(ValidationError, match="cannot exceed 255 characters"):
        service.create_reminder(title=long_title, scheduled_at=future)


def test_reject_past_one_time_reminder(service):
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    with pytest.raises(ValidationError, match="Cannot schedule a one-time reminder in the past"):
        service.create_reminder(
            title="Past Event",
            scheduled_at=past,
            recurrence_rule=RecurrenceRule.NONE,
            allow_past=False,
        )


def test_reject_invalid_priority(service):
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    with pytest.raises(ValidationError, match="Invalid priority"):
        service.create_reminder(title="Valid", scheduled_at=future, priority="SUPER_HIGH")


def test_reject_invalid_recurrence(service):
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    with pytest.raises(ValidationError, match="Invalid recurrence"):
        service.create_reminder(title="Valid", scheduled_at=future, recurrence_rule="BI_WEEKLY")


def test_reject_negative_or_zero_snooze(service):
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    rem = service.create_reminder(title="Task", scheduled_at=future)

    with pytest.raises(ValidationError, match="greater than 0"):
        service.snooze_reminder(rem.id, snooze_minutes=0)

    with pytest.raises(ValidationError, match="greater than 0"):
        service.snooze_reminder(rem.id, snooze_minutes=-10)


def test_nonexistent_reminder_raises_not_found(service):
    with pytest.raises(ReminderNotFoundError):
        service.get_reminder(999999)

    with pytest.raises(ReminderNotFoundError):
        service.delete_reminder(999999)
