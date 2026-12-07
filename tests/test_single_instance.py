"""Локальный арбитраж экземпляра и настоящие дочерние процессы Windows."""

from pathlib import Path
import time
from uuid import uuid4
import json
import os
import subprocess
import sys
from types import SimpleNamespace
import pytest


def test_primary_uses_sid_identity_user_only_pipe_and_releases_lock(qapp, tmp_path):
    from mylibrary.single_instance import SingleInstance
    from PySide6.QtCore import QLockFile
    from PySide6.QtNetwork import QLocalServer

    first = SingleInstance(directory=tmp_path, sid="test-sid")
    same = SingleInstance(directory=tmp_path, sid="test-sid")
    other = SingleInstance(directory=tmp_path, sid="other-sid")
    assert first.server_name == same.server_name != other.server_name
    assert first.lock_path == same.lock_path != other.lock_path
    assert first.acquire_or_notify() is True
    assert first.acquire_or_notify() is True
    assert first._server.socketOptions() == QLocalServer.UserAccessOption
    assert first._lock.staleLockTime() == 0
    blocked = QLockFile(str(first.lock_path))
    assert blocked.tryLock(0) is False
    first.close()
    first.close()
    assert blocked.tryLock(0) is True
    blocked.unlock()
    same.close()
    other.close()


def pump(qapp, condition, timeout=5):
    end = time.monotonic() + timeout
    while not condition() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(.005)
    assert condition(), "Ожидаемое локальное событие не получено"


def test_pipe_accepts_activation_after_complete_line_and_acknowledges(qapp, tmp_path):
    from mylibrary.single_instance import SingleInstance
    from PySide6.QtNetwork import QLocalSocket

    guard = SingleInstance(directory=tmp_path, sid=str(uuid4()))
    activated = []
    guard.activation_requested.connect(lambda: activated.append(True))
    assert guard.acquire_or_notify()
    socket = QLocalSocket()
    socket.connectToServer(guard.server_name)
    assert socket.waitForConnected(1000)
    socket.write(b"act")
    socket.flush()
    for _ in range(10):
        qapp.processEvents()
        time.sleep(.005)
    assert activated == []
    socket.write(b"ivate\n")
    socket.flush()
    pump(qapp, lambda: socket.bytesAvailable() > 0)
    assert bytes(socket.readAll()) == b"ok\n"
    assert activated == [True]
    socket.abort()
    pump(qapp, lambda: not guard._clients)
    guard.close()


DRIVER = '''
import json, sys, time
from pathlib import Path
from PySide6.QtCore import QCoreApplication, QTimer
from mylibrary.single_instance import SingleInstance

config = json.loads(sys.argv[1])
app = QCoreApplication([])
folder = Path(config["folder"])
if config["barrier"]:
    while not Path(config["barrier"]).exists():
        time.sleep(.01)
guard = SingleInstance(directory=config["directory"], sid=config["sid"], timeout_ms=config["timeout"])
if config["mode"] == "silent":
    guard._read_activation = lambda socket: None
if config["mode"] == "delay":
    original = guard._server.listen
    def delayed(name):
        (folder / "locked").write_text("yes")
        while not (folder / "release").exists():
            time.sleep(.01)
        return original(name)
    guard._server.listen = delayed
guard.activation_requested.connect(lambda: (folder / "activated").open("a").write("yes\\n"))
(folder / "starting").write_text("yes")
try:
    primary = guard.acquire_or_notify()
    print("PRIMARY" if primary else "SECONDARY", flush=True)
    if primary:
        (folder / "ready").write_text(guard.server_name)
        timer = QTimer()
        timer.timeout.connect(lambda: app.quit() if (folder / "stop").exists() else None)
        timer.start(10)
        app.exec()
finally:
    guard.close()
'''


def wait_for(condition, timeout=10):
    end = time.monotonic() + timeout
    while not condition() and time.monotonic() < end:
        time.sleep(.01)
    assert condition(), "Дочерний процесс не достиг ожидаемого состояния"


@pytest.fixture
def workers(tmp_path):
    script = tmp_path / "ipc_driver.py"
    script.write_text(DRIVER, encoding="utf-8")
    children = []
    sid = str(uuid4())

    def start(*, mode="", barrier=None, timeout_ms=4000):
        folder = tmp_path / f"worker{len(children)}"
        folder.mkdir()
        output = folder / "output.txt"
        stream = output.open("w", encoding="utf-8")
        config = dict(folder=str(folder), directory=str(tmp_path / "shared"), sid=sid,
                      mode=mode, barrier=str(barrier) if barrier else "", timeout=timeout_ms)
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        process = subprocess.Popen([sys.executable, "-X", "utf8", str(script), json.dumps(config)],
                                   stdout=stream, stderr=subprocess.STDOUT, env=env)
        child = SimpleNamespace(process=process, folder=folder, output=output, stream=stream)
        children.append(child)
        return child

    yield start
    for child in children:
        (child.folder / "stop").touch()
        (child.folder / "release").touch()
    for child in children:
        try:
            child.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.process.kill()
            child.process.wait(timeout=5)
        child.stream.close()


