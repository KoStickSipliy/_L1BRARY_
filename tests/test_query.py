"""Правила отбора и сортировки без QApplication и QWidget."""

from dataclasses import replace
from datetime import datetime, timezone
from datetime import date
from uuid import UUID

import pytest
from PySide6.QtCore import QLocale

from mylibrary.catalog import Book
from mylibrary import query


def book(number=1, **values):
    data = dict(title="Книга", author="Автор", id=str(UUID(int=number)),
                added_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    data.update(values)
    return Book(**data)


@pytest.mark.parametrize("search,expected", [
    ("МАСТЕР", {1}), ("булгаков", {1}), ("струГАЦКИЙ", {2}),
    ("елка", set()), ("е\u0308лка", {3}), ("STRASSE", {3}),
    ("\u00a0 МАСТЕР \u3000", {1}), ("", {1, 2, 3}),
    ("\u2009\t", {1, 2, 3}), ("\x1cМАСТЕР", set()),
])
def test_search_title_author_unicode_and_empty(search, expected):
    books = [book(1, title="Мастер и Маргарита", author="Михаил Булгаков"),
             book(2, title="Понедельник", author="Аркадий Стругацкий; Борис Стругацкий"),
             book(3, title="Ёлка", author="Straße")]
    state = query.ViewState()
    assert state.set_filters(search=search) is None
    assert {UUID(item.id).int for item in state.select(books)} == expected


@pytest.mark.parametrize("lower,upper,expected", [
    ("", "", {1, 2, 3, 4}), ("1900", "2000", {1, 2}),
    ("1900", "1900", {1}), ("", "1900", {1}),
    ("2000", "", {2, 3}), ("\u00a00001900 ", " 02000\u3000", {1, 2}),
    ("2001", "2002", set()),
])
def test_inclusive_year_limits_and_unknown_year(lower, upper, expected):
    books = [book(1, year=1900), book(2, year=2000),
             book(3, year=2026), book(4)]
    state = query.ViewState()
    assert state.set_filters(year_from=lower, year_to=upper) is None
    assert {UUID(item.id).int for item in state.select(books)} == expected


def test_all_filters_apply_together():
    state = query.ViewState()
    books = [book(1, title="Мастер", genre="Роман", year=1967, status="read"),
             book(2, title="Мастер", genre="Роман", year=1966, status="read"),
             book(3, title="Другое", genre="Роман", year=1967, status="read"),
             book(4, title="Мастер", genre="Фантастика", year=1967, status="read"),
             book(5, title="Мастер", genre="Роман", year=1967, status="reading")]
    assert state.set_filters(search="мастер", genre="РОМАН", status="read",
                             year_from="1967", year_to="1967") is None
    assert state.select(books) == [books[0]]
    assert len(books) == 5


@pytest.mark.parametrize("filters,expected", [
    ({"genre": "РОМАН"}, {1, 2}), ({"status": "read"}, {1, 3}),
    ({"search": "книга", "genre": "роман", "status": "read"}, {1}),
    ({"genre": "Все"}, {3}), ({"genre": "Всё"}, {4}),
    ({"genre": "STRASSE"}, {5}), ({"status": "reading"}, {2}),
    ({"status": "unread"}, {4, 5}), ({"genre": "неизвестный"}, set()),
    ({"search": "книга", "genre": "роман", "status": "unread"}, set()),
    ({}, {1, 2, 3, 4, 5}),
])
def test_genre_status_and_combined_conditions(filters, expected):
    books = [book(1, genre="Роман", status="read"),
             book(2, genre="РОМАН", status="reading"),
             book(3, genre="Все", status="read"),
             book(4, genre="Всё"), book(5, genre="Straße")]
    state = query.ViewState()
    assert state.set_filters(**filters) is None
    assert {UUID(item.id).int for item in state.select(books)} == expected


@pytest.mark.parametrize("field", ["year_from", "year_to"])
@pytest.mark.parametrize("invalid", ["0", "2027", "+1", "-1", "1.5", "1 0", "٢٠٢٠", "１２", "\x1c2000", "9" * 5000])
def test_invalid_year_keeps_all_last_valid_conditions(field, invalid, fixed_today):
    state = query.ViewState(today=fixed_today)
    state.set_filters(search="Книга", genre="Роман", status="read", year_from="1900", year_to="2000")
    previous = state.conditions
    error = state.set_filters(search="другое", genre="новый", status="reading", **{field: invalid})
    assert error == f"Год {'от' if field == 'year_from' else 'до'}: допустимо целое число от 1 до 2026"
    assert state.error == error
    assert state.conditions == previous
    # Последние условия заново применяются к актуальным данным, не к снимку строк.
    changed = [book(2, genre="Роман", status="read", year=1950),
               book(3, title="Другое", genre="Роман", status="read", year=1950)]
    assert state.select(changed) == [changed[0]]
    assert state.set_filters(year_from="2026") is None
    assert state.error is None


def test_inverted_range_keeps_previous_then_recovers(fixed_today):
    state = query.ViewState(today=fixed_today)
    assert state.set_filters(year_from="1900", year_to="2000") is None
    previous = state.conditions
    assert state.set_filters(year_from="2001", year_to="2000") == "Год от не должен быть больше года до"
    assert state.conditions == previous
    assert state.set_filters(year_from="2000", year_to="2001") is None
    assert state.error is None


def test_year_validation_uses_current_date_each_time():
    current = [date(2026, 12, 31)]
    state = query.ViewState(today=lambda: current[0])
    assert state.set_filters(year_to="2027") is not None
    current[0] = date(2027, 1, 1)
    assert state.set_filters(year_to="2027") is None
    assert state.conditions.year_to == 2027


def test_long_leading_zero_year_is_accepted(fixed_today):
    state = query.ViewState(today=fixed_today)
    assert state.set_filters(year_from="0" * 5000 + "1", year_to="2026") is None
    assert state.conditions.year_from == 1


def test_genres_use_whole_catalog_and_numeric_minimum_uuid():
    books = [book(1, id="B0000000-0000-0000-0000-000000000000", genre="Роман"),
             book(2, id="a0000000-0000-0000-0000-000000000000", genre="РОМАН"),
             book(3, genre="Все"), book(4, genre="Всё"), book(5),
             book(6, genre="Straße"), book(7, genre="STRASSE")]
    before = books.copy()
    assert query.genres(books) == ["Straße", "Все", "Всё", "РОМАН"]
    assert books == before
    assert query.genres([]) == []
    state = query.ViewState()
    state.set_filters(search="нет совпадений")
    assert state.select(books) == []
    assert len(query.genres(books)) == 4


@pytest.mark.parametrize("field", ["title", "author"])
@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("left,right", [("е", "ё"), ("ё", "ж"),
                                          ("книга 10", "книга 2"),
                                          ("A", "А"), ("аб", "а-б")])
def test_text_sort_follows_russian_controls_and_both_directions(field, descending, left, right):
    previous_locale = QLocale()
    QLocale.setDefault(QLocale("en_US"))
    try:
        first, second = book(1, **{field: left}), book(2, **{field: right})
        books = [second, first]
        before = books.copy()
        state = query.ViewState()
        state.sort_field = field
        state.descending = descending
        assert state.select(books) == ([second, first] if descending else [first, second])
        assert books == before
    finally:
        QLocale.setDefault(previous_locale)


def test_default_sort_is_title_ascending():
    books = [book(1, title="Я"), book(2, title="А")]
    state = query.ViewState()
    assert state.sort_field == "title"
    assert state.descending is False
    assert state.select(books) == [books[1], books[0]]


@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("field,lower,upper", [
    ("year", 2, 10), ("rating", 2, 5),
    ("added_at", datetime(2026, 1, 1, 0, 0, 1, tzinfo=timezone.utc),
                 datetime(2026, 1, 1, 0, 0, 2, tzinfo=timezone.utc)),
])
def test_numeric_and_time_sort_by_value(field, lower, upper, descending):
    first, second = book(1, **{field: lower}), book(2, **{field: upper})
    state = query.ViewState()
    state.sort_field = field
    state.descending = descending
    assert state.select([second, first]) == ([second, first] if descending else [first, second])


@pytest.mark.parametrize("field", ["year", "rating"])
@pytest.mark.parametrize("descending", [False, True])
def test_null_numeric_values_always_last(field, descending):
    missing = book(3)
    first, second = book(1, **{field: 1}), book(2, **{field: 5})
    books = [missing, second, first]
    before = books.copy()
    state = query.ViewState()
    state.sort_field = field
    state.descending = descending
    expected = [second, first, missing] if descending else [first, second, missing]
    assert state.select(books) == expected
    assert books == before


@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("field,left,right", [
    ("title", "а", "А"), ("author", "Е", "е"), ("title", "Ё", "ё"),
    ("year", 2000, 2000), ("rating", 3, 3), ("year", None, None),
    ("rating", None, None),
    ("added_at", datetime(2026, 1, 1, tzinfo=timezone.utc),
                 datetime(2026, 1, 1, tzinfo=timezone.utc)),
])
def test_equal_values_always_use_numeric_uuid_ascending(field, left, right, descending):
    first = book(1, id="a0000000-0000-0000-0000-000000000000", **{field: left})
    second = book(2, id="B0000000-0000-0000-0000-000000000000", **{field: right})
    state = query.ViewState()
    state.sort_field = field
    state.descending = descending
    assert state.select([second, first]) == [first, second]


def test_reset_clears_all_conditions_and_error_preserves_sort(fixed_today):
    state = query.ViewState(today=fixed_today)
    state.sort_field = "rating"
    state.descending = True
    state.set_filters(search="книга", genre="Роман", status="read", year_from="1900", year_to="2000")
    assert state.set_filters(year_from="2001", year_to="2000") is not None
    state.reset()
    assert state.conditions == query.Conditions()
    assert state.error is None
    assert state.sort_field == "rating"
    assert state.descending is True
    books = [book(1, title="Другое", rating=1), book(2, rating=5)]
    assert state.select(books) == [books[1], books[0]]
