"""Windows 11 Native Notification Service using WinRT / windows-toasts with tray fallback."""

import ctypes
import logging
import os
import platform
import shutil
import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from app.settings.config import APP_ID, APP_NAME, get_asset_path, get_data_dir

logger = logging.getLogger(__name__)


def _get_persistent_icon_path() -> Optional[Path]:
    """Ensure the app icon PNG exists at a persistent local appdata path for Windows Notification Center."""
    try:
        src = get_asset_path("assets/icons/my_reminder.png")
        dst = get_data_dir() / "my_reminder.png"
        if src.exists():
            if not dst.exists() or src.stat().st_size != dst.stat().st_size:
                shutil.copy2(src, dst)
            return dst
        if dst.exists():
            return dst
    except Exception as e:
        logger.debug("Could not resolve persistent notification icon path: %s", e)
    return None


def _ensure_windows_aumid_registry(aumid: str, display_name: str) -> None:
    """Register HKCU AppUserModelId metadata and Action Center persistence for Windows 10/11."""
    if sys.platform != "win32":
        return
    if os.environ.get("MY_REMINDER_TEST_MODE", "").lower() in ("1", "true", "yes") or "pytest" in sys.modules:
        return

    try:
        import winreg

        icon_path = _get_persistent_icon_path()
        aumid_key_path = rf"Software\Classes\AppUserModelId\{aumid}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, aumid_key_path) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, display_name)
            winreg.SetValueEx(key, "IconBackgroundColor", 0, winreg.REG_SZ, "FF1E293B")
            if icon_path and icon_path.exists():
                winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(icon_path))

        notif_settings_path = rf"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings\{aumid}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, notif_settings_path) as key:
            winreg.SetValueEx(key, "ShowInActionCenter", 0, winreg.REG_DWORD, 1)
    except Exception as e:
        logger.warning("Could not register HKCU AUMID metadata for %s: %s", aumid, e)


