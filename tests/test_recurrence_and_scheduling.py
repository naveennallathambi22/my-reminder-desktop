"""Tests for recurrence calculation, month-end clamping, leap years, and DST."""

from datetime import datetime
from zoneinfo import ZoneInfo
import pytest

from app.database.models import RecurrenceRule
from app.services.recurrence import calculate_next_occurrence, get_month_clamped_date


def test_daily_recurrence():
    base = datetime(2026, 10, 12, 9, 30, 0, tzinfo=ZoneInfo("UTC"))
    next_occ = calculate_next_occurrence(base, RecurrenceRule.DAILY)
    assert next_occ == datetime(2026, 10, 13, 9, 30, 0, tzinfo=ZoneInfo("UTC"))


def test_weekly_recurrence():
    base = datetime(2026, 10, 12, 14, 0, 0, tzinfo=ZoneInfo("UTC"))  # Monday
    next_occ = calculate_next_occurrence(base, RecurrenceRule.WEEKLY)
    assert next_occ == datetime(2026, 10, 19, 14, 0, 0, tzinfo=ZoneInfo("UTC"))  # Following Monday
    assert next_occ.weekday() == base.weekday()


def test_monthly_standard_recurrence():
    base = datetime(2026, 5, 15, 10, 0, 0, tzinfo=ZoneInfo("UTC"))
    next_occ = calculate_next_occurrence(base, RecurrenceRule.MONTHLY)
    assert next_occ == datetime(2026, 6, 15, 10, 0, 0, tzinfo=ZoneInfo("UTC"))


def test_month_end_clamping_non_leap_year():
    """Jan 31 clamped to Feb 28 in a non-leap year (2026)."""
    base = datetime(2026, 1, 31, 8, 0, 0, tzinfo=ZoneInfo("UTC"))
    feb_occ = calculate_next_occurrence(base, RecurrenceRule.MONTHLY, target_day_of_month=31)
    assert feb_occ == datetime(2026, 2, 28, 8, 0, 0, tzinfo=ZoneInfo("UTC"))

    # Advancing from Feb clamped date should restore March 31!
    mar_occ = calculate_next_occurrence(feb_occ, RecurrenceRule.MONTHLY, target_day_of_month=31)
    assert mar_occ == datetime(2026, 3, 31, 8, 0, 0, tzinfo=ZoneInfo("UTC"))

    # March 31 to April 30
    apr_occ = calculate_next_occurrence(mar_occ, RecurrenceRule.MONTHLY, target_day_of_month=31)
    assert apr_occ == datetime(2026, 4, 30, 8, 0, 0, tzinfo=ZoneInfo("UTC"))


def test_month_end_clamping_leap_year():
    """Jan 31 clamped to Feb 29 in a leap year (2028)."""
    base = datetime(2028, 1, 31, 12, 0, 0, tzinfo=ZoneInfo("UTC"))
    feb_occ = calculate_next_occurrence(base, RecurrenceRule.MONTHLY, target_day_of_month=31)
    assert feb_occ == datetime(2028, 2, 29, 12, 0, 0, tzinfo=ZoneInfo("UTC"))


def test_dst_transition_preserves_wall_clock_time():
    """Ensure that daily recurrence across a DST transition maintains the local wall-clock time."""
    tz = "America/New_York"
    # US DST ends first Sunday in November (Nov 1, 2026: clocks fall back from EDT to EST)
    base = datetime(2026, 10, 31, 9, 0, 0, tzinfo=ZoneInfo(tz))
    next_occ = calculate_next_occurrence(base, RecurrenceRule.DAILY, tz_name=tz)

    assert next_occ.year == 2026
    assert next_occ.month == 11
    assert next_occ.day == 1
    # Wall clock time remains exactly 09:00 AM
    assert next_occ.hour == 9
    assert next_occ.minute == 0
