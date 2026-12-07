"""Single-instance application guard using Qt QLocalServer / QLocalSocket IPC."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger("desktop_buddy.windows.single_instance")

ACTIVATION_SHOW_COMMAND = "SHOW"


def build_instance_server_name(app_data_dir: Path | str) -> str:
    """Derive a deterministic local IPC pipe name per Desktop Buddy data directory."""
    try:
        resolved = str(Path(app_data_dir).resolve()).replace("/", "\\").lower()
    except OSError:
        resolved = str(app_data_dir).replace("/", "\\").lower()
    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:12]
    return f"DesktopBuddy_{digest}"


def _retire_socket(sock: QLocalSocket) -> None:
    """Block further signal emissions, close pipe cleanly, and hand DeferredDelete to app."""
    try:
        sock.blockSignals(True)
    except RuntimeError:
        pass
    try:
        sock.close()
    except RuntimeError:
        pass
    app = QCoreApplication.instance()
    if app is not None:
        try:
            sock.setParent(app)
        except RuntimeError:
            pass
    try:
        sock.deleteLater()
    except RuntimeError:
        pass


class SingleInstanceGuard(QObject):
    """Prevents duplicate Desktop Buddy background processes and wakes existing instances."""

    activation_requested = Signal(str)

    def __init__(
        self,
        app_data_dir: Path | str,
        *,
        server_name: str | None = None,
        parent: QObject | None = None,
        app_logger: logging.Logger | None = None,
    ) -> None:
        super().__init__(parent)
        self._logger = app_logger or logger
        self._server_name = server_name or build_instance_server_name(app_data_dir)
        self._server: QLocalServer | None = None
        self._clients: set[QLocalSocket] = set()

    @property
    def server_name(self) -> str:
        return self._server_name

    @property
    def is_listening(self) -> bool:
        return self._server is not None and self._server.isListening()

    def notify_running_instance(
        self,
        command: str = ACTIVATION_SHOW_COMMAND,
        *,
        timeout_ms: int = 400,
    ) -> bool:
        """Connect to an already running instance and request activation; return True if acknowledged."""
        probe = QLocalSocket(self)
        try:
            probe.connectToServer(self._server_name)
            if not probe.waitForConnected(timeout_ms):
                return False
            payload = f"{command.strip() or ACTIVATION_SHOW_COMMAND}\n".encode()
            probe.write(payload)
            probe.flush()
            probe.waitForBytesWritten(timeout_ms)
            probe.waitForReadyRead(timeout_ms)
            probe.disconnectFromServer()
            return True
        except (OSError, RuntimeError) as exc:  # pragma: no cover - defensive IPC boundary
            self._logger.debug("Single-instance probe failed (%s).", type(exc).__name__)
            return False
        finally:
            _retire_socket(probe)

    def acquire(self, *, command_on_existing: str = ACTIVATION_SHOW_COMMAND) -> bool:
        """Acquire primary instance lock, or signal running instance and return False."""
        if self.is_listening:
            return True

        if self.notify_running_instance(command_on_existing):
            self._logger.info("Existing Desktop Buddy instance detected (%s); activation sent.", self._server_name)
            return False

        # Safe stale-pipe recovery: probe above failed cleanly, so no active listener exists.
        QLocalServer.removeServer(self._server_name)
        server = QLocalServer(self)
        server.newConnection.connect(self._on_new_connection)
        if not server.listen(self._server_name):
            if self.notify_running_instance(command_on_existing):
                server.deleteLater()
                return False
            self._logger.warning(
                "Could not acquire local IPC lock (%s: %s).",
                self._server_name,
                server.errorString(),
            )
            server.deleteLater()
            return True  # Degrade gracefully rather than blocking user launch on restricted IPC.

        self._server = server
        self._logger.info("Acquired single-instance IPC server (%s).", self._server_name)
        return True

    def stop(self) -> None:
        """Release local IPC server and drop client sockets cleanly on shutdown."""
        app = QCoreApplication.instance()
        for client in list(self._clients):
            _retire_socket(client)
        self._clients.clear()

        if self._server is not None:
            try:
                self._server.blockSignals(True)
            except RuntimeError:
                pass
            try:
                self._server.close()
            except RuntimeError:
                pass
            try:
                if app is not None:
                    self._server.setParent(app)
                self._server.deleteLater()
            except RuntimeError:
                pass
            self._server = None
            QLocalServer.removeServer(self._server_name)
            self._logger.info("Released single-instance IPC server (%s).", self._server_name)

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            self._clients.add(client)
            client.readyRead.connect(lambda c=client: self._on_client_ready_read(c))
            client.disconnected.connect(lambda c=client: self._cleanup_client(c))
            if client.bytesAvailable() > 0:
                self._on_client_ready_read(client)

    def _on_client_ready_read(self, client: QLocalSocket) -> None:
        raw = bytes(client.readAll()).decode("utf-8", errors="replace").strip()
        cmd = raw.splitlines()[0].strip().upper() if raw else ACTIVATION_SHOW_COMMAND
        if not cmd:
            cmd = ACTIVATION_SHOW_COMMAND
        try:
            client.write(b"OK\n")
            client.flush()
        except RuntimeError:
            pass
        self._logger.info("Received single-instance activation command: %s", cmd)
        self.activation_requested.emit(cmd)

    def _cleanup_client(self, client: QLocalSocket) -> None:
        self._clients.discard(client)
        _retire_socket(client)
