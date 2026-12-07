"""SQLite-каталог: реальные временные файлы, без окон."""

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path
import sqlite3

import pytest

from mylibrary import catalog
from mylibrary.validation import ValidationError


RAW = {"title": "  И\u0306ога  ", "author": " А;Б ", "year": "0001",
       "genre": " Роман ", "status": "READ", "rating": "05", "note": " а\r\nб "}


def test_first_start_creates_empty_database(isolated_appdata):
    store = catalog.Catalog()
    assert store.path == isolated_appdata / "PersonalLibrary" / "library.sqlite3"
    assert store.path.is_file()
    assert store.all_books() == []
    with closing(sqlite3.connect(store.path)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert store._connection.execute("PRAGMA synchronous").fetchone()[0] == 2
    store.close()


@pytest.mark.parametrize("kind", ["corrupt", "directory", "parent_file", "permission"])
def test_open_error_has_path_reason_and_preserves_file(tmp_path, monkeypatch, kind):
    path = tmp_path / "nested" / "db.sqlite3"
    if kind == "corrupt":
        path.parent.mkdir()
        path.write_bytes(b"This is not SQLite\x00")
    elif kind == "directory":
        path.mkdir(parents=True)
    elif kind == "parent_file":
        path.parent.write_bytes(b"keep parent")
    else:
        def denied(*args, **kwargs):
            raise PermissionError("access denied by test")
        monkeypatch.setattr(Path, "mkdir", denied)
    with pytest.raises(catalog.CatalogError) as raised:
        catalog.Catalog(path)
    assert str(path) in str(raised.value)
    assert raised.value.path == path
    assert raised.value.reason
    if kind == "corrupt":
        assert path.read_bytes() == b"This is not SQLite\x00"
        path.unlink()  # failed constructor released its connection
    if kind == "parent_file":
        assert path.parent.read_bytes() == b"keep parent"


def test_add_normalizes_preserves_and_reopens(tmp_path, fixed_now, fixed_uuid, monkeypatch):
    monkeypatch.setattr(catalog, "new_metadata", lambda: (str(fixed_uuid()), fixed_now().replace(microsecond=0)))
    path = tmp_path / "каталог" / "library.sqlite3"
    store = catalog.Catalog(path)
    book = store.add(RAW)
    assert (book.title, book.author, book.year, book.genre, book.status, book.rating, book.note) == (
        "Йога", "А; Б", 1, "Роман", "read", 5, "а\nб")
    assert book.id == str(fixed_uuid())
    assert book.added_at == fixed_now().replace(microsecond=0)
    with pytest.raises(FrozenInstanceError):
        book.title = "другое"
    assert store.get(book.id) == book
    assert store.get("missing") is None
    store.close()
    reopened = catalog.Catalog(path)
    assert reopened.all_books() == [book]
    reopened.close()


def test_optional_null_duplicate_books_and_validation(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    first = store.add({"title": "Книга", "author": "Автор"})
    second = store.add({"title": "Книга", "author": "Автор"})
    assert first.id != second.id
    assert first.added_at.tzinfo == timezone.utc and first.added_at.microsecond == 0
    assert (first.year, first.genre, first.rating, first.note) == (None, None, None, None)
    with pytest.raises(ValidationError):
        store.add({"title": "", "author": "Автор"})
    assert len(store.all_books()) == 2
    with closing(sqlite3.connect(store.path)) as connection:
        assert connection.execute("SELECT year, genre, rating, note FROM books LIMIT 1").fetchone() == (None,) * 4
    store.close()


def test_update_all_user_fields_preserves_metadata_and_delete(tmp_path):
    store = catalog.Catalog(tmp_path / "db")
    original = store.add({"title": "Книга", "author": "Автор"})
    raw = dict(RAW)
    assert store.get(original.id) == original  # changing form input writes nothing
    updated = store.update(original, raw)
    assert updated == replace(original, title="Йога", author="А; Б", year=1,
                              genre="Роман", status="read", rating=5, note="а\nб")
    assert store.get(original.id) == updated
    with pytest.raises(ValidationError):
        store.update(updated, {"title": "", "author": ""})
    assert store.get(original.id) == updated
    with closing(sqlite3.connect(store.path)) as connection:
        assert connection.execute("SELECT title FROM books").fetchone()[0] == "Йога"
    store.delete(updated.id)
    assert store.all_books() == []
    store.delete("missing")
    store.close()
