"""Таблица этапа 5; Qt offscreen, данные не пишутся в каталог."""

from datetime import datetime, timezone

import pytest
from PySide6.QtCore import QModelIndex, Qt, QTimeZone
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QAbstractItemView

from mylibrary import table
from mylibrary.catalog import Book


def book(number=1, **values):
    fields = dict(title=f"Книга {number}", author="Автор", id=f"{number:08x}-1234-4234-8234-123456789abc",
                  added_at=datetime(2026, 10, 7, 12, 30, 45, tzinfo=timezone.utc))
    fields.update(values)
    return Book(**fields)


def test_model_has_exactly_seven_russian_columns_and_flat_rows(qapp):
    model = table.BookTableModel()
    assert model.books == []
    assert model.rowCount() == 0
    assert model.columnCount() == 7
    assert table.HEADERS == ("Название", "Автор", "Год издания", "Жанр", "Статус", "Оценка", "Дата добавления")
    assert [model.headerData(i, Qt.Horizontal) for i in range(7)] == list(table.HEADERS)
    assert model.headerData(0, Qt.Vertical) == 1
    assert model.headerData(0, Qt.Horizontal, Qt.DecorationRole) is None
    with_books = table.BookTableModel([book()])
    assert with_books.rowCount() == 1
    parent = with_books.index(0, 0)
    assert with_books.rowCount(parent) == 0
    assert with_books.columnCount(parent) == 0


@pytest.mark.parametrize("status,label", [("unread", "Не прочитана"), ("reading", "Читаю"), ("read", "Прочитана")])
def test_model_displays_user_values_russian_status_and_local_date(qapp, monkeypatch, status, label):
    monkeypatch.setattr(QTimeZone, "systemTimeZone", lambda: QTimeZone(3 * 3600))
    record = book(title="Мастер и Маргарита", author="А; Б", year=1967, genre="Роман", status=status, rating=5)
    model = table.BookTableModel([record])
    assert table.STATUS_LABELS[status] == label
    assert [model.data(model.index(0, i)) for i in range(7)] == [
        "Мастер и Маргарита", "А; Б", "1967", "Роман", label, "5", "07.10.2026 15:30"]
    assert model.data(QModelIndex()) is None
    assert model.data(model.index(0, 0), Qt.DecorationRole) is None
    assert not model.flags(model.index(0, 0)) & Qt.ItemIsEditable
    assert model.flags(model.index(0, 0)) & Qt.ItemIsSelectable


def test_model_displays_nulls_as_dash(qapp):
    model = table.BookTableModel([book()])
    assert [model.data(model.index(0, column)) for column in (2, 3, 5)] == ["-", "-", "-"]


def test_other_columns_do_not_convert_date_during_layout(qapp, monkeypatch):
    """НФТ-03: подгонка других колонок не должна повторять дорогую дату."""
    calls = []
    monkeypatch.setattr(table, "display_added_at", lambda moment, zone=None: calls.append(moment) or "Локальная дата")
    record = book()
    model = table.BookTableModel([record])
    assert [model.data(model.index(0, column)) for column in range(6)] == [
        record.title, record.author, "-", "-", "Не прочитана", "-"]
    assert calls == []
    assert model.data(model.index(0, 6)) == "Локальная дата"
    assert calls == [record.added_at]


def test_model_reads_timezone_once_per_refresh_and_preserves_historical_dst(qapp, monkeypatch):
    current = [QTimeZone(b"Europe/Berlin")]
    calls = []

    def system_zone():
        calls.append(True)
        return current[0]

    monkeypatch.setattr(QTimeZone, "systemTimeZone", system_zone)
    records = [
        book(1, added_at=datetime(2010, 7, 1, 12, tzinfo=timezone.utc)),
        book(2, added_at=datetime(2026, 1, 1, 12, tzinfo=timezone.utc)),
        book(3, added_at=datetime(2026, 3, 29, 1, 30, tzinfo=timezone.utc)),
    ]
    model = table.BookTableModel(records)
    for _ in range(2):
        assert [model.data(model.index(row, 6)) for row in range(3)] == [
            "01.07.2010 14:00", "01.01.2026 13:00", "29.03.2026 03:30"]
    assert len(calls) == 1
    current[0] = QTimeZone(3 * 3600)
    model.set_books(records)
    assert [model.data(model.index(row, 6)) for row in range(3)] == [
        "01.07.2010 15:00", "01.01.2026 15:00", "29.03.2026 04:30"]
    assert len(calls) == 2


