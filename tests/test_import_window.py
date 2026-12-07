from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from mylibrary.file_dialog import FileDialog as QFileDialog
from threading import Event

from mylibrary.catalog import Catalog
from mylibrary.main_window import MainWindow


def wait_for(predicate):
    for _ in range(500):
        if predicate():
            return
        QTest.qWait(10)
    assert predicate()


def test_import_action_preserves_filters_sort_and_selection(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nАльфа;Автор;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    old = store.add({"title": "Исходная", "author": "Автор"})
    window = MainWindow(store)
    window.show()
    window.search.setText("Автор")
    window.sort_direction.setCurrentIndex(1)
    window._select_id(old.id)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))
    window.import_button.click()
    wait_for(lambda: window._import_dialog.confirm_button.isVisible())
    window._import_dialog.confirm_button.click()
    wait_for(lambda: len(store.all_books()) == 2 and window._import_dialog.worker is None)
    assert len(window.model.books) == 2
    assert window.search.text() == "Автор"
    assert window.sort_direction.currentData() is True
    assert window.selected_id == old.id
    assert "Всего книг: 2" in window.statistics_label.text()
    window._import_dialog.close()
    window.close()
    store.close()


def test_main_window_close_waits_for_import_thread(qapp, tmp_path, monkeypatch):
    from mylibrary.csv_import import CsvResult
    started, release = Event(), Event()
    def slow_check(path, progress, cancelled):
        started.set()
        release.wait()
        return CsvResult((), 0, 0, complete=False, total_errors=None, cancelled=True,
                         message="Импорт отменён. Каталог не изменён")
    monkeypatch.setattr("mylibrary.import_worker.check_csv", slow_check)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("file.csv", ""))
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, message: messages.append(message))
    store = Catalog(tmp_path / "db")
    window = MainWindow(store)
    window.show()
    window.import_button.click()
    wait_for(started.is_set)
    dialog = window._import_dialog
    window.close()
    assert window.isVisible()
    assert dialog.worker.isRunning()
    release.set()
    wait_for(lambda: not window.isVisible())
    assert messages == ["Импорт отменён. Каталог не изменён"]
    store.close()


def test_file_picker_cancel_does_not_open_import(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
    store = Catalog(tmp_path / "db")
    window = MainWindow(store)
    window.show()
    window.import_button.click()
    assert window._import_dialog is None
    assert store.all_books() == []
    window.close()
    store.close()


def test_repeated_import_creates_distinct_instances(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))
    store = Catalog(tmp_path / "db")
    window = MainWindow(store)
    window.show()
    for count in (1, 2):
        window.import_button.click()
        dialog = window._import_dialog
        wait_for(lambda: dialog.confirm_button.isVisible())
        dialog.confirm_button.click()
        wait_for(lambda: dialog.message.text() == "Добавлено книг: 1")
        assert len(store.all_books()) == count
        dialog.close()
    assert len({book.id for book in store.all_books()}) == 2
    window.close()
    store.close()


def test_import_action_ignores_open_modal_dialog(qapp, tmp_path, monkeypatch):
    store = Catalog(tmp_path / "db")
    window = MainWindow(store)
    calls = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: calls.append(1))
    window._book_dialog = object()
    window._import_csv()
    window._book_dialog = None
    window._import_dialog = object()
    window._import_csv()
    window._import_dialog = None
    assert not calls
    window.close()
    store.close()


def test_main_close_during_commit_finishes_after_success_message(qapp, tmp_path, monkeypatch):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))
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
    window = MainWindow(store)
    window.show()
    window.import_button.click()
    dialog = window._import_dialog
    try:
        wait_for(lambda: dialog.confirm_button.isVisible())
        dialog.confirm_button.click()
        wait_for(entered.is_set)
        window.close()
        assert window.isVisible()
    finally:
        release.set()
    wait_for(lambda: not window.isVisible())
    assert messages == ["Добавлено книг: 1"]
    assert len(store.all_books()) == 1
    store.close()
