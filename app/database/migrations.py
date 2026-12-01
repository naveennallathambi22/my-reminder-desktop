"""Database schema initialization and versioned migrations."""

import sqlite3
import logging
from datetime import datetime, timezone
from typing import Callable, List, Tuple

from app.database.connection import DatabaseConnection
from app.database.exceptions import MigrationError

logger = logging.getLogger(__name__)


# List of migrations: (version: int, name: str, up_sql: str)
MIGRATIONS: List[Tuple[int, str, str]] = [
    (
        1,
        "001_initial_schema",
        """
        -- Reminders table
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL CHECK(length(trim(title)) > 0),
            description TEXT,
            scheduled_at TEXT NOT NULL,
            timezone TEXT NOT NULL DEFAULT 'UTC',
            category TEXT NOT NULL DEFAULT 'General',
            priority TEXT NOT NULL DEFAULT 'MEDIUM' CHECK(priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
            recurrence_rule TEXT NOT NULL DEFAULT 'NONE' CHECK(recurrence_rule IN ('NONE', 'DAILY', 'WEEKLY', 'MONTHLY')),
            status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING', 'COMPLETED', 'SNOOZED', 'DISMISSED')),
            target_day_of_month INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            next_occurrence TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_reminders_status_next ON reminders(status, next_occurrence);
        CREATE INDEX IF NOT EXISTS idx_reminders_scheduled ON reminders(scheduled_at);

        -- Notification event history
        CREATE TABLE IF NOT EXISTS notification_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reminder_id INTEGER NOT NULL REFERENCES reminders(id) ON DELETE CASCADE,
            occurrence_id TEXT NOT NULL UNIQUE,
            scheduled_time TEXT NOT NULL,
            triggered_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'TRIGGERED' CHECK(status IN ('TRIGGERED', 'DELIVERED', 'SNOOZED', 'COMPLETED', 'MISSED')),
            details TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_notification_history_reminder ON notification_history(reminder_id);
        CREATE INDEX IF NOT EXISTS idx_notification_history_occurrence ON notification_history(occurrence_id);
        """
    ),
    (
        2,
        "002_add_tags_support",
        """
        -- Add optional tags column for category/tag filtering in Phase 4
        ALTER TABLE reminders ADD COLUMN tags TEXT DEFAULT '';
        """
    ),
    (
        3,
        "003_custom_recurrence_and_multiple_alerts",
        """
        PRAGMA foreign_keys = OFF;

        CREATE TABLE IF NOT EXISTS reminders_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL CHECK(length(trim(title)) > 0),
            description TEXT,
            scheduled_at TEXT NOT NULL,
            timezone TEXT NOT NULL DEFAULT 'UTC',
            category TEXT NOT NULL DEFAULT 'General',
            priority TEXT NOT NULL DEFAULT 'MEDIUM' CHECK(priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
            recurrence_rule TEXT NOT NULL DEFAULT 'NONE' CHECK(recurrence_rule IN ('NONE', 'DAILY', 'WEEKLY', 'MONTHLY', 'CUSTOM')),
            status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING', 'COMPLETED', 'SNOOZED', 'DISMISSED')),
            target_day_of_month INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            next_occurrence TEXT,
            tags TEXT DEFAULT '',
            recurrence_interval INTEGER DEFAULT 1,
            recurrence_days TEXT DEFAULT '',
            advance_notices TEXT DEFAULT '',
            dismissed_at TEXT
        );

        INSERT INTO reminders_new (
            id, title, description, scheduled_at, timezone, category,
            priority, recurrence_rule, status, target_day_of_month,
            created_at, updated_at, next_occurrence, tags
        )
        SELECT 
            id, title, description, scheduled_at, timezone, category,
            priority, recurrence_rule, status, target_day_of_month,
            created_at, updated_at, next_occurrence, COALESCE(tags, '')
        FROM reminders;

        DROP TABLE reminders;
        ALTER TABLE reminders_new RENAME TO reminders;

        CREATE INDEX IF NOT EXISTS idx_reminders_status_next ON reminders(status, next_occurrence);
        CREATE INDEX IF NOT EXISTS idx_reminders_scheduled ON reminders(scheduled_at);

        -- Upgrade notification_history check constraint to allow DISMISSED status
        CREATE TABLE IF NOT EXISTS notification_history_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reminder_id INTEGER NOT NULL REFERENCES reminders(id) ON DELETE CASCADE,
            occurrence_id TEXT NOT NULL UNIQUE,
            scheduled_time TEXT NOT NULL,
            triggered_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'TRIGGERED' CHECK(status IN ('TRIGGERED', 'DELIVERED', 'SNOOZED', 'COMPLETED', 'MISSED', 'DISMISSED')),
            details TEXT
        );

        INSERT INTO notification_history_new (id, reminder_id, occurrence_id, scheduled_time, triggered_at, status, details)
        SELECT id, reminder_id, occurrence_id, scheduled_time, triggered_at, status, details FROM notification_history;

        DROP TABLE notification_history;
        ALTER TABLE notification_history_new RENAME TO notification_history;

        CREATE INDEX IF NOT EXISTS idx_notification_history_reminder ON notification_history(reminder_id);
        CREATE INDEX IF NOT EXISTS idx_notification_history_occurrence ON notification_history(occurrence_id);

        PRAGMA foreign_keys = ON;
        """
    ),
]


class MigrationManager:
    """Applies and tracks schema migrations."""

    def __init__(self, db_conn: DatabaseConnection):
        self.db_conn = db_conn

    def _ensure_migration_table(self, conn: sqlite3.Connection) -> None:
        """Create schema_migrations tracking table if it does not exist."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            );
        """)

    def get_applied_versions(self, conn: sqlite3.Connection) -> List[int]:
        """Return list of applied migration version numbers."""
        self._ensure_migration_table(conn)
        cursor = conn.cursor()
        cursor.execute("SELECT version FROM schema_migrations ORDER BY version ASC;")
        return [row[0] for row in cursor.fetchall()]

    def get_current_version(self) -> int:
        """Return the current applied migration version."""
        with self.db_conn.transaction() as conn:
            versions = self.get_applied_versions(conn)
            return max(versions) if versions else 0

    def apply_migrations(self, target_version: int = None) -> int:
        """Apply all pending migrations up to target_version (or latest)."""
        with self.db_conn.transaction() as conn:
            self._ensure_migration_table(conn)
            applied = set(self.get_applied_versions(conn))
            applied_count = 0

            for version, name, sql in MIGRATIONS:
                if target_version is not None and version > target_version:
                    continue

                if version not in applied:
                    logger.info("Applying migration %d: %s", version, name)
                    try:
                        conn.executescript(sql)
                        now_iso = datetime.now(timezone.utc).isoformat()
                        conn.execute(
                            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?);",
                            (version, name, now_iso)
                        )
                        applied_count += 1
                        logger.info("Successfully applied migration %d: %s", version, name)
                    except sqlite3.Error as e:
                        logger.error("Failed to apply migration %d (%s): %s", version, name, e)
                        raise MigrationError(f"Migration {version} ({name}) failed: {e}") from e

            return applied_count
