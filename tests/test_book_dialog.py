"""Форма книги: реальные Qt Widgets и временная SQLite."""

import pytest
import sqlite3
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest, QSignalSpy
from PySide6.QtWidgets import QDialog, QLineEdit, QTextEdit, QMessageBox

from mylibrary.catalog import Catalog


@pytest.fixture
def store(tmp_path):
    catalog = Catalog(tmp_path / "library.sqlite3")
    yield catalog
    catalog.close()


@pytest.fixture
def dialogs(qapp):
    opened = []
    yield opened
    for dialog in opened:
        dialog.done(QDialog.Rejected)
        dialog.deleteLater()
    qapp.processEvents()


def open_dialog(store, dialogs, original=None):
    from mylibrary.book_dialog import BookDialog
    dialog = BookDialog(store, original)
    dialogs.append(dialog)
    dialog.show()
    return dialog


def test_new_book_fields_are_empty_unread_and_metadata_readonly(store, dialogs):
    dialog = open_dialog(store, dialogs)
    assert isinstance(dialog, QDialog)
    assert dialog.windowTitle() == "Добавление книги"
    assert dialog.isModal()
    assert dialog.windowModality() == Qt.ApplicationModal
    assert dialog.raw_data() == {"title": "", "author": "", "year": "", "genre": "",
                                 "status": "unread", "rating": "", "note": ""}
    assert isinstance(dialog.fields["note"], QTextEdit)
    assert dialog.fields["status"].currentText() == "Не прочитана"
    for field in (dialog.id_field, dialog.added_at_field):
        assert isinstance(field, QLineEdit) and field.isReadOnly()
        assert field.text() == ""
    assert dialog.save_button.text() == "Сохранить"
    assert dialog.cancel_button.text() == "Отмена"
    assert dialog.saved_book is None
    assert store.all_books() == []


def test_edit_uses_same_form_and_loads_every_user_and_automatic_field(store, dialogs):
    from mylibrary.metadata import display_added_at
    book = store.add({"title": "Книга", "author": "Автор; Второй", "year": "2000",
                      "genre": "Роман", "status": "reading", "rating": "4", "note": "Заметка\nещё"})
    dialog = open_dialog(store, dialogs, book)
    assert dialog.windowTitle() == "Редактирование книги"
    assert dialog.raw_data() == {"title": "Книга", "author": "Автор; Второй", "year": "2000",
                                 "genre": "Роман", "status": "reading", "rating": "4", "note": "Заметка\nещё"}
    assert dialog.id_field.text() == book.id
    assert dialog.added_at_field.text() == display_added_at(book.added_at)
    assert dialog.id_field.isReadOnly() and dialog.added_at_field.isReadOnly()
    assert store.get(book.id) == book


def test_empty_optional_values_load_as_empty_fields(store, dialogs):
    book = store.add({"title": "Книга", "author": "Автор"})
    dialog = open_dialog(store, dialogs, book)
    assert [dialog.raw_data()[f] for f in ("year", "genre", "rating", "note")] == [""] * 4


@pytest.mark.parametrize("field,value,expected", [
    ("title", "  Е\u0308ж😀  ", "3 / 200"),
    ("author", "  Первый ;   Второй  ", "14 / 200"),
    ("genre", "\u00a0Роман\u00a0", "5 / 100"),
    ("note", " \r\nЕ\u0308ж😀\r\nвторая\rстрока \r", "17 / 2000"),
])
def test_live_counters_use_shared_normalization_and_codepoints(store, dialogs, field, value, expected):
    dialog = open_dialog(store, dialogs)
    widget = dialog.fields[field]
    if field == "note":
        widget.setPlainText(value)
    else:
        widget.setText(value)
    assert dialog.counters[field].text() == expected
    assert store.all_books() == []


@pytest.mark.parametrize("field,length,limit", [("title", 40000, 200), ("author", 201, 200),
                                                ("genre", 101, 100), ("note", 2001, 2000)])
