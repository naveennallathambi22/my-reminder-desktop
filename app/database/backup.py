"""SQLite atomic backup and restore engine."""

import sqlite3
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Union

from app.database.connection import DatabaseConnection
from app.database.exceptions import BackupRestoreError
from app.settings.config import get_backup_dir

logger = logging.getLogger(__name__)


class DatabaseBackupManager:
    """Handles online backup and restore for SQLite."""

    def __init__(self, db_conn: DatabaseConnection):
        self.db_conn = db_conn

    def create_backup(self, dest_path: Union[str, Path] = None) -> Path:
        """Create a consistent, atomic snapshot of the SQLite database.
        
        Uses SQLite's online backup API (conn.backup), which works cleanly
        without locks or corruption even while readers and writers are active.
        """
        if dest_path is None:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            dest_path = get_backup_dir() / f"my_reminder_backup_{timestamp}.sqlite"
        else:
            dest_path = Path(dest_path)

        dest_path.parent.mkdir(parents=True, exist_ok=True)

        source_conn = self.db_conn.get_raw_connection()
        dest_conn = None
        try:
            dest_conn = sqlite3.connect(str(dest_path))
            source_conn.backup(dest_conn, pages=100)
            logger.info("Database backup created successfully at %s", dest_path)
            return dest_path
        except sqlite3.Error as e:
            logger.error("Failed to create database backup at %s: %s", dest_path, e)
            raise BackupRestoreError(f"Backup failed: {e}") from e
        finally:
            if dest_conn:
                dest_conn.close()
            if not self.db_conn.is_memory:
                source_conn.close()

    def restore_backup(self, backup_path: Union[str, Path]) -> None:
        """Restore database from a backup file after verifying integrity."""
        backup_path = Path(backup_path)
        if not backup_path.exists():
            raise BackupRestoreError(f"Backup file not found: {backup_path}")

        # Verify integrity of backup file first
        try:
            verify_conn = sqlite3.connect(str(backup_path))
            cursor = verify_conn.cursor()
            cursor.execute("PRAGMA integrity_check;")
            result = cursor.fetchone()
            verify_conn.close()
            if not result or result[0] != "ok":
                raise BackupRestoreError(f"Backup file failed integrity check: {result}")
        except sqlite3.Error as e:
            raise BackupRestoreError(f"Corrupt backup file: {e}") from e

        # Stream backup data into target database
        target_conn = self.db_conn.get_raw_connection()
        backup_source = None
        try:
            backup_source = sqlite3.connect(str(backup_path))
            backup_source.backup(target_conn, pages=100)
            logger.info("Successfully restored database from %s", backup_path)
        except sqlite3.Error as e:
            logger.error("Failed to restore database from %s: %s", backup_path, e)
            raise BackupRestoreError(f"Restore failed: {e}") from e
        finally:
            if backup_source:
                backup_source.close()
            if not self.db_conn.is_memory:
                target_conn.close()
