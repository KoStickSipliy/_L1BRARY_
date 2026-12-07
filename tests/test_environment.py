"""Проверки инфраструктуры этапа 1, не функции будущего каталога."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unicodedata

from PySide6.QtCore import QCollator, QLocale, QThread, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget
import pytest

import mylibrary


def test_python_unicode_and_package():
    assert sys.version_info[:3] == (3, 14, 5)
    assert unicodedata.unidata_version == "16.0.0"
    assert Path(mylibrary.__file__).parent.name == "mylibrary"


def test_temporary_file_and_sqlite(tmp_path, isolated_appdata):
    assert Path(os.environ["LOCALAPPDATA"]) == isolated_appdata
    filename = tmp_path / "папка с пробелами.sqlite3"
    with sqlite3.connect(filename) as connection:
        connection.execute("CREATE TABLE sample (value TEXT)")
        connection.execute("INSERT INTO sample VALUES (?)", ("Книга",))
    connection.close()
    with sqlite3.connect(filename) as connection:
        assert connection.execute("SELECT value FROM sample").fetchone() == ("Книга",)
    connection.close()


def test_controlled_sources(fixed_today, fixed_now, fixed_uuid):
    assert fixed_today().year == 2026
    assert fixed_now().microsecond == 987654
    assert str(fixed_uuid()) == "12345678-1234-4234-8234-123456789abc"


def test_standard_window_opens_and_closes(qapp):
    widget = QWidget()
    widget.setWindowTitle("Проверка окружения")
    widget.resize(400, 160)
    widget.show()
    QTest.qWait(100)
    assert widget.isVisible()
    widget.close()
    qapp.processEvents()
    assert not widget.isVisible()
    widget.deleteLater()
    qapp.processEvents()


def test_qt_thread_is_joined_by_fixture(qapp, qt_threads):
    thread = QThread()
    qt_threads.append(thread)
    thread.start()
    QTest.qWait(30)
    assert thread.isRunning()


@pytest.mark.parametrize("left,right,sign", [
    ("а", "А", 0), ("Е", "е", 0), ("Ё", "ё", 0),
    ("е", "ё", -1), ("ё", "ж", -1),
    ("книга 10", "книга 2", -1), ("A", "А", -1), ("аб", "а-б", -1),
])
def test_russian_collator(left, right, sign):
    collator = QCollator(QLocale("ru_RU"))
    collator.setCaseSensitivity(Qt.CaseInsensitive)
    collator.setNumericMode(False)
    collator.setIgnorePunctuation(False)
    result = collator.compare(left, right)
    assert (result > 0) - (result < 0) == sign


def test_coverage_includes_child_process(tmp_path):
    """Обе ветви пробника покрываются только при учёте дочернего Python."""
    (tmp_path / "probe.py").write_text(
        "def choose(flag):\n    if flag:\n        return 1\n    return 2\n", encoding="utf-8"
    )
    (tmp_path / "driver.py").write_text(
        "import subprocess, sys\nfrom probe import choose\n"
        "assert choose(True) == 1\n"
        "subprocess.run([sys.executable, '-c', 'from probe import choose; assert choose(False) == 2'], check=True)\n",
        encoding="utf-8",
    )
    config = tmp_path / "coverage.ini"
    config.write_text("[run]\nsource = probe\nbranch = True\npatch = subprocess\n", encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if not key.startswith(("COV_CORE_", "COVERAGE_"))}
    for arguments in [
        ["run", "--rcfile", str(config), "driver.py"],
        ["combine", "--rcfile", str(config)],
        ["json", "--rcfile", str(config), "-o", "result.json"],
    ]:
        result = subprocess.run([sys.executable, "-m", "coverage", *arguments], cwd=tmp_path,
                                env=env, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr
    totals = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))["totals"]
    assert totals["num_statements"] == 4
    assert totals["num_branches"] == 2
    assert totals["missing_lines"] == totals["missing_branches"] == 0
