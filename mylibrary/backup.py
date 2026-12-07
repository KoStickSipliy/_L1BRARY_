"""JSON-копия всего каталога: сохранение и строгая проверка без исправлений."""

from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path

from .catalog import Book
from .metadata import format_utc, parse_utc, parse_uuid
from .validation import LABELS, validate_book


BOOK_KEYS = {"id", "title", "author", "year", "genre", "status", "rating", "note", "added_at"}


class BackupError(RuntimeError):
    def __init__(self, path, reason):
        self.path = Path(path)
        self.reason = str(reason)
        super().__init__(f"Резервная копия {self.path}: {self.reason}")


def backup_name(now=None):
    moment = datetime.now() if now is None else now
    return moment.strftime("PersonalLibrary_%Y-%m-%d_%H-%M-%S.plbackup")


def write_backup(path, books):
    items = []
    for book in books:
        item = asdict(book)
        item["added_at"] = format_utc(book.added_at)
        items.append(item)
    try:
        with Path(path).open("w", encoding="utf-8", newline="") as target:
            json.dump({"format_version": 1, "books": items}, target, ensure_ascii=False, indent=2)
    except OSError as error:
        raise BackupError(path, error) from error
    return len(items)


def _exact_keys(value, expected, label):
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"{label}: отсутствующие или неизвестные ключи либо неверный тип объекта")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Повторяющийся ключ JSON: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"Недопустимое значение JSON: {value}")


def read_backup(path):
    try:
        with Path(path).open("r", encoding="utf-8") as source:
            document = json.load(source, object_pairs_hook=_unique_object,
                                 parse_constant=_invalid_constant)
        _exact_keys(document, {"format_version", "books"}, "Корень")
        if type(document["format_version"]) is not int or document["format_version"] != 1:
            raise ValueError("Неподдерживаемая версия резервной копии")
        if not isinstance(document["books"], list):
            raise ValueError("books: ожидается массив книг")
        books = []
        identifiers = set()
        for item in document["books"]:
            _exact_keys(item, BOOK_KEYS, "Книга")
            for field in ("title", "author", "status"):
                if not isinstance(item[field], str):
                    raise ValueError(f"{field}: ожидается строка")
            for field in ("genre", "note"):
                if item[field] is not None and not isinstance(item[field], str):
                    raise ValueError(f"{field}: ожидается строка или null")
            for field in ("year", "rating"):
                if item[field] is not None and type(item[field]) is not int:
                    raise ValueError(f"{field}: ожидается целое число или null")
            raw = {field: "" if item[field] is None else str(item[field]) for field in LABELS}
            validated = validate_book(raw)
            if asdict(validated) != {field: item[field] for field in LABELS}:
                raise ValueError("Значения книги должны быть уже нормализованы; копия не исправляется")
            identifier = parse_uuid(item["id"])
            if identifier in identifiers:
                raise ValueError("Повторяющийся UUID в резервной копии")
            identifiers.add(identifier)
            values = dict(item)
            values["added_at"] = parse_utc(values["added_at"])
            books.append(Book(**values))
        return books
    except json.JSONDecodeError as error:
        raise BackupError(path, f"Неверный JSON: строка {error.lineno}, столбец {error.colno}") from error
    except RecursionError as error:
        raise BackupError(path, "Слишком большая вложенность JSON") from error
    except UnicodeError as error:
        raise BackupError(path, "Некорректная кодировка UTF-8") from error
    except OSError as error:
        raise BackupError(path, error) from error
    except ValueError as error:
        raise BackupError(path, error) from error
