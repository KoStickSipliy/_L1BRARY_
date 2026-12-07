"""Статистика всего каталога, независимо от условий представления."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from mylibrary.catalog import Book
from mylibrary import query


def book(number=1, **values):
    data = dict(title="Книга", author="Автор", id=str(UUID(int=number)),
                added_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    data.update(values)
    return Book(**data)


def test_statistics_empty_and_each_status():
    empty = query.statistics([])
    assert (empty.total, empty.unread, empty.reading, empty.read) == (0, 0, 0, 0)
    books = [book(1), book(2, status="reading"), book(3, status="read"),
             book(4, status="read"), book(5)]
    stats = query.statistics(books)
    assert (stats.total, stats.unread, stats.reading, stats.read) == (5, 2, 1, 2)


def test_statistics_do_not_change_when_filters_change():
    books = [book(1, status="read"), book(2, status="reading")]
    expected = query.statistics(books)
    state = query.ViewState()
    state.set_filters(search="нет совпадений", status="unread")
    assert state.select(books) == []
    assert query.statistics(books) == expected


@pytest.mark.parametrize("ratings,expected,text", [
    ([], None, "Нет оценок"), ([None, None], None, "Нет оценок"),
    ([1, 1, 1, 2], Decimal("1.3"), "1,3"),
    ([5, None], Decimal("5.0"), "5,0"),
    ([1, 2, 2], Decimal("1.7"), "1,7"),
    ([1, 1, 2], Decimal("1.3"), "1,3"),
    ([1, 1, 1, 1, 2], Decimal("1.2"), "1,2"),
])
def test_average_excludes_null_rounds_half_up_and_formats(ratings, expected, text):
    books = [book(index + 1, rating=rating) for index, rating in enumerate(ratings)]
    result = query.statistics(books)
    assert result.average == expected
    assert result.average_text == text