def test_set_books_resets_model_and_keeps_supplied_order(qapp):
    model = table.BookTableModel([book()])
    reset = QSignalSpy(model.modelReset)
    records = [book(3), book(2)]
    model.set_books(records)
    assert reset.count() == 1
    assert model.books == records
    assert model.books is not records
    records.clear()
    assert model.rowCount() == 2
    assert model.data(model.index(0, 0)) == "Книга 3"
    model.set_books([])
    assert reset.count() == 2
    assert model.rowCount() == 0


def test_view_is_standard_single_row_readonly_table(qapp):
    view = table.BookTableView()
    model = table.BookTableModel([book(), book(2)])
    view.setModel(model)
    assert view.selectionBehavior() == QAbstractItemView.SelectRows
    assert view.selectionMode() == QAbstractItemView.SingleSelection
    assert view.editTriggers() == QAbstractItemView.NoEditTriggers
    assert not view.tabKeyNavigation()
    assert not view.isSortingEnabled()
    assert not view.selectionModel().hasSelection()
    assert not view.currentIndex().isValid()
    view.selectRow(1)
    assert [index.row() for index in view.selectionModel().selectedRows()] == [1]
    model.set_books([book(3)])
    assert not view.selectionModel().hasSelection()
    view.close()


@pytest.mark.parametrize("key", [Qt.Key_Return, Qt.Key_Enter])
def test_enter_requests_open_once_and_other_keys_keep_standard_behavior(qapp, key):
    view = table.BookTableView()
    model = table.BookTableModel([book()])
    view.setModel(model)
    opened = QSignalSpy(view.open_requested)
    view.show()
    view.setFocus()
    qapp.processEvents()
    view.setCurrentIndex(model.index(0, 0))
    view.selectRow(0)
    QTest.keyClick(view, key)
    assert opened.count() == 1
    QTest.keyClick(view, Qt.Key_Right)
    assert view.currentIndex().column() == 1
    assert opened.count() == 1
    view.clearSelection()
    QTest.keyClick(view, key)
    assert opened.count() == 2  # MainWindow decides whether a book is selected
    assert not view.selectionModel().hasSelection()
    view.close()


@pytest.mark.parametrize("key,expected", [(Qt.Key_Up, 2), (Qt.Key_Down, 0)])
@pytest.mark.parametrize("stale_current", [False, True])
def test_arrows_without_selection_choose_last_or_first_even_with_stale_current(qapp, key, expected, stale_current):
    view = table.BookTableView()
    model = table.BookTableModel([book(), book(2), book(3)])
    view.setModel(model)
    view.setCurrentIndex(model.index(1, 0) if stale_current else QModelIndex())
    view.clearSelection()
    assert not view.selectionModel().hasSelection()
    QTest.keyClick(view, key)
    assert [index.row() for index in view.selectionModel().selectedRows()] == [expected]
    assert view.currentIndex().row() == expected
    view.close()


@pytest.mark.parametrize("key", [Qt.Key_Up, Qt.Key_Down])
@pytest.mark.parametrize("with_model", [False, True])
def test_arrows_on_empty_view_leave_selection_empty(qapp, key, with_model):
    view = table.BookTableView()
    if with_model:
        view.setModel(table.BookTableModel(parent=view))
    QTest.keyClick(view, key)
    assert not view.currentIndex().isValid()
    assert view.selectionModel() is None or not view.selectionModel().hasSelection()
    view.close()


@pytest.mark.parametrize("key,expected", [(Qt.Key_Up, 0), (Qt.Key_Down, 2)])
def test_arrows_with_selection_keep_standard_adjacent_row_navigation(qapp, key, expected):
    view = table.BookTableView()
    model = table.BookTableModel([book(), book(2), book(3)])
    view.setModel(model)
    view.setCurrentIndex(model.index(1, 0))
    view.selectRow(1)
    QTest.keyClick(view, key)
    assert [index.row() for index in view.selectionModel().selectedRows()] == [expected]
    view.close()
