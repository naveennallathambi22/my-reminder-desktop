"""Headless background runner for My Reminder without GUI."""

import logging
import signal
import sys
import time

from app import __app_name__, __version__
from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.notifications.service import NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.reminder_service import ReminderService
from app.settings.config import get_db_path, get_logs_dir
from app.settings.user_settings import UserSettings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [BG-AGENT] [%(levelname)s]: %(message)s",
    handlers=[
        logging.FileHandler(str(get_logs_dir() / "background_agent.log"), encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("my_reminder_agent")


def run_agent():
    """Run headless scheduler service."""
    logger.info("Initializing %s headless background agent v%s...", __app_name__, __version__)

    settings = UserSettings()
    db_conn = DatabaseConnection(get_db_path())
    MigrationManager(db_conn).apply_migrations()

    service = ReminderService(db_conn)
    notification_svc = NotificationService()

    def handle_toast_action(reminder_id: int, action: str, param: int = 10):
        logger.info("Background agent handling toast action '%s' for reminder %d", action, reminder_id)
        try:
            if action == "complete":
                service.complete_reminder(reminder_id)
            elif action == "snooze":
                service.snooze_reminder(reminder_id, snooze_minutes=param or 10)
            elif action == "dismiss":
                service.dismiss_reminder(reminder_id)
        except Exception as ex:
            logger.error("Error executing action: %s", ex)

    notification_svc.set_action_callback(handle_toast_action)

    scheduler = ReminderScheduler(
        service=service,
        notification_service=notification_svc,
        settings=settings,
        tick_interval_seconds=5,
    )
    scheduler.start()

    running = True

    def handle_exit(signum, frame):
        nonlocal running
        logger.info("Termination signal received. Shutting down background agent...")
        running = False
        scheduler.shutdown()

    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    logger.info("My Reminder background agent is active and monitoring SQLite database.")
    try:
        while running:
            time.sleep(1)
    except KeyboardInterrupt:
        handle_exit(None, None)


if __name__ == "__main__":
    run_agent()
