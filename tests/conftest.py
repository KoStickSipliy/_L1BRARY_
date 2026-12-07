"""Общие тестовые условия; настоящая библиотека пользователя не используется."""

import os
from datetime import date, datetime, timezone
from uuid import UUID

import pytest


def pytest_addoption(parser):
    parser.addoption("--gui-real", action="store_true", help="Показать настоящие окна Windows")


def pytest_configure(config):
    os.environ["QT_QPA_PLATFORM"] = "windows" if config.getoption("--gui-real") else "offscreen"


@pytest.fixture(autouse=True)
def isolated_appdata(tmp_path, monkeypatch):
    folder = tmp_path / "local-app-data"
    folder.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(folder))
    return folder


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    yield app
    app.closeAllWindows()
    app.processEvents()


@pytest.fixture
def qt_threads():
    threads = []
    yield threads
    for thread in threads:
        thread.quit()
        assert thread.wait(5000), "Тестовый поток Qt не завершился"


@pytest.fixture
def fixed_today():
    return lambda: date(2026, 11, 18)


@pytest.fixture
def fixed_now():
    return lambda: datetime(2026, 10, 7, 12, 30, 45, 987654, tzinfo=timezone.utc)


@pytest.fixture
def fixed_uuid():
    return lambda: UUID("12345678-1234-4234-8234-123456789abc")
