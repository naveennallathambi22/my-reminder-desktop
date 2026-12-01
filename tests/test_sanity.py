"""Sanity tests for My Reminder project configuration."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import app
from app.settings import APP_NAME, APP_VERSION, DEFAULT_DB_FILE


def test_metadata():
    """Verify application metadata is properly defined."""
    assert app.__app_name__ == "My Reminder"
    assert app.__version__ == "0.1.0"


def test_config_constants():
    """Verify application configuration defaults."""
    assert APP_NAME == "My Reminder"
    assert APP_VERSION == "0.1.0"
    assert DEFAULT_DB_FILE.name.endswith(".sqlite")