# Register Windows 10/11 Application User Model ID (AUMID)
def register_app_user_model_id(aumid: str = APP_ID) -> bool:
    """Set the Windows Application User Model ID and register display metadata for notifications."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(aumid)
            _ensure_windows_aumid_registry(aumid, APP_NAME)
            logger.info("Successfully registered Windows AUMID: %s", aumid)
            return True
        except Exception as e:
            logger.warning("Could not set process AppUserModelID: %s", e)
    return False


@dataclass
class NotificationResult:
    """Record of a notification attempt."""
    success: bool
    mechanism: str
    timestamp: datetime
    error_message: Optional[str] = None
    notification_id: Optional[str] = None


class NotificationService:
    """Manages dispatching native Windows 11 notifications and audio chimes."""

    def __init__(
        self,
        app_title: str = APP_NAME,
        tray_callback: Optional[Callable[[str, str], None]] = None,
        test_mode: Optional[bool] = None,
    ):
        self.app_title = app_title
        self.tray_callback = tray_callback
        
        # Test mode auto-detection:
        # Check environment variable MY_REMINDER_TEST_MODE, or if pytest/unittest is active in sys.modules
        import os
        if test_mode is None:
            self.test_mode = (
                os.environ.get("MY_REMINDER_TEST_MODE", "").lower() in ("1", "true", "yes")
                or "pytest" in sys.modules
                or "unittest" in sys.modules
            )
        else:
            self.test_mode = test_mode

        self.dispatched_notifications = []
        self._local = threading.local()
        self._action_callback: Optional[Callable[..., None]] = None
        self.custom_audio_callback: Optional[Callable[[str], None]] = None

        if not self.test_mode:
            self.aumid_registered = register_app_user_model_id()
        else:
            self.aumid_registered = False
            logger.info("NotificationService initialized in TEST MODE (native OS toasts disabled).")

    def _get_toaster(self):
        """Get or initialize thread-local WinRT toaster to avoid COM apartment marshalling errors."""
        if sys.platform != "win32" or self.test_mode:
            return None
        toaster = getattr(self._local, "toaster", None)
        if toaster is None:
            try:
                from windows_toasts import InteractableWindowsToaster
                toaster = InteractableWindowsToaster(self.app_title, notifierAUMID=APP_ID)
                self._local.toaster = toaster
                logger.debug(
                    "WinRT InteractableWindowsToaster initialized with AUMID=%s on thread %s.",
                    APP_ID,
                    threading.current_thread().name,
                )
            except Exception as e:
                logger.warning("Failed to initialize WinRT toaster on thread %s: %s", threading.current_thread().name, e)
                return None
        return toaster

    @property
    def _toaster(self):
        return self._get_toaster()

    @_toaster.setter
    def _toaster(self, value):
        self._local.toaster = value

    def set_action_callback(self, callback: Callable[..., None]):
        """Set callback function for toast button actions: callback(reminder_id, action_name, param)."""
        self._action_callback = callback

    def _dispatch_action(self, reminder_id: int, action: str, param: int = 0):
        """Invoke action callback with signature flexibility."""
        if not self._action_callback:
            return
        try:
            import inspect
            sig = inspect.signature(self._action_callback)
            if len(sig.parameters) >= 3:
                self._action_callback(reminder_id, action, param)
            else:
                self._action_callback(reminder_id, action)
        except Exception as e:
            logger.error("Error executing action callback for reminder %s (%s): %s", reminder_id, action, e)

    def _init_toaster(self):
        """Initialize windows-toasts WinRT toaster on current thread."""
        if sys.platform != "win32":
            logger.info("Non-Windows platform detected; notifications will use tray/log fallback.")
            return
        self._get_toaster()

    def show_notification(
        self,
        title: str,
        message: str,
        reminder_id: Optional[int] = None,
        scheduled_time: Optional[datetime] = None,
        sound_enabled: bool = True,
        sound_name: str = "default",
        custom_sound_path: Optional[str] = None,
        priority: str = "MEDIUM",
        allow_actions: bool = True,
    ) -> NotificationResult:
        """Deliver a notification to the user via Windows 11 Action Center or tray fallback.
        
        Args:
            title: Reminder title.
            message: Reminder description or details.
            reminder_id: Database reminder ID for action routing.
            scheduled_time: Scheduled local or UTC datetime.
            sound_enabled: Whether to play an audio chime.
            sound_name: Configured sound type ('default', 'reminder', 'alarm', 'silent', 'custom').
            custom_sound_path: Optional WAV/MP3 file path for custom playback.
            priority: Priority label (CRITICAL, HIGH, MEDIUM, LOW).
            allow_actions: Whether to include interactive Snooze, Dismiss, and Complete controls.
        """
        now = datetime.now(timezone.utc)
        header_text = f"{self.app_title}: {title}" if title else self.app_title

        # Include formatted scheduled time in message body
        body_parts = []
        if scheduled_time:
            loc_dt = scheduled_time.astimezone() if scheduled_time.tzinfo else scheduled_time
            body_parts.append(f"⏰ Scheduled: {loc_dt.strftime('%b %d, %Y at %I:%M %p')}")
        if message:
            body_parts.append(message)
        body_text = "\n".join(body_parts) if body_parts else "You have a scheduled reminder."

        # Safety Check: Prevent automated test fixtures/records from firing real notifications in production
        is_test_data = any(
            pattern in title
            for pattern in (
                "Concurrent Reminder #",
                "Due Task",
                "Unit Test",
                "QA Test",
                "Smoke Test",
                "[TEST]",
            )
        )
        if not self.test_mode and is_test_data:
            logger.warning(
                "SAFETY BLOCK: Prevented dispatch of test reminder '%s' (reminder_id=%s) in production mode.",
                title,
                reminder_id,
            )
            return NotificationResult(
                success=False,
                mechanism="blocked_test_data",
                timestamp=now,
                error_message="Test reminder blocked from production notification dispatch.",
            )

        # Test Mode: Capture in memory for test assertions without touching Windows shell or audio
        if self.test_mode:
            logger.info("[TEST MODE] Suppressed OS toast for reminder_id=%s ('%s')", reminder_id, title)
            self.dispatched_notifications.append({
                "title": title,
                "message": body_text,
                "reminder_id": reminder_id,
                "scheduled_time": scheduled_time,
                "priority": priority,
                "sound_enabled": sound_enabled,
                "sound_name": sound_name,
                "allow_actions": allow_actions,
                "timestamp": now,
            })
            return NotificationResult(
                success=True,
                mechanism="windows_toast",
                timestamp=now,
                notification_id=f"test_toast_{reminder_id}_{int(now.timestamp())}",
            )

        # 1. Play audio chime if enabled (skip if explicitly silent)
        is_silent = (not sound_enabled) or (sound_name.lower() in ("silent", "none"))
        is_custom = sound_name.lower() == "custom"
        if not is_silent and is_custom:
            if custom_sound_path and self.custom_audio_callback:
                try:
                    self.custom_audio_callback(custom_sound_path)
                except Exception:
                    logger.exception("Could not request custom reminder sound playback.")
            elif not custom_sound_path:
                logger.warning("Custom sound selected but no custom_sound_path was supplied.")
        elif not is_silent and sys.platform == "win32":
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION if priority in ("CRITICAL", "HIGH") else winsound.MB_ICONASTERISK)
            except Exception as e:
                logger.debug("Sound playback error: %s", e)

        # 2. Try WinRT Toast Notification
        toaster = self._get_toaster()
        if toaster is not None:
            try:
                from windows_toasts import (
                    AudioSource,
                    Toast,
                    ToastAudio,
                    ToastButton,
                    ToastDisplayImage,
                    ToastDuration,
                    ToastImagePosition,
                    ToastInputSelectionBox,
                    ToastScenario,
                    ToastSelection,
                )

                toast_lines = [title or self.app_title]
                if scheduled_time:
                    loc_dt = scheduled_time.astimezone() if scheduled_time.tzinfo else scheduled_time
                    toast_lines.append(f"⏰ Scheduled: {loc_dt.strftime('%b %d, %Y at %I:%M %p')}")
                if message:
                    toast_lines.append(message)
                if len(toast_lines) == 1:
                    toast_lines.append("You have a scheduled reminder.")

                toast = Toast(toast_lines)
                toast.duration = ToastDuration.Long

                icon_path = _get_persistent_icon_path()
                if icon_path and icon_path.exists():
                    toast.AddImage(ToastDisplayImage.fromPath(str(icon_path), position=ToastImagePosition.AppLogo))

                # Configure sound source
                if is_silent or is_custom:
                    toast.audio = ToastAudio(silent=True)
                else:
                    snd_lower = sound_name.lower()
                    if snd_lower == "reminder":
                        toast.audio = ToastAudio(sound=AudioSource.Reminder)
                    elif snd_lower == "alarm":
                        toast.audio = ToastAudio(sound=AudioSource.Alarm)
                    else:
                        toast.audio = ToastAudio(sound=AudioSource.Default)

                if priority == "CRITICAL":
                    toast.scenario = ToastScenario.Alarm
                elif allow_actions and reminder_id is not None:
                    toast.scenario = ToastScenario.Reminder

                toast.on_failed = lambda args: logger.error(
                    "WinRT toast failed event for reminder %s ('%s'): %s",
                    reminder_id,
                    title,
                    getattr(args, "error_code", args),
                )

                # Add interactive action buttons
                if allow_actions and reminder_id is not None:
                    action_state = {"handled": False}
                    # 5-option Snooze selection box
                    snooze_input = ToastInputSelectionBox(
                        input_id="snooze_mins",
                        caption="Snooze / Remind again:",
                        selections=[
                            ToastSelection("5", "Remind in 5 minutes"),
                            ToastSelection("10", "Remind in 10 minutes"),
                            ToastSelection("15", "Remind in 15 minutes"),
                            ToastSelection("30", "Remind in 30 minutes"),
                            ToastSelection("60", "Remind in 1 hour"),
                        ],
                        default_selection=ToastSelection("10", "Remind in 10 minutes"),
                    )
                    toast.AddInput(snooze_input)

                    def on_toast_activated(args):
                        arg_str = getattr(args, "arguments", "") or ""
                        inputs = getattr(args, "inputs", {}) or {}
                        logger.info("Toast activated: %s with inputs: %s", arg_str, inputs)
                        action_state["handled"] = True
                        if arg_str.startswith(f"snooze_{reminder_id}"):
                            mins = int(inputs.get("snooze_mins", 10))
                            self._dispatch_action(reminder_id, "snooze", mins)
                        elif arg_str.startswith(f"dismiss_{reminder_id}"):
                            self._dispatch_action(reminder_id, "dismiss", 0)
                        elif arg_str.startswith(f"complete_{reminder_id}"):
                            self._dispatch_action(reminder_id, "complete", 0)
                        else:
                            # Clicked toast body: open interactive alert window
                            self._dispatch_action(reminder_id, "open", 0)

                    def on_toast_dismissed(args):
                        if action_state["handled"]:
                            return
                        try:
                            from winrt.windows.ui.notifications import ToastDismissalReason
                            reason = getattr(args, "reason", None)
                            if reason == ToastDismissalReason.USER_CANCELED:
                                action_state["handled"] = True
                                logger.info("User closed/dismissed toast for reminder %d", reminder_id)
                                self._dispatch_action(reminder_id, "dismiss", 0)
                        except Exception as ex:
                            logger.debug("Toast dismissal reason check: %s", ex)

                    toast.on_activated = on_toast_activated
                    toast.on_dismissed = on_toast_dismissed

                    btn_snooze = ToastButton("Snooze", arguments=f"snooze_{reminder_id}", relatedInput=snooze_input)
                    toast.AddAction(btn_snooze)

                    btn_dismiss = ToastButton("Dismiss", arguments=f"dismiss_{reminder_id}")
                    toast.AddAction(btn_dismiss)

                    btn_complete = ToastButton("Complete", arguments=f"complete_{reminder_id}")
                    toast.AddAction(btn_complete)

                toaster.show_toast(toast)
                logger.info("Native Windows 11 toast delivered: '%s'", title)
                return NotificationResult(
                    success=True,
                    mechanism="windows_toast",
                    timestamp=now,
                )
            except Exception as e:
                logger.warning("WinRT toast delivery failed: %s. Falling back to system tray.", e)

        # 3. Fallback to System Tray Message
        if self.tray_callback is not None:
            try:
                self.tray_callback(header_text, body_text)
                logger.info("Delivered notification via system tray balloon: '%s'", title)
                return NotificationResult(
                    success=True,
                    mechanism="system_tray",
                    timestamp=now,
                )
            except Exception as e:
                logger.error("Tray notification fallback failed: %s", e)
                return NotificationResult(
                    success=False,
                    mechanism="failed",
                    timestamp=now,
                    error_message=str(e),
                )

        # 4. If neither toaster nor tray callback worked
        logger.warning("No notification display mechanism available.")
        return NotificationResult(
            success=False,
            mechanism="none",
            timestamp=now,
            error_message="Neither WinRT toaster nor system tray callback was available.",
        )
