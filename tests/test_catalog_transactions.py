"""Фиксация, rollback и конфликты на настоящем SQLite."""

from dataclasses import replace
from datetime import timedelta
from contextlib import closing
import sqlite3

import pytest

from mylibrary import catalog
from mylibrary.validation import ValidationError


RAW = {"title": "Книга", "author": "Автор"}


@pytest.mark.parametrize("operation", ["add", "update", "delete"])
def test_changes_use_explicit_transaction_and_commit(tmp_path, operation):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    statements = []
    store._connection.set_trace_callback(statements.append)
    if operation == "add":
        store.add(RAW)
    elif operation == "update":
        store.update(original, {**RAW, "title": "Новое"})
    else:
        store.delete(original.id)
    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"
    with closing(sqlite3.connect(store.path)) as connection:
        rows = connection.execute("SELECT title FROM books").fetchall()
    assert rows == ({"add": [("Книга",), ("Книга",)], "update": [("Новое",)], "delete": []}[operation])
    store.close()


@pytest.mark.parametrize("operation", ["add", "update", "delete"])
def test_real_commit_lock_rolls_back_and_allows_retry(tmp_path, operation):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    store._connection.execute("PRAGMA busy_timeout=0")
    reader = sqlite3.connect(store.path, isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM books").fetchall()
    def change():
        if operation == "add":
            return store.add(RAW)
        if operation == "update":
            return store.update(original, {**RAW, "title": "Новое"})
        return store.delete(original.id)
    with pytest.raises(catalog.CatalogError, match="locked") as raised:
        change()
    assert str(store.path) in str(raised.value)
    assert not store._connection.in_transaction
    reader.execute("ROLLBACK")
    reader.close()
    assert store.all_books() == [original]
    change()
    store.close()


def test_begin_lock_is_reported_without_rollback_of_other_connection(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    store._connection.execute("PRAGMA busy_timeout=0")
    writer = sqlite3.connect(store.path, isolation_level=None)
    writer.execute("BEGIN IMMEDIATE")
    with pytest.raises(catalog.CatalogError, match="locked"):
        store.add(RAW)
    assert writer.in_transaction
    writer.execute("ROLLBACK")
    writer.close()
    assert store.all_books() == []
    store.close()


@pytest.mark.parametrize("method,args", [("all_books", ()), ("get", ("missing",))])
def test_read_failure_includes_path(tmp_path, method, args):
    store = catalog.Catalog(tmp_path / "db")
    store.close()
    with pytest.raises(catalog.CatalogError) as raised:
        getattr(store, method)(*args)
    assert str(store.path) in str(raised.value)


@pytest.mark.parametrize("field,value", [
    ("title", "Чужое"), ("author", "Другой"), ("year", 2000), ("genre", "Роман"),
    ("status", "reading"), ("rating", 4), ("note", "Правка"),
    ("added_at", "2001-01-01T00:00:01Z"), ("id", "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
    ("delete", None),
])
@pytest.mark.parametrize("noop", [False, True])
def test_every_external_change_blocks_overwrite_even_noop(tmp_path, field, value, noop):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    with closing(sqlite3.connect(store.path)) as other, other:
        if field == "delete":
            other.execute("DELETE FROM books")
        else:
            other.execute(f"UPDATE books SET {field}=?", (value,))
    current = store.all_books()
    with pytest.raises(catalog.ConflictError) as raised:
        store.update(original, RAW if noop else {**RAW, "title": "Моя правка"})
    assert str(raised.value) == (
        "Книга была изменена или удалена после открытия формы. Сохранение невозможно. "
        "Закройте форму и откройте книгу заново")
    assert store.all_books() == current
    assert not store._connection.in_transaction
    store.close()


def test_conflict_check_has_write_lock_before_read(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    other = sqlite3.connect(store.path, timeout=0, isolation_level=None)
    attempts = []
    def concurrent_write(statement):
        if statement.startswith("SELECT"):
            try:
                other.execute("UPDATE books SET title='Потерянная правка'")
            except sqlite3.OperationalError as error:
                attempts.append(str(error))
    store._connection.set_trace_callback(concurrent_write)
    assert store.update(original, RAW) == original
    assert attempts == ["database is locked"]
    store._connection.set_trace_callback(None)
    other.close()
    store.close()


def test_add_many_is_atomic_with_independent_metadata_and_optional_nulls(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    originals = store.add_many([RAW, {**RAW, "title": "Вторая"}])
    assert len({book.id for book in originals}) == 2
    assert sorted(store.all_books(), key=lambda book: book.title) == sorted(originals, key=lambda book: book.title)
    with pytest.raises(ValidationError):
        store.add_many([RAW, {**RAW, "author": ""}])
    assert len(store.all_books()) == 2
    assert store.add_many([]) == []
    store.close()


@pytest.mark.parametrize("operation", ["add_many", "replace_all"])
def test_mid_batch_write_error_rolls_back_whole_operation(tmp_path, operation):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    store._connection.execute("""CREATE TRIGGER reject_bad BEFORE INSERT ON books
        WHEN new.title='Ошибка' BEGIN SELECT RAISE(ABORT, 'write denied'); END""")
    raw = [RAW, {**RAW, "title": "Ошибка"}]
    books = [replace(original, id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
             replace(original, id="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", title="Ошибка")]
    with pytest.raises(catalog.CatalogError, match="write denied"):
        getattr(store, operation)(raw if operation == "add_many" else books)
    assert store.all_books() == [original]
    assert not store._connection.in_transaction
    store.close()


def test_replace_all_preserves_ids_dates_and_all_values_or_clears(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    book = replace(original, title="Замена", id="ABCDEFAB-1234-4234-8234-123456789ABC",
                   added_at=original.added_at - timedelta(seconds=13))
    store.replace_all([book])
    assert store.all_books() == [book]
    store.close()
    reopened = catalog.Catalog(tmp_path / "db")
    assert reopened.all_books() == [book]
    reopened.replace_all([])
    assert reopened.all_books() == []
    reopened.close()


@pytest.mark.parametrize("operation", ["add_many", "replace_all"])
def test_batch_commit_failure_keeps_old_catalog(tmp_path, operation):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    store._connection.execute("PRAGMA busy_timeout=0")
    reader = sqlite3.connect(store.path, isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM books").fetchall()
    with pytest.raises(catalog.CatalogError, match="locked"):
        if operation == "add_many":
            store.add_many([RAW, RAW])
        else:
            store.replace_all([])
    reader.execute("ROLLBACK")
    reader.close()
    assert store.all_books() == [original]
    store.close()


def test_replace_all_rejects_duplicate_uuid_value_including_case(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    book = replace(original, id="ABCDEFAB-1234-4234-8234-123456789ABC")
    with pytest.raises(ValueError, match="UUID"):
        store.replace_all([book, replace(book, id=book.id.lower())])
    assert store.all_books() == [original]
    store.close()


def test_new_uuid_collision_with_restored_case_variant_is_rejected(tmp_path, monkeypatch):
    store = catalog.Catalog(tmp_path / "db")
    book = store.add(RAW)
    restored = replace(book, id="ABCDEFAB-1234-4234-8234-123456789ABC")
    store.replace_all([restored])
    monkeypatch.setattr(catalog, "new_metadata", lambda: (restored.id.lower(), restored.added_at))
    with pytest.raises(catalog.CatalogError, match="UNIQUE"):
        store.add(RAW)
    assert store.all_books() == [restored]
    store.close()


@pytest.mark.parametrize("operation", ["update", "delete"])
def test_statement_error_rolls_back_and_retry_works(tmp_path, operation):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    store._connection.execute(f"""CREATE TRIGGER deny_write BEFORE {operation.upper()} ON books
        BEGIN SELECT RAISE(ABORT, 'write denied'); END""")
    def change():
        if operation == "update":
            return store.update(original, {**RAW, "title": "Правка"})
        return store.delete(original.id)
    with pytest.raises(catalog.CatalogError, match="write denied"):
        change()
    assert store.all_books() == [original]
    assert not store._connection.in_transaction
    store._connection.execute("DROP TRIGGER deny_write")
    change()
    store.close()


def test_closing_unfinished_transaction_restores_committed_values(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    store._connection.execute("BEGIN IMMEDIATE")
    store._connection.execute("DELETE FROM books")
    store.close()
    reopened = catalog.Catalog(tmp_path / "db")
    assert reopened.all_books() == [original]
    reopened.close()


def test_replace_all_invalid_uuid_keeps_committed_catalog(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add(RAW)
    with pytest.raises(ValueError, match="UUID"):
        store.replace_all([replace(original, id="invalid")])
    assert store.all_books() == [original]
    store.close()
