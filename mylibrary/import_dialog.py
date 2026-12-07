"""Модальный диалог проверки и импорта CSV."""

from threading import Event

from PySide6.QtCore import Qt, QTimer, Signal, QElapsedTimer
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout

from .import_control import ImportControl
from .import_worker import CheckWorker, AddWorker


class ImportDialog(QDialog):
    imported = Signal(int)

    def __init__(self, catalog_path, source_path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Импорт CSV")
        self.setMinimumWidth(320)
        self.setWindowModality(Qt.ApplicationModal)
        self.catalog_path = catalog_path
        self.source_path = source_path
        self.control = ImportControl()
        self.worker = None
        self.result = None
        self.outcome = None
        self.cancel_requested = False
        self.closed = False
        self.close_requested = False
        self.message = QLabel("Проверка файла")
        self.message.setWordWrap(True)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.hide()
        self.progress = QProgressBar()
        self.elapsed = QElapsedTimer()
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(500)
        self.refresh_timer.timeout.connect(self._refresh_progress)
        self.confirm_button = QPushButton("Импортировать")
        self.confirm_button.hide()
        self.cancel_button = QPushButton("Отмена")
        buttons = QHBoxLayout()
        buttons.addWidget(self.confirm_button)
        buttons.addWidget(self.cancel_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.message)
        layout.addWidget(self.details)
        layout.addWidget(self.progress)
        layout.addLayout(buttons)
        self.cancel_button.clicked.connect(self.reject)
        self.confirm_button.clicked.connect(self._start_add)
        QTimer.singleShot(0, self._start_check)

    def _start_check(self):
        if self.closed:
            return
        self._begin_progress()
        self.worker = CheckWorker(self.source_path, self.control, self)
        self.worker.progress.connect(self._progress)
        self.worker.checked.connect(self._checked)
        self.worker.finished.connect(self._check_finished)
        self.worker.start()

    def _progress(self, value, maximum):
        self.progress.setRange(0, max(maximum, 1))
        self.progress.setValue(value)

    def _begin_progress(self):
        self.elapsed.start()
        self._refresh_progress()
        self.refresh_timer.start()

    def _refresh_progress(self):
        self.progress.setFormat(f"%v / %m (%p%) · прошло {self.elapsed.elapsed() // 1000} с")

    def _checked(self, result):
        self.result = result

    def _check_finished(self):
        self.refresh_timer.stop()
        self.worker.deleteLater()
        self.worker = None
        if self.cancel_requested:
            self.progress.hide()
            self.cancel_button.setText("Закрыть")
            self.message.setText("Импорт отменён. Каталог не изменён")
        elif self.result.ok:
            self.message.setText(f"Будет добавлено книг: {len(self.result.books)}")
            self.progress.hide()
            self.confirm_button.show()
        else:
            self.progress.hide()
            self.cancel_button.setText("Закрыть")
            if self.result.errors:
                self.message.setText("Ошибки в файле")
                self.details.setPlainText(self.result.report)
                self.details.show()
                self.resize(650, 450)
            else:
                self.message.setText(self.result.report)
        self._finish_deferred_close()

    def _start_add(self):
        self.confirm_button.hide()
        self.progress.show()
        self.message.setText("Добавление книг")
        self._progress(0, len(self.result.books))
        self._begin_progress()
        self.ack = Event()
        self.worker = AddWorker(self.catalog_path, self.result.books, self.control, self, self.ack)
        self.worker.progress.connect(self._progress)
        self.worker.finalizing.connect(self._finalizing)
        self.worker.succeeded.connect(self._succeeded)
        self.worker.cancelled.connect(self._cancelled)
        self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._add_finished)
        self.worker.start()

    def _finalizing(self):
        self.message.setText("Завершение импорта")
        self.cancel_button.setEnabled(False)
        self.ack.set()

    def _succeeded(self, count):
        self.outcome = ("success", count)

    def _cancelled(self):
        self.outcome = ("cancelled", None)

    def _failed(self, error):
        self.outcome = ("error", error)

    def _add_finished(self):
        self.refresh_timer.stop()
        self.worker.deleteLater()
        self.worker = None
        self.progress.hide()
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText("Закрыть")
        kind, value = self.outcome
        if kind == "success":
            self.message.setText(f"Добавлено книг: {value}")
            self.imported.emit(value)
        elif kind == "cancelled":
            self.message.setText("Импорт отменён. Каталог не изменён")
        else:
            self.message.setText(value)
        self._finish_deferred_close()

    def _finish_deferred_close(self):
        if self.close_requested:
            QMessageBox.information(self, "Импорт CSV", self.message.text())
            self.reject()

    def closeEvent(self, event):
        if self.worker is not None:
            self.close_requested = True
            self.reject()
            event.ignore()
            return
        super().closeEvent(event)

    def reject(self):
        if self.worker is not None:
            if self.control.cancel():
                self.cancel_requested = True
            return
        self.closed = True
        super().reject()
