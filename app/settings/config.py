"""Application configuration, paths, and platform defaults."""

import os
import shutil
import sys
from pathlib import Path
from platformdirs import user_data_dir, user_log_dir

APP_NAME = "My Reminder"
APP_VERSION = "0.1.0"
APP_ID = "com.myreminder.desktop"
APP_AUTHOR = "MyReminder"

# Environment variable overrides
ENV_DATA_DIR = "MY_REMINDER_DATA_DIR"
ENV_DB_PATH = "MY_REMINDER_DB_PATH"


def get_data_dir() -> Path:
    """Return the application data directory.
    
    Priority:
    1. MY_REMINDER_DATA_DIR or legacy TIGER_REMINDER_DATA_DIR environment variable
    2. %LOCALAPPDATA%\\MyReminder on Windows (via platformdirs)
    3. Fallback to ~/.my_reminder on non-Windows
    """
    env_dir = os.environ.get(ENV_DATA_DIR) or os.environ.get("TIGER_REMINDER_DATA_DIR")
    if env_dir:
        data_dir = Path(env_dir)
    else:
        data_dir = Path(user_data_dir(appname=APP_NAME, appauthor=APP_AUTHOR))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_logs_dir() -> Path:
    """Return the application logs directory."""
    log_dir = Path(user_log_dir(appname=APP_NAME, appauthor=APP_AUTHOR))
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def get_asset_path(relative_path: str = "") -> Path:
    """Return the absolute path to an asset file, compatible with PyInstaller and development mode."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_dir = Path(sys._MEIPASS)
    else:
        base_dir = Path(__file__).resolve().parent.parent.parent

    target = base_dir / relative_path
    if not target.exists():
        exe_dir = Path(sys.executable).parent
        if (exe_dir / relative_path).exists():
            return exe_dir / relative_path
    return target


def get_db_path() -> Path:
    """Return absolute path to the SQLite database file."""
    env_db = os.environ.get(ENV_DB_PATH) or os.environ.get("TIGER_REMINDER_DB_PATH")
    if env_db:
        db_path = Path(env_db)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return db_path
    
    new_db = get_data_dir() / "my_reminder.sqlite"
    old_db = get_data_dir() / "tiger_reminder.sqlite"
    if not new_db.exists() and old_db.exists():
        try:
            shutil.copy2(old_db, new_db)
        except Exception:
            pass
    return new_db


def get_backup_dir() -> Path:
    """Return path to backup directory."""
    backup_dir = get_data_dir() / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    return backup_dir


# Convenience property constants
DEFAULT_DB_FILE = get_db_path()
DEFAULT_LOG_FILE = get_logs_dir() / "my_reminder.log"
