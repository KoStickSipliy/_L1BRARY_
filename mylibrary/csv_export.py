"""Экспорт пользовательских полей каталога в CSV."""

import csv
from pathlib import Path

from .query import ViewState


FIELDS = ("title", "author", "year", "genre", "status", "rating", "note")


class ExportError(RuntimeError):
    def __init__(self, path, reason):
        self.path = Path(path)
        self.reason = str(reason)
        super().__init__(f"CSV {self.path}: {self.reason}")


def export_csv(path, books, view_state, *, selection=False):
    order = view_state
    if not selection:
        order = ViewState()
        order.sort_field = view_state.sort_field
        order.descending = view_state.descending
    books = order.select(books)
    try:
        with Path(path).open("w", encoding="utf-8-sig", newline="") as target:
            writer = csv.writer(target, delimiter=";", lineterminator="\r\n")
            writer.writerow(FIELDS)
            writer.writerows([getattr(book, field) for field in FIELDS] for book in books)
    except OSError as error:
        raise ExportError(path, error) from error
    return len(books)