def test_text_widgets_do_not_truncate_over_limit_values(store, dialogs, field, length, limit):
    dialog = open_dialog(store, dialogs)
    widget = dialog.fields[field]
    if field == "note":
        widget.setPlainText("Я" * length)
    else:
        widget.setText("Я" * length)
    assert dialog.raw_data()[field] == "Я" * length
    assert dialog.counters[field].text() == f"{length} / {limit}"


def test_counter_reports_invalid_text_without_crashing_or_modifying_input(store, dialogs):
    dialog = open_dialog(store, dialogs)
    dialog.fields["genre"].setText("Ро\x00ман")
    assert dialog.raw_data()["genre"] == "Ро\x00ман"
    assert "U+0000" in dialog.counters["genre"].text()


def fill(dialog, **values):
    for field, value in values.items():
        widget = dialog.fields[field]
        if field == "note":
            widget.setPlainText(value)
        elif field == "status":
            widget.setCurrentIndex(widget.findData(value))
        else:
            widget.setText(value)


def test_save_invalid_fields_shows_each_error_preserves_all_input_and_form(store, dialogs):
    dialog = open_dialog(store, dialogs)
    fill(dialog, title="  ", author="Первый;;Второй", year="+2000", genre="Ж" * 101,
         rating="6", note="З" * 2001)
    before = dialog.raw_data()
    rejected = QSignalSpy(dialog.rejected)
    accepted = QSignalSpy(dialog.accepted)
    QTest.mouseClick(dialog.save_button, Qt.LeftButton)
    assert {field for field, label in dialog.errors.items() if label.text()} == {
        "title", "author", "year", "genre", "rating", "note"}
    assert dialog.errors["title"].text() == "Название: обязательное поле"
    assert dialog.raw_data() == before
    assert dialog.isVisible()
    assert accepted.count() == rejected.count() == 0
    assert dialog.saved_book is None
    assert store.all_books() == []


def test_add_normalizes_all_fields_and_closes_only_after_catalog_commit(store, dialogs):
    dialog = open_dialog(store, dialogs)
    fill(dialog, title="  Е\u0308ж  ", author=" Первый ;   Второй ", year="002000", genre=" Роман ",
         status="reading", rating="005", note=" Строка\r\nследующая ")
    assert store.all_books() == []
    accepted = QSignalSpy(dialog.accepted)
    QTest.mouseClick(dialog.save_button, Qt.LeftButton)
    assert accepted.count() == 1 and not dialog.isVisible()
    saved = dialog.saved_book
    assert (saved.title, saved.author, saved.year, saved.genre, saved.status, saved.rating, saved.note) == (
        "Ёж", "Первый; Второй", 2000, "Роман", "reading", 5, "Строка\nследующая")
    with_catalog = Catalog(store.path)
    try:
        assert with_catalog.get(saved.id) == saved
    finally:
        with_catalog.close()


def test_edit_saves_all_fields_keeps_uuid_and_date_and_clears_old_errors(store, dialogs):
    original = store.add({"title": "До", "author": "Автор", "year": "2000", "genre": "Роман",
                          "status": "read", "rating": "2", "note": "Раньше"})
    dialog = open_dialog(store, dialogs, original)
    fill(dialog, title="")
    QTest.mouseClick(dialog.save_button, Qt.LeftButton)
    assert dialog.errors["title"].text()
    fill(dialog, title="После", author="Новый", year="", genre="", status="unread", rating="5", note="")
    assert store.get(original.id) == original
    QTest.mouseClick(dialog.save_button, Qt.LeftButton)
    saved = dialog.saved_book
    assert saved is not None
    assert (saved.title, saved.author, saved.year, saved.genre, saved.status, saved.rating, saved.note) == (
        "После", "Новый", None, None, "unread", 5, None)
    assert (saved.id, saved.added_at) == (original.id, original.added_at)
    assert all(not label.text() for label in dialog.errors.values())
    assert store.get(original.id) == saved


