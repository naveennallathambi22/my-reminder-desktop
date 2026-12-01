"""Recurrence calculations, month-end clamping, and timezone awareness."""

import calendar
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.database.exceptions import SchedulingError
from app.database.models import RecurrenceRule


def get_safe_zoneinfo(tz_name: str) -> ZoneInfo:
    """Return ZoneInfo object, falling back to UTC if invalid."""
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, Exception):
        return ZoneInfo("UTC")


def get_month_clamped_date(year: int, month: int, target_day: int) -> int:
    """Clamp target_day to the maximum days in target year/month.
    
    Handles leap years (Feb 29 vs Feb 28) and 30-day months (Apr, Jun, Sep, Nov).
    """
    _, max_days = calendar.monthrange(year, month)
    return min(target_day, max_days)


def calculate_next_occurrence(
    scheduled_at: datetime,
    rule: RecurrenceRule,
    after_dt: Optional[datetime] = None,
    target_day_of_month: Optional[int] = None,
    tz_name: str = "UTC",
    recurrence_interval: int = 1,
    recurrence_days: Optional[str] = None,
) -> Optional[datetime]:
    """Calculate the next scheduled occurrence after `after_dt`.
    
    Args:
        scheduled_at: Original scheduled local datetime.
        rule: NONE, DAILY, WEEKLY, MONTHLY, or CUSTOM.
        after_dt: Threshold datetime (occurrences <= after_dt are considered past).
        target_day_of_month: Original intended day of month (1-31) for monthly clamping.
        tz_name: IANA timezone string (e.g. 'America/New_York', 'UTC').
        recurrence_interval: Step count for intervals (e.g. every N days/weeks/months).
        recurrence_days: Comma-separated days of week for custom/weekly patterns (e.g. 'Mon,Wed,Fri').
        
    Returns:
        The next occurrence datetime, or None if rule is NONE.
    """
    if rule == RecurrenceRule.NONE:
        return None

    tz = get_safe_zoneinfo(tz_name)
    
    # Ensure datetimes are timezone-aware in the target timezone
    if scheduled_at.tzinfo is None:
        current_dt = scheduled_at.replace(tzinfo=tz)
    else:
        current_dt = scheduled_at.astimezone(tz)

    if after_dt is None:
        threshold_dt = current_dt
    else:
        if after_dt.tzinfo is None:
            threshold_dt = after_dt.replace(tzinfo=tz)
        else:
            threshold_dt = after_dt.astimezone(tz)

    # Determine original intended target day of month
    orig_day = target_day_of_month if target_day_of_month is not None else scheduled_at.day

    next_dt = current_dt
    interval = max(1, recurrence_interval)

    if rule == RecurrenceRule.DAILY:
        # Advance day by day (or interval) until > threshold_dt
        while next_dt <= threshold_dt:
            try:
                new_date = next_dt.date() + timedelta(days=interval)
                next_dt = datetime(
                    new_date.year, new_date.month, new_date.day,
                    current_dt.hour, current_dt.minute, current_dt.second, current_dt.microsecond,
                    tzinfo=tz
                )
            except Exception as e:
                raise SchedulingError(f"Error advancing daily reminder: {e}") from e
        return next_dt

    elif rule == RecurrenceRule.WEEKLY:
        # If specific days are selected in weekly pattern, handle them
        if recurrence_days and recurrence_days.strip():
            day_map = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
            target_days = {
                day_map[d[:3].capitalize()]
                for d in recurrence_days.split(",")
                if d.strip() and d[:3].capitalize() in day_map
            }
            if target_days:
                while True:
                    new_date = next_dt.date() + timedelta(days=1)
                    next_dt = datetime(
                        new_date.year, new_date.month, new_date.day,
                        current_dt.hour, current_dt.minute, current_dt.second, current_dt.microsecond,
                        tzinfo=tz
                    )
                    if next_dt.weekday() in target_days and next_dt > threshold_dt:
                        return next_dt

        # Default weekly advancement
        while next_dt <= threshold_dt:
            try:
                new_date = next_dt.date() + timedelta(days=7 * interval)
                next_dt = datetime(
                    new_date.year, new_date.month, new_date.day,
                    current_dt.hour, current_dt.minute, current_dt.second, current_dt.microsecond,
                    tzinfo=tz
                )
            except Exception as e:
                raise SchedulingError(f"Error advancing weekly reminder: {e}") from e
        return next_dt

    elif rule == RecurrenceRule.MONTHLY:
        # Advance month by month respecting target_day_of_month and month-end clamping
        year = next_dt.year
        month = next_dt.month

        while next_dt <= threshold_dt:
            month += interval
            while month > 12:
                month -= 12
                year += 1

            clamped_day = get_month_clamped_date(year, month, orig_day)
            try:
                next_dt = datetime(
                    year, month, clamped_day,
                    current_dt.hour, current_dt.minute, current_dt.second, current_dt.microsecond,
                    tzinfo=tz
                )
            except Exception as e:
                raise SchedulingError(f"Error advancing monthly reminder: {e}") from e

        return next_dt

    elif rule == RecurrenceRule.CUSTOM:
        # Custom recurrence: checks specific days of week if provided, or custom day interval
        if recurrence_days and recurrence_days.strip():
            day_map = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
            target_days = {
                day_map[d[:3].capitalize()]
                for d in recurrence_days.split(",")
                if d.strip() and d[:3].capitalize() in day_map
            }
            if target_days:
                while True:
                    new_date = next_dt.date() + timedelta(days=1)
                    next_dt = datetime(
                        new_date.year, new_date.month, new_date.day,
                        current_dt.hour, current_dt.minute, current_dt.second, current_dt.microsecond,
                        tzinfo=tz
                    )
                    if next_dt.weekday() in target_days and next_dt > threshold_dt:
                        return next_dt

        # Otherwise advance by interval days
        while next_dt <= threshold_dt:
            try:
                new_date = next_dt.date() + timedelta(days=interval)
                next_dt = datetime(
                    new_date.year, new_date.month, new_date.day,
                    current_dt.hour, current_dt.minute, current_dt.second, current_dt.microsecond,
                    tzinfo=tz
                )
            except Exception as e:
                raise SchedulingError(f"Error advancing custom reminder: {e}") from e
        return next_dt

    return None
