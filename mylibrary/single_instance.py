"""Единственный экземпляр пользователя: файловый арбитраж и локальный канал Qt."""

from hashlib import sha256
from pathlib import Path
import os
import time
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QObject, QLockFile, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from .windows_identity import IdentityError, current_user_sid


class InstanceError(RuntimeError):
    pass


class SingleInstance(QObject):
    activation_requested = Signal()

    def __init__(self, parent=None, *, directory=None, sid=None, timeout_ms=5000):
        super().__init__(parent)
        try:
            if sid is None:
                sid = current_user_sid()
            directory = Path(directory) if directory is not None else Path(os.environ["LOCALAPPDATA"]) / "PersonalLibrary"
            directory.mkdir(parents=True, exist_ok=True)
        except (IdentityError, OSError) as error:
            raise InstanceError(f"Не удалось подготовить проверку единственного экземпляра: {error}") from error
        digest = sha256(sid.encode("utf-8")).hexdigest()
        self.server_name = f"PersonalLibrary-{digest}"
        self.lock_path = directory / f"instance-{digest}.lock"
        self._lock = QLockFile(str(self.lock_path))
        self._lock.setStaleLockTime(0)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.UserAccessOption)
        self._server.newConnection.connect(self._accept_connections)
        self._clients = set()
        self._timeout_ms = timeout_ms

    def acquire_or_notify(self):
        if self._lock.isLocked():
            return True
        deadline = time.monotonic() + self._timeout_ms / 1000
        while True:
            if self._lock.tryLock(0):
                if not self._server.listen(self.server_name):
                    self._lock.unlock()
                    raise InstanceError(f"Не удалось открыть локальный канал: {self._server.errorString()}")
                return True
            if self._lock.error() != QLockFile.LockFailedError:
                raise InstanceError(f"Не удалось создать блокировку единственного экземпляра: {self.lock_path}")
            if self._notify():
                return False
            if time.monotonic() >= deadline:
                raise InstanceError("Не удалось активировать существующее окно приложения")
            time.sleep(.02)

    def _notify(self):
        socket = QLocalSocket()
        try:
            socket.connectToServer(self.server_name)
            if not socket.waitForConnected(100):
                return False
            pid, _hostname, _application = self._lock.getLockInfo()
            if pid:
                allow = ctypes.WinDLL("user32", use_last_error=True).AllowSetForegroundWindow
                allow.argtypes = [wintypes.DWORD]
                allow.restype = wintypes.BOOL
                allow(pid)
            socket.write(b"activate\n")
            socket.flush()
            if not socket.waitForReadyRead(200):
                return False
            return bytes(socket.readAll()) == b"ok\n"
        finally:
            socket.abort()

    def close(self):
        for socket in tuple(self._clients):
            socket.abort()
        self._server.close()
        self._lock.unlock()

    def _accept_connections(self):
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            self._clients.add(socket)
            socket.readyRead.connect(lambda current=socket: self._read_activation(current))
            socket.disconnected.connect(lambda current=socket: self._forget_client(current))
            self._read_activation(socket)

    def _read_activation(self, socket):
        if not socket.canReadLine():
            return
        if bytes(socket.readLine(32)) == b"activate\n":
            self.activation_requested.emit()
            socket.write(b"ok\n")
        socket.disconnectFromServer()

    def _forget_client(self, socket):
        self._clients.discard(socket)
        socket.readyRead.disconnect()
        socket.disconnected.disconnect()
        socket.deleteLater()
