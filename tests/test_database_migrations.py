"""Tests for database initialization, schema versioning, and migrations."""

import sqlite3
import pytest
from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager, MIGRATIONS


def test_migrations_applied_incrementally(tmp_path):
    """Test that migrations are applied in order and tracked in schema_migrations."""
    db_file = tmp_path / "test_migrations.sqlite"
    db_conn = DatabaseConnection(db_file)
    manager = MigrationManager(db_conn)

    assert manager.get_current_version() == 0

    # Apply only migration 1
    applied = manager.apply_migrations(target_version=1)
    assert applied == 1
    assert manager.get_current_version() == 1

    # Verify tables exist after migration 1
    with db_conn.transaction() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = {row[0] for row in cursor.fetchall()}
        assert "reminders" in tables
        assert "notification_history" in tables
        assert "schema_migrations" in tables

    # Apply migration 2
    applied_v2 = manager.apply_migrations(target_version=2)
    assert applied_v2 == 1
    assert manager.get_current_version() == 2

    # Verify migration 2 added the 'tags' column
    with db_conn.transaction() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(reminders);")
        columns = [row["name"] for row in cursor.fetchall()]
        assert "tags" in columns

    # Apply migration 3
    applied_v3 = manager.apply_migrations(target_version=3)
    assert applied_v3 == 1
    assert manager.get_current_version() == 3

    # Verify migration 3 added custom recurrence and advance notices columns
    with db_conn.transaction() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(reminders);")
        columns = [row["name"] for row in cursor.fetchall()]
        assert "recurrence_interval" in columns
        assert "recurrence_days" in columns
        assert "advance_notices" in columns
        assert "dismissed_at" in columns

    # Re-running migrations should be idempotent (0 newly applied)
    assert manager.apply_migrations() == 0


def test_migration_tracking_table_structure(tmp_path):
    """Test the structure and records of schema_migrations."""
    db_file = tmp_path / "test_tracker.sqlite"
    db_conn = DatabaseConnection(db_file)
    manager = MigrationManager(db_conn)
    manager.apply_migrations()

    with db_conn.transaction() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT version, name, applied_at FROM schema_migrations ORDER BY version;")
        rows = cursor.fetchall()
        assert len(rows) == len(MIGRATIONS)
        assert rows[0]["version"] == 1
        assert rows[1]["version"] == 2
        assert rows[2]["version"] == 3
