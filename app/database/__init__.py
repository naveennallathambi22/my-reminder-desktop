"""Database package exports."""

from app.database.connection import DatabaseConnection
from app.database.models import (
    Reminder,
    NotificationHistory,
    Priority,
    RecurrenceRule,
    ReminderStatus,
    NotificationStatus,
)
from app.database.exceptions import (
    MyReminderError,
    TigerReminderError,
    ValidationError,
    DatabaseError,
    MigrationError,
    BackupRestoreError,
    DuplicateOccurrenceError,
    ReminderNotFoundError,
    SchedulingError,
)
from app.database.migrations import MigrationManager
from app.database.backup import DatabaseBackupManager

__all__ = [
    "DatabaseConnection",
    "Reminder",
    "NotificationHistory",
    "Priority",
    "RecurrenceRule",
    "ReminderStatus",
    "NotificationStatus",
    "MyReminderError",
    "TigerReminderError",
    "ValidationError",
    "DatabaseError",
    "MigrationError",
    "BackupRestoreError",
    "DuplicateOccurrenceError",
    "ReminderNotFoundError",
    "SchedulingError",
    "MigrationManager",
    "DatabaseBackupManager",
]
