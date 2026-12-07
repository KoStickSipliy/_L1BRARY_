"""Локализация затрат штатного ResizeToContents, не приёмочный замер."""

from collections import Counter
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from mylibrary.catalog import Catalog
from mylibrary import main_window
from mylibrary.table import BookTableModel
from verification.stage13_performance import fixture_books, prepare, flush_paint, verify


class CountedModel(BookTableModel):
    def __init__(self, *args, **kwargs):
        self.calls = Counter()
        self.data_seconds = 0
        super().__init__(*args, **kwargs)

    def data(self, index, role=Qt.DisplayRole):
        start = perf_counter()
        value = super().data(index, role)
        self.data_seconds += perf_counter() - start
        if role == Qt.DisplayRole:
            self.calls[index.column()] += 1
        return value


os.environ["QT_QPA_PLATFORM"] = "windows"
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
main_window.BookTableModel = CountedModel
source = fixture_books()
results = []
with tempfile.TemporaryDirectory(prefix="mylibrary-layout-") as folder:
    catalog = Catalog(Path(folder) / "library.sqlite3")
    catalog.replace_all(source)
    for precision in (1000, 100):
        window = main_window.MainWindow(catalog)
        window.table.horizontalHeader().setResizeContentsPrecision(precision)
        window.show()
        flush_paint(app, window)
        for repetition in range(2):
            prepare(window, {})
            flush_paint(app, window)
            window.model.calls.clear()
            window.model.data_seconds = 0
            start = perf_counter()
            window.search.setText("БОРИС")
            flush_paint(app, window)
            seconds = perf_counter() - start
            verify(window, source, {"search": "БОРИС"})
            row = dict(precision=precision, repetition=repetition, seconds=seconds,
                       display_calls=sum(window.model.calls.values()),
                       display_calls_per_column=dict(window.model.calls),
                       data_seconds=window.model.data_seconds, rows=window.model.rowCount())
            results.append(row)
            print(json.dumps(row), flush=True)
        window.close()
        window.deleteLater()
        app.processEvents()
    catalog.close()
target = Path(__file__).with_name("S13P-layout-profile.json")
target.write_text(json.dumps(results, indent=2), encoding="utf-8")
