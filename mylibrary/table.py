"""Стандартная таблица книг: представление и клавиатурная навигация."""

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal, QTimeZone
from PySide6.QtWidgets import QAbstractItemView, QTableView

from .metadata import display_added_at
from .qt_text import qt_text


HEADERS = ("Название", "Автор", "Год издания", "Жанр", "Статус", "Оценка", "Дата добавления")
STATUS_LABELS = {"unread": "Не прочитана", "reading": "Читаю", "read": "Прочитана"}


class BookTableModel(QAbstractTableModel):
    def __init__(self, books=(), parent=None):
        super().__init__(parent)
        self.books = list(books)
        self._display_zone = QTimeZone.systemTimeZone()

    def set_books(self, books):
        self.beginResetModel()
        self.books = list(books)
        self._display_zone = QTimeZone.systemTimeZone()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.books)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return HEADERS[section]
        return super().headerData(section, orientation, role)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or role != Qt.DisplayRole:
            return None
        book = self.books[index.row()]
        values = (book.title, book.author, book.year, book.genre,
                  STATUS_LABELS[book.status], book.rating)
        value = display_added_at(book.added_at, self._display_zone) if index.column() == 6 else values[index.column()]
        return "-" if value is None else qt_text(str(value))


class BookTableView(QTableView):
    open_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setTabKeyNavigation(False)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.open_requested.emit()
            return
        selection = self.selectionModel()
        if event.key() in (Qt.Key_Up, Qt.Key_Down) and (selection is None or not selection.hasSelection()):
            model = self.model()
            if model is not None and model.rowCount():
                row = model.rowCount() - 1 if event.key() == Qt.Key_Up else 0
                self.setCurrentIndex(model.index(row, 0))
                self.selectRow(row)
            return
        super().keyPressEvent(event)