def test_real_secondary_exits_after_ack_and_normal_close_allows_restart(workers):
    first = workers()
    wait_for(lambda: (first.folder / "ready").exists())
    second = workers()
    assert second.process.wait(timeout=10) == 0
    assert second.output.read_text(encoding="utf-8").strip() == "SECONDARY"
    assert (first.folder / "activated").read_text().splitlines() == ["yes"]
    assert first.process.poll() is None
    (first.folder / "stop").touch()
    assert first.process.wait(timeout=10) == 0
    third = workers()
    wait_for(lambda: (third.folder / "ready").exists())
    assert third.output.read_text(encoding="utf-8").strip() == "PRIMARY"


@pytest.mark.parametrize("owner_dies", [False, True])
def test_start_between_lock_and_listen_waits_or_takes_over_after_crash(workers, owner_dies):
    first = workers(mode="delay")
    wait_for(lambda: (first.folder / "locked").exists())
    second = workers()
    wait_for(lambda: (second.folder / "starting").exists())
    time.sleep(.2)
    assert second.process.poll() is None, second.output.read_text(encoding="utf-8")
    if owner_dies:
        first.process.kill()
        first.process.wait(timeout=5)
        wait_for(lambda: (second.folder / "ready").exists())
        assert second.output.read_text(encoding="utf-8").strip() == "PRIMARY"
    else:
        (first.folder / "release").touch()
        assert second.process.wait(timeout=10) == 0
        assert second.output.read_text(encoding="utf-8").strip() == "SECONDARY"
        assert (first.folder / "activated").exists()


def test_default_identity_uses_windows_sid_and_local_appdata(qapp, isolated_appdata):
    from hashlib import sha256
    from mylibrary.single_instance import SingleInstance, current_user_sid

    guard = SingleInstance()
    assert guard.server_name == "PersonalLibrary-" + sha256(current_user_sid().encode()).hexdigest()
    assert guard.lock_path.parent == isolated_appdata / "PersonalLibrary"
    assert guard.lock_path.parent.is_dir()
    guard.close()


def test_sid_and_directory_failures_are_russian_instance_errors(qapp, tmp_path, monkeypatch):
    import mylibrary.single_instance as module
    from mylibrary.windows_identity import IdentityError

    def fail():
        raise IdentityError("Отказ SID")
    monkeypatch.setattr(module, "current_user_sid", fail)
    with pytest.raises(module.InstanceError, match="Отказ SID"):
        module.SingleInstance(directory=tmp_path)
    path = tmp_path / "file"
    path.write_text("занято", encoding="utf-8")
    with pytest.raises(module.InstanceError, match="единственного экземпляра"):
        module.SingleInstance(directory=path, sid="test")


def test_listen_failure_releases_lock_and_has_russian_error(qapp, tmp_path, monkeypatch):
    from mylibrary.single_instance import SingleInstance, InstanceError

    guard = SingleInstance(directory=tmp_path, sid=str(uuid4()))
    monkeypatch.setattr(guard._server, "listen", lambda name: False)
    monkeypatch.setattr(guard._server, "errorString", lambda: "Отказ канала")
    with pytest.raises(InstanceError, match="Отказ канала"):
        guard.acquire_or_notify()
    assert not guard._lock.isLocked()
    guard.close()


@pytest.mark.parametrize("code", ["PermissionError", "UnknownError"])
def test_lock_io_failure_is_reported_without_listening(qapp, tmp_path, monkeypatch, code):
    from mylibrary.single_instance import SingleInstance, InstanceError
    from PySide6.QtCore import QLockFile

    guard = SingleInstance(directory=tmp_path, sid=str(uuid4()))
    monkeypatch.setattr(guard._lock, "tryLock", lambda timeout: False)
    monkeypatch.setattr(guard._lock, "error", lambda: getattr(QLockFile, code))
    with pytest.raises(InstanceError, match="блокировк"):
        guard.acquire_or_notify()
    assert not guard._server.isListening()
    guard.close()


def test_secondary_grants_foreground_to_owner_before_activation(qapp, tmp_path, monkeypatch):
    import ctypes
    from ctypes import wintypes
    import mylibrary.single_instance as module

    calls = []
    class Function:
        def __call__(self, pid):
            calls.append(("allow", pid))
            return 1
    function = Function()
    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: SimpleNamespace(AllowSetForegroundWindow=function))
    class Socket:
        def connectToServer(self, name): pass
        def waitForConnected(self, timeout): return True
        def write(self, data):
            assert calls == [("allow", 12345)]
            calls.append(("write", data))
        def flush(self): pass
        def waitForReadyRead(self, timeout): return True
        def readAll(self): return b"ok\n"
        def abort(self): calls.append(("abort",))
    guard = module.SingleInstance(directory=tmp_path, sid=str(uuid4()))
    monkeypatch.setattr(guard._lock, "getLockInfo", lambda: (12345, "host", "python"))
    monkeypatch.setattr(module, "QLocalSocket", Socket)
    assert guard._notify() is True
    assert function.argtypes == [wintypes.DWORD]
    assert function.restype is wintypes.BOOL
    assert calls == [("allow", 12345), ("write", b"activate\n"), ("abort",)]
    guard.close()


