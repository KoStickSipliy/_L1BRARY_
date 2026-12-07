"""Пользовательский сценарий импорта CSV."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from threading import Event
from time import sleep
import sqlite3

from mylibrary.catalog import Catalog
from mylibrary.import_dialog import ImportDialog


def wait_for(predicate):
    for _ in range(500):
        if predicate():
            return
        QTest.qWait(10)
    assert predicate(), "Ожидаемое состояние диалога не наступило"


def test_checked_file_requires_confirmation_before_database_changes(qapp, tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    dialog = ImportDialog(store.path, source)
    dialog.show()
    wait_for(lambda: dialog.confirm_button.isVisible())
    assert dialog.windowModality() == Qt.ApplicationModal
    assert dialog.message.text() == "Будет добавлено книг: 1"
    assert store.all_books() == []
    dialog.cancel_button.click()
    wait_for(lambda: not dialog.isVisible())
    assert store.all_books() == []
    store.close()


def test_dialog_has_space_for_title_and_messages(qapp, tmp_path):
    dialog = ImportDialog(tmp_path / "db", tmp_path / "file.csv")
    dialog.show()
    assert dialog.width() >= 320
    dialog.close()


def test_confirm_adds_checked_books_even_if_source_is_removed(qapp, tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    dialog = ImportDialog(store.path, source)
    dialog.show()
    wait_for(lambda: dialog.confirm_button.isVisible())
    source.unlink()
    dialog.confirm_button.click()
    wait_for(lambda: dialog.message.text() == "Добавлено книг: 1")
    assert [book.title for book in store.all_books()] == ["A"]
    dialog.cancel_button.click()
    store.close()


def test_closing_progress_requests_cancellation_and_waits_for_worker(qapp, tmp_path, monkeypatch):
    from mylibrary.csv_import import CsvResult
    started = Event()
    release = Event()
    def slow_check(path, progress, cancelled):
        started.set()
        while not release.is_set():
            sleep(0.01)
        assert cancelled()
        return CsvResult((), 0, 0, complete=False, total_errors=None, cancelled=True,
                         message="Импорт отменён. Каталог не изменён")
    monkeypatch.setattr("mylibrary.import_worker.check_csv", slow_check)
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, message: messages.append(message))
    store = Catalog(tmp_path / "db")
    dialog = ImportDialog(store.path, tmp_path / "any.csv")
    dialog.show()
    wait_for(started.is_set)
    dialog.close()
    assert dialog.isVisible()
    assert dialog.worker.isRunning()
    release.set()
    wait_for(lambda: dialog.worker is None)
    assert dialog.message.text() == "Импорт отменён. Каталог не изменён"
    assert messages == ["Импорт отменён. Каталог не изменён"]
    assert not dialog.isVisible()
    assert store.all_books() == []
    dialog.close()
    store.close()


def test_cancel_after_last_check_does_not_offer_confirmation(qapp, tmp_path, monkeypatch):
    from mylibrary.csv_import import CsvResult
    from mylibrary.validation import BookData
    started, release = Event(), Event()
    def slow_check(path, progress, cancelled):
        started.set()
        release.wait()
        return CsvResult((BookData(title="A", author="B"),), 1, 1)
    monkeypatch.setattr("mylibrary.import_worker.check_csv", slow_check)
    store = Catalog(tmp_path / "db")
    dialog = ImportDialog(store.path, tmp_path / "any.csv")
    dialog.show()
    wait_for(started.is_set)
    dialog.cancel_button.click()
    release.set()
    wait_for(lambda: dialog.worker is None)
    assert not dialog.confirm_button.isVisible()
    assert dialog.message.text() == "Импорт отменён. Каталог не изменён"
    dialog.close()
    store.close()


def test_close_before_scheduled_start_does_not_start_worker(qapp, tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr("mylibrary.import_dialog.CheckWorker.start", lambda self: started.append(True))
    dialog = ImportDialog(tmp_path / "db", tmp_path / "file.csv")
    dialog.show()
    dialog.close()
    QTest.qWait(30)
    assert not started


def test_close_during_commit_is_deferred_and_success_is_reported(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    entered, release = Event(), Event()
    original_init = Catalog.__init__
    def delayed_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        def trace(sql):
            if sql == "COMMIT":
                entered.set()
                release.wait(5)
        self._connection.set_trace_callback(trace)
    monkeypatch.setattr(Catalog, "__init__", delayed_init)
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, message: messages.append(message))
    dialog = ImportDialog(store.path, source)
    dialog.show()
    try:
        wait_for(lambda: dialog.confirm_button.isVisible())
        dialog.confirm_button.click()
        wait_for(entered.is_set)
        assert dialog.message.text() == "Завершение импорта"
        assert not dialog.cancel_button.isEnabled()
        dialog.close()
        assert dialog.isVisible()
    finally:
        release.set()
    wait_for(lambda: dialog.worker is None)
    assert dialog.message.text() == "Добавлено книг: 1"
    assert messages == ["Добавлено книг: 1"]
    assert not dialog.isVisible()
    assert len(store.all_books()) == 1
    dialog.close()
    store.close()


def test_cancel_during_insert_rolls_back_all_books(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\nC;D;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    original = store.add({"title": "Старая", "author": "Автор"})
    entered, release = Event(), Event()
    original_insert = Catalog._insert
    def delayed_insert(self, book):
        original_insert(self, book)
        entered.set()
        release.wait(5)
    monkeypatch.setattr(Catalog, "_insert", delayed_insert)
    dialog = ImportDialog(store.path, source)
    dialog.show()
    try:
        wait_for(lambda: dialog.confirm_button.isVisible())
        dialog.confirm_button.click()
        wait_for(entered.is_set)
        dialog.cancel_button.click()
    finally:
        release.set()
    wait_for(lambda: dialog.worker is None)
    assert dialog.message.text() == "Импорт отменён. Каталог не изменён"
    assert store.all_books() == [original]
    dialog.close()
    store.close()


def test_unexpected_check_failure_ends_operation_without_hanging(qapp, tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("Сбой чтения")
    monkeypatch.setattr("mylibrary.import_worker.check_csv", broken)
    dialog = ImportDialog(tmp_path / "db", tmp_path / "books.csv")
    dialog.show()
    wait_for(lambda: dialog.worker is None and "Сбой чтения" in dialog.message.text())
    assert not dialog.confirm_button.isVisible()
    dialog.close()


def test_long_validation_report_is_scrollable(qapp, tmp_path):
    source = tmp_path / "invalid.csv"
    source.write_text("title;author;year;genre;status;rating;note\n" + ";B;;;;;\n" * 110, encoding="utf-8")
    dialog = ImportDialog(tmp_path / "db", source)
    dialog.show()
    wait_for(lambda: dialog.worker is None and dialog.details.isVisible())
    assert "Всего ошибок: 110" in dialog.details.toPlainText()
    assert "Скрыто ошибок: 10" in dialog.details.toPlainText()
    assert not dialog.confirm_button.isVisible()
    dialog.close()


def test_commit_error_displays_failure_and_leaves_catalog_unchanged(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    original = store.add({"title": "До", "author": "Автор"})
    reader = sqlite3.connect(store.path, isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM books").fetchall()
    original_init = Catalog.__init__
    def no_wait_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self._connection.execute("PRAGMA busy_timeout=0")
    monkeypatch.setattr(Catalog, "__init__", no_wait_init)
    dialog = ImportDialog(store.path, source)
    dialog.show()
    wait_for(lambda: dialog.confirm_button.isVisible())
    dialog.confirm_button.click()
    wait_for(lambda: dialog.worker is None and "locked" in dialog.message.text())
    reader.execute("ROLLBACK")
    reader.close()
    assert store.all_books() == [original]
    assert "Добавлено" not in dialog.message.text()
    dialog.close()
    store.close()


def test_slow_check_keeps_gui_responsive_and_updates_progress(qapp, tmp_path, monkeypatch):
    from mylibrary.csv_import import CsvResult
    from mylibrary.validation import BookData
    def slow_check(path, progress, cancelled):
        for value in range(1, 7):
            sleep(0.2)
            progress(value, 6)
        return CsvResult((BookData(title="A", author="B"),), 6, 1)
    monkeypatch.setattr("mylibrary.import_worker.check_csv", slow_check)
    dialog = ImportDialog(tmp_path / "db", tmp_path / "file.csv")
    values, ticks = [], []
    dialog.progress.valueChanged.connect(values.append)
    timer = QTimer(dialog)
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(100)
    dialog.show()
    wait_for(lambda: dialog.confirm_button.isVisible())
    assert values == [1, 2, 3, 4, 5, 6]
    assert len(ticks) >= 5
    dialog.close()


def test_empty_file_of_records_shows_no_books_message(qapp, tmp_path):
    source = tmp_path / "empty.csv"
    source.write_text("title;author;year;genre;status;rating;note\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    dialog = ImportDialog(store.path, source)
    dialog.show()
    wait_for(lambda: dialog.message.text() == "В файле нет книг для импорта")
    assert store.all_books() == []
    assert not dialog.confirm_button.isVisible()
    dialog.close()
    store.close()


def test_error_in_last_record_does_not_add_first(qapp, tmp_path):
    source = tmp_path / "invalid.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    original = store.add({"title": "До", "author": "Автор"})
    dialog = ImportDialog(store.path, source)
    dialog.show()
    wait_for(lambda: dialog.details.isVisible())
    assert "Строка 3" in dialog.details.toPlainText()
    assert not dialog.confirm_button.isVisible()
    assert store.all_books() == [original]
    dialog.close()
    store.close()


def test_long_operation_refreshes_progress_even_while_waiting_for_io(qapp, tmp_path, monkeypatch):
    from mylibrary.csv_import import CsvResult
    entered, release = Event(), Event()
    def slow_check(path, progress, cancelled):
        progress(0, 10)
        entered.set()
        release.wait(5)
        return CsvResult((), 0, 0, complete=False, total_errors=None,
                         message="Импорт отменён. Каталог не изменён", cancelled=True)
    monkeypatch.setattr("mylibrary.import_worker.check_csv", slow_check)
    dialog = ImportDialog(tmp_path / "db", tmp_path / "file.csv")
    dialog.show()
    try:
        wait_for(entered.is_set)
        wait_for(lambda: "1 с" in dialog.progress.format())
    finally:
        release.set()
    wait_for(lambda: dialog.worker is None)
    dialog.close()


def test_mid_import_write_error_rolls_back(qapp, tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\nC;D;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    original = store.add({"title": "До", "author": "Автор"})
    store._connection.execute("""CREATE TRIGGER fail_second BEFORE INSERT ON books
        WHEN NEW.title='C' BEGIN SELECT RAISE(ABORT, 'write denied'); END""")
    dialog = ImportDialog(store.path, source)
    dialog.show()
    wait_for(lambda: dialog.confirm_button.isVisible())
    dialog.confirm_button.click()
    wait_for(lambda: dialog.worker is None and "write denied" in dialog.message.text())
    assert store.all_books() == [original]
    dialog.close()
    store.close()


def test_addition_progress_starts_at_zero_of_total_records(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\nC;D;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    entered, release = Event(), Event()
    original_insert = Catalog._insert
    def slow_insert(self, book):
        entered.set()
        release.wait(5)
        original_insert(self, book)
    monkeypatch.setattr(Catalog, "_insert", slow_insert)
    dialog = ImportDialog(store.path, source)
    dialog.show()
    try:
        wait_for(lambda: dialog.confirm_button.isVisible())
        dialog.confirm_button.click()
        wait_for(entered.is_set)
        assert dialog.progress.minimum() == 0
        assert dialog.progress.maximum() == 2
        assert dialog.progress.value() == 0
    finally:
        release.set()
    wait_for(lambda: dialog.worker is None)
    dialog.close()
    store.close()


def test_close_request_during_commit_is_completed_after_result(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    entered, release = Event(), Event()
    original_init = Catalog.__init__
    def delayed_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        def trace(sql):
            if sql == "COMMIT":
                entered.set()
                release.wait(5)
        self._connection.set_trace_callback(trace)
    monkeypatch.setattr(Catalog, "__init__", delayed_init)
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, message: messages.append(message))
    dialog = ImportDialog(store.path, source)
    dialog.show()
    try:
        wait_for(lambda: dialog.confirm_button.isVisible())
        dialog.confirm_button.click()
        wait_for(entered.is_set)
        dialog.close()
        assert dialog.isVisible()
    finally:
        release.set()
    wait_for(lambda: dialog.worker is None)
    assert messages == ["Добавлено книг: 1"]
    assert not dialog.isVisible()
    assert len(store.all_books()) == 1
    dialog.close()
    store.close()
