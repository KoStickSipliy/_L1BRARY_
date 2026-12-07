"""Транзакционные контрольные точки импорта."""

import pytest

from mylibrary.catalog import Catalog
from mylibrary.csv_import import check_csv


RAW = {"title": "Книга", "author": "Автор"}


def test_import_progress_and_finalization_before_commit(tmp_path):
    store = Catalog(tmp_path / "catalog.sqlite3")
    events = []
    books = store.add_many([RAW, RAW], progress=lambda done, total: events.append((done, total)),
                           before_commit=lambda: events.append("commit"))
    assert events == [(1, 2), (2, 2), "commit"]
    assert len(books) == len(store.all_books()) == 2
    store.close()


def test_import_uses_checked_values_after_source_changes(tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nКнига;Автор;2020;;read;4;Текст\n", encoding="utf-8")
    checked = check_csv(source)
    assert checked.ok
    source.unlink()
    store = Catalog(tmp_path / "catalog.sqlite3")
    imported = store.add_checked(checked.books)
    assert imported[0].title == "Книга"
    assert imported[0].year == 2020
    assert imported[0].rating == 4
    assert store.all_books() == imported
    store.close()


def test_import_cancellation_rolls_back_all_insertions(tmp_path):
    store = Catalog(tmp_path / "catalog.sqlite3")
    original = store.add(RAW)

    def cancel_after_first(done, total):
        raise InterruptedError("отмена")

    with pytest.raises(InterruptedError):
        store.add_many([RAW, RAW], progress=cancel_after_first)
    assert store.all_books() == [original]
    assert not store._connection.in_transaction
    store.close()