@pytest.mark.parametrize("attempt", range(3))
def test_simultaneous_real_processes_have_exactly_one_owner(workers, tmp_path, attempt):
    """Дополнительная процессная проверка реализованного арбитража, не TDD."""
    barrier = tmp_path / "go"
    children = [workers(barrier=barrier), workers(barrier=barrier)]
    barrier.touch()
    wait_for(lambda: all(child.output.read_text(encoding="utf-8").strip() for child in children))
    roles = [child.output.read_text(encoding="utf-8").strip() for child in children]
    assert sorted(roles) == ["PRIMARY", "SECONDARY"]
    primary = children[roles.index("PRIMARY")]
    secondary = children[roles.index("SECONDARY")]
    assert secondary.process.wait(timeout=5) == 0
    assert primary.process.poll() is None
    assert (primary.folder / "activated").read_text().splitlines() == ["yes"]


def test_real_crash_after_listen_allows_next_owner(workers):
    """Дополнительная проверка stale lock после уже работающего сервера."""
    first = workers()
    wait_for(lambda: (first.folder / "ready").exists())
    first.process.kill()
    first.process.wait(timeout=5)
    second = workers()
    wait_for(lambda: (second.folder / "ready").exists())
    assert second.output.read_text(encoding="utf-8").strip() == "PRIMARY"


def test_live_owner_without_server_times_out_without_stealing_lock(qapp, tmp_path):
    """Дополнительный отказ связи с живым владельцем: второй не открывается."""
    from mylibrary.single_instance import SingleInstance, InstanceError
    from PySide6.QtCore import QLockFile

    guard = SingleInstance(directory=tmp_path, sid=str(uuid4()), timeout_ms=40)
    owner = QLockFile(str(guard.lock_path))
    owner.setStaleLockTime(0)
    assert owner.tryLock(0)
    before = time.monotonic()
    with pytest.raises(InstanceError, match="активировать"):
        guard.acquire_or_notify()
    assert .035 <= time.monotonic() - before < 1
    assert owner.isLocked() and not guard._server.isListening()
    owner.unlock()
    guard.close()


def test_real_secondary_without_ack_fails_without_second_primary(workers):
    """Дополнительный настоящий процесс: соединение без ACK не считается успехом."""
    first = workers(mode="silent")
    wait_for(lambda: (first.folder / "ready").exists())
    second = workers(timeout_ms=100)
    assert second.process.wait(timeout=10) == 1
    output = second.output.read_text(encoding="utf-8")
    assert "InstanceError" in output and "активировать" in output
    assert not (second.folder / "ready").exists()
    assert first.process.poll() is None
    assert not (first.folder / "activated").exists()


@pytest.mark.parametrize("connected,ready,reply,expected", [
    (False, False, b"", False), (True, False, b"", False),
    (True, True, b"wrong\n", False), (True, True, b"ok\n", True),
])
def test_notification_requires_correct_ack_and_always_closes_socket(
        qapp, tmp_path, monkeypatch, connected, ready, reply, expected):
    """Дополнительные ветви отказов уже реализованного протокола."""
    import mylibrary.single_instance as module

    closed = []
    socket = SimpleNamespace(connectToServer=lambda name: None, waitForConnected=lambda ms: connected,
        write=lambda data: None, flush=lambda: None, waitForReadyRead=lambda ms: ready,
        readAll=lambda: reply, abort=lambda: closed.append(True))
    guard = module.SingleInstance(directory=tmp_path, sid=str(uuid4()))
    monkeypatch.setattr(module, "QLocalSocket", lambda: socket)
    monkeypatch.setattr(guard._lock, "getLockInfo", lambda: (0, "", ""))
    assert guard._notify() is expected
    assert closed == [True]
    guard.close()


@pytest.mark.parametrize("payload", [b"invalid\n", b"unfinished"])
def test_bad_command_or_close_with_pending_client_does_not_activate(qapp, tmp_path, payload):
    """Дополнительная проверка обработки неверного и незавершённого запроса."""
    from mylibrary.single_instance import SingleInstance
    from PySide6.QtNetwork import QLocalSocket

    guard = SingleInstance(directory=tmp_path, sid=str(uuid4()))
    activated = []
    guard.activation_requested.connect(lambda: activated.append(True))
    assert guard.acquire_or_notify()
    socket = QLocalSocket()
    socket.connectToServer(guard.server_name)
    assert socket.waitForConnected(1000)
    socket.write(payload)
    socket.flush()
    for _ in range(20):
        qapp.processEvents()
        time.sleep(.005)
    assert activated == []
    assert bool(guard._clients) is (payload == b"unfinished")
    guard.close()
    qapp.processEvents()
    socket.abort()
    assert not guard._clients
