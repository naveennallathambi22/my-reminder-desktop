"""Unit and integration tests for the Streamlit web dashboard data handling logic."""

from datetime import datetime, timezone
import pytest

from app.database.models import Priority, RecurrenceRule, Reminder, ReminderStatus
from streamlit_app.utils import ensure_utc, parse_export_data, validate_import_item


def test_ensure_utc():
    """Verify datetime normalization to UTC."""
    naive_dt = datetime(2026, 10, 15, 12, 0, 0)
    utc_dt = ensure_utc(naive_dt)
    assert utc_dt.tzinfo == timezone.utc

    aware_dt = datetime(2026, 10, 15, 12, 0, 0, tzinfo=timezone.utc)
    res_dt = ensure_utc(aware_dt)
    assert res_dt == aware_dt


def test_parse_export_data():
    """Verify that reminders convert cleanly to dictionaries for export."""
    now = datetime.now(timezone.utc)
    rem = Reminder(
        id="test-123",
        title="Team Standup",
        description="Daily scrum sync",
        scheduled_at=now,
        category="Work",
        priority=Priority.HIGH,
        recurrence_rule=RecurrenceRule.DAILY,
        status=ReminderStatus.PENDING,
    )

    exported = parse_export_data([rem])
    assert len(exported) == 1
    record = exported[0]
    assert record["id"] == "test-123"
    assert record["title"] == "Team Standup"
    assert record["category"] == "Work"
    assert record["priority"] == "HIGH"
    assert record["recurrence_rule"] == "DAILY"


def test_validate_import_item_valid():
    """Verify validation passes for properly formatted import dictionaries."""
    raw = {
        "title": "Buy groceries",
        "description": "Apples, Milk, Bread",
        "scheduled_at": "2026-10-20T10:00:00+00:00",
        "category": "Personal",
        "priority": "HIGH",
        "recurrence_rule": "WEEKLY",
    }
    is_valid, msg, clean = validate_import_item(raw)
    assert is_valid is True
    assert msg == "Valid"
    assert clean is not None
    assert clean["title"] == "Buy groceries"
    assert clean["priority"] == Priority.HIGH
    assert clean["recurrence_rule"] == RecurrenceRule.WEEKLY
    assert isinstance(clean["scheduled_at"], datetime)


def test_validate_import_item_missing_title():
    """Verify validation fails when title is empty or missing."""
    raw = {
        "title": "   ",
        "scheduled_at": "2026-10-20T10:00:00+00:00",
    }
    is_valid, msg, clean = validate_import_item(raw)
    assert is_valid is False
    assert "Missing title" in msg
    assert clean is None


def test_validate_import_item_invalid_datetime():
    """Verify validation catches bad date formats."""
    raw = {
        "title": "Doctor Appointment",
        "scheduled_at": "invalid-datetime-string",
    }
    is_valid, msg, clean = validate_import_item(raw)
    assert is_valid is False
    assert "Invalid scheduled_at ISO format" in msg
    assert clean is None


def test_validate_import_item_defaults():
    """Verify fallback defaults for priority, category, and recurrence."""
    raw = {
        "title": "Read Book",
        "scheduled_at": "2026-10-20T15:00:00+00:00",
    }
    is_valid, msg, clean = validate_import_item(raw)
    assert is_valid is True
    assert clean is not None
    assert clean["category"] == "General"
    assert clean["priority"] == Priority.MEDIUM
    assert clean["recurrence_rule"] == RecurrenceRule.NONE
