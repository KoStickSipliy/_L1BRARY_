"""Запуск приложения, русский язык и активация существующих окон."""

from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QTranslator
from PySide6.QtWidgets import QApplication, QMessageBox
import sys

from .catalog import Catalog, CatalogError
from .main_window import MainWindow
from .single_instance import SingleInstance, InstanceError


def configure_language(app):
    translator = QTranslator(app)
    if not translator.load("qtbase_ru", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        raise RuntimeError("Не удалось загрузить русский перевод Qt")
    app.installTranslator(translator)
    QLocale.setDefault(QLocale("ru_RU"))
    # Стандартные диалоги Qt переводятся и на Windows с другим языком системы.
    QApplication.setAttribute(Qt.AA_DontUseNativeDialogs, True)
    app.setApplicationName("PersonalLibrary")
    app.setApplicationDisplayName("Личная библиотека")
    return translator


def activate_window(window):
    target = QApplication.activeModalWidget() or window
    if window.isMinimized():
        window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
    if target.isMinimized():
        target.setWindowState(target.windowState() & ~Qt.WindowMinimized)
    target.show()
    target.raise_()
    target.activateWindow()


def show_startup_error(message):
    box = QMessageBox(QMessageBox.Critical, "Ошибка запуска", message)
    box.addButton("Закрыть", QMessageBox.AcceptRole)
    box.exec()


def run(app):
    guard = None
    catalog = None
    try:
        guard = SingleInstance()
        if not guard.acquire_or_notify():
            return 0
        catalog = Catalog()
        window = MainWindow(catalog)
        guard.activation_requested.connect(lambda: activate_window(window))
        window.show()
        return app.exec()
    except (InstanceError, CatalogError) as error:
        show_startup_error(str(error))
        return 1
    finally:
        if catalog is not None:
            catalog.close()
        if guard is not None:
            guard.close()


def main(argv=None):
    app = QApplication(sys.argv if argv is None else argv)
    try:
        translator = configure_language(app)
    except RuntimeError as error:
        show_startup_error(str(error))
        return 1
    return run(app)
