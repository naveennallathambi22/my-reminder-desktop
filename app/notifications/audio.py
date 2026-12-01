"""Qt Multimedia playback for user-selected reminder sounds."""

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Qt, Signal, Slot
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

logger = logging.getLogger(__name__)


class AudioPlaybackController(QObject):
    """Play WAV/MP3 files on the Qt GUI thread, even when requested by the scheduler."""

    play_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(0.85)
        self.player.setAudioOutput(self.audio_output)
        self.play_requested.connect(self._play, Qt.ConnectionType.QueuedConnection)

    def play(self, file_path: str) -> None:
        """Thread-safe request to play a sound file."""
        if file_path:
            self.play_requested.emit(str(file_path))

    @Slot(str)
    def _play(self, file_path: str) -> None:
        path = Path(file_path)
        if not path.is_file():
            logger.warning("Custom reminder sound does not exist: %s", path)
            return
        try:
            self.player.stop()
            self.player.setSource(QUrl.fromLocalFile(str(path.resolve())))
            self.player.play()
        except Exception:
            logger.exception("Could not play custom reminder sound: %s", path)
