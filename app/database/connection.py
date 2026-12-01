"""SQLite connection handling, PRAGMA configuration, and transaction management."""

import sqlite3
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional, Union

from app.database.exceptions import DatabaseError

logger = logging.getLogger(__name__)


class DatabaseConnection:
    """Manages SQLite database connections and PRAGMA settings."""

    def __init__(self, db_path: Union[str, Path]):
        self.db_path = str(db_path)
        self.is_memory = self.db_path == ":memory:"
        self._memory_conn: Optional[sqlite3.Connection] = None

    def _configure_connection(self, conn: sqlite3.Connection) -> None:
        """Apply performance, integrity, and concurrency pragmas."""
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON;")
        if not self.is_memory:
            cursor.execute("PRAGMA journal_mode = WAL;")
            cursor.execute("PRAGMA synchronous = NORMAL;")
        cursor.execute("PRAGMA busy_timeout = 5000;")

    def get_raw_connection(self) -> sqlite3.Connection:
        """Create and configure a fresh raw SQLite connection."""
        if self.is_memory:
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._configure_connection(self._memory_conn)
            return self._memory_conn

        try:
            # Ensure parent directory exists
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
            self._configure_connection(conn)
            return conn
        except sqlite3.Error as e:
            logger.error("Failed to connect to SQLite database at %s: %s", self.db_path, e)
            raise DatabaseError(f"Database connection error: {e}") from e

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager providing an atomic transactional connection."""
        conn = self.get_raw_connection()
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.warning("Transaction rolled back due to error: %s", e)
            raise
        finally:
            if not self.is_memory:
                conn.close()

    def close(self) -> None:
        """Close persistent connection if any (useful for in-memory DBs in tests)."""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None