@pytest.mark.parametrize("editing", [False, True])
def test_real_failed_commit_keeps_form_and_input_then_retry_can_succeed(store, dialogs, editing):
    original = store.add({"title": "До", "author": "Автор"}) if editing else None
    dialog = open_dialog(store, dialogs, original)
    fill(dialog, title="После", author="Новый", rating="5")
    before_input, before_catalog = dialog.raw_data(), store.all_books()
    reader = sqlite3.connect(store.path)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM books").fetchall()
    store._connection.execute("PRAGMA busy_timeout=0")
    try:
        QTest.mouseClick(dialog.save_button, Qt.LeftButton)
        assert dialog.isVisible() and dialog.saved_book is None
        assert dialog.raw_data() == before_input
        assert "База данных" in dialog.error_label.text()
        assert str(store.path) in dialog.error_label.text()
        assert dialog.save_button.isEnabled() and dialog.cancel_button.isEnabled()
        assert store.all_books() == before_catalog
    finally:
        reader.rollback()
        reader.close()
    QTest.mouseClick(dialog.save_button, Qt.LeftButton)
    assert not dialog.isVisible()
    assert dialog.saved_book.title == "После"
    assert dialog.error_label.text() == ""


@pytest.mark.parametrize("external", ["change", "delete"])
def test_external_change_or_delete_does_not_overwrite_and_keeps_form_input(store, dialogs, external):
    original = store.add({"title": "До", "author": "Автор"})
    dialog = open_dialog(store, dialogs, original)
    fill(dialog, title="Моя правка")
    other = sqlite3.connect(store.path)
    try:
        if external == "change":
            other.execute("UPDATE books SET note=? WHERE id=?", ("Внешняя правка", original.id))
        else:
            other.execute("DELETE FROM books WHERE id=?", (original.id,))
        other.commit()
    finally:
        other.close()
    before = store.all_books()
    QTest.mouseClick(dialog.save_button, Qt.LeftButton)
    assert dialog.error_label.text() == (
        "Книга была изменена или удалена после открытия формы. Сохранение невозможно. "
        "Закройте форму и откройте книгу заново")
    assert dialog.isVisible() and dialog.saved_book is None
    assert dialog.raw_data()["title"] == "Моя правка"
    assert store.all_books() == before


def request_close(dialog, method):
    if method == "cancel":
        QTest.mouseClick(dialog.cancel_button, Qt.LeftButton)
    elif method == "escape":
        QTest.keyClick(dialog, Qt.Key_Escape)
    elif method == "altf4":
        QTest.keyClick(dialog, Qt.Key_F4, Qt.AltModifier)
    else:
        dialog.close()


@pytest.mark.parametrize("method", ["cancel", "escape", "close", "altf4"])
@pytest.mark.parametrize("editing", [False, True])
def test_all_close_methods_without_changes_close_immediately(store, dialogs, method, editing):
    original = store.add({"title": "Книга", "author": "Автор"}) if editing else None
    dialog = open_dialog(store, dialogs, original)
    before = store.all_books()
    rejected = QSignalSpy(dialog.rejected)
    request_close(dialog, method)
    assert rejected.count() == 1 and not dialog.isVisible()
    assert dialog.saved_book is None
    assert store.all_books() == before


def arrange_confirmation(qapp, answer, observed):
    def respond():
        box = qapp.activeModalWidget()
        if not isinstance(box, QMessageBox):
            observed.append(None)
            return
        observed.append({"text": box.text(), "buttons": {button.text() for button in box.buttons()},
                         "default": box.defaultButton().text(), "escape": box.escapeButton().text()})
        if answer == "cross":
            box.close()
        elif answer == "escape":
            QTest.keyClick(box, Qt.Key_Escape)
        elif answer == "enter":
            QTest.keyClick(box, Qt.Key_Return)
        else:
            text = "Закрыть без сохранения" if answer == "discard" else "Продолжить редактирование"
            button = next(button for button in box.buttons() if button.text() == text)
            QTest.mouseClick(button, Qt.LeftButton)
    QTimer.singleShot(0, respond)


