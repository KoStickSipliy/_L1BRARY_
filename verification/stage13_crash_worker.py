"""Только стенд: остановиться у реального COMMIT для внешнего TerminateProcess.

Не заменяет SQLite и не моделирует ошибку записи. trace_callback вызывается
SQLite перед исполнением COMMIT; после него контрольная точка достижима
только после успешного возврата публичной операции каталога.
"""

from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from threading import Event
from uuid import UUID


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mylibrary import catalog


ADDED_AT = datetime(2026, 11, 18, 10, 30, tzinfo=timezone.utc)
BATCH_SIZE = 240
RAW = {
    "title": "Добавленная книга ёжика", "author": "Автор; Другой автор",
    "year": "2001", "genre": "Роман", "status": "reading",
    "rating": "4", "note": "Первая строка\nВторая строка",
}


def initial_books():
    return [catalog.Book(
        id=str(UUID(int=position + 1)), title=f"Исходная книга {position:03d}",
        author="Исходный автор", year=None if position % 2 else 1984,
        genre=None if position % 2 else "Фантастика", status="unread",
        rating=None, note="я" * 2000, added_at=ADDED_AT + timedelta(seconds=position),
    ) for position in range(BATCH_SIZE)]


def batch_raws():
    return [{**RAW, "title": f"Импортированная книга {position:03d}",
             "note": "ё" * 2000} for position in range(BATCH_SIZE)]


def replacement_books():
    return [replace(book, id=str(UUID(int=2000 + position)), title=f"Замена {position:03d}",
                    status="read", rating=5, added_at=ADDED_AT - timedelta(days=2))
            for position, book in enumerate(initial_books())]


def snapshot(books):
    values = []
    for book in sorted(books, key=lambda item: item.id):
        value = asdict(book)
        value["added_at"] = book.added_at.isoformat()
        values.append(value)
    return values


def main():
    database, operation, point, marker = sys.argv[1:]
    store = catalog.Catalog(database)
    # Малый cache заставляет массовые изменения действительно затрагивать файл
    # до COMMIT; это тест восстановления hot rollback journal после kill.
    store._connection.execute("PRAGMA cache_size=10")
    sequence = iter(range(1000, 1000 + BATCH_SIZE))
    catalog.new_metadata = lambda: (str(UUID(int=next(sequence))), ADDED_AT)

    def pause():
        store._connection.set_trace_callback(None)
        payload = {
            "point": point,
            "in_transaction": store._connection.in_transaction,
            "journal_bytes": Path(database + "-journal").stat().st_size
            if Path(database + "-journal").exists() else 0,
            "books": snapshot(store.all_books()),
        }
        temporary = Path(marker + ".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temporary.replace(marker)
        Event().wait()  # Только родитель завершает процесс, без close/rollback.

    def trace(statement):
        if statement == "COMMIT":
            pause()

    if point == "before_commit":
        store._connection.set_trace_callback(trace)
    original = store.all_books()[0]
    if operation == "add":
        store.add(RAW)
    elif operation == "update":
        store.update(original, RAW)
    elif operation == "delete":
        store.delete(original.id)
    elif operation == "add_many":
        store.add_many(batch_raws())
    elif operation == "replace_all":
        store.replace_all(replacement_books())
    else:
        raise ValueError(operation)
    if point == "after_commit":
        pause()


if __name__ == "__main__":
    main()
