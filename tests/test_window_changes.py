"""Удаление, статистика и переходы выбора главного окна."""

import sqlite3
import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QMessageBox
from PySide6.QtTest import QTest

from test_form_integration import window
from test_book_dialog import fill


def answer_delete(qapp, answer, observed):
    def respond():
        box = qapp.activeModalWidget()
        if not isinstance(box, QMessageBox):
            observed.append(None)
            return
        observed.append((box.text(), {b.text() for b in box.buttons()},
                         box.defaultButton().text(), box.escapeButton().text()))
        if answer == "cross":
            box.close()
        elif answer in ("enter", "escape"):
            QTest.keyClick(box, Qt.Key_Return if answer == "enter" else Qt.Key_Escape)
        else:
            next(b for b in box.buttons() if b.text() == answer).click()
    QTimer.singleShot(0, respond)


def seed(window, count=3):
    books = window.catalog.add_many([{"title": title, "author": "Автор"}
                                     for title in ["А", "Б", "В"][:count]])
    window.refresh()
    return books


@pytest.mark.parametrize("answer", ["Удалить", "Отмена", "cross", "enter", "escape"])
def test_delete_selected_book_uses_exact_safe_confirmation(window, qapp, answer):
    books = seed(window)
    window.table.setCurrentIndex(window.model.index(1, 0))
    observed = []
    answer_delete(qapp, answer, observed)
    window.delete_button.click()
    assert observed == [("Удалить книгу „Б“ из библиотеки?", {"Удалить", "Отмена"}, "Отмена", "Отмена")]
    remaining = window.catalog.all_books()
    assert len(remaining) == (2 if answer == "Удалить" else 3)
    assert {b.id for b in window.model.books} == {b.id for b in remaining}
    if answer != "Удалить":
        assert window.selected_id == books[1].id


def test_delete_guards_no_selection_and_open_form(window):
    books = seed(window)
    window.delete_requested.emit(books[0].id)
    assert len(window.catalog.all_books()) == 3
    window.table.setCurrentIndex(window.model.index(0, 0))
    window._show_book_form()
    window.delete_requested.emit(books[0].id)
    assert len(window.catalog.all_books()) == 3
    window._book_dialog.reject()


def test_failed_delete_commit_preserves_rows_selection_then_retry_succeeds(window, qapp):
    books = seed(window)
    window.table.setCurrentIndex(window.model.index(1, 0))
    reader = sqlite3.connect(window.catalog.path)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM books").fetchall()
    window.catalog._connection.execute("PRAGMA busy_timeout=0")
    before_statistics = window.statistics_label.text()
    try:
        answer_delete(qapp, "Удалить", [])
        window._delete_book(books[1].id)
        assert len(window.catalog.all_books()) == window.model.rowCount() == 3
        assert window.selected_id == books[1].id
        assert str(window.catalog.path) in window.error_label.text()
        assert window.statistics_label.text() == before_statistics
    finally:
        reader.rollback()
        reader.close()
    answer_delete(qapp, "Удалить", [])
    window._delete_book(books[1].id)
    assert window.catalog.get(books[1].id) is None
    assert window.model.rowCount() == 2
    assert window.error_label.text() == ""
    assert window.statistics_label.text().startswith("Всего книг: 2 |")


@pytest.mark.parametrize("editing", [False, True])
@pytest.mark.parametrize("visible", [False, True])
def test_saved_book_is_selected_only_if_visible_conditions_and_sort_unchanged(window, editing, visible):
    books = seed(window)
    window.search.setText("А")
    window.sort_direction.setCurrentIndex(1)
    window.table.setCurrentIndex(window.model.index(0, 0))
    window._show_book_form(books[0].id if editing else None)
    dialog = window._book_dialog
    fill(dialog, title="АА" if visible else "Скрыто", author="Другой")
    dialog.save_button.click()
    saved_id = dialog.saved_book.id
    assert window.search.text() == "А"
    assert window.sort_direction.currentData() is True
    assert window.state.conditions.query == "а"
    assert window.selected_id == (saved_id if visible else None)
    assert window.edit_button.isEnabled() == visible


def test_saved_book_leaves_vanished_genre_condition_and_empty_result(window):
    book = window.catalog.add({"title": "А", "author": "Автор", "genre": "Роман"})
    window.refresh()
    window.genre_filter.setCurrentIndex(window.genre_filter.findData("Роман"))
    window.table.setCurrentIndex(window.model.index(0, 0))
    window.edit_button.click()
    dialog = window._book_dialog
    fill(dialog, genre="Сказка")
    dialog.save_button.click()
    assert window.genre_filter.currentData() == "Роман"
    assert window.state.conditions.genre == "роман"
    assert window.model.rowCount() == 0 and window.selected_id is None
    assert window.empty_label.text() == "По вашему запросу ничего не найдено"
    assert window.catalog.get(book.id).genre == "Сказка"


