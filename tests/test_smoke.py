"""Smoke tests for My Reminder Phase 1 environment."""

import sys
import platform
import sqlite3
from pathlib import Path

# Add project root to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import app
from app.settings import APP_NAME, APP_VERSION, APP_ID, DEFAULT_DB_FILE


def test_python_version():
    """Verify Python interpreter is 3.10 or newer."""
    assert sys.version_info >= (3, 10), f"Python version {sys.version} is older than 3.10"


def test_platform_is_windows():
    """Verify host operating system."""
    assert platform.system() == "Windows", f"Expected Windows, got {platform.system()}"


def test_app_metadata():
    """Verify application version and name."""
    assert app.__app_name__ == "My Reminder"
    assert app.__version__ == "0.1.0"
    assert APP_NAME == "My Reminder"
    assert APP_VERSION == "0.1.0"
    assert APP_ID == "com.myreminder.desktop"


def test_sqlite_builtin_support():
    """Verify built-in SQLite engine is functional."""
    conn = sqlite3.connect(":memory:")
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE smoke_test (id INTEGER PRIMARY KEY, note TEXT)")
    cursor.execute("INSERT INTO smoke_test (note) VALUES ('my_ok')")
    conn.commit()
    cursor.execute("SELECT note FROM smoke_test WHERE id = 1")
    row = cursor.fetchone()
    assert row is not None
    assert row[0] == "my_ok"
    conn.close()


def test_database_path_resolution():
    """Verify database target path resolves correctly."""
    assert DEFAULT_DB_FILE.name.endswith(".sqlite")
