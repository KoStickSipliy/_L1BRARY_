"""Каталог книг в SQLite; окна не требуются."""

from pathlib import Path
from dataclasses import dataclass, asdict, replace
from datetime import datetime
from contextlib import contextmanager
import os
import sqlite3

from .metadata import new_metadata, format_utc, parse_utc, parse_uuid
from .validation import BookData, validate_book


@dataclass(frozen=True, kw_only=True)
class Book(BookData):
    id: str
    added_at: datetime


class CatalogError(RuntimeError):
    def __init__(self, path, reason):
        self.path = Path(path)
        self.reason = str(reason)
        super().__init__(f"База данных {self.path}: {self.reason}")


class ConflictError(RuntimeError):
    def __init__(self):
        super().__init__("Книга была изменена или удалена после открытия формы. Сохранение невозможно. "
                         "Закройте форму и откройте книгу заново")


class Catalog:
    """Одно соединение текущего потока; операции возвращают успех после COMMIT."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else Path(os.environ["LOCALAPPDATA"]) / "PersonalLibrary" / "library.sqlite3"
        self._connection = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._connection = sqlite3.connect(self.path, isolation_level=None)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA journal_mode=DELETE")
            self._connection.execute("PRAGMA synchronous=FULL")
            self._connection.execute("""CREATE TABLE IF NOT EXISTS books (
                id TEXT PRIMARY KEY COLLATE NOCASE, title TEXT NOT NULL, author TEXT NOT NULL,
                year INTEGER, genre TEXT, status TEXT NOT NULL, rating INTEGER,
                note TEXT, added_at TEXT NOT NULL)""")
        except (OSError, sqlite3.Error) as error:
            if self._connection is not None:
                self._connection.close()
            raise CatalogError(self.path, error) from error

    def all_books(self):
        with self._errors():
            return [self._book(row) for row in self._connection.execute("SELECT * FROM books ORDER BY id")]

    @staticmethod
    def _book(row):
        values = dict(row)
        values["added_at"] = parse_utc(values["added_at"])
        return Book(**values)

    def get(self, book_id):
        with self._errors():
            row = self._connection.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
            return self._book(row) if row is not None else None

    @contextmanager
    def _errors(self):
        try:
            yield
        except sqlite3.Error as error:
            raise CatalogError(self.path, error) from error

    @contextmanager
    def _transaction(self):
        with self._errors():
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield
                self._connection.execute("COMMIT")
            except BaseException:
                self._connection.rollback()
                raise

    def add(self, raw):
        return self.add_many([raw])[0]

    def add_many(self, raws, *, progress=None, before_commit=None):
        """Проверить набор и добавить целиком; результат только после COMMIT."""
        return self.add_checked((validate_book(raw) for raw in raws), progress=progress,
                                before_commit=before_commit)

    def add_checked(self, data_items, *, progress=None, before_commit=None):
        """Добавить ранее проверенные значения без повторного чтения источника."""
        data_items = list(data_items)
        books = []
        with self._transaction():
            for position, data in enumerate(data_items, 1):
                book_id, added_at = new_metadata()
                book = Book(**asdict(data), id=book_id, added_at=added_at)
                books.append(book)
                self._insert(book)
                if progress is not None:
                    progress(position, len(data_items))
            if before_commit is not None:
                before_commit()
        return books

    def _insert(self, book):
        values = asdict(book)
        values["added_at"] = format_utc(book.added_at)
        self._connection.execute("""INSERT INTO books
            (title,author,year,genre,status,rating,note,id,added_at)
            VALUES (:title,:author,:year,:genre,:status,:rating,:note,:id,:added_at)""", values)

    def replace_all(self, books):
        """Заменить каталог уже проверенными Book одной транзакцией.

        Строгая проверка формата и значений резервной копии — ответственность
        загрузчика копии; здесь дополнительно защищена уникальность UUID.
        """
        books = list(books)
        identifiers = [parse_uuid(book.id) for book in books]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("Повторяющийся UUID в заменяемом каталоге")
        with self._transaction():
            self._connection.execute("DELETE FROM books")
            for book in books:
                self._insert(book)

    def update(self, original, raw):
        data = validate_book(raw)
        updated = replace(original, **asdict(data))
        with self._transaction():
            if self.get(original.id) != original:
                raise ConflictError()
            self._connection.execute("""UPDATE books SET title=:title,author=:author,
                year=:year,genre=:genre,status=:status,rating=:rating,note=:note
                WHERE id=:id""", asdict(updated))
        return updated

    def delete(self, book_id):
        with self._transaction():
            self._connection.execute("DELETE FROM books WHERE id=?", (book_id,))

    def close(self):
        self._connection.close()
