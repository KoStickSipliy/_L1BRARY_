import pytest
from PySide6.QtWidgets import QMessageBox
from mylibrary.file_dialog import FileDialog as QFileDialog
from PySide6.QtCore import QTimer

from mylibrary.catalog import Catalog
from mylibrary.main_window import MainWindow
from mylibrary.csv_import import check_csv


@pytest.mark.parametrize('selection', [False, True])
def test_export_actions_use_current_order_and_last_valid_filters(qapp, tmp_path, monkeypatch, selection):
    store = Catalog(tmp_path / 'db')
    store.add({'title': 'Альфа', 'author': 'Автор', 'year': '2000'})
    store.add({'title': 'Бета', 'author': 'Автор', 'year': '2020'})
    window = MainWindow(store)
    window.year_from.setText('2010')
    window.year_to.setText('2001')  # сохраняется последний корректный отбор
    window.sort_direction.setCurrentIndex(1)
    path = tmp_path / 'export.csv'
    calls, messages = [], []
    def pick(*args):
        calls.append(args)
        return str(path), ''
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', pick)
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[-1]))
    (window.export_selection_button if selection else window.export_all_button).click()
    result = check_csv(path)
    assert [book.title for book in result.books] == (['Бета'] if selection else ['Бета', 'Альфа'])
    assert messages == [f'Экспортировано книг: {1 if selection else 2}']
    assert calls[0][3] == 'CSV (*.csv)'
    assert window.year_to.text() == '2001'
    window.close()
    store.close()


def test_export_cancel_and_write_error_never_report_success(qapp, tmp_path, monkeypatch):
    store = Catalog(tmp_path / 'db')
    window = MainWindow(store)
    messages, errors = [], []
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[-1]))
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args[-1]))
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: ('', ''))
    window.export_all_button.click()
    assert not messages and not errors
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(tmp_path), ''))
    window.export_selection_button.click()
    assert not messages
    assert len(errors) == 1 and str(tmp_path) in errors[0]
    window.close()
    store.close()


@pytest.mark.parametrize('overwrite', [False, True])
def test_standard_save_dialog_confirms_overwrite(qapp, tmp_path, monkeypatch, overwrite):
    path = tmp_path / 'existing.csv'
    original = b'original file'
    path.write_bytes(original)
    store = Catalog(tmp_path / 'db')
    window = MainWindow(store)
    seen = []
    def standard_picker(parent, caption, suggested, file_filter):
        dialog = QFileDialog(parent, caption, str(tmp_path), file_filter)
        dialog.setOption(QFileDialog.DontUseNativeDialog)
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.selectFile(str(path))
        def respond():
            box = qapp.activeModalWidget()
            assert isinstance(box, QMessageBox)
            seen.append(box.standardButtons())
            box.button(QMessageBox.Yes if overwrite else QMessageBox.No).click()
            if not overwrite:
                QTimer.singleShot(0, dialog.reject)
        def save():
            QTimer.singleShot(100, respond)
            dialog.accept()
        QTimer.singleShot(100, save)
        accepted = dialog.exec()
        return (dialog.selectedFiles()[0] if accepted else ''), ''
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', standard_picker)
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: None)
    window.export_all_button.click()
    assert seen == [QMessageBox.Yes | QMessageBox.No]
    assert path.read_bytes() == (b'\xef\xbb\xbftitle;author;year;genre;status;rating;note\r\n' if overwrite else original)
    window.close()
    store.close()


def test_export_database_read_error_is_reported(qapp, tmp_path, monkeypatch):
    store = Catalog(tmp_path / 'db')
    window = MainWindow(store)
    messages = []
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(tmp_path / 'out.csv'), ''))
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: messages.append(args[-1]))
    store.close()
    window.export_all_button.click()
    assert len(messages) == 1 and str(store.path) in messages[0]
    assert not (tmp_path / 'out.csv').exists()
    window.close()
