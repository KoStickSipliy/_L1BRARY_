"""Главное окно: реальные Qt Widgets с временным каталогом."""

import pytest
from datetime import date, datetime, timedelta, timezone
from dataclasses import replace
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest, QSignalSpy
from PySide6.QtWidgets import QMainWindow, QStyleOptionViewItem

from mylibrary import main_window
from mylibrary.catalog import Catalog


@pytest.fixture
def store(tmp_path):
    catalog = Catalog(tmp_path / "library.sqlite3")
    yield catalog
    catalog.close()


@pytest.fixture
def opened(qapp):
    windows = []
    yield windows
    for window in windows:
        window.close()
        window.deleteLater()
    qapp.processEvents()


def open_window(store, opened):
    window = main_window.MainWindow(store)
    opened.append(window)
    window.show()
    return window


def test_large_catalog_layout_limits_display_queries_without_losing_rows(store, opened, qapp, monkeypatch):
    """НФТ-03: подгонка ширины не сканирует тысячи невидимых ячеек."""
    from verification.stage13_performance import fixture_books, flush_paint

    calls = []
    original_model = main_window.BookTableModel

    class CountedModel(original_model):
        def data(self, index, role=Qt.DisplayRole):
            if role == Qt.DisplayRole:
                calls.append(index.column())
            return super().data(index, role)

    monkeypatch.setattr(main_window, "BookTableModel", CountedModel)
    books = fixture_books()
    store.replace_all(books)
    window = open_window(store, opened)
    flush_paint(qapp, window)
    calls.clear()
    window.search.setText("БОРИС")
    flush_paint(qapp, window)
    assert {book.id for book in window.model.books} == {
        book.id for book in books if "борис" in book.author.casefold()}
    assert window.model.rowCount() == 2500
    assert 0 < len(calls) < 2000


def test_main_window_reads_catalog_in_default_order(store, opened):
    store.add({"title": "Яблоко", "author": "Автор"})
    store.add({"title": "Азбука", "author": "Автор"})
    window = open_window(store, opened)
    assert isinstance(window, QMainWindow)
    assert window.windowTitle() == "Личная библиотека"
    assert window.table.model() is window.model
    assert window.model.rowCount() == 2
    assert [book.title for book in window.model.books] == ["Азбука", "Яблоко"]


def test_each_window_starts_with_clear_controls_and_no_selection(store, opened):
    store.add({"title": "Книга", "author": "Автор", "genre": "Роман"})
    first = open_window(store, opened)
    assert first.search.text() == ""
    assert first.genre_filter.currentData() == ""
    assert first.status_filter.currentData() == ""
    assert [first.status_filter.itemText(i) for i in range(4)] == [
        "Все статусы", "Не прочитана", "Читаю", "Прочитана"]
    assert first.year_from.text() == first.year_to.text() == ""
    assert first.sort_field.currentData() == "title"
    assert first.sort_direction.currentData() is False
    assert first.selected_id is None
    assert not first.edit_button.isEnabled()
    assert not first.delete_button.isEnabled()
    assert first.add_button.isEnabled()
    first.search.setText("запрос")
    first.genre_filter.setCurrentIndex(1)
    first.status_filter.setCurrentIndex(2)
    first.year_from.setText("2000")
    first.year_to.setText("2020")
    first.sort_field.setCurrentIndex(2)
    first.sort_direction.setCurrentIndex(1)
    second = open_window(store, opened)
    assert second.search.text() == second.year_from.text() == second.year_to.text() == ""
    assert second.genre_filter.currentData() == second.status_filter.currentData() == ""
    assert second.sort_field.currentData() == "title"
    assert second.sort_direction.currentData() is False
    assert second.selected_id is None


def seed_books(store):
    return store.add_many([
        {"title": "Мастер и Маргарита", "author": "Булгаков", "genre": "Роман", "status": "read", "year": "1967", "rating": "5"},
        {"title": "Ёлка", "author": "Петров; Сидоров", "genre": "Сказка", "status": "reading", "year": "2000", "rating": "2"},
        {"title": "Азбука", "author": "Николай"},
    ])


def choose(combo, value):
    index = combo.findData(value)
    assert index >= 0
    combo.setCurrentIndex(index)


def visible_ids(window):
    return [book.id for book in window.model.books]