@pytest.mark.parametrize("count,removed,next_index", [(3, 0, 0), (3, 1, 1), (3, 2, 1), (1, 0, None)])
def test_deleting_first_middle_last_only_selects_replacement_position(window, qapp, count, removed, next_index):
    books = seed(window, count)
    window.table.setCurrentIndex(window.model.index(removed, 0))
    answer_delete(qapp, "Удалить", [])
    window.delete_button.click()
    remaining = [book for book in books if book.id != books[removed].id]
    assert window.selected_id == (None if next_index is None else remaining[next_index].id)
    assert window.edit_button.isEnabled() == bool(remaining)
    assert window.delete_button.isEnabled() == bool(remaining)


def test_external_deleted_selection_refreshes_without_confirmation(window):
    books = seed(window)
    window.table.setCurrentIndex(window.model.index(0, 0))
    window.catalog.delete(books[0].id)
    window._delete_book(books[0].id)
    assert window.model.rowCount() == 2 and window.selected_id is None


def test_statistics_shows_entire_catalog_rounds_half_up_and_ignores_filters(window):
    assert window.statistics_label.text() == (
        "Всего книг: 0 | Не прочитана: 0 | Читаю: 0 | Прочитана: 0 | Средняя оценка: Нет оценок")
    for status, rating in [("unread", "1"), ("reading", "1"), ("read", "1"), ("read", "2"), ("read", "")]:
        window.catalog.add({"title": "Книга", "author": "Автор", "status": status, "rating": rating})
    window.refresh()
    expected = "Всего книг: 5 | Не прочитана: 1 | Читаю: 1 | Прочитана: 3 | Средняя оценка: 1,3"
    assert window.statistics_label.text() == expected
    window.search.setText("Пустая выборка")
    window.status_filter.setCurrentIndex(1)
    window.year_from.setText("2000")
    window.year_to.setText("1900")
    assert window.model.rowCount() == 0
    assert window.statistics_label.text() == expected


def test_statistics_refreshes_after_real_add_edit_and_delete(window, qapp):
    window.add_button.click()
    fill(window._book_dialog, title="Книга", author="Автор", rating="5")
    window._book_dialog.save_button.click()
    assert window.statistics_label.text() == (
        "Всего книг: 1 | Не прочитана: 1 | Читаю: 0 | Прочитана: 0 | Средняя оценка: 5,0")
    window.edit_button.click()
    fill(window._book_dialog, status="read", rating="")
    window._book_dialog.save_button.click()
    assert window.statistics_label.text() == (
        "Всего книг: 1 | Не прочитана: 0 | Читаю: 0 | Прочитана: 1 | Средняя оценка: Нет оценок")
    answer_delete(qapp, "Удалить", [])
    window.delete_button.click()
    assert window.statistics_label.text().startswith("Всего книг: 0 |")


def test_duplicate_titles_delete_exact_uuid_in_filtered_order_and_cancel_form_keeps_selection(window, qapp):
    books = window.catalog.add_many([
        {"title": "Совпадение", "author": "Автор", "year": "2000", "genre": "Роман"},
        {"title": "Совпадение", "author": "Автор", "year": "2001", "genre": "Роман"},
        {"title": "Совпадение", "author": "Автор", "year": "2002", "genre": "Другой"}])
    window.refresh()
    window.genre_filter.setCurrentIndex(window.genre_filter.findData("Роман"))
    window.sort_field.setCurrentIndex(window.sort_field.findData("year"))
    window.sort_direction.setCurrentIndex(1)
    window.table.setCurrentIndex(window.model.index(0, 0))
    assert window.selected_id == books[1].id
    window.edit_button.click()
    window._book_dialog.cancel_button.click()
    assert window.selected_id == books[1].id
    answer_delete(qapp, "Удалить", [])
    window.delete_button.click()
    assert window.selected_id == books[0].id
    assert window.catalog.get(books[1].id) is None
    assert window.catalog.get(books[0].id) is not None
    assert window.catalog.get(books[2].id) is not None
    assert window.genre_filter.currentData() == "Роман"
    assert window.sort_field.currentData() == "year" and window.sort_direction.currentData() is True
