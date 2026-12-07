"""Побайтовые и интеграционные проверки экспорта каталога."""

from datetime import datetime, timezone

import pytest

from mylibrary.catalog import Book
from mylibrary.query import ViewState


def book(**changes):
    values = dict(title="Книга", author="Автор", year=None, genre=None,
                  status="unread", rating=None, note=None,
                  id="00000000-0000-4000-8000-000000000001",
                  added_at=datetime(2020, 1, 1, tzinfo=timezone.utc))
    values.update(changes)
    return Book(**values)


def test_empty_export_has_bom_exact_header_and_crlf(tmp_path):
    from mylibrary.csv_export import export_csv

    path = tmp_path / "пустой.csv"
    assert export_csv(path, [], ViewState()) == 0
    assert path.read_bytes() == b"\xef\xbb\xbftitle;author;year;genre;status;rating;note\r\n"


@pytest.mark.parametrize("status", ["unread", "reading", "read"])
def test_exact_record_bytes_and_escaping(tmp_path, status):
    from mylibrary.csv_export import export_csv

    path = tmp_path / "книги.csv"
    item = book(title='Книга; "одна"', author="Иванов; Петров", year=2001,
                status=status, rating=5, note='Первая\n"Вторая"; часть')
    assert export_csv(path, [item], ViewState()) == 1
    expected = ('\ufefftitle;author;year;genre;status;rating;note\r\n'
                '"Книга; ""одна""";"Иванов; Петров";2001;;' + status +
                ';5;"Первая\n""Вторая""; часть"\r\n')
    assert path.read_bytes() == expected.encode("utf-8")


def test_missing_values_are_empty_fields_without_metadata(tmp_path):
    from mylibrary.csv_export import export_csv

    path = tmp_path / "empty_fields.csv"
    assert export_csv(path, [book()], ViewState()) == 1
    assert path.read_bytes() == (
        '\ufefftitle;author;year;genre;status;rating;note\r\n'
        'Книга;Автор;;;unread;;\r\n').encode("utf-8")


@pytest.mark.parametrize("selection, expected", [(False, ["Я", "Б", "А"]),
                                                (True, ["Б", "А"])])
def test_scope_current_sorting_and_last_valid_filters(tmp_path, selection, expected):
    from mylibrary.csv_export import export_csv
    from mylibrary.csv_import import check_csv

    books = [book(title="А", year=2000),
             book(title="Я", year=1990, id="00000000-0000-4000-8000-000000000002"),
             book(title="Б", year=2001, id="00000000-0000-4000-8000-000000000003")]
    view = ViewState()
    view.sort_field, view.descending = "title", True
    assert view.set_filters(year_from="2000", year_to="2001") is None
    valid_conditions = view.conditions
    assert view.set_filters(year_from="2001", year_to="2000") is not None
    path = tmp_path / "scope.csv"
    assert export_csv(path, iter(books), view, selection=selection) == len(expected)
    result = check_csv(path)
    assert result.ok, result.report
    assert [item.title for item in result.books] == expected
    assert view.conditions is valid_conditions
    assert view.error is not None
    assert (view.sort_field, view.descending) == ("title", True)


def test_empty_selection_exports_header_only(tmp_path):
    from mylibrary.csv_export import export_csv

    view = ViewState()
    view.set_filters(search="Нет совпадений")
    path = tmp_path / "selection.csv"
    assert export_csv(path, [book()], view, selection=True) == 0
    assert path.read_bytes() == b"\xef\xbb\xbftitle;author;year;genre;status;rating;note\r\n"


def test_write_error_contains_path_and_reason(tmp_path):
    from mylibrary.csv_export import ExportError, export_csv

    path = tmp_path / "missing" / "books.csv"
    with pytest.raises(ExportError) as caught:
        export_csv(path, [book()], ViewState())
    assert caught.value.path == path
    assert caught.value.reason
    assert str(path) in str(caught.value)
    assert "CSV" in str(caught.value)


def test_write_error_after_open_is_wrapped(tmp_path, monkeypatch):
    from mylibrary.csv_export import ExportError, export_csv
    import mylibrary.csv_export as module

    def fail(*args, **kwargs):
        raise OSError("Тестовый отказ записи")

    monkeypatch.setattr(module.csv, "writer", fail)
    path = tmp_path / "books.csv"
    with pytest.raises(ExportError, match="Тестовый отказ записи"):
        export_csv(path, [book()], ViewState())


def test_export_import_preserves_fields_and_generates_new_metadata(tmp_path, monkeypatch):
    """Дополнительная интеграционная проверка после реализации экспорта, не TDD."""
    from dataclasses import asdict
    from mylibrary.catalog import Catalog
    from mylibrary.csv_export import export_csv
    from mylibrary.csv_import import check_csv
    import mylibrary.catalog as catalog_module

    original = book(title='Книга; "Одна"', author="Иванов; Петров", year=2020,
                    genre="Роман", status="read", rating=4, note="Строка\nДругая")
    new_id = "12345678-1234-4234-8234-123456789abc"
    new_time = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(catalog_module, "new_metadata", lambda: (new_id, new_time))
    path = tmp_path / "roundtrip.csv"
    export_csv(path, [original], ViewState())
    checked = check_csv(path)
    assert checked.ok, checked.report
    catalog = Catalog(tmp_path / "destination.sqlite3")
    try:
        imported, = catalog.add_checked(checked.books)
        expected = asdict(original)
        expected.update(id=new_id, added_at=new_time)
        assert asdict(imported) == expected
        assert imported.id != original.id
        assert imported.added_at != original.added_at
        assert catalog.get(new_id) == imported
    finally:
        catalog.close()