def test_search_genre_and_status_controls_filter_actual_rows(store, opened):
    first, second, third = seed_books(store)
    window = open_window(store, opened)
    window.search.setText("  МАСТЕР  ")
    assert visible_ids(window) == [first.id]
    window.search.setText("сИДоров")
    assert visible_ids(window) == [second.id]
    window.search.clear()
    choose(window.genre_filter, "Роман")
    assert visible_ids(window) == [first.id]
    choose(window.status_filter, "reading")
    assert visible_ids(window) == []
    assert window.genre_filter.count() == 3  # жанры всего каталога
    choose(window.genre_filter, "")
    assert visible_ids(window) == [second.id]
    choose(window.status_filter, "unread")
    assert visible_ids(window) == [third.id]
    choose(window.status_filter, "")
    assert len(visible_ids(window)) == 3


def test_year_controls_are_inclusive_and_combine_with_other_conditions(store, opened):
    first, second, third = seed_books(store)
    window = open_window(store, opened)
    window.year_from.setText("001967")
    window.year_to.setText("1967")
    assert visible_ids(window) == [first.id]
    window.search.setText("мастер")
    choose(window.genre_filter, "Роман")
    choose(window.status_filter, "read")
    assert visible_ids(window) == [first.id]
    window.year_to.setText("2000")
    window.year_from.setText("1968")
    assert visible_ids(window) == []
    window.search.clear()
    choose(window.genre_filter, "")
    choose(window.status_filter, "")
    assert visible_ids(window) == [second.id]
    window.year_to.clear()
    assert visible_ids(window) == [second.id]
    window.year_from.clear()
    assert set(visible_ids(window)) == {first.id, second.id, third.id}
    window.year_to.setText("1967")
    assert visible_ids(window) == [first.id]


def test_invalid_year_keeps_input_and_last_conditions_on_fresh_catalog(store, opened):
    first, _, _ = seed_books(store)
    window = open_window(store, opened)
    window.year_from.setText("1960")
    window.year_to.setText("1970")
    assert visible_ids(window) == [first.id]
    previous = window.state.conditions
    window.year_from.setText("2001")
    assert window.error_label.text() == "Год от не должен быть больше года до"
    window.search.setText("нет совпадений")
    assert window.state.conditions == previous
    assert window.year_from.text() == "2001"
    store.delete(first.id)
    replacement = store.add({"title": "Новая книга", "author": "Автор", "year": "1967"})
    window.refresh()
    assert visible_ids(window) == [replacement.id]
    assert window.state.conditions == previous
    assert window.search.text() == "нет совпадений"
    window.year_from.setText("1960")
    assert window.error_label.text() == ""
    assert visible_ids(window) == []
    window.search.clear()
    assert visible_ids(window) == [replacement.id]
    window.year_to.setText("٢٠٠٠")
    assert window.year_to.text() == "٢٠٠٠"
    assert window.error_label.text() == f"Год до: допустимо целое число от 1 до {date.today().year}"


def test_empty_catalog_and_empty_result_show_distinct_exact_messages(store, opened):
    window = open_window(store, opened)
    assert window.empty_label.isVisible()
    assert window.empty_label.text() == "В библиотеке пока нет книг"
    assert window.add_button.isEnabled()
    book = store.add({"title": "Книга", "author": "Автор"})
    window.refresh()
    assert not window.empty_label.isVisible()
    window.search.setText("без совпадений")
    assert window.empty_label.isVisible()
    assert window.empty_label.text() == "По вашему запросу ничего не найдено"
    assert window.reset_button.text() == "Сбросить поиск и фильтры"
    assert window.reset_button.isEnabled()
    window.search.clear()
    assert not window.empty_label.isVisible()
    store.delete(book.id)
    window.refresh()
    assert window.empty_label.text() == "В библиотеке пока нет книг"


