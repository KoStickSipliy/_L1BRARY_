"""Главное окно личной библиотеки."""

from PySide6.QtCore import QModelIndex, Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QPushButton,
    QVBoxLayout, QWidget, QMessageBox,
)

from .query import ViewState, genres, statistics
from .table import BookTableModel, BookTableView, HEADERS, STATUS_LABELS
from .book_dialog import BookDialog
from .catalog import CatalogError
from .qt_text import qt_text
from .import_dialog import ImportDialog
from .csv_export import export_csv, ExportError
from .backup import backup_name, write_backup, read_backup, BackupError
from .file_dialog import FileDialog as QFileDialog


def _labeled(layout, text, field):
    label = QLabel(text)
    label.setBuddy(field)
    field.setAccessibleName(text.rstrip(":"))
    layout.addWidget(label)
    layout.addWidget(field)


class MainWindow(QMainWindow):
    add_requested = Signal()
    book_open_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, catalog):
        super().__init__()
        self.catalog = catalog
        self._book_dialog = None
        self._import_dialog = None
        self._close_after_import = False
        self.state = ViewState()
        self.setWindowTitle("Личная библиотека")
        self.resize(1200, 640)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Название или автор")
        self.genre_filter = QComboBox()
        self.genre_filter.addItem("Все жанры", "")
        self.status_filter = QComboBox()
        self.status_filter.addItem("Все статусы", "")
        for code, label in STATUS_LABELS.items():
            self.status_filter.addItem(label, code)
        self.year_from = QLineEdit()
        self.year_to = QLineEdit()
        self.year_from.setMaximumWidth(110)
        self.year_to.setMaximumWidth(110)
        self.sort_field = QComboBox()
        for field, column in [("title", 0), ("author", 1), ("year", 2), ("rating", 5), ("added_at", 6)]:
            self.sort_field.addItem(HEADERS[column], field)
        self.sort_direction = QComboBox()
        self.sort_direction.addItem("По возрастанию", False)
        self.sort_direction.addItem("По убыванию", True)
        self.reset_button = QPushButton("Сбросить поиск и фильтры")
        self.add_button = QPushButton("Добавить книгу")
        self.edit_button = QPushButton("Редактировать")
        self.delete_button = QPushButton("Удалить")
        self.import_button = QPushButton("Импорт CSV")
        self.export_all_button = QPushButton("Экспорт всего каталога")
        self.export_selection_button = QPushButton("Экспорт текущей выборки")
        self.restore_button = QPushButton("Восстановить из копии")
        self.backup_button = QPushButton("Создать резервную копию")
        self.edit_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.empty_label = QLabel()
        self.error_label = QLabel()
        self.statistics_label = QLabel()
        self.statistics_label.setWordWrap(True)
        self.table = BookTableView()
        self.model = BookTableModel(parent=self)
        self.table.setModel(self.model)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setResizeContentsPrecision(100)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        central = QWidget()
        layout = QVBoxLayout(central)
        search_row = QHBoxLayout()
        _labeled(search_row, "Поиск:", self.search)
        layout.addLayout(search_row)
        filter_row = QHBoxLayout()
        for text, field in [("Жанр:", self.genre_filter), ("Статус:", self.status_filter),
                            ("Год от:", self.year_from), ("Год до:", self.year_to)]:
            _labeled(filter_row, text, field)
        layout.addLayout(filter_row)
        sort_row = QHBoxLayout()
        _labeled(sort_row, "Сортировка:", self.sort_field)
        _labeled(sort_row, "Порядок:", self.sort_direction)
        sort_row.addStretch()
        sort_row.addWidget(self.reset_button)
        layout.addLayout(sort_row)
        actions = QHBoxLayout()
        for button in [self.add_button, self.edit_button, self.delete_button, self.import_button,
                       self.export_all_button, self.export_selection_button]:
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        backup_actions = QHBoxLayout()
        backup_actions.addWidget(self.backup_button)
        backup_actions.addWidget(self.restore_button)
        backup_actions.addStretch()
        layout.addLayout(backup_actions)
        layout.addWidget(self.error_label)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.statistics_label)
        self.setCentralWidget(central)
        self.table.clearSelection()
        self.table.setCurrentIndex(QModelIndex())
        self.search.setFocus()
        self.search.textChanged.connect(self.refresh)
        self.genre_filter.currentIndexChanged.connect(self.refresh)
        self.status_filter.currentIndexChanged.connect(self.refresh)
        self.year_from.textChanged.connect(self.refresh)
        self.year_to.textChanged.connect(self.refresh)
        self.sort_field.currentIndexChanged.connect(self._sort_changed)
        self.sort_direction.currentIndexChanged.connect(self._sort_changed)
        self.reset_button.clicked.connect(self._reset_filters)
        self.table.selectionModel().selectionChanged.connect(self._selection_changed)
        self.table.open_requested.connect(self._open_selected)
        self.table.doubleClicked.connect(self._open_selected)
        self.add_button.clicked.connect(lambda _checked=False: self.add_requested.emit())
        self.edit_button.clicked.connect(self._open_selected)
        self.delete_button.clicked.connect(self._request_delete)
        self.import_button.clicked.connect(self._import_csv)
        self.export_all_button.clicked.connect(lambda: self._export_csv(False))
        self.export_selection_button.clicked.connect(lambda: self._export_csv(True))
        self.restore_button.clicked.connect(self._restore_backup)
        self.backup_button.clicked.connect(self._backup_catalog)
        self.add_requested.connect(lambda: self._show_book_form())
        self.book_open_requested.connect(lambda book_id: self._show_book_form(book_id))
        self.delete_requested.connect(lambda book_id: self._delete_book(book_id))
        self.refresh()

    def _backup_catalog(self):
        path, _ = QFileDialog.getSaveFileName(self, "Резервная копия", backup_name(), "Резервные копии (*.plbackup)")
        if not path:
            return
        try:
            count = write_backup(path, self.catalog.all_books())
        except (BackupError, CatalogError) as error:
            QMessageBox.critical(self, "Ошибка резервной копии", str(error))
            return
        QMessageBox.information(self, "Резервная копия", f"Резервная копия создана. Книг: {count}")

    def _restore_backup(self):
        path, _ = QFileDialog.getOpenFileName(self, "Восстановление каталога", "", "Резервные копии (*.plbackup)")
        if not path:
            return
        try:
            books = read_backup(path)
        except BackupError as error:
            QMessageBox.critical(self, "Ошибка восстановления", str(error))
            return
        question = QMessageBox(QMessageBox.Warning, "Восстановление каталога",
                               "Текущий каталог будет заменён данными из резервной копии. Продолжить?",
                               parent=self)
        restore = question.addButton("Восстановить", QMessageBox.DestructiveRole)
        cancel = question.addButton("Отмена", QMessageBox.RejectRole)
        question.setDefaultButton(cancel)
        question.setEscapeButton(cancel)
        question.exec()
        if question.clickedButton() is not restore:
            return
        try:
            self.catalog.replace_all(books)
        except CatalogError as error:
            QMessageBox.critical(self, "Ошибка восстановления", str(error))
            return
        self.sort_field.blockSignals(True)
        self.sort_direction.blockSignals(True)
        self.sort_field.setCurrentIndex(0)
        self.sort_direction.setCurrentIndex(0)
        self.sort_field.blockSignals(False)
        self.sort_direction.blockSignals(False)
        self.state.sort_field = "title"
        self.state.descending = False
        self._select_id(None)
        self._reset_filters()
        QMessageBox.information(self, "Восстановление каталога", f"Восстановлено книг: {len(books)}")

    def _export_csv(self, selection):
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт CSV", "library.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            count = export_csv(path, self.catalog.all_books(), self.state, selection=selection)
        except (ExportError, CatalogError) as error:
            QMessageBox.critical(self, "Ошибка экспорта", str(error))
            return
        QMessageBox.information(self, "Экспорт CSV", f"Экспортировано книг: {count}")

    def _import_csv(self):
        if self._import_dialog is not None or self._book_dialog is not None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Импорт CSV", "", "CSV (*.csv)")
        if not path:
            return
        dialog = ImportDialog(self.catalog.path, path, self)
        self._import_dialog = dialog
        dialog.imported.connect(lambda _count: self.refresh())
        dialog.finished.connect(lambda _result: self._import_finished(dialog))
        dialog.show()

    def _import_finished(self, dialog):
        self._import_dialog = None
        dialog.deleteLater()
        if self._close_after_import:
            self._close_after_import = False
            self.close()

    def _delete_book(self, book_id):
        if self._book_dialog is not None or self.selected_id != book_id:
            return
        book = self.catalog.get(book_id)
        if book is None:
            self.refresh()
            return
        question = QMessageBox(QMessageBox.Question, "Удаление книги",
                               f"Удалить книгу „{book.title}“ из библиотеки?", parent=self)
        remove = question.addButton("Удалить", QMessageBox.DestructiveRole)
        cancel = question.addButton("Отмена", QMessageBox.RejectRole)
        question.setDefaultButton(cancel)
        question.setEscapeButton(cancel)
        question.exec()
        if question.clickedButton() is remove:
            position = self.table.selectionModel().selectedRows()[0].row()
            try:
                self.catalog.delete(book_id)
            except CatalogError as error:
                self.error_label.setText(str(error))
                return
            self.refresh()
            if self.model.books:
                self._select_id(self.model.books[min(position, len(self.model.books) - 1)].id)

    def _show_book_form(self, book_id=None):
        if self._book_dialog is not None:
            self._book_dialog.raise_()
            self._book_dialog.activateWindow()
            return
        original = self.catalog.get(book_id) if book_id is not None else None
        if book_id is not None and original is None:
            return
        dialog = BookDialog(self.catalog, original=original, parent=self)
        self._book_dialog = dialog
        dialog.finished.connect(lambda result: self._form_finished(dialog, result))
        dialog.show()

    def _form_finished(self, dialog, result):
        self._book_dialog = None
        if dialog.saved_book is not None:
            self.refresh()
            self._select_id(dialog.saved_book.id)
        dialog.deleteLater()

    def closeEvent(self, event):
        if self._import_dialog is not None:
            self._close_after_import = True
            event.ignore()
            self._import_dialog.close()
            return
        if self._book_dialog is not None and not self._book_dialog.close():
            event.ignore()
            return
        event.accept()

    @property
    def selected_id(self):
        rows = self.table.selectionModel().selectedRows()
        return self.model.books[rows[0].row()].id if rows else None

    def refresh(self):
        selected = self.selected_id
        books = self.catalog.all_books()
        counts = statistics(books)
        self.statistics_label.setText(
            f"Всего книг: {counts.total} | Не прочитана: {counts.unread} | Читаю: {counts.reading} | "
            f"Прочитана: {counts.read} | Средняя оценка: {counts.average_text}")
        self._refresh_genres(books)
        error = self.state.set_filters(
            search=self.search.text(), genre=self.genre_filter.currentData(),
            status=self.status_filter.currentData(), year_from=self.year_from.text(),
            year_to=self.year_to.text(),
        )
        self.error_label.setText(error or "")
        self.model.set_books(self.state.select(books))
        self.empty_label.setText("В библиотеке пока нет книг" if not books
                                 else "По вашему запросу ничего не найдено")
        self.empty_label.setVisible(not self.model.books)
        self._select_id(selected)

    def _select_id(self, book_id):
        self.table.clearSelection()
        self.table.setCurrentIndex(QModelIndex())
        for row, book in enumerate(self.model.books):
            if book.id == book_id:
                self.table.setCurrentIndex(self.model.index(row, 0))
                break
        self._selection_changed()

    def _refresh_genres(self, books):
        current = self.genre_filter.currentData()
        self.genre_filter.blockSignals(True)
        self.genre_filter.clear()
        self.genre_filter.addItem("Все жанры", "")
        chosen = 0
        for genre in genres(books):
            self.genre_filter.addItem(qt_text(genre), qt_text(genre))
            if genre.casefold() == current.casefold():
                chosen = self.genre_filter.count() - 1
        if current and chosen == 0:
            # Исчезнувший выбранный жанр остаётся условием до сброса.
            self.genre_filter.addItem(qt_text(current), qt_text(current))
            chosen = self.genre_filter.count() - 1
        self.genre_filter.setCurrentIndex(chosen)
        self.genre_filter.blockSignals(False)

    def _selection_changed(self):
        enabled = self.selected_id is not None
        self.edit_button.setEnabled(enabled)
        self.delete_button.setEnabled(enabled)

    def _open_selected(self):
        selected = self.selected_id
        if selected is not None:
            self.book_open_requested.emit(selected)

    def _request_delete(self):
        selected = self.selected_id
        if selected is not None:
            self.delete_requested.emit(selected)

    def _sort_changed(self):
        self.state.sort_field = self.sort_field.currentData()
        self.state.descending = self.sort_direction.currentData()
        self.refresh()

    def _reset_filters(self):
        fields = [self.search, self.genre_filter, self.status_filter, self.year_from, self.year_to]
        for field in fields:
            field.blockSignals(True)
        self.search.clear()
        self.genre_filter.setCurrentIndex(0)
        self.status_filter.setCurrentIndex(0)
        self.year_from.clear()
        self.year_to.clear()
        for field in fields:
            field.blockSignals(False)
        self.state.reset()
        self.refresh()
