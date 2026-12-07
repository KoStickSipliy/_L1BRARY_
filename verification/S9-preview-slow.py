"""Видимая проверка отзывчивости импорта на Windows, только временная база."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from mylibrary import import_worker
from mylibrary.catalog import Catalog
from mylibrary.import_dialog import ImportDialog
from mylibrary.main_window import MainWindow


original_check = import_worker.check_csv
def slow_check(path, progress, cancelled):
    def slow_progress(value, total):
        progress(value, total)
        for _ in range(200):
            sleep(0.1)
            if cancelled():
                break
    return original_check(path, progress=slow_progress, cancelled=cancelled)


import_worker.check_csv = slow_check
app = QApplication([])
with TemporaryDirectory(prefix="personal-library-stage9-") as folder:
    catalog = Catalog(Path(folder) / "library.sqlite3")
    window = MainWindow(catalog)
    window.show()
    dialog = ImportDialog(catalog.path, Path(__file__).resolve().parents[1] / "examples" / "valid_books.csv", window)
    window._import_dialog = dialog
    dialog.finished.connect(lambda _result: window._import_finished(dialog))
    QTimer.singleShot(0, dialog.show)
    app.exec()
    catalog.close()
