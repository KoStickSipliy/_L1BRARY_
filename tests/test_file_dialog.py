import pytest
from PySide6.QtCore import QFileInfo, QTimer
from PySide6.QtWidgets import QLineEdit, QMessageBox


def test_standard_file_picker_uses_russian_file_types(qapp, tmp_path):
    from mylibrary.file_dialog import FileDialog
    source = tmp_path / 'book.csv'
    source.write_text('test', encoding='utf-8')
    dialog = FileDialog()
    assert dialog.iconProvider().type(QFileInfo(str(tmp_path))) == 'Папка'
    assert dialog.iconProvider().type(QFileInfo(str(source))) == 'Файл'
    dialog.close()


@pytest.mark.parametrize('save,accept', [(False, False), (False, True), (True, False), (True, True)])
def test_file_picker_cancel_open_and_default_save_extension(qapp, tmp_path, save, accept):
    from mylibrary.file_dialog import FileDialog
    path = tmp_path / 'book.plbackup'
    if not save:
        path.write_text('{}', encoding='utf-8')
    seen = []
    def answer():
        dialog = qapp.activeModalWidget()
        seen.append(dialog.acceptMode())
        if accept:
            dialog.findChild(QLineEdit, 'fileNameEdit').setText('new' if save else path.name)
            dialog.accept()
        else:
            dialog.reject()
    QTimer.singleShot(100, answer)
    picker = FileDialog.getSaveFileName if save else FileDialog.getOpenFileName
    chosen, selected_filter = picker(None, 'Копия', str(path), 'Резервные копии (*.plbackup)')
    assert chosen == (str(tmp_path / 'new.plbackup' if save else path).replace('\\', '/') if accept else '')
    assert selected_filter == 'Резервные копии (*.plbackup)'
    assert seen == [FileDialog.AcceptSave if save else FileDialog.AcceptOpen]


def test_added_suffix_is_included_before_standard_overwrite_question(qapp, tmp_path):
    """Дополнительная проверка стандартного Qt после реализации picker."""
    from mylibrary.file_dialog import FileDialog
    path = tmp_path / 'existing.plbackup'
    path.write_bytes(b'original')
    seen = []
    def answer():
        dialog = qapp.activeModalWidget()
        dialog.findChild(QLineEdit, 'fileNameEdit').setText(str(path.with_suffix('')))
        def reject_overwrite():
            box = qapp.activeModalWidget()
            assert isinstance(box, QMessageBox)
            seen.append(box.text())
            box.button(QMessageBox.No).click()
            QTimer.singleShot(0, dialog.reject)
        QTimer.singleShot(100, reject_overwrite)
        dialog.accept()
    QTimer.singleShot(100, answer)
    selected, _ = FileDialog.getSaveFileName(None, 'Копия', str(tmp_path / 'copy.plbackup'), 'Копии (*.plbackup)')
    assert selected == '' and path.read_bytes() == b'original'
    assert len(seen) == 1 and 'existing.plbackup' in seen[0]


@pytest.mark.parametrize('suffix', ['plbackup', 'csv'])
@pytest.mark.parametrize('typed', ['other.txt', 'correct', 'UPPER'])
def test_save_always_retains_selected_format_extension(qapp, tmp_path, suffix, typed):
    from mylibrary.file_dialog import FileDialog
    name = f'UPPER.{suffix.upper()}' if typed == 'UPPER' else typed
    def save():
        dialog = qapp.activeModalWidget()
        dialog.findChild(QLineEdit, 'fileNameEdit').setText(name)
        dialog.accept()
    QTimer.singleShot(100, save)
    chosen, _ = FileDialog.getSaveFileName(None, 'Сохранение', str(tmp_path / f'copy.{suffix}'), f'Файлы (*.{suffix})')
    expected = name if typed == 'UPPER' else name + '.' + suffix
    assert chosen == str(tmp_path / expected).replace('\\', '/')


@pytest.mark.parametrize('empty', [False, True])
def test_save_extension_keeps_standard_directory_navigation_and_empty_name(qapp, tmp_path, empty):
    from mylibrary.file_dialog import FileDialog
    folder = tmp_path / 'nested'
    folder.mkdir()
    seen, errors = [], []
    def navigate():
        dialog = qapp.activeModalWidget()
        dialog.findChild(QLineEdit, 'fileNameEdit').setText('' if empty else str(folder))
        try:
            dialog.accept()
            seen.append((dialog.isVisible(), dialog.directory().absolutePath()))
        except Exception as error:
            errors.append(error)
        dialog.reject()
    QTimer.singleShot(100, navigate)
    chosen, _ = FileDialog.getSaveFileName(None, 'Сохранение', str(tmp_path / 'copy.plbackup'), 'Копии (*.plbackup)')
    assert not errors
    assert chosen == ''
    assert seen == [(True, str(tmp_path if empty else folder).replace('\\', '/'))]
