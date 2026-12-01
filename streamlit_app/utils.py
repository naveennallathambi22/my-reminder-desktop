"""Utility functions for Streamlit web dashboard: export, import, and data handling."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.database.models import Priority, RecurrenceRule, Reminder


def _is_not_na(val: Any) -> bool:
    if val is None:
        return False
    if isinstance(val, float) and val != val:
        return False
    return True


def ensure_utc(dt: datetime) -> datetime:
    """Normalize any datetime to UTC-aware datetime."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_export_data(reminders: List[Reminder]) -> List[Dict[str, Any]]:
    """Convert a list of reminders to JSON/CSV serializable dictionaries."""
    data = []
    for r in reminders:
        data.append(r.to_dict())
    return data


def validate_import_item(item: Dict[str, Any]) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate a single imported reminder dictionary."""
    title = str(item.get("title", "")).strip()
    if not title:
        return False, "Missing title", None

    sched_raw = item.get("scheduled_at") or item.get("next_occurrence")
    if not sched_raw:
        return False, "Missing scheduled_at date/time", None

    try:
        sched_dt = datetime.fromisoformat(str(sched_raw))
    except Exception as e:
        return False, f"Invalid scheduled_at ISO format: {e}", None

    cat = str(item.get("category", "General")).strip() or "General"

    prio_str = str(item.get("priority", "MEDIUM")).upper()
    try:
        prio = Priority(prio_str)
    except ValueError:
        prio = Priority.MEDIUM

    rec_str = str(item.get("recurrence_rule", "NONE")).upper()
    try:
        rec = RecurrenceRule(rec_str)
    except ValueError:
        rec = RecurrenceRule.NONE

    return True, "Valid", {
        "title": title,
        "description": item.get("description") if _is_not_na(item.get("description")) else None,
        "scheduled_at": sched_dt,
        "category": cat,
        "priority": prio,
        "recurrence_rule": rec,
    }
