"""Ручная проверка этапа 5: временный каталог, без личных данных пользователя."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication
from mylibrary.catalog import Catalog
from mylibrary.main_window import MainWindow


app = QApplication([])
with TemporaryDirectory(prefix="personal-library-preview-") as folder:
    catalog = Catalog(Path(folder) / "library.sqlite3")
    if "--empty" not in sys.argv:
        catalog.add_many([
            {"title": "Мастер и Маргарита", "author": "Михаил Булгаков", "year": "1967", "genre": "Роман", "status": "read", "rating": "5"},
            {"title": "Ёлка", "author": "Петров; Сидоров", "year": "2000", "genre": "Сказка", "status": "reading", "rating": "2"},
            {"title": "Азбука", "author": "Николай"},
        ])
    window = MainWindow(catalog)
    window.show()
    app.exec()
    catalog.close()
