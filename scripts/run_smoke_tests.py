"""Standalone smoke test runner for Phase 1 verification."""

import sys
import platform
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app
from app.settings import APP_NAME, APP_VERSION, DEFAULT_DB_FILE


def run_checks() -> int:
    print(f"=== My Reminder Environment Smoke Check ===")
    print(f"Python: {platform.python_version()} ({platform.architecture()[0]})")
    print(f"Platform: {platform.system()} {platform.release()} (Build {platform.version()})")

    # 1. App package check
    assert app.__app_name__ == "My Reminder"
    print(f"[OK] App metadata: {APP_NAME} v{APP_VERSION}")

    # 2. SQLite check
    conn = sqlite3.connect(":memory:")
    c = conn.cursor()
    c.execute("CREATE TABLE test (v TEXT)")
    c.execute("INSERT INTO test VALUES ('my_ok')")
    c.execute("SELECT v FROM test")
    assert c.fetchone()[0] == "my_ok"
    conn.close()
    print(f"[OK] SQLite built-in library verified (SQLite {sqlite3.sqlite_version})")

    # 3. Path check
    print(f"[OK] Default database target: {DEFAULT_DB_FILE}")

    # 4. Check installed dependencies
    packages_to_check = [
        ("PySide6", "PySide6 (Qt 6 UI Framework)"),
        ("apscheduler", "APScheduler (Task Scheduler)"),
        ("platformdirs", "platformdirs (Windows Paths)"),
        ("windows_toasts", "windows-toasts (WinRT Notifications)"),
        ("pytest", "pytest (Testing Framework)"),
    ]

    print("\nPackage Import Status:")
    for mod_name, label in packages_to_check:
        try:
            __import__(mod_name)
            print(f"  [INSTALLED] {label}")
        except ImportError:
            print(f"  [PENDING]   {label} (not installed in current interpreter)")

    print("\n[SUCCESS] All basic smoke checks passed!")
    return 0


if __name__ == "__main__":
    sys.exit(run_checks())