@pytest.mark.parametrize("field,descending,positions", [
    ("title", False, [2, 1, 0]), ("title", True, [0, 1, 2]),
    ("author", False, [0, 2, 1]), ("author", True, [1, 2, 0]),
    ("year", False, [0, 1, 2]), ("year", True, [1, 0, 2]),
    ("rating", False, [1, 0, 2]), ("rating", True, [0, 1, 2]),
    ("added_at", False, [1, 2, 0]), ("added_at", True, [0, 2, 1]),
])
def test_sort_controls_apply_all_ten_orders(store, opened, field, descending, positions):
    books = seed_books(store)
    epoch = datetime(2026, 10, 7, 12, 30, tzinfo=timezone.utc)
    store.replace_all([replace(book, added_at=epoch + timedelta(seconds=seconds))
                       for book, seconds in zip(books, [2, 0, 1])])
    window = open_window(store, opened)
    choose(window.sort_field, field)
    choose(window.sort_direction, descending)
    assert window.state.sort_field == field
    assert window.state.descending is descending
    assert visible_ids(window) == [books[position].id for position in positions]


def test_reset_clears_all_conditions_and_error_but_keeps_sort(store, opened):
    books = seed_books(store)
    window = open_window(store, opened)
    choose(window.sort_field, "rating")
    choose(window.sort_direction, True)
    window.search.setText("мастер")
    choose(window.genre_filter, "Роман")
    choose(window.status_filter, "read")
    window.year_from.setText("2001")
    window.year_to.setText("1900")
    assert window.error_label.text()
    QTest.mouseClick(window.reset_button, Qt.LeftButton)
    assert window.search.text() == window.year_from.text() == window.year_to.text() == ""
    assert window.genre_filter.currentData() == window.status_filter.currentData() == ""
    assert window.error_label.text() == ""
    assert window.state.error is None
    assert window.sort_field.currentData() == "rating"
    assert window.sort_direction.currentData() is True
    assert visible_ids(window) == [books[0].id, books[1].id, books[2].id]


def click_row(window, row, modifiers=Qt.NoModifier):
    position = window.table.visualRect(window.model.index(row, 0)).center()
    QTest.mouseClick(window.table.viewport(), Qt.LeftButton, modifiers, position)


def test_single_row_selection_controls_edit_and_delete_availability(store, opened):
    store.add_many([{"title": "Совпадение", "author": "Автор"}] * 2)
    window = open_window(store, opened)
    click_row(window, 0)
    assert window.selected_id == window.model.books[0].id
    assert window.edit_button.isEnabled() and window.delete_button.isEnabled()
    click_row(window, 1, Qt.ControlModifier)
    assert len(window.table.selectionModel().selectedRows()) == 1
    assert window.selected_id == window.model.books[1].id
    window.table.clearSelection()
    assert window.table.currentIndex().isValid()  # текущая ячейка не равна выбору
    assert window.selected_id is None
    assert not window.edit_button.isEnabled() and not window.delete_button.isEnabled()


def test_sort_and_filter_keep_selected_uuid_only_while_visible(store, opened):
    _, second, _ = seed_books(store)
    window = open_window(store, opened)
    click_row(window, 1)
    assert window.selected_id == second.id
    choose(window.sort_field, "author")
    assert window.selected_id == second.id
    assert window.table.selectionModel().selectedRows()[0].row() == 2
    choose(window.sort_direction, True)
    assert window.selected_id == second.id
    assert window.table.selectionModel().selectedRows()[0].row() == 0
    choose(window.genre_filter, "Сказка")
    assert window.selected_id == second.id
    choose(window.genre_filter, "Роман")
    assert window.selected_id is None
    assert not window.edit_button.isEnabled() and not window.delete_button.isEnabled()
    choose(window.genre_filter, "")
    assert window.selected_id is None


