"""Single-instance protection using Qt local sockets."""

import logging
import os
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger(__name__)

SOCKET_NAME = "MyReminder_SingleInstance_IPC"


class SingleInstanceChecker(QObject):
    """Enforces single application instance and forwards activate commands to running process."""

    show_requested = Signal()

    def __init__(self, parent=None, socket_name: str = None):
        super().__init__(parent)
        self.socket_name = socket_name or os.environ.get("MY_REMINDER_IPC_SOCKET", SOCKET_NAME)
        self.server: QLocalServer = None

    def check_or_bind(self) -> bool:
        """Return True if this is the only instance, or False if an instance is already running."""
        # 1. Attempt connecting to an existing instance
        test_socket = QLocalSocket()
        test_socket.connectToServer(self.socket_name)

        if test_socket.waitForConnected(300):
            logger.info("Another My Reminder instance is already running. Signaling it to activate.")
            test_socket.write(b"SHOW\n")
            test_socket.waitForBytesWritten(500)
            test_socket.disconnectFromServer()
            return False  # Existing instance found

        # 2. No running instance found; remove any stale socket and start server
        QLocalServer.removeServer(self.socket_name)
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._handle_connection)

        if not self.server.listen(self.socket_name):
            logger.warning("Could not listen on local socket %s: %s", self.socket_name, self.server.errorString())
            # Don't block startup if socket listen fails due to system restriction
            return True

        logger.info("Single instance lock acquired. Listening on %s.", self.socket_name)
        return True

    def _handle_connection(self):
        """Handle incoming connection from a second instance attempting to launch."""
        socket = self.server.nextPendingConnection()
        if not socket:
            return

        socket.waitForReadyRead(500)
        data = socket.readAll().data().decode("utf-8", errors="ignore").strip()

        if "SHOW" in data:
            logger.info("Received activation signal from secondary instance.")
            self.show_requested.emit()

        socket.disconnectFromServer()

    def cleanup(self):
        """Clean up local socket server and remove socket binding."""
        if self.server:
            try:
                self.server.close()
            except Exception as e:
                logger.debug("Error closing local socket server: %s", e)
            self.server = None
        QLocalServer.removeServer(self.socket_name)

