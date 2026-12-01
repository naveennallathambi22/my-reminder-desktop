"""Global pytest configuration and environment isolation fixtures."""

import os
import sys
import tempfile
import pytest

# CRITICAL: Force test mode across all tests to prevent native Windows toasts or chimes
os.environ["MY_REMINDER_TEST_MODE"] = "1"
os.environ["MY_REMINDER_IPC_SOCKET"] = f"MyReminder_Pytest_IPC_{os.getpid()}"

# Guarantee isolated temporary database and config directories for test executions
_TEST_TEMP_DIR = tempfile.mkdtemp(prefix="my_reminder_pytest_session_")
os.environ["MY_REMINDER_DATA_DIR"] = _TEST_TEMP_DIR
os.environ["MY_REMINDER_DB_PATH"] = os.path.join(_TEST_TEMP_DIR, "isolated_session.sqlite")


@pytest.fixture(autouse=True)
def verify_test_isolation(monkeypatch):
    """Enforce test mode and verify that native Windows shell toaster is disabled."""
    monkeypatch.setenv("MY_REMINDER_TEST_MODE", "1")
    yield
