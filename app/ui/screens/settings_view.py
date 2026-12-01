"""Settings view: theme customization, notification alerts, startup behavior, and SQLite backup/restore."""

import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.database.backup import DatabaseBackupManager
from app.database.connection import DatabaseConnection
from app.notifications.service import NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.startup import WindowsStartupManager
from app.settings.config import get_backup_dir, get_data_dir, get_db_path
from app.settings.user_settings import UserSettings

logger = logging.getLogger(__name__)


class SettingsView(QWidget):
    """Configuration screen for visual theme, notifications, startup, and data backups."""

    theme_changed = Signal(str)
    refresh_needed = Signal()

    def __init__(
        self,
        settings: UserSettings,
        db_conn: DatabaseConnection,
        scheduler: Optional[ReminderScheduler] = None,
        notification_service: Optional[NotificationService] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.settings = settings
        self.db_conn = db_conn
        self.scheduler = scheduler
        self.notification_service = notification_service
        self.backup_mgr = DatabaseBackupManager(db_conn)
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(16)

        # Title
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        page_title = QLabel("Settings")
        page_title.setProperty("class", "PageTitle")
        title_col.addWidget(page_title)

        sub_title = QLabel("Preferences, Windows background behavior, and database snapshots.")
        sub_title.setProperty("class", "PageSubtitle")
        title_col.addWidget(sub_title)
        main_layout.addLayout(title_col)

        # 1. Appearance Section
        theme_box = QGroupBox("Appearance & Theme")
        theme_layout = QHBoxLayout(theme_box)
        theme_layout.setContentsMargins(16, 12, 16, 12)

        theme_lbl = QLabel("Interface Theme:")
        theme_layout.addWidget(theme_lbl)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark Theme", "Dark")
        self.theme_combo.addItem("Light Theme", "Light")
        current_theme = self.settings.get("theme", "Dark")
        idx = self.theme_combo.findData(current_theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        theme_layout.addWidget(self.theme_combo)
        theme_layout.addStretch()

        main_layout.addWidget(theme_box)

        # 2. Windows 11 Startup & Background Behavior
        startup_box = QGroupBox("Windows 11 Startup & Background Integration")
        startup_layout = QVBoxLayout(startup_box)
        startup_layout.setContentsMargins(16, 12, 16, 12)
        startup_layout.setSpacing(8)

        self.autostart_check = QCheckBox("Start My Reminder when signing into Windows (Auto-start)")
        self.autostart_check.setChecked(WindowsStartupManager.is_enabled())
        self.autostart_check.toggled.connect(self._on_autostart_toggled)
        startup_layout.addWidget(self.autostart_check)

        self.start_minimized_check = QCheckBox("Start minimized to system tray")
        self.start_minimized_check.setChecked(self.settings.get("start_minimized", False))
        self.start_minimized_check.toggled.connect(lambda val: self.settings.set("start_minimized", val))
        startup_layout.addWidget(self.start_minimized_check)

        self.close_to_tray_check = QCheckBox("Minimize to system tray when closing window instead of exiting")
        self.close_to_tray_check.setChecked(self.settings.get("close_to_tray", True))
        self.close_to_tray_check.toggled.connect(lambda val: self.settings.set("close_to_tray", val))
        startup_layout.addWidget(self.close_to_tray_check)

        main_layout.addWidget(startup_box)

        # 3. Notification & Audio Section
        alerts_box = QGroupBox("Notifications & Real Alert Testing")
        alerts_layout = QVBoxLayout(alerts_box)
        alerts_layout.setContentsMargins(16, 12, 16, 12)
        alerts_layout.setSpacing(10)

        self.sound_check = QCheckBox("Play notification chime when reminder is triggered")
        self.sound_check.setChecked(self.settings.get("sound_enabled", True))
        self.sound_check.toggled.connect(lambda val: self.settings.set("sound_enabled", val))
        alerts_layout.addWidget(self.sound_check)

        self.popup_alert_check = QCheckBox("Show persistent actionable reminder popup window when reminder is due")
        self.popup_alert_check.setChecked(self.settings.get("show_alert_popup", True))
        self.popup_alert_check.toggled.connect(lambda val: self.settings.set("show_alert_popup", val))
        alerts_layout.addWidget(self.popup_alert_check)

        sound_row = QHBoxLayout()
        sound_row.addWidget(QLabel("Notification Sound:"))
        self.sound_combo = QComboBox()
        self.sound_combo.addItem("Default Windows Chime", "default")
        self.sound_combo.addItem("Reminder Alert", "reminder")
        self.sound_combo.addItem("Alarm Tone", "alarm")
        self.sound_combo.addItem("Silent / Mute", "silent")
        self.sound_combo.addItem("Custom Audio File", "custom")
        cur_sound = self.settings.get("notification_sound", "default")
        idx = self.sound_combo.findData(cur_sound)
        if idx >= 0:
            self.sound_combo.setCurrentIndex(idx)
        self.sound_combo.currentIndexChanged.connect(self._on_sound_choice_changed)
        sound_row.addWidget(self.sound_combo)
        sound_row.addStretch()
        alerts_layout.addLayout(sound_row)

        custom_sound_row = QHBoxLayout()
        self.custom_sound_label = QLabel(self._custom_sound_display())
        self.custom_sound_label.setWordWrap(True)
        self.custom_sound_label.setStyleSheet("color: #94A3B8; font-size: 11px;")
        custom_sound_row.addWidget(self.custom_sound_label, 1)
        self.browse_sound_btn = QPushButton("Browse WAV / MP3...")
        self.browse_sound_btn.setProperty("class", "SecondaryButton")
        self.browse_sound_btn.clicked.connect(self._browse_custom_sound)
        custom_sound_row.addWidget(self.browse_sound_btn)
        self.preview_sound_btn = QPushButton("Preview Sound")
        self.preview_sound_btn.setProperty("class", "SecondaryButton")
        self.preview_sound_btn.clicked.connect(self._preview_custom_sound)
        custom_sound_row.addWidget(self.preview_sound_btn)
        alerts_layout.addLayout(custom_sound_row)

        test_row = QHBoxLayout()
        test_row.setSpacing(10)

        self.test_instant_btn = QPushButton("🔔 Test Instant Toast")
        self.test_instant_btn.setProperty("class", "SecondaryButton")
        self.test_instant_btn.clicked.connect(self._send_instant_notification)
        test_row.addWidget(self.test_instant_btn)

        self.test_scheduled_btn = QPushButton("⏳ Schedule Real Alert in 15s")
        self.test_scheduled_btn.setProperty("class", "SecondaryButton")
        self.test_scheduled_btn.clicked.connect(self._schedule_real_test_alert)
        test_row.addWidget(self.test_scheduled_btn)

        self.test_feedback = QLabel("")
        self.test_feedback.setStyleSheet("color: #10B981; font-size: 12px; font-weight: 500;")
        test_row.addWidget(self.test_feedback)
        test_row.addStretch()
        alerts_layout.addLayout(test_row)

        main_layout.addWidget(alerts_box)

        # 4. Defaults Section
        defaults_box = QGroupBox("Reminder Defaults")
        defaults_layout = QGridLayout(defaults_box)
        defaults_layout.setContentsMargins(16, 12, 16, 12)
        defaults_layout.setSpacing(10)

        defaults_layout.addWidget(QLabel("Default Category:"), 0, 0)
        self.default_cat_combo = QComboBox()
        for cat in ["General", "Work", "Personal", "Health", "Finance", "Study"]:
            self.default_cat_combo.addItem(cat)
        self.default_cat_combo.setCurrentText(self.settings.get("default_category", "General"))
        self.default_cat_combo.currentTextChanged.connect(
            lambda val: self.settings.set("default_category", val)
        )
        defaults_layout.addWidget(self.default_cat_combo, 0, 1)

        defaults_layout.addWidget(QLabel("Default Snooze Duration:"), 1, 0)
        self.snooze_combo = QComboBox()
        snooze_presets = [(5, "5 minutes"), (10, "10 minutes"), (15, "15 minutes"), (30, "30 minutes"), (60, "1 hour")]
        for mins, txt in snooze_presets:
            self.snooze_combo.addItem(txt, mins)
        cur_snooze = self.settings.get("default_snooze_minutes", 15)
        s_idx = self.snooze_combo.findData(cur_snooze)
        if s_idx >= 0:
            self.snooze_combo.setCurrentIndex(s_idx)
        self.snooze_combo.currentIndexChanged.connect(
            lambda idx: self.settings.set("default_snooze_minutes", self.snooze_combo.currentData())
        )
        defaults_layout.addWidget(self.snooze_combo, 1, 1)

        main_layout.addWidget(defaults_box)

        # 5. Database & Backups Section
        db_box = QGroupBox("Data Storage & Backups")
        db_layout = QVBoxLayout(db_box)
        db_layout.setContentsMargins(16, 12, 16, 12)
        db_layout.setSpacing(10)

        db_path_lbl = QLabel(f"Active SQLite Database: {get_db_path()}")
        db_path_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        db_path_lbl.setWordWrap(True)
        db_layout.addWidget(db_path_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        backup_btn = QPushButton("💾 Create Database Backup")
        backup_btn.setProperty("class", "SecondaryButton")
        backup_btn.clicked.connect(self._create_backup)
        btn_row.addWidget(backup_btn)

        restore_btn = QPushButton("📥 Restore from Backup...")
        restore_btn.setProperty("class", "SecondaryButton")
        restore_btn.clicked.connect(self._restore_backup)
        btn_row.addWidget(restore_btn)

        btn_row.addStretch()
        db_layout.addLayout(btn_row)

        main_layout.addWidget(db_box)
        main_layout.addStretch()

    def _custom_sound_display(self) -> str:
        path = self.settings.get("custom_sound_path", "")
        return f"Selected custom sound: {path}" if path else "No custom sound selected. Choose a WAV or MP3 file."

    def _on_sound_choice_changed(self):
        choice = self.sound_combo.currentData()
        self.settings.set("notification_sound", choice)
        if choice == "custom" and not self.settings.get("custom_sound_path", ""):
            self.test_feedback.setText("Choose a WAV or MP3 file using Browse.")

    def _browse_custom_sound(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose Reminder Sound",
            str(Path.home()),
            "Audio Files (*.wav *.mp3);;WAV Files (*.wav);;MP3 Files (*.mp3)",
        )
        if not file_path:
            return
        source = Path(file_path)
        if source.suffix.lower() not in (".wav", ".mp3"):
            QMessageBox.warning(self, "Unsupported Audio", "Please select a WAV or MP3 file.")
            return
        try:
            target_dir = get_data_dir() / "custom_sounds"
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / source.name
            if source.resolve() != target.resolve():
                if target.exists() and target.stat().st_size != source.stat().st_size:
                    target = target_dir / f"{source.stem}_{int(datetime.now().timestamp())}{source.suffix.lower()}"
                shutil.copy2(source, target)
            self.settings.set("custom_sound_path", str(target))
            self.settings.set("notification_sound", "custom")
            self.sound_combo.setCurrentIndex(self.sound_combo.findData("custom"))
            self.custom_sound_label.setText(self._custom_sound_display())
            self.test_feedback.setText("✓ Custom reminder sound saved.")
        except Exception as e:
            logger.exception("Could not copy selected reminder sound.")
            QMessageBox.critical(self, "Sound Selection Failed", f"Could not save the selected audio file: {e}")

    def _preview_custom_sound(self):
        path = self.settings.get("custom_sound_path", "")
        if not path or not Path(path).is_file():
            QMessageBox.information(self, "No Custom Sound", "Browse and select a WAV or MP3 file first.")
            return
        if self.notification_service and self.notification_service.custom_audio_callback:
            self.notification_service.custom_audio_callback(path)
            self.test_feedback.setText("▶ Playing custom sound preview.")
        else:
            QMessageBox.warning(self, "Audio Unavailable", "The audio playback component is not initialized.")

    def _on_theme_changed(self):
        selected_theme = self.theme_combo.currentData()
        self.settings.set("theme", selected_theme)
        self.theme_changed.emit(selected_theme)

    def _on_autostart_toggled(self, checked: bool):
        if checked:
            minimized = self.start_minimized_check.isChecked()
            success = WindowsStartupManager.enable(minimized=minimized)
            if success:
                self.settings.set("start_with_windows", True)
                self.test_feedback.setText("✓ Auto-start enabled in Windows registry (HKCU Run).")
            else:
                self.autostart_check.setChecked(False)
                QMessageBox.warning(self, "Registration Error", "Could not write to Windows user registry.")
        else:
            WindowsStartupManager.disable()
            self.settings.set("start_with_windows", False)
            self.test_feedback.setText("✓ Auto-start removed from Windows registry.")

    def _send_instant_notification(self):
        """Dispatches an instant test notification through NotificationService."""
        svc = self.notification_service or NotificationService()
        now_utc = datetime.now(timezone.utc)
        sound_choice = self.sound_combo.currentData() if hasattr(self, "sound_combo") else "default"
        res = svc.show_notification(
            title="Notification Verification",
            message="My Reminder native notification mechanism is operational.",
            scheduled_time=now_utc,
            sound_enabled=self.sound_check.isChecked(),
            sound_name=sound_choice,
            custom_sound_path=self.settings.get("custom_sound_path", ""),
        )
        if res.success:
            self.test_feedback.setText(f"✓ Toast delivered via {res.mechanism}.")
        else:
            self.test_feedback.setText(f"⚠️ Notification delivery error: {res.error_message}")

    def _schedule_real_test_alert(self):
        """Schedules a real reminder in SQLite due in 15 seconds to test background dispatch."""
        if not self.scheduler:
            self.test_feedback.setText("⚠️ Scheduler engine is not attached.")
            return

        rem = self.scheduler.schedule_test_notification(
            seconds=15,
            title="Scheduled Test Alert",
            message="15 seconds elapsed! The My Reminder scheduler successfully fired.",
        )
        self.test_feedback.setText(f"✓ Real alert #{rem.id} scheduled for 15s in the future. Keep app open or minimized.")
        self.refresh_needed.emit()

    def _create_backup(self):
        try:
            backup_path = self.backup_mgr.create_backup()
            size_kb = backup_path.stat().st_size / 1024
            QMessageBox.information(
                self,
                "Backup Successful",
                f"Atomic database backup created successfully!\n\nLocation: {backup_path}\nSize: {size_kb:.1f} KB",
            )
        except Exception as e:
            QMessageBox.critical(self, "Backup Failed", f"Could not create database backup: {e}")

    def _restore_backup(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Database Backup to Restore",
            str(get_backup_dir()),
            "SQLite Databases (*.sqlite *.db);;All Files (*)",
        )
        if not file_path:
            return

        confirm = QMessageBox.warning(
            self,
            "Confirm Database Restore",
            f"Are you sure you want to restore the database from:\n{file_path}?\n\nCurrent reminders will be replaced with the backup data.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return

        try:
            self.backup_mgr.restore_backup(file_path)
            QMessageBox.information(
                self,
                "Restore Successful",
                "Database restored successfully. Data views will now refresh.",
            )
            self.refresh_needed.emit()
        except Exception as e:
            QMessageBox.critical(self, "Restore Failed", f"Could not restore database: {e}")
