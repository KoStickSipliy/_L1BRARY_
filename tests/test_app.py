import pytest
from PySide6.QtCore import QLocale, Qt
from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox, QPushButton


@pytest.fixture
def russian(qapp):
    from mylibrary.app import configure_language
    locale = QLocale()
    native = QApplication.testAttribute(Qt.AA_DontUseNativeDialogs)
    translator = configure_language(qapp)
    yield translator
    qapp.removeTranslator(translator)
    QLocale.setDefault(locale)
    QApplication.setAttribute(Qt.AA_DontUseNativeDialogs, native)


def test_standard_qt_dialogs_are_russian(qapp, russian):
    assert QLocale().language() == QLocale.Russian
    assert QApplication.testAttribute(Qt.AA_DontUseNativeDialogs)
    dialog = QFileDialog()
    dialog.setAcceptMode(QFileDialog.AcceptSave)
    labels = [button.text().replace('&', '') for button in dialog.findChildren(QPushButton)]
    assert 'Сохранить' in labels and 'Отмена' in labels
    box = QMessageBox(QMessageBox.Question, 'Вопрос', 'Продолжить?', QMessageBox.Yes | QMessageBox.No)
    assert box.button(QMessageBox.Yes).text().replace('&', '') == 'Да'
    assert box.button(QMessageBox.No).text().replace('&', '') == 'Нет'
    box.close()
    dialog.close()


def test_missing_qt_translation_has_russian_error(qapp, monkeypatch):
    from mylibrary import app
    class MissingTranslator:
        def __init__(self, parent):
            pass
        def load(self, *args):
            return False
    monkeypatch.setattr(app, 'QTranslator', MissingTranslator)
    with pytest.raises(RuntimeError, match='Не удалось загрузить русский перевод Qt'):
        app.configure_language(qapp)


@pytest.mark.parametrize('modal,minimized,maximized', [(False, False, False), (False, True, False),
    (False, True, True), (True, False, False), (True, True, False), (True, True, True)])
def test_activation_restores_main_and_targets_active_modal(qapp, tmp_path, modal, minimized, maximized):
    from mylibrary.app import activate_window
    from mylibrary.catalog import Catalog
    from mylibrary.main_window import MainWindow
    store = Catalog(tmp_path / 'db')
    window = MainWindow(store)
    window.showMaximized() if maximized else window.show()
    dialog = QDialog(window) if modal else None
    if dialog:
        dialog.setWindowModality(Qt.ApplicationModal)
        dialog.show()
    if minimized:
        window.showMinimized()
        if dialog:
            dialog.showMinimized()
    QTest.qWait(30)
    activate_window(window)
    QTest.qWait(30)
    target = dialog or window
    assert not window.isMinimized()
    assert window.isMaximized() == maximized
    assert not target.isMinimized()
    assert qapp.activeWindow() is target
    if dialog:
        dialog.close()
    window.close()
    store.close()


@pytest.mark.parametrize('case', ['secondary', 'primary', 'constructor_error', 'instance_error', 'catalog_error', 'window_error'])
def test_startup_checks_instance_before_catalog_and_always_releases_resources(qapp, monkeypatch, tmp_path, case):
    from mylibrary import app
    from mylibrary.catalog import CatalogError
    events, holder = [], {}
    class TestInstanceError(RuntimeError):
        pass
    class Guard(QObject):
        activation_requested = Signal()
        def __init__(self):
            super().__init__()
            events.append('guard')
            holder['guard'] = self
            if case == 'constructor_error':
                raise TestInstanceError('Ошибка блокировки')
        def acquire_or_notify(self):
            events.append('acquire')
            if case == 'instance_error':
                raise TestInstanceError('Ошибка локальной связи')
            return case != 'secondary'
        def close(self):
            events.append('unlock')
    class Store:
        def __init__(self):
            events.append('catalog')
            if case == 'catalog_error':
                raise CatalogError(tmp_path / 'db', 'Отказ')
        def close(self):
            events.append('close_catalog')
    class Window:
        def __init__(self, store):
            events.append('window')
            if case == 'window_error':
                raise CatalogError(tmp_path / 'db', 'Ошибка чтения')
        def show(self):
            events.append('show')
    class App:
        def exec(self):
            events.append('exec')
            holder['guard'].activation_requested.emit()
            return 7
    monkeypatch.setattr(app, 'InstanceError', TestInstanceError, raising=False)
    monkeypatch.setattr(app, 'SingleInstance', Guard, raising=False)
    monkeypatch.setattr(app, 'Catalog', Store, raising=False)
    monkeypatch.setattr(app, 'MainWindow', Window, raising=False)
    monkeypatch.setattr(app, 'activate_window', lambda window: events.append('activate'))
    monkeypatch.setattr(app, 'show_startup_error', lambda message: events.append('error'), raising=False)
    result = app.run(App())
    expected = {
        'secondary': ['guard', 'acquire', 'unlock'],
        'primary': ['guard', 'acquire', 'catalog', 'window', 'show', 'exec', 'activate', 'close_catalog', 'unlock'],
        'constructor_error': ['guard', 'error'],
        'instance_error': ['guard', 'acquire', 'error', 'unlock'],
        'catalog_error': ['guard', 'acquire', 'catalog', 'error', 'unlock'],
        'window_error': ['guard', 'acquire', 'catalog', 'window', 'error', 'close_catalog', 'unlock'],
    }
    assert events == expected[case]
    assert result == (0 if case == 'secondary' else 7 if case == 'primary' else 1)


@pytest.mark.parametrize('language_error', [False, True])
def test_main_configures_language_before_run_and_reports_missing_translation(qapp, monkeypatch, language_error):
    from mylibrary import app
    events = []
    monkeypatch.setattr(app, 'QApplication', lambda args: events.append(args) or qapp)
    def language(application):
        assert application is qapp
        events.append('language')
        if language_error:
            raise RuntimeError('Не удалось загрузить русский перевод Qt')
        return object()
    monkeypatch.setattr(app, 'configure_language', language)
    monkeypatch.setattr(app, 'run', lambda application: events.append('run') or 0, raising=False)
    monkeypatch.setattr(app, 'show_startup_error', lambda message: events.append(message), raising=False)
    assert app.main(['test']) == (1 if language_error else 0)
    assert events == [['test'], 'language', 'Не удалось загрузить русский перевод Qt' if language_error else 'run']


def test_startup_error_uses_russian_button_without_translator(qapp):
    from PySide6.QtCore import QTimer
    from mylibrary.app import show_startup_error
    seen = []
    def close():
        box = qapp.activeModalWidget()
        seen.append((box.text(), [button.text() for button in box.buttons()]))
        box.buttons()[0].click()
    QTimer.singleShot(30, close)
    show_startup_error('Ошибка запуска')
    assert seen == [('Ошибка запуска', ['Закрыть'])]


def test_python_module_entry_preserves_exit_status(monkeypatch):
    import runpy
    from mylibrary import app
    monkeypatch.setattr(app, 'main', lambda: 7)
    with pytest.raises(SystemExit) as raised:
        runpy.run_module('mylibrary', run_name='__main__')
    assert raised.value.code == 7
