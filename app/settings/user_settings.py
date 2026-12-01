"""User preferences and settings storage."""

import json
import logging
from pathlib import Path
from typing import Any, Dict

from app.settings.config import get_data_dir

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "theme": "Dark",
    "sound_enabled": True,
    "notification_sound": "default",
    "custom_sound_path": "",
    "show_alert_popup": True,
    "default_category": "General",
    "default_snooze_minutes": 15,
}


class UserSettings:
    """Manages reading and writing application user preferences."""

    def __init__(self, settings_file: Path = None):
        self.file_path = settings_file or (get_data_dir() / "settings.json")
        self._data = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> None:
        """Load settings from JSON file."""
        if self.file_path.exists():
            try:
                with open(self.file_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    self._data.update(loaded)
            except Exception as e:
                logger.warning("Could not read settings from %s, using defaults: %s", self.file_path, e)

    def save(self) -> None:
        """Persist settings to JSON file."""
        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
        except Exception as e:
            logger.error("Failed to save settings to %s: %s", self.file_path, e)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default if default is not None else DEFAULT_SETTINGS.get(key))

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.save()
