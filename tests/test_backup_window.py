import json
import re
import sqlite3
from dataclasses import asdict

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox
from mylibrary.file_dialog import FileDialog as QFileDialog

from mylibrary.catalog import Catalog
from mylibrary.main_window import MainWindow
from mylibrary.metadata import format_utc


def copy_file(path, books):
    records = []
    for book in books:
        record = asdict(book)
        record['added_at'] = format_utc(book.added_at)
        records.append(record)
    path.write_text(json.dumps({'format_version': 1, 'books': records}, ensure_ascii=False), encoding='utf-8')


def confirm(qapp, accepted, seen):
    def answer():
        box = qapp.activeModalWidget()
        assert isinstance(box, QMessageBox)
        seen.append(box.text())
        assert box.defaultButton().text() == 'Отмена'
        box.buttonClicked.connect(lambda button: None)
        next(button for button in box.buttons() if button.text() == ('Восстановить' if accepted else 'Отмена')).click()
    QTimer.singleShot(30, answer)


def configure(window, book):
    window.search.setText('Старая')
    window.genre_filter.setCurrentIndex(1)
    window.status_filter.setCurrentIndex(1)
    window.year_from.setText('1990')
    window.sort_field.setCurrentIndex(2)
    window.sort_direction.setCurrentIndex(1)
    window._select_id(book.id)


def snapshot(window):
    return (window.search.text(), window.genre_filter.currentData(), window.status_filter.currentData(),
            window.year_from.text(), window.sort_field.currentData(), window.sort_direction.currentData(),
            window.selected_id, window.state.conditions, list(window.model.books), window.statistics_label.text())


@pytest.mark.parametrize('empty', [False, True])
def test_restore_success_resets_only_after_commit_and_preserves_identity(qapp, tmp_path, monkeypatch, empty):
    store = Catalog(tmp_path / 'db')
    old = store.add({'title': 'Старая', 'author': 'Автор', 'genre': 'Роман', 'year': '2000'})
    path = tmp_path / 'copy.plbackup'
    new = store.add({'title': 'Новая', 'author': 'Другой', 'status': 'read', 'rating': '5'})
    copy_file(path, [] if empty else [new])
    store.delete(new.id)
    window = MainWindow(store)
    window.show()
    configure(window, old)
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (str(path), ''))
    messages, seen = [], []
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[-1]))
    confirm(qapp, True, seen)
    window.restore_button.click()
    assert seen == ['Текущий каталог будет заменён данными из резервной копии. Продолжить?']
    assert store.all_books() == ([] if empty else [new])
    assert window.search.text() == window.year_from.text() == window.year_to.text() == ''
    assert window.genre_filter.currentData() == window.status_filter.currentData() == ''
    assert window.sort_field.currentData() == 'title'
    assert window.sort_direction.currentData() is False
    assert window.selected_id is None
    assert not window.edit_button.isEnabled() and not window.delete_button.isEnabled()
    assert f'Всего книг: {0 if empty else 1}' in window.statistics_label.text()
    assert len(messages) == 1
    window.close()
    store.close()


def test_restore_cancel_file_or_confirmation_preserves_catalog_and_view(qapp, tmp_path, monkeypatch):
    store = Catalog(tmp_path / 'db')
    old = store.add({'title': 'Старая', 'author': 'Автор', 'genre': 'Роман', 'year': '2000'})
    window = MainWindow(store)
    window.show()
    configure(window, old)
    initial = snapshot(window)
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: ('', ''))
    window.restore_button.click()
    assert snapshot(window) == initial
    path = tmp_path / 'empty.plbackup'
    copy_file(path, [])
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (str(path), ''))
    seen = []
    confirm(qapp, False, seen)
    window.restore_button.click()
    assert seen and snapshot(window) == initial and store.all_books() == [old]
    window.close()
    store.close()


