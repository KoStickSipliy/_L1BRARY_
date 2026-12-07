"""Общие правила данных книги; не зависят от окон и SQLite."""

from dataclasses import dataclass
from collections.abc import Callable, Mapping
from datetime import date
import unicodedata


@dataclass(frozen=True)
class BookData:
    title: str
    author: str
    year: int | None = None
    genre: str | None = None
    status: str = "unread"
    rating: int | None = None
    note: str | None = None


class ValidationError(ValueError):
    """По одной понятной причине для каждого ошибочного поля."""

    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("; ".join(errors.values()))


LABELS = {"title": "Название", "author": "Автор", "year": "Год издания",
          "genre": "Жанр", "status": "Статус", "rating": "Оценка", "note": "Заметка"}
WHITE_SPACE = ("\u0009\u000a\u000b\u000c\u000d\u0020\u0085\u00a0\u1680"
               "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
               "\u2028\u2029\u202f\u205f\u3000")


def _field_error(field, reason):
    return ValidationError({field: f"{LABELS[field]}: {reason}"})


def normalize_text(value: str, field: str) -> str:
    """Общая нормализация строкового ввода до проверки длины и обязательности."""
    if not isinstance(value, str):
        raise _field_error(field, "ожидается строка")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        raise _field_error(field, "некорректный Unicode") from None
    if "\x00" in value:
        raise _field_error(field, "символ U+0000 запрещён")
    if field == "note":
        value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = unicodedata.normalize("NFC", value).strip(WHITE_SPACE)
    if field == "status":
        value = value.casefold() or "unread"
    if field in ("title", "author", "genre") and ("\r" in value or "\n" in value):
        raise _field_error(field, "внутренние переносы строк запрещены")
    if field == "author":
        value = "; ".join(part.strip(WHITE_SPACE) for part in value.split(";"))
    return value


def _parse_integer(value, field, maximum):
    if not value:
        return None
    if not value.isascii() or not value.isdecimal():
        raise _field_error(field, "допустимы только ASCII-цифры 0–9")
    digits = value.lstrip("0") or "0"
    if len(digits) > len(str(maximum)):
        raise _field_error(field, f"допустимо целое число от 1 до {maximum}")
    number = int(digits)
    if not 1 <= number <= maximum:
        raise _field_error(field, f"допустимо целое число от 1 до {maximum}")
    return number


def validate_book(raw: Mapping[str, str], today: Callable[[], date] = date.today) -> BookData:
    """Проверить семь строковых полей формы/CSV и вернуть значения для хранения."""
    errors = {}
    values = {}
    for field in LABELS:
        try:
            values[field] = normalize_text(raw.get(field, "unread" if field == "status" else ""), field)
        except ValidationError as error:
            errors.update(error.errors)
    for field, label in [("title", "Название"), ("author", "Автор")]:
        if field not in errors and not values[field]:
            errors[field] = f"{label}: обязательное поле"
    if "author" not in errors and any(not part.strip(WHITE_SPACE) for part in values["author"].split(";")):
        errors["author"] = "Автор: пустые элементы списка запрещены"
    for field, maximum in [("title", 200), ("author", 200), ("genre", 100), ("note", 2000)]:
        if field not in errors and len(values[field]) > maximum:
            errors[field] = f"{LABELS[field]}: {len(values[field])} кодовых точек при максимуме {maximum}"
    if "status" not in errors and values["status"] not in ("unread", "reading", "read"):
        errors["status"] = "Статус: допустимы unread, reading, read"
    for field, maximum in [("year", today().year), ("rating", 5)]:
        if field not in errors:
            try:
                values[field] = _parse_integer(values[field], field, maximum)
            except ValidationError as error:
                errors.update(error.errors)
    if errors:
        raise ValidationError(errors)
    return BookData(title=values["title"], author=values["author"], status=values["status"],
                    year=values["year"], rating=values["rating"],
                    genre=values["genre"] or None, note=values["note"] or None)


def _comparison_value(raw, field, year):
    value = raw.get(field, "")
    try:
        normalized = normalize_text(value, field)
        if field in ("year", "rating"):
            return _parse_integer(normalized, field, year if field == "year" else 5)
        return normalized
    except ValidationError:
        # Неверный ввод нельзя молча заменить исходным значением.
        return ("invalid", value)


def has_changes(current: Mapping[str, str], initial: Mapping[str, str],
                today: Callable[[], date] = date.today) -> bool:
    """Сравнить ввод с исходным вводом; автоматические поля игнорируются."""
    year = today().year
    return any(_comparison_value(current, field, year) != _comparison_value(initial, field, year)
               for field in LABELS)
