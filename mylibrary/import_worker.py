"""Длительные операции импорта вне главного потока Qt."""

from PySide6.QtCore import QThread, Signal

from .csv_import import check_csv, CsvResult
from .import_control import ImportCancelled, add_checked_books
from .catalog import Catalog


class CheckWorker(QThread):
    progress = Signal(int, int)
    checked = Signal(object)

    def __init__(self, path, control, parent=None):
        super().__init__(parent)
        self.path = path
        self.control = control

    def run(self):
        def cancelled():
            try:
                self.control.checkpoint()
                return False
            except ImportCancelled:
                return True

        try:
            result = check_csv(self.path, progress=self.progress.emit, cancelled=cancelled)
        except Exception as error:
            result = CsvResult((), 0, 0, complete=False, total_errors=None,
                               message=f"Ошибка проверки файла: {error}")
        self.checked.emit(result)


class AddWorker(QThread):
    progress = Signal(int, int)
    finalizing = Signal()
    succeeded = Signal(int)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, path, books, control, parent=None, finalize_ack=None):
        super().__init__(parent)
        self.path, self.books, self.control = path, books, control
        self.finalize_ack = finalize_ack

    def run(self):
        store = None
        try:
            store = Catalog(self.path)
            def finalizing():
                self.finalizing.emit()
                if self.finalize_ack is not None:
                    self.finalize_ack.wait()
            books = add_checked_books(store, self.books, self.control,
                                      progress=self.progress.emit, finalizing=finalizing)
            self.succeeded.emit(len(books))
        except ImportCancelled:
            self.cancelled.emit()
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            if store is not None:
                store.close()