def test_backup_button_saves_entire_catalog_and_offers_local_name(qapp, tmp_path, monkeypatch):
    store = Catalog(tmp_path / 'db')
    book = store.add({'title': 'Старая', 'author': 'Автор', 'genre': 'Роман', 'year': '2000'})
    window = MainWindow(store)
    window.search.setText('Нет совпадений')
    initial = snapshot(window)
    path = tmp_path / 'saved.plbackup'
    calls, messages = [], []
    def pick(*args):
        calls.append(args)
        return str(path), ''
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', pick)
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[-1]))
    window.backup_button.click()
    document = json.loads(path.read_text(encoding='utf-8'))
    assert document['books'][0]['id'] == book.id
    assert document['books'][0]['added_at'] == format_utc(book.added_at)
    assert re.fullmatch(r'PersonalLibrary_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.plbackup', calls[0][2])
    assert calls[0][3] == 'Резервные копии (*.plbackup)'
    assert messages == ['Резервная копия создана. Книг: 1']
    assert snapshot(window) == initial
    window.close()
    store.close()


@pytest.mark.parametrize('fault', ['json', 'last_book', 'missing', 'version'])
def test_bad_backup_is_fully_rejected_before_question(qapp, tmp_path, monkeypatch, fault):
    """Дополнительные проверки уже реализованного обработчика ошибок GUI."""
    store = Catalog(tmp_path / 'db')
    old = store.add({'title': 'Старая', 'author': 'Автор', 'genre': 'Роман', 'year': '2000'})
    window = MainWindow(store)
    configure(window, old)
    initial = snapshot(window)
    path = tmp_path / 'bad.plbackup'
    if fault == 'json':
        path.write_text('{', encoding='utf-8')
    elif fault in ('last_book', 'version'):
        copy_file(path, [old])
        doc = json.loads(path.read_text(encoding='utf-8'))
        if fault == 'last_book':
            doc['books'].append({})
        else:
            doc['format_version'] = 2
        path.write_text(json.dumps(doc), encoding='utf-8')
    errors, successes = [], []
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (str(path), ''))
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args[-1]))
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: successes.append(args[-1]))
    monkeypatch.setattr(QMessageBox, 'exec', lambda self: pytest.fail('Неверная копия не должна вызывать вопрос'))
    window.restore_button.click()
    assert len(errors) == 1 and not successes
    assert snapshot(window) == initial and store.all_books() == [old]
    window.close()
    store.close()


def test_restore_real_commit_failure_preserves_view_then_retry_succeeds(qapp, tmp_path, monkeypatch):
    """Дополнительная проверка существующего SQLite rollback из обработчика GUI."""
    store = Catalog(tmp_path / 'db')
    old = store.add({'title': 'Старая', 'author': 'Автор', 'genre': 'Роман', 'year': '2000'})
    store._connection.execute('PRAGMA busy_timeout=0')
    reader = sqlite3.connect(store.path, isolation_level=None)
    reader.execute('BEGIN')
    reader.execute('SELECT * FROM books').fetchall()
    window = MainWindow(store)
    window.show()
    configure(window, old)
    initial = snapshot(window)
    path = tmp_path / 'empty.plbackup'
    copy_file(path, [])
    errors, messages, seen = [], [], []
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (str(path), ''))
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args[-1]))
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[-1]))
    confirm(qapp, True, seen)
    window.restore_button.click()
    assert len(errors) == 1 and not messages
    assert store.all_books() == [old] and snapshot(window) == initial
    assert not store._connection.in_transaction
    reader.execute('ROLLBACK')
    reader.close()
    confirm(qapp, True, seen)
    window.restore_button.click()
    assert store.all_books() == [] and len(messages) == 1
    window.close()
    store.close()


def test_backup_cancel_and_errors_never_report_success(qapp, tmp_path, monkeypatch):
    store = Catalog(tmp_path / 'db')
    window = MainWindow(store)
    errors, messages = [], []
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args[-1]))
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[-1]))
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: ('', ''))
    window.backup_button.click()
    assert not errors and not messages
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(tmp_path), ''))
    window.backup_button.click()
    assert len(errors) == 1 and not messages
    store.close()
    window.backup_button.click()
    assert len(errors) == 2 and not messages
    window.close()
