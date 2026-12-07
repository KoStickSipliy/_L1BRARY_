"""Строгая проверка резервных копий без изменения исходных данных."""

from dataclasses import asdict
from datetime import datetime, timezone
import json

import pytest

from mylibrary.catalog import Book


def book(**changes):
    data = dict(title="Книга", author="Автор", year=None, genre=None,
                status="unread", rating=None, note=None,
                id="12345678-1234-4234-8234-123456789abc",
                added_at=datetime(2020, 1, 2, 3, 4, 5, tzinfo=timezone.utc))
    data.update(changes)
    return Book(**data)


def document(**changes):
    item = asdict(book())
    item["added_at"] = "2020-01-02T03:04:05Z"
    item.update(changes)
    return {"format_version": 1, "books": [item]}


def source(tmp_path, content):
    path = tmp_path / "PersonalLibrary.plbackup"
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    return path


def test_backup_name_uses_local_second_precision():
    from mylibrary.backup import backup_name

    assert backup_name(datetime(2026, 11, 24, 9, 8, 7, 123456)) == (
        "PersonalLibrary_2026-11-24_09-08-07.plbackup")
    assert backup_name().startswith("PersonalLibrary_")
    assert backup_name().endswith(".plbackup")


def test_write_backup_has_all_keys_types_and_exact_utc(tmp_path):
    from mylibrary.backup import write_backup

    path = tmp_path / "Каталог.plbackup"
    item = book(title="Книга 😀", genre="Роман", status="read", year=2000,
                rating=5, note="Одна\nДругая")
    assert write_backup(path, iter([item])) == 1
    content = path.read_bytes()
    assert not content.startswith(b"\xef\xbb\xbf")
    assert "Книга 😀".encode("utf-8") in content
    expected = document(title="Книга 😀", genre="Роман", status="read", year=2000,
                        rating=5, note="Одна\nДругая")
    assert json.loads(content.decode("utf-8")) == expected
    assert write_backup(path, []) == 0
    assert json.loads(path.read_text(encoding="utf-8")) == {"format_version": 1, "books": []}


def test_read_valid_copy_preserves_identity_and_empty_catalog(tmp_path):
    from mylibrary.backup import read_backup, write_backup

    item = book(id="12345678-1234-4234-8234-123456789ABC", year=2020, rating=1,
                genre="Роман", status="reading", note="Одна\nДругая")
    path = source(tmp_path, document())
    assert read_backup(path) == [book()]
    write_backup(path, [item])
    assert read_backup(path) == [item]
    path = source(tmp_path, {"format_version": 1, "books": []})
    assert read_backup(path) == []


