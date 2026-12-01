"""My Reminder Desktop Application Entry Point with Single-Instance & Background Scheduling."""

import argparse
import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app import __app_name__, __version__
from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.notifications.service import NotificationService, register_app_user_model_id
from app.notifications.audio import AudioPlaybackController
from app.scheduler.engine import ReminderScheduler
from app.services.reminder_service import ReminderService
from app.settings.config import APP_ID, get_asset_path, get_db_path, get_logs_dir
from app.settings.user_settings import UserSettings
from app.ui.main_window import MainWindow
from app.utils.single_instance import SingleInstanceChecker

# Setup logging
log_file = get_logs_dir() / "my_reminder.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(str(log_file), encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("my_reminder")


def main() -> int:
    """Bootstrap and launch the My Reminder PySide6 application."""
    logger.info("Starting %s v%s...", __app_name__, __version__)

    # Parse CLI flags
    parser = argparse.ArgumentParser(description=f"{__app_name__} desktop launcher")
    parser.add_argument("--minimized", action="store_true", help="Launch directly into the system tray")
    args, _ = parser.parse_known_args()

    # Register Windows Application User Model ID (AUMID) before creating QApplication
    if sys.platform == "win32":
        register_app_user_model_id(APP_ID)

    # High DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("MyReminder")
    app.setDesktopFileName(APP_ID)

    # Set Window / Taskbar Icon
    app_icon = QIcon()
    ico_path = get_asset_path("assets/icons/my_reminder.ico")
    png_path = get_asset_path("assets/icons/my_reminder.png")
    if ico_path.exists():
        app_icon.addFile(str(ico_path))
    if png_path.exists():
        app_icon.addFile(str(png_path))
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    # 1. Single-Instance Protection
    instance_checker = SingleInstanceChecker()
    if not instance_checker.check_or_bind():
        logger.info("Another instance is running. Exiting current process.")
        return 0

    # 2. Initialize user settings
    settings = UserSettings()

    # 3. Initialize Database and run schema migrations
    db_path = get_db_path()
    logger.info("Connecting to database at %s", db_path)
    db_conn = DatabaseConnection(db_path)

    migration_mgr = MigrationManager(db_conn)
    applied_count = migration_mgr.apply_migrations()
    logger.info("Migrations checked. Applied %d pending migrations.", applied_count)

    # 4. Initialize Reminder Service
    service = ReminderService(db_conn)

    # 5. Initialize Notification Service
    notification_svc = NotificationService()
    audio_controller = AudioPlaybackController(app)
    notification_svc.custom_audio_callback = audio_controller.play

    # 6. Initialize and start Background Scheduler Engine
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notification_svc,
        settings=settings,
        tick_interval_seconds=3,
    )
    scheduler.start()

    # 7. Construct Main Window
    window = MainWindow(
        service=service,
        settings=settings,
        db_conn=db_conn,
        scheduler=scheduler,
        notification_service=notification_svc,
    )

    # Wire scheduler refresh & alert popup callbacks to UI (thread-safe Qt signals)
    scheduler.on_refresh_callback = window.request_refresh
    scheduler.on_reminder_triggered = window.request_due_alert

    # Single-instance activation handler
    instance_checker.show_requested.connect(window.restore_and_activate)

    # Clean shutdown hooks
    app.aboutToQuit.connect(scheduler.shutdown)
    app.aboutToQuit.connect(instance_checker.cleanup)

    # 8. Visibility: Check if starting minimized
    start_minimized = args.minimized or settings.get("start_minimized", False)
    if start_minimized:
        logger.info("Starting minimized to system tray.")
        window.hide()
    else:
        window.show()

    try:
        return app.exec()
    finally:
        scheduler.shutdown()
        instance_checker.cleanup()



if __name__ == "__main__":
    sys.exit(main())
