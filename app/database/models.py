"""Data models and enums for My Reminder."""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Priority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RecurrenceRule(str, Enum):
    NONE = "NONE"
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"
    CUSTOM = "CUSTOM"


class ReminderStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    SNOOZED = "SNOOZED"
    DISMISSED = "DISMISSED"


class NotificationStatus(str, Enum):
    TRIGGERED = "TRIGGERED"
    DELIVERED = "DELIVERED"
    SNOOZED = "SNOOZED"
    COMPLETED = "COMPLETED"
    MISSED = "MISSED"
    DISMISSED = "DISMISSED"


@dataclass
class Reminder:
    title: str
    scheduled_at: datetime
    id: Optional[int] = None
    description: Optional[str] = None
    timezone: str = "UTC"
    category: str = "General"
    priority: Priority = Priority.MEDIUM
    recurrence_rule: RecurrenceRule = RecurrenceRule.NONE
    status: ReminderStatus = ReminderStatus.PENDING
    target_day_of_month: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    next_occurrence: Optional[datetime] = None
    recurrence_interval: int = 1
    recurrence_days: Optional[str] = None
    advance_notices: Optional[str] = None
    dismissed_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
            "timezone": self.timezone,
            "category": self.category,
            "priority": self.priority.value if isinstance(self.priority, Priority) else str(self.priority),
            "recurrence_rule": self.recurrence_rule.value if isinstance(self.recurrence_rule, RecurrenceRule) else str(self.recurrence_rule),
            "status": self.status.value if isinstance(self.status, ReminderStatus) else str(self.status),
            "target_day_of_month": self.target_day_of_month,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "next_occurrence": self.next_occurrence.isoformat() if self.next_occurrence else None,
            "recurrence_interval": self.recurrence_interval,
            "recurrence_days": self.recurrence_days,
            "advance_notices": self.advance_notices,
            "dismissed_at": self.dismissed_at.isoformat() if self.dismissed_at else None,
        }


@dataclass
class NotificationHistory:
    reminder_id: int
    occurrence_id: str
    scheduled_time: datetime
    triggered_at: datetime
    status: NotificationStatus = NotificationStatus.TRIGGERED
    details: Optional[str] = None
    id: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "reminder_id": self.reminder_id,
            "occurrence_id": self.occurrence_id,
            "scheduled_time": self.scheduled_time.isoformat() if self.scheduled_time else None,
            "triggered_at": self.triggered_at.isoformat() if self.triggered_at else None,
            "status": self.status.value if isinstance(self.status, NotificationStatus) else str(self.status),
            "details": self.details,
        }