def test_commands_double_click_and_enter_emit_selected_uuid_once(store, opened, monkeypatch):
    seed_books(store)
    window = open_window(store, opened)
    # Здесь проверяем только маршрутизацию команд; настоящая форма — в интеграционных тестах.
    monkeypatch.setattr(window, "_show_book_form", lambda *args: None)
    monkeypatch.setattr(window, "_delete_book", lambda *args: None)
    opening = QSignalSpy(window.book_open_requested)
    adding = QSignalSpy(window.add_requested)
    deleting = QSignalSpy(window.delete_requested)
    window.table.setFocus()
    QTest.keyClick(window.table, Qt.Key_Return)
    assert opening.count() == 0
    QTest.keyClick(window.table, Qt.Key_Down)
    selected = window.model.books[0].id
    assert window.selected_id == selected
    QTest.keyClick(window.table, Qt.Key_Return)
    assert opening.count() == 1 and opening.at(0) == [selected]
    QTest.keyClick(window.table, Qt.Key_Enter)
    assert opening.count() == 2 and opening.at(1) == [selected]
    click_row(window, 0)  # первый press/release физического двойного щелчка
    position = window.table.visualRect(window.model.index(0, 0)).center()
    QTest.mouseDClick(window.table.viewport(), Qt.LeftButton, Qt.NoModifier, position)
    assert opening.count() == 3 and opening.at(2) == [selected]
    QTest.mouseClick(window.edit_button, Qt.LeftButton)
    assert opening.count() == 4 and opening.at(3) == [selected]
    QTest.mouseClick(window.delete_button, Qt.LeftButton)
    assert deleting.count() == 1 and deleting.at(0) == [selected]
    QTest.mouseClick(window.add_button, Qt.LeftButton)
    assert adding.count() == 1
    window.table.clearSelection()
    assert window.table.currentIndex().isValid()
    QTest.keyClick(window.table, Qt.Key_Return)
    window._request_delete()
    assert opening.count() == 4 and deleting.count() == 1
    # Эти сигналы подключатся к форме/подтверждению на этапах 6–7.
    assert len(store.all_books()) == 3


def test_genre_refresh_updates_variant_without_losing_active_condition(store, opened):
    first = store.add({"title": "А", "author": "Автор", "genre": "Роман"})
    second = store.add({"title": "Б", "author": "Автор", "genre": "РОМАН"})
    first = replace(first, id="00000000-0000-0000-0000-000000000001")
    second = replace(second, id="00000000-0000-0000-0000-000000000002")
    store.replace_all([first, second])
    window = open_window(store, opened)
    choose(window.genre_filter, "Роман")
    store.delete(first.id)
    store.add({"title": "В", "author": "Автор", "genre": "Сказка"})
    window.refresh()
    assert window.genre_filter.currentText() == "РОМАН"
    assert window.genre_filter.count() == 3  # все жанры, один вариант группы
    assert visible_ids(window) == [second.id]
    store.delete(second.id)
    window.refresh()
    assert window.genre_filter.currentText() == "РОМАН"
    assert window.state.conditions.genre == "роман"
    assert visible_ids(window) == []
    assert window.empty_label.text() == "По вашему запросу ничего не найдено"


def test_standard_tab_order_shift_tab_and_russian_control_labels(store, opened, qapp):
    seed_books(store)
    window = open_window(store, opened)
    window.activateWindow()
    window.search.setFocus()
    QTest.qWait(20)
    assert window.search.hasFocus()
    chain = [window.genre_filter, window.status_filter, window.year_from, window.year_to,
             window.sort_field, window.sort_direction, window.reset_button, window.add_button,
             window.import_button, window.export_all_button, window.export_selection_button,
             window.backup_button, window.restore_button, window.table, window.search]
    for target in chain:
        QTest.keyClick(qapp.focusWidget(), Qt.Key_Tab)
        assert target.hasFocus()
    for target in reversed([window.search] + chain[:-1]):
        QTest.keyClick(qapp.focusWidget(), Qt.Key_Tab, Qt.ShiftModifier)
        assert target.hasFocus()
    assert [field.accessibleName() for field in [window.search, window.genre_filter,
            window.status_filter, window.year_from, window.year_to, window.sort_field,
            window.sort_direction]] == ["Поиск", "Жанр", "Статус", "Год от", "Год до", "Сортировка", "Порядок"]
    assert window.add_button.text() == "Добавить книгу"
    assert window.edit_button.text() == "Редактировать"
    assert window.delete_button.text() == "Удалить"
    assert window.import_button.text() == "Импорт CSV"


def test_initial_columns_show_sample_values_without_truncation(store, opened, qapp):
    seed_books(store)
    window = open_window(store, opened)
    qapp.processEvents()
    option = QStyleOptionViewItem()
    option.initFrom(window.table)
    option.font = window.table.font()
    for row in range(window.model.rowCount()):
        for column in range(7):
            index = window.model.index(row, column)
            required = window.table.itemDelegateForIndex(index).sizeHint(option, index).width()
            assert window.table.columnWidth(column) >= required
    assert sum(window.table.columnWidth(column) for column in range(7)) <= window.table.viewport().width()
