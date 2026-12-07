from PySide6.QtTest import QSignalSpy
from threading import Event

from mylibrary.import_control import ImportControl
from mylibrary.import_worker import CheckWorker, AddWorker
from mylibrary.catalog import Catalog
from mylibrary.csv_import import check_csv


def test_check_worker_reads_file_and_reports_checked_books(qapp, tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    worker = CheckWorker(source, ImportControl())
    result = QSignalSpy(worker.checked)
    worker.start()
    assert worker.wait(5000)
    qapp.processEvents()
    assert result.count() == 1
    assert result.at(0)[0].books[0].title == "A"


def test_add_worker_opens_own_connection_and_commits_checked_books(qapp, tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    worker = AddWorker(store.path, check_csv(source).books, ImportControl())
    result = QSignalSpy(worker.succeeded)
    worker.start()
    assert worker.wait(5000)
    qapp.processEvents()
    assert result.count() == 1
    assert result.at(0)[0] == 1
    assert store.all_books()[0].title == "A"
    store.close()


def test_workers_report_cancellation(qapp, tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    control = ImportControl()
    control.cancel()
    check = CheckWorker(source, control)
    checked = QSignalSpy(check.checked)
    check.start()
    assert check.wait(5000)
    qapp.processEvents()
    assert checked.at(0)[0].cancelled
    add = AddWorker(tmp_path / "db", (), control)
    cancelled = QSignalSpy(add.cancelled)
    add.start()
    assert add.wait(5000)
    qapp.processEvents()
    assert cancelled.count() == 1


def test_add_worker_reports_database_error(qapp, tmp_path):
    path = tmp_path / "directory"
    path.mkdir()
    worker = AddWorker(path, (), ImportControl())
    failed = QSignalSpy(worker.failed)
    worker.start()
    assert worker.wait(5000)
    qapp.processEvents()
    assert failed.count() == 1


def test_worker_run_paths_are_measured_by_coverage(qapp, tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    control = ImportControl()
    checked_worker = CheckWorker(source, control)
    checked = QSignalSpy(checked_worker.checked)
    checked_worker.run()
    books = checked.at(0)[0].books
    success = AddWorker(tmp_path / "db", books, control)
    succeeded = QSignalSpy(success.succeeded)
    success.run()
    assert succeeded.count() == 1

    cancelled_control = ImportControl()
    cancelled_control.cancel()
    check_cancel = CheckWorker(source, cancelled_control)
    check_cancelled = QSignalSpy(check_cancel.checked)
    check_cancel.run()
    assert check_cancelled.at(0)[0].cancelled
    add_cancel = AddWorker(tmp_path / "db", books, cancelled_control)
    add_cancelled = QSignalSpy(add_cancel.cancelled)
    add_cancel.run()
    assert add_cancelled.count() == 1

    failure = AddWorker(tmp_path, books, ImportControl())
    failed = QSignalSpy(failure.failed)
    failure.run()
    assert failed.count() == 1


def test_direct_run_covers_unexpected_error_and_commit_ack(qapp, tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("Ошибка проверки")
    monkeypatch.setattr("mylibrary.import_worker.check_csv", broken)
    check = CheckWorker(tmp_path / "file", ImportControl())
    result = QSignalSpy(check.checked)
    check.run()
    assert "Ошибка проверки" in result.at(0)[0].message
    ack = Event()
    ack.set()
    add = AddWorker(tmp_path / "db", (), ImportControl(), finalize_ack=ack)
    succeeded = QSignalSpy(add.succeeded)
    add.run()
    assert succeeded.count() == 1
