"""Custom exception hierarchy for My Reminder data and business layers."""


class MyReminderError(Exception):
    """Base exception for all My Reminder errors."""
    pass


# Backward compatibility alias
TigerReminderError = MyReminderError


class ValidationError(MyReminderError):
    """Raised when reminder fields or scheduling parameters fail validation."""
    pass


class DatabaseError(MyReminderError):
    """Raised when an SQLite database operation fails."""
    pass


class MigrationError(DatabaseError):
    """Raised when a schema migration fails or is invalid."""
    pass


class BackupRestoreError(DatabaseError):
    """Raised when backup or restore operation fails."""
    pass


class DuplicateOccurrenceError(DatabaseError):
    """Raised when attempting to record a duplicate notification occurrence."""
    pass


class ReminderNotFoundError(MyReminderError):
    """Raised when a specified reminder is not found in the database."""
    def __init__(self, reminder_id: int):
        super().__init__(f"Reminder with ID {reminder_id} not found.")
        self.reminder_id = reminder_id


class SchedulingError(MyReminderError):
    """Raised when calculating next occurrence or scheduling fails."""
    pass
