"""Дополнительный контроль стенда измерений; это не TDD приложения."""

from dataclasses import asdict
from datetime import date

from mylibrary.validation import validate_book
from verification.stage13_performance import fixture_books, scenarios


def test_performance_fixture_is_reproducible_valid_and_covers_required_variety():
    books = fixture_books()
    assert len(books) == len({book.id for book in books}) == 10000
    assert books == fixture_books()
    assert {b.status for b in books} == {"unread", "reading", "read"}
    assert any(b.year is None for b in books) and any(b.rating is None for b in books)
    assert any(b.genre is None for b in books) and any("; " in b.author for b in books)
    assert any("Ё" in b.title for b in books) and any("Е" in b.title for b in books)
    assert len({b.title for b in books}) < len(books)
    assert len({b.added_at for b in books}) < len(books)
    for book in books:
        values = {k: v for k, v in asdict(book).items() if k not in ("id", "added_at")}
        raw = {k: str(v) if v is not None else "" for k, v in values.items()}
        assert asdict(validate_book(raw, today=lambda: date(2026, 11, 24))) == values


def test_performance_scenarios_include_ten_sorts_and_nonempty_combination():
    cases = scenarios()
    assert len(cases) == 25
    assert len({name for name, _, _ in cases}) == len(cases)
    assert len([name for name, _, _ in cases if name.startswith("sort-")]) == 10
    books = fixture_books()
    assert sum(b.author == "Редкий автор" for b in books) == 1
    assert any("книга" in b.title.casefold() and (b.genre or "").casefold() == "роман"
               and b.status == "reading" and b.year is not None and 1900 <= b.year <= 2026
               for b in books)
