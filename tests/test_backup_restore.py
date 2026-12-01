"""Tests for SQLite online backup and restore."""

from datetime import datetime, timedelta, timezone
import pytest

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.backup import DatabaseBackupManager
from app.database.exceptions import BackupRestoreError
from app.services.reminder_service import ReminderService


def test_backup_and_restore(tmp_path):
    primary_db = tmp_path / "primary.sqlite"
    backup_file = tmp_path / "backup.sqlite"
    restored_db = tmp_path / "restored.sqlite"

    conn = DatabaseConnection(primary_db)
    MigrationManager(conn).apply_migrations()
    service = ReminderService(conn)

    # Insert reminders
    now = datetime.now(timezone.utc) + timedelta(days=1)
    r1 = service.create_reminder(title="Backup Test 1", scheduled_at=now)
    r2 = service.create_reminder(title="Backup Test 2", scheduled_at=now + timedelta(hours=2))

    # Create online backup
    backup_mgr = DatabaseBackupManager(conn)
    created_path = backup_mgr.create_backup(backup_file)
    assert created_path.exists()
    assert created_path.stat().st_size > 0

    # Restore into fresh restored_db
    restore_conn = DatabaseConnection(restored_db)
    restore_mgr = DatabaseBackupManager(restore_conn)
    restore_mgr.restore_backup(backup_file)

    # Verify restored data
    restore_service = ReminderService(restore_conn)
    restored_r1 = restore_service.get_reminder(r1.id)
    restored_r2 = restore_service.get_reminder(r2.id)

    assert restored_r1.title == "Backup Test 1"
    assert restored_r2.title == "Backup Test 2"


def test_restore_nonexistent_file_raises_error(tmp_path):
    db_file = tmp_path / "test.sqlite"
    conn = DatabaseConnection(db_file)
    mgr = DatabaseBackupManager(conn)

    with pytest.raises(BackupRestoreError):
        mgr.restore_backup(tmp_path / "does_not_exist.sqlite")


def test_restore_corrupt_file_raises_error(tmp_path):
    db_file = tmp_path / "test2.sqlite"
    corrupt_file = tmp_path / "corrupt.sqlite"
    corrupt_file.write_text("NOT A VALID SQLITE DATABASE FILE")

    conn = DatabaseConnection(db_file)
    mgr = DatabaseBackupManager(conn)

    with pytest.raises(BackupRestoreError):
        mgr.restore_backup(corrupt_file)