@pytest.mark.parametrize("content", [None, [], 1, "copy", {},
    {"format_version": 1}, {"books": []}, {"format_version": 1, "books": [], "extra": 1},
    {"format_version": 2, "books": []}, {"format_version": True, "books": []},
    {"format_version": "1", "books": []}, {"format_version": 1.0, "books": []},
    {"format_version": None, "books": []}, {"format_version": 1, "books": None},
    {"format_version": 1, "books": {}}, {"format_version": 1, "books": [None]},
    {"format_version": 1, "books": [[]]}, {"format_version": 1, "books": [{}]},
    {"format_version": 1, "books": [{**document()["books"][0], "extra": 1}]},
    {"format_version": 1, "books": [{k: v for k, v in document()["books"][0].items() if k != "title"}]},
])
def test_invalid_root_version_and_key_sets_are_rejected(tmp_path, content):
    from mylibrary.backup import BackupError, read_backup

    path = source(tmp_path, content)
    before = path.read_bytes()
    with pytest.raises(BackupError):
        read_backup(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("text", ["", "{", "{} trailing", "NaN", "Infinity", "-Infinity",
    '{"format_version":1,"format_version":1,"books":[]}',
    '{"format_version":1,"books":[],"books":[]}',
    json.dumps(document()).replace('"title": "', '"title":"Книга","title": "'),
    json.dumps(document()).replace('"year": null', '"year": NaN'),
    json.dumps(document()).replace('"year": null', '"year": Infinity'),
    json.dumps(document()).replace('"year": null', '"year": -Infinity'),
    '{"format_version":1,"books":[],"unknown":{"x":1,"x":2}}',
])
def test_json_syntax_constants_and_duplicate_keys_are_rejected(tmp_path, text):
    from mylibrary.backup import BackupError, read_backup

    path = tmp_path / "bad.plbackup"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(BackupError):
        read_backup(path)


@pytest.mark.parametrize("field, value", [
    ("title", None), ("title", 1), ("title", True), ("title", []),
    ("author", None), ("author", {}), ("status", None), ("status", 1),
    ("genre", 1), ("genre", False), ("note", []), ("note", True),
    ("year", "2000"), ("year", 2000.0), ("year", True), ("year", {}),
    ("rating", "5"), ("rating", 5.0), ("rating", False), ("rating", []),
    ("id", None), ("id", 1), ("id", "not-uuid"),
    ("added_at", None), ("added_at", 1), ("added_at", "2020-01-02T03:04:05+00:00"),
    ("added_at", "2020-01-02T03:04:05.000Z"), ("added_at", "2020-02-30T03:04:05Z"),
])
def test_wrong_field_types_uuid_and_utc_are_rejected(tmp_path, field, value):
    from mylibrary.backup import BackupError, read_backup

    with pytest.raises(BackupError):
        read_backup(source(tmp_path, document(**{field: value})))


def test_duplicate_uuid_is_case_insensitive(tmp_path):
    from mylibrary.backup import BackupError, read_backup

    data = document()
    data["books"].append({**data["books"][0], "id": data["books"][0]["id"].upper()})
    with pytest.raises(BackupError, match="UUID"):
        read_backup(source(tmp_path, data))


@pytest.mark.parametrize("field, value", [
    ("title", ""), ("author", ""), ("title", "а" * 201), ("author", "а" * 201),
    ("genre", "а" * 101), ("note", "а" * 2001), ("year", 0), ("year", 9999),
    ("rating", 0), ("rating", 6), ("status", "unknown"),
    ("author", "Иванов;;Петров"), ("author", ";Иванов"), ("author", "Иванов;"),
    ("title", "а\nб"), ("author", "а\rб"), ("genre", "а\nб"),
    ("title", "а\x00б"), ("note", "\ud800"),
    ("title", " Книга"), ("author", "Автор\u00a0"), ("genre", " Роман "),
    ("title", "и\u0306"), ("note", "Одна\r\nДругая"), ("note", "Одна\rДругая"),
    ("author", "Иванов ;Петров"), ("author", "Иванов;Петров"),
    ("status", "READ"), ("status", ""), ("status", " unread "),
    ("genre", ""), ("note", ""), ("note", " Одна\nДругая "),
])
def test_invalid_or_not_normalized_fields_are_rejected_without_fixing(tmp_path, field, value):
    from mylibrary.backup import BackupError, read_backup

    data = document(**{field: value})
    # ensure_ascii=True позволяет записать проверяемый отдельный суррогат как JSON escape.
    path = tmp_path / "invalid.plbackup"
    path.write_text(json.dumps(data), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(BackupError):
        read_backup(path)
    assert path.read_bytes() == before


def test_last_invalid_book_prevents_complete_result(tmp_path):
    from mylibrary.backup import BackupError, read_backup

    data = document()
    data["books"].append({**data["books"][0],
                          "id": "00000000-0000-4000-8000-000000000002", "title": ""})
    with pytest.raises(BackupError):
        read_backup(source(tmp_path, data))


def test_file_read_and_write_errors_have_path_and_reason(tmp_path):
    from mylibrary.backup import BackupError, read_backup, write_backup

    missing = tmp_path / "missing" / "copy.plbackup"
    for operation in (lambda: read_backup(missing), lambda: write_backup(missing, [book()])):
        with pytest.raises(BackupError) as caught:
            operation()
        assert caught.value.path == missing
        assert caught.value.reason
        assert "Резервная копия" in str(caught.value)
        assert str(missing) in str(caught.value)


def test_invalid_utf8_is_reported_in_russian(tmp_path):
    from mylibrary.backup import BackupError, read_backup

    path = tmp_path / "encoding.plbackup"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(BackupError, match="Некорректная кодировка UTF-8"):
        read_backup(path)


def test_write_failure_after_open_is_not_success(tmp_path, monkeypatch):
    from mylibrary.backup import BackupError, write_backup
    import mylibrary.backup as module

    def fail(*args, **kwargs):
        raise OSError("Отказ записи")

    monkeypatch.setattr(module.json, "dump", fail)
    with pytest.raises(BackupError, match="Отказ записи"):
        write_backup(tmp_path / "copy.plbackup", [book()])


@pytest.mark.parametrize("key", list(document()["books"][0]))
def test_each_book_key_is_required_supplementary(tmp_path, key):
    """Дополнительные проверки после реализации точного набора ключей, не TDD."""
    from mylibrary.backup import BackupError, read_backup

    data = document()
    del data["books"][0][key]
    with pytest.raises(BackupError):
        read_backup(source(tmp_path, data))


def test_boundaries_and_unicode_are_preserved_supplementary(tmp_path):
    """Дополнительные положительные границы после реализации, не TDD."""
    from mylibrary.backup import read_backup, write_backup

    item = book(title="😀" * 200, author="Иванов; Иванов", genre="я" * 100,
                year=1, rating=5, note="👩‍💻" * 666 + "👍🏽")
    path = tmp_path / "boundaries.plbackup"
    write_backup(path, [item])
    assert read_backup(path) == [item]


def test_no_csv_limits_for_backup_supplementary(tmp_path):
    """Дополнительная проверка 10001 книг и >20MiB после реализации, не TDD."""
    from dataclasses import replace
    from uuid import UUID
    from mylibrary.backup import read_backup, write_backup

    item = book(note="я" * 1100)
    books = [replace(item, id=str(UUID(int=index))) for index in range(1, 10002)]
    path = tmp_path / "large.plbackup"
    assert write_backup(path, books) == 10001
    assert path.stat().st_size > 20_971_520
    assert read_backup(path) == books


def test_backup_restore_replaces_all_identity_and_fields_supplementary(tmp_path):
    """Дополнительная интеграция с SQLite после реализации ядра, не TDD."""
    from mylibrary.backup import read_backup, write_backup
    from mylibrary.catalog import Catalog

    catalog = Catalog(tmp_path / "library.sqlite3")
    try:
        old = catalog.add({"title": "Старая", "author": "Автор"})
        target = book(genre="Роман", year=2000, status="read", rating=4, note="Заметка")
        path = tmp_path / "restore.plbackup"
        write_backup(path, [target])
        catalog.replace_all(read_backup(path))
        assert catalog.all_books() == [target]
        assert catalog.get(old.id) is None
        write_backup(path, [])
        catalog.replace_all(read_backup(path))
        assert catalog.all_books() == []
    finally:
        catalog.close()


# def test_excessive_json_nesting_has_russian_backup_error(tmp_path):
#     from mylibrary.backup import BackupError, read_backup

#     path = tmp_path / "nested.plbackup"
#     path.write_text("[" * 10000 + "]" * 10000, encoding="utf-8")
#     with pytest.raises(BackupError, match="Слишком большая вложенность JSON"):
#         read_backup(path)
