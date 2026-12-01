"""Reversible Windows Startup Manager (HKCU Run key)."""

import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

REG_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_APP_NAME = "MyReminder"
LEGACY_REG_APP_NAME = "TigerReminder"


class WindowsStartupManager:
    """Manages optional, reversible auto-start configuration via standard Windows user registry."""

    @staticmethod
    def is_supported() -> bool:
        return sys.platform == "win32"

    @staticmethod
    def is_enabled() -> bool:
        """Check if My Reminder is registered to start on Windows login."""
        if not WindowsStartupManager.is_supported():
            return False

        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY_PATH, 0, winreg.KEY_READ)
            try:
                try:
                    winreg.QueryValueEx(key, REG_APP_NAME)
                    return True
                except FileNotFoundError:
                    winreg.QueryValueEx(key, LEGACY_REG_APP_NAME)
                    return True
            except FileNotFoundError:
                return False
            finally:
                winreg.CloseKey(key)
        except Exception as e:
            logger.warning("Error checking startup registry key: %s", e)
            return False

    @staticmethod
    def enable(minimized: bool = True) -> bool:
        """Register application in HKCU Run key to start on Windows user login."""
        if not WindowsStartupManager.is_supported():
            return False

        try:
            import winreg
            # Determine launch command
            if getattr(sys, "frozen", False):
                # Bundled PyInstaller executable
                exe_path = sys.executable
                cmd = f'"{exe_path}"'
            else:
                # Running via Python interpreter in development
                python_exe = sys.executable
                # Use pythonw if available to avoid terminal window
                pythonw_exe = Path(python_exe).parent / "pythonw.exe"
                launcher = str(pythonw_exe) if pythonw_exe.exists() else python_exe
                project_dir = Path(__file__).resolve().parent.parent.parent
                cmd = f'"{launcher}" -m app.main'

            if minimized:
                cmd += " --minimized"

            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY_PATH, 0, winreg.KEY_SET_VALUE)
            try:
                winreg.SetValueEx(key, REG_APP_NAME, 0, winreg.REG_SZ, cmd)
                logger.info("Successfully enabled Start with Windows: %s", cmd)
                return True
            finally:
                winreg.CloseKey(key)
        except Exception as e:
            logger.error("Failed to enable Start with Windows: %s", e)
            return False

    @staticmethod
    def disable() -> bool:
        """Remove application from HKCU Run key."""
        if not WindowsStartupManager.is_supported():
            return False

        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY_PATH, 0, winreg.KEY_SET_VALUE)
            try:
                for name in (REG_APP_NAME, LEGACY_REG_APP_NAME):
                    try:
                        winreg.DeleteValue(key, name)
                    except FileNotFoundError:
                        pass
                logger.info("Successfully removed Start with Windows registry key.")
                return True
            finally:
                winreg.CloseKey(key)
        except Exception as e:
            logger.error("Failed to disable Start with Windows: %s", e)
            return False