@pytest.mark.parametrize("method", ["cancel", "escape", "close", "altf4"])
@pytest.mark.parametrize("editing", [False, True])
@pytest.mark.parametrize("invalid", [False, True])
@pytest.mark.parametrize("answer", ["continue", "discard", "cross", "escape", "enter"])
def test_close_with_changes_uses_exact_safe_confirmation(store, dialogs, qapp, method, editing, invalid, answer):
    original = store.add({"title": "Книга", "author": "Автор"}) if editing else None
    dialog = open_dialog(store, dialogs, original)
    fill(dialog, title="Моя правка", year="+2000" if invalid else "2000")
    before_input, before_catalog = dialog.raw_data(), store.all_books()
    observed = []
    arrange_confirmation(qapp, answer, observed)
    request_close(dialog, method)
    qapp.processEvents()
    assert observed == [{
        "text": "Есть несохранённые изменения. Закрыть форму и потерять изменения?",
        "buttons": {"Закрыть без сохранения", "Продолжить редактирование"},
        "default": "Продолжить редактирование", "escape": "Продолжить редактирование"}]
    assert dialog.isVisible() == (answer != "discard")
    assert dialog.raw_data() == before_input
    assert dialog.saved_book is None and store.all_books() == before_catalog


@pytest.mark.parametrize("editing", [False, True])
def test_equivalent_normalized_input_and_restored_values_do_not_prompt(store, dialogs, monkeypatch, editing):
    original = store.add({"title": "Ёж", "author": "Первый; Второй", "year": "2000", "rating": "5",
                          "genre": "Роман", "note": "Строка\nследующая"}) if editing else None
    dialog = open_dialog(store, dialogs, original)
    initial = dialog.raw_data()
    fill(dialog, title="Существенная правка", year="+2000")
    fill(dialog, **initial)
    if editing:
        fill(dialog, title="  Е\u0308ж  ", author=" Первый ;   Второй ", year="002000", rating="005",
             genre=" Роман ", note=" \r\nСтрока\rследующая \r\n")
    else:
        fill(dialog, title="\u00a0  ", author="  ", year=" ", genre=" ", rating=" ", note="\r\n  ")
    def unexpected_confirmation(_box):
        pytest.fail("Нормализованно равные значения не должны требовать подтверждения")
    monkeypatch.setattr(QMessageBox, "exec", unexpected_confirmation)
    assert dialog.discard_changes() is True
    assert dialog.close() is True
    assert not dialog.isVisible() and dialog.saved_book is None


def test_russian_accessible_names_initial_title_focus_and_tab_chain(store, dialogs, qapp):
    from mylibrary.validation import LABELS
    dialog = open_dialog(store, dialogs)
    dialog.activateWindow()
    QTest.qWait(20)
    assert dialog.fields["title"].hasFocus()
    assert {field: widget.accessibleName() for field, widget in dialog.fields.items()} == LABELS
    assert dialog.id_field.accessibleName() == "Идентификатор"
    assert dialog.added_at_field.accessibleName() == "Дата добавления"
    chain = [dialog.fields[field] for field in ("author", "year", "genre", "status", "rating", "note")]
    chain += [dialog.save_button, dialog.cancel_button, dialog.id_field, dialog.added_at_field,
              dialog.fields["title"]]
    for target in chain:
        QTest.keyClick(qapp.focusWidget(), Qt.Key_Tab)
        assert target.hasFocus()
    QTest.keyClick(dialog.fields["title"], Qt.Key_Tab, Qt.ShiftModifier)
    assert dialog.added_at_field.hasFocus()
