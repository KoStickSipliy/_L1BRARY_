"""Дополнительная приёмка НФТ-04/07: настоящий kill, не TDD нового кода."""

from dataclasses import asdict, replace
from pathlib import Path
import json
import sqlite3
import subprocess
import sys
import time
from uuid import UUID

import pytest

from mylibrary.catalog import Book, Catalog
from mylibrary.validation import validate_book
from verification.stage13_crash_worker import (
    ADDED_AT, RAW, batch_raws, initial_books, replacement_books, snapshot,
)


ROOT = Path(__file__).resolve().parents[1]


def expected_committed(operation, before):
    if operation == "add":
        added = Book(**asdict(validate_book(RAW)), id=str(UUID(int=1000)), added_at=ADDED_AT)
        return before + [added]
    if operation == "update":
        return [replace(before[0], **asdict(validate_book(RAW))), *before[1:]]
    if operation == "delete":
        return before[1:]
    if operation == "add_many":
        added = [Book(**asdict(validate_book(raw)), id=str(UUID(int=1000 + position)), added_at=ADDED_AT)
                 for position, raw in enumerate(batch_raws())]
        return before + added
    return replacement_books()


@pytest.mark.parametrize("operation", ["add", "update", "delete", "add_many", "replace_all"])
@pytest.mark.parametrize("point", ["before_commit", "after_commit"])
def test_real_process_kill_preserves_only_committed_catalog(tmp_path, operation, point):
    database = tmp_path / "аварийная библиотека.sqlite3"
    marker = tmp_path / "ready.json"
    before = initial_books()
    committed = expected_committed(operation, before)
    store = Catalog(database)
    store.replace_all(before)
    store.close()
    original_file = database.read_bytes()

    with (tmp_path / "worker.log").open("w", encoding="utf-8") as worker_log:
        process = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(ROOT / "verification" / "stage13_crash_worker.py"),
             str(database), operation, point, str(marker)],
            cwd=ROOT, stdout=worker_log, stderr=worker_log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            deadline = time.monotonic() + 30
            while not marker.exists():
                assert process.poll() is None, (tmp_path / "worker.log").read_text(encoding="utf-8")
                assert time.monotonic() < deadline, "Не достигнута контрольная точка COMMIT"
                time.sleep(0.02)
            ready = json.loads(marker.read_text(encoding="utf-8"))
            assert ready["point"] == point
            assert ready["books"] == snapshot(committed), "Операция не завершила все изменения до контрольной точки"
            assert ready["in_transaction"] is (point == "before_commit")
            if point == "before_commit":
                assert ready["journal_bytes"] > 0, "Отсутствует настоящий rollback journal"
                if operation in {"add_many", "replace_all"}:
                    assert database.read_bytes() != original_file, "Не проверена запись грязных страниц в файл"
                    assert Path(str(database) + "-journal").read_bytes()[:8] == bytes.fromhex("d9d505f920a163d7")
            else:
                assert ready["journal_bytes"] == 0, "COMMIT не завершил удаление журнала"
            assert process.poll() is None
            process.kill()  # Windows TerminateProcess: Python finally/SQLite.close не исполняются.
            process.wait(timeout=10)
            assert process.returncode != 0
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)

    # Сначала независимое новое соединение SQLite выполняет восстановление файла.
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT count(*) FROM books").fetchone()[0] == len(
            before if point == "before_commit" else committed)
    finally:
        connection.close()

    # Затем новый экземпляр реального Catalog сравнивает все 9 полей каждой книги.
    reopened = Catalog(database)
    try:
        assert snapshot(reopened.all_books()) == snapshot(before if point == "before_commit" else committed)
        # После восстановления файл снова допускает штатную запись и повторное открытие.
        extra = reopened.add({"title": "После аварии", "author": "Проверка"})
    finally:
        reopened.close()
    reopened_again = Catalog(database)
    try:
        assert reopened_again.get(extra.id) == extra
    finally:
        reopened_again.close()
