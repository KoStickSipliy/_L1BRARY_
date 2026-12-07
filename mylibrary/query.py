"""Поиск и представление каталога; не создают окна."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from functools import cmp_to_key
import unicodedata
from uuid import UUID

from PySide6.QtCore import QCollator, QLocale, Qt

from .validation import WHITE_SPACE
from .qt_text import qt_text


def _fold(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip(WHITE_SPACE).casefold()


def _collator():
    collator = QCollator(QLocale("ru_RU"))
    collator.setCaseSensitivity(Qt.CaseInsensitive)
    collator.setNumericMode(False)
    collator.setIgnorePunctuation(False)
    return collator


def genres(books) -> list[str]:
    """Жанры всего каталога; подпись из минимального 128-битного UUID."""
    variants = {}
    for book in sorted(books, key=lambda item: UUID(item.id).int):
        if book.genre:
            variants.setdefault(_fold(book.genre), book.genre)
    collator = _collator()
    return sorted(variants.values(), key=cmp_to_key(lambda a, b: collator.compare(qt_text(a), qt_text(b))))


@dataclass(frozen=True)
class Conditions:
    query: str = ""
    genre: str = ""
    status: str = ""
    year_from: int | None = None
    year_to: int | None = None


class ViewState:
    def __init__(self, today=date.today):
        self.conditions = Conditions()
        self.error = None
        self._today = today
        self.sort_field = "title"
        self.descending = False

    def set_filters(self, search="", genre="", status="", year_from="", year_to=""):
        maximum = self._today().year
        try:
            lower = _year_limit(year_from, "Год от", maximum)
            upper = _year_limit(year_to, "Год до", maximum)
            if lower is not None and upper is not None and lower > upper:
                raise ValueError("Год от не должен быть больше года до")
        except ValueError as error:
            self.error = str(error)
            return self.error
        self.conditions = Conditions(query=_fold(search), genre=_fold(genre), status=status,
                                     year_from=lower, year_to=upper)
        self.error = None

    def reset(self):
        self.conditions = Conditions()
        self.error = None

    def select(self, books):
        conditions = self.conditions
        text = conditions.query
        selected = [book for book in books
                if (text in _fold(book.title) or text in _fold(book.author))
                and (not conditions.genre or _fold(book.genre or "") == conditions.genre)
                and (not conditions.status or book.status == conditions.status)
                and (conditions.year_from is None or
                     book.year is not None and book.year >= conditions.year_from)
                and (conditions.year_to is None or
                     book.year is not None and book.year <= conditions.year_to)]
        # Стабильная основная сортировка сохраняет UUID↑ и при reverse=True.
        selected.sort(key=lambda item: UUID(item.id).int)
        if self.sort_field in ("title", "author"):
            collator = _collator()
            compare = lambda left, right: collator.compare(qt_text(getattr(left, self.sort_field)),
                                                          qt_text(getattr(right, self.sort_field)))
            return sorted(selected, key=cmp_to_key(compare), reverse=self.descending)
        present = [item for item in selected if getattr(item, self.sort_field) is not None]
        missing = [item for item in selected if getattr(item, self.sort_field) is None]
        return sorted(present, key=lambda item: getattr(item, self.sort_field), reverse=self.descending) + missing


def _year_limit(raw: str, label: str, maximum: int) -> int | None:
    value = raw.strip(WHITE_SPACE)
    if not value:
        return None
    digits = value.lstrip("0") or "0"
    if (not value.isascii() or not value.isdecimal() or
            len(digits) > len(str(maximum)) or not 1 <= int(digits) <= maximum):
        raise ValueError(f"{label}: допустимо целое число от 1 до {maximum}")
    return int(digits)


@dataclass(frozen=True)
class Statistics:
    total: int
    unread: int
    reading: int
    read: int
    average: Decimal | None

    @property
    def average_text(self) -> str:
        return "Нет оценок" if self.average is None else f"{self.average:.1f}".replace(".", ",")


def statistics(books) -> Statistics:
    """Получает весь актуальный каталог, а не результат ViewState.select."""
    ratings = [book.rating for book in books if book.rating is not None]
    average = None
    if ratings:
        average = (Decimal(sum(ratings)) / Decimal(len(ratings))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return Statistics(total=len(books), unread=sum(book.status == "unread" for book in books),
                      reading=sum(book.status == "reading" for book in books),
                      read=sum(book.status == "read" for book in books), average=average)
