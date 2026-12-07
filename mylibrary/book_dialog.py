"""Одна модальная форма добавления и редактирования книги."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QMessageBox,
)

from .table import STATUS_LABELS
from .validation import LABELS, normalize_text, validate_book, has_changes, ValidationError
from .metadata import display_added_at
from .catalog import CatalogError, ConflictError
from .qt_text import qt_text
from .note_edit import NoteEdit


class BookDialog(QDialog):
    def __init__(self, catalog, original=None, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.original = original
        self.saved_book = None
        self.setWindowTitle("Добавление книги" if original is None else "Редактирование книги")
        self.setWindowModality(Qt.ApplicationModal)
        self.resize(620, 650)
        self.fields = {}
        self.counters = {}
        self.errors = {}
        self.id_field = QLineEdit()
        self.added_at_field = QLineEdit()
        self.id_field.setReadOnly(True)
        self.added_at_field.setReadOnly(True)
        self.id_field.setAccessibleName("Идентификатор")
        self.added_at_field.setAccessibleName("Дата добавления")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.addRow("Идентификатор:", self.id_field)
        form.addRow("Дата добавления:", self.added_at_field)
        for field, label in LABELS.items():
            widget = NoteEdit() if field == "note" else QLineEdit()
            if field == "note":
                widget.setTabChangesFocus(True)
            if field == "status":
                widget = QComboBox()
                for code, text in STATUS_LABELS.items():
                    widget.addItem(text, code)
            elif field != "note":
                widget.setMaxLength(2_147_483_647)
            self.fields[field] = widget
            widget.setAccessibleName(label)
            form.addRow(label + ":", widget)
            if field in ("title", "author", "genre", "note"):
                self.counters[field] = QLabel()
                form.addRow("", self.counters[field])
                widget.textChanged.connect(self._update_counters)
            self.errors[field] = QLabel()
            self.errors[field].setWordWrap(True)
            form.addRow("", self.errors[field])
        layout.addLayout(form)
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        buttons = QHBoxLayout()
        self.save_button = QPushButton("Сохранить")
        self.cancel_button = QPushButton("Отмена")
        buttons.addStretch()
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.save_button.clicked.connect(self._save)
        self.cancel_button.clicked.connect(self.reject)
        if original is not None:
            self.id_field.setText(original.id)
            self.added_at_field.setText(display_added_at(original.added_at))
            for field, widget in self.fields.items():
                value = getattr(original, field)
                if field == "status":
                    widget.setCurrentIndex(widget.findData(value))
                elif field == "note":
                    widget.setPlainText(value or "")
                else:
                    widget.setText(qt_text("" if value is None else str(value)))
        self._update_counters()
        self.initial_data = self.raw_data()
        self.fields["title"].setFocus()

    def discard_changes(self):
        """Можно ли закрыть форму; подтверждение никогда не сохраняет книгу."""
        if not has_changes(self.raw_data(), self.initial_data):
            return True
        question = QMessageBox(QMessageBox.Question, "Несохранённые изменения",
                               "Есть несохранённые изменения. Закрыть форму и потерять изменения?",
                               parent=self)
        discard = question.addButton("Закрыть без сохранения", QMessageBox.DestructiveRole)
        keep = question.addButton("Продолжить редактирование", QMessageBox.RejectRole)
        question.setDefaultButton(keep)
        question.setEscapeButton(keep)
        question.exec()
        return question.clickedButton() is discard

    def reject(self):
        if self.discard_changes():
            super().reject()

    def closeEvent(self, event):
        if self.discard_changes():
            self.done(QDialog.Rejected)
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F4 and event.modifiers() & Qt.AltModifier:
            self.close()
        else:
            super().keyPressEvent(event)

    def _save(self):
        self.error_label.clear()
        for label in self.errors.values():
            label.clear()
        try:
            validate_book(self.raw_data())
        except ValidationError as error:
            for field, message in error.errors.items():
                self.errors[field].setText(message)
            return
        try:
            self.saved_book = (self.catalog.add(self.raw_data()) if self.original is None
                               else self.catalog.update(self.original, self.raw_data()))
        except (CatalogError, ConflictError) as error:
            self.error_label.setText(str(error))
            return
        self.accept()

    def _update_counters(self):
        values = self.raw_data()
        for field, limit in [("title", 200), ("author", 200), ("genre", 100), ("note", 2000)]:
            try:
                text = f"{len(normalize_text(values[field], field))} / {limit}"
            except ValidationError as error:
                text = str(error)
            self.counters[field].setText(text)

    def raw_data(self):
        values = {field: self.fields[field].text() for field in LABELS
                  if field not in ("note", "status")}
        values["note"] = self.fields["note"].toPlainText()
        values["status"] = self.fields["status"].currentData()
        return {field: values[field] for field in LABELS}
