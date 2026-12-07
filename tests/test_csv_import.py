"""Проверка целого настоящего CSV без окон и изменения каталога."""

import codecs
import csv
import io
from dataclasses import asdict
from pathlib import Path

import pytest

HEADER = b"title;author;year;genre;status;rating;note"
ROW = "Книга;Автор;2000;Роман;read;5;Заметка".encode("utf-8")
MAX_BYTES = 20_971_520


def check_file(tmp_path, content, **kwargs):
    from mylibrary.csv_import import check_csv
    path = tmp_path / "книги.csv"
    path.write_bytes(content)
    return check_csv(path, **kwargs)


@pytest.mark.parametrize("bom", [b"", codecs.BOM_UTF8])
def test_utf8_with_optional_initial_bom_returns_normalized_books_and_read_data(tmp_path, bom):
    result = check_file(tmp_path, bom + HEADER + b"\n" + ROW)
    assert result.ok and result.complete
    assert result.bytes_read == len(bom + HEADER + b"\n" + ROW)
    assert result.record_count == 1
    assert [asdict(book) for book in result.books] == [
        {"title": "Книга", "author": "Автор", "year": 2000, "genre": "Роман",
         "status": "read", "rating": 5, "note": "Заметка"}]


@pytest.mark.parametrize("bad", [b"\xff", b"\xc0\xaf", b"\xed\xa0\x80", b"\xe2\x82", "Книга".encode("cp1251")])
def test_invalid_utf8_stops_without_line_number_or_partial_books(tmp_path, bad):
    result = check_file(tmp_path, HEADER + b"\n" + ROW + b"\n" + bad)
    assert not result.ok and not result.complete
    assert not result.books and not result.errors
    assert result.total_errors is None and result.hidden_errors is None
    assert result.message == "Некорректная кодировка UTF-8"


@pytest.mark.parametrize("header", [b"", codecs.BOM_UTF8, b"\n" + HEADER,
    b" " + HEADER, HEADER + b" ", HEADER.replace(b"title", b"Title"),
    HEADER.replace(b"note", b"extra"), HEADER.replace(b"note", b"title"),
    HEADER + b";id", HEADER.replace(b";note", b""), HEADER.replace(b";", b",")])
def test_headers_are_exact_seven_unique_names_on_first_physical_line(tmp_path, header):
    content = header if header in (b"", codecs.BOM_UTF8) else header + b"\n" + ROW
    result = check_file(tmp_path, content)
    assert not result.ok and not result.complete and not result.books
    assert "заголов" in result.message.lower()
    assert result.total_errors is None and result.record_count == 0


def test_headers_may_be_permuted_without_changing_field_meanings(tmp_path):
    fields = HEADER.decode().split(";")
    raw = dict(zip(fields, ROW.decode().split(";")))
    reverse = fields[::-1]
    result = check_file(tmp_path, (";".join(reverse) + "\n" + ";".join(raw[f] for f in reverse)).encode())
    assert result.ok and result.books[0].title == "Книга" and result.books[0].note == "Заметка"


def test_header_only_has_exact_no_books_message(tmp_path):
    result = check_file(tmp_path, HEADER)
    assert result.complete and result.total_errors == result.hidden_errors == 0
    assert not result.books and not result.ok
    assert result.message == "В файле нет книг для импорта"


def test_all_bad_fields_are_reported_once_in_source_column_order_and_no_partial_import(tmp_path):
    fields = ["rating", "note", "status", "genre", "year", "author", "title"]
    raw = {"rating": "6", "note": "N" * 2001, "status": "Прочитана", "genre": "G" * 101,
           "year": "+2000", "author": "", "title": "\x00" + "T" * 201}
    bad = ";".join(raw[f] for f in fields)
    good = dict(zip(HEADER.decode().split(";"), ROW.decode().split(";")))
    content = ";".join(fields) + "\n" + bad + "\n" + ";".join(good[f] for f in fields)
    result = check_file(tmp_path, content.encode())
    assert not result.ok and result.complete and not result.books
    assert result.record_count == 2 and result.total_errors == 7 and result.hidden_errors == 0
    assert [error.field for error in result.errors] == fields
    assert [error.record_start for error in result.errors] == [2] * 7
    assert "U+0000" in result.errors[-1].reason
    assert str(result.errors[0]) == "Строка 2, поле rating: допустимо целое число от 1 до 5"


def test_wrong_field_count_is_one_structural_error_and_continues_next_records(tmp_path):
    result = check_file(tmp_path, HEADER + b'\nA;B;;;;\nA;B;;;;;;\n""\n;;;;;;\n' + ROW)
    assert result.complete and not result.books and result.record_count == 5
    assert result.total_errors == 5
    assert [error.record_start for error in result.errors] == [2, 3, 4, 5, 5]
    assert [error.field for error in result.errors] == [None, None, None, "title", "author"]
    assert "6" in result.errors[0].reason and "7" in result.errors[0].reason
    assert str(result.errors[0]).startswith("Строка 2:")


def test_only_permitted_blank_physical_lines_are_skipped_after_header(tmp_path):
    from mylibrary.validation import WHITE_SPACE
    blank = WHITE_SPACE.replace("\r", "").replace("\n", "")
    result = check_file(tmp_path, HEADER + b"\r\n\n" + blank.encode() + b"\n" + ROW + b"\n \t")
    assert result.ok and result.record_count == 1
    empty = check_file(tmp_path, HEADER + b"\n\n" + blank.encode() + b"\n")
    assert empty.complete and empty.record_count == 0
    assert empty.message == "В файле нет книг для импорта"
    other = check_file(tmp_path, HEADER + b"\n\x1c\n" + ROW)
    assert other.record_count == 2 and other.total_errors == 1


@pytest.mark.parametrize("count", [99, 100, 101, 123])
def test_only_first_hundred_errors_are_returned_with_exact_complete_totals(tmp_path, count):
    result = check_file(tmp_path, HEADER + b'\n' + b'""\n' * count)
    assert result.complete and not result.ok and not result.books
    assert result.total_errors == count
    assert len(result.errors) == min(count, 100)
    assert result.hidden_errors == max(count - 100, 0)
    assert [error.record_start for error in result.errors] == list(range(2, 2 + min(count, 100)))
    assert result.report.endswith(f"Всего ошибок: {count}\nСкрыто ошибок: {max(count - 100, 0)}")


@pytest.mark.parametrize("prefix", [b"", b';;;;;;\n', b'""\n' * 101])
def test_syntax_error_keeps_earlier_issues_and_positions_but_never_claims_complete_total(tmp_path, prefix):
    content = HEADER + b'\n' + prefix + b'A;B;;;;"first\nsecond\n'
    result = check_file(tmp_path, content)
    start = 2 + prefix.count(b"\n")
    assert not result.complete and not result.ok and not result.books
    assert result.total_errors is None and result.hidden_errors is None
    assert result.syntax_error.record_start == start
    assert result.syntax_error.detection_line == start + 2
    assert len(result.errors) == (0 if not prefix else 2 if prefix == b';;;;;;\n' else 100)
    assert "Проверка остановлена из-за ошибки формата CSV" in result.report
    assert str(start) in result.message and str(start + 2) in result.message
    assert "Всего ошибок" not in result.report and "Скрыто ошибок" not in result.report


def test_syntax_error_in_header_is_a_stopped_format_report(tmp_path):
    result = check_file(tmp_path, b'"title" ;author;year;genre;status;rating;note\n' + ROW)
    assert result.syntax_error.record_start == result.syntax_error.detection_line == 1
    assert not result.complete and result.total_errors is None


def test_exact_twenty_mib_real_file_is_allowed_including_bom_and_endings(tmp_path):
    content = codecs.BOM_UTF8 + HEADER + b"\r\n"
    content += b" " * (MAX_BYTES - len(content))
    result = check_file(tmp_path, content)
    assert (tmp_path / "книги.csv").stat().st_size == MAX_BYTES
    assert result.complete and result.bytes_read == MAX_BYTES and result.record_count == 0
    assert result.message == "В файле нет книг для импорта"


def test_real_file_one_byte_above_twenty_mib_stops_before_reading_or_reporting_values(tmp_path):
    content = HEADER + b"\n;;;;;;\n"
    content += b" " * (MAX_BYTES + 1 - len(content))
    result = check_file(tmp_path, content)
    assert (tmp_path / "книги.csv").stat().st_size == MAX_BYTES + 1
    assert not result.complete and not result.ok and not result.books and not result.errors
    assert result.bytes_read == 0 and result.total_errors is None
    assert "20 971 520" in result.message


def test_file_physically_growing_during_read_is_rejected_by_actual_byte_count(tmp_path):
    from mylibrary.csv_import import check_csv
    path = tmp_path / "growing.csv"
    path.write_bytes(HEADER + b"\n;;;;;;\n" + b" " * 70_000)
    initial_size = path.stat().st_size
    updates = []
    grown = False
    def progress(processed, total):
        nonlocal grown
        updates.append((processed, total))
        if processed and not grown:
            grown = True
            with path.open("ab") as destination:
                destination.write(b" " * (MAX_BYTES + 1 - initial_size))
    result = check_csv(path, progress=progress)
    assert grown and path.stat().st_size == MAX_BYTES + 1
    assert result.bytes_read == MAX_BYTES + 1
    assert not result.complete and not result.errors and not result.books
    assert "20 971 520" in result.message
    assert updates and [n for n, _ in updates] == sorted(n for n, _ in updates)


@pytest.mark.parametrize("count,bad", [(10000, False), (10001, False), (10000, True), (10001, True)])
def test_record_limit_counts_invalid_data_but_never_headers_or_blank_lines(tmp_path, count, bad):
    row = b";;;;;;\n" if bad else b"A;B;;;;;\n"
    result = check_file(tmp_path, HEADER + b"\n" + (b" \t\n\n" + row) * count)
    assert result.record_count == count
    if count == 10000:
        assert result.complete and result.total_errors == (20000 if bad else 0)
        assert len(result.books) == (0 if bad else 10000)
        assert result.ok == (not bad)
    else:
        assert not result.complete and not result.ok and not result.books and not result.errors
        assert result.total_errors is None and result.hidden_errors is None
        assert "10 000" in result.message


def test_large_single_invalid_field_is_a_value_error_within_both_limits(tmp_path):
    result = check_file(tmp_path, HEADER + b"\n" + b"T" * 200_000 + b";A;;;;;")
    assert result.complete and result.record_count == 1
    assert result.total_errors == 1 and result.errors[0].field == "title"


@pytest.mark.parametrize("failure", ["stat", "open", "read"])
def test_file_io_failure_returns_path_reason_and_no_import(tmp_path, monkeypatch, failure):
    from mylibrary.csv_import import check_csv
    path = tmp_path / "недоступный.csv"
    path.write_bytes(HEADER + b"\n" + ROW + b"\n" + b" " * 70_000)
    if failure == "stat":
        path.unlink()
    else:
        original_open = Path.open
        class BrokenReader:
            def __init__(self, stream):
                self.stream = stream
                self.calls = 0
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.stream.close()
            def read(self, count):
                self.calls += 1
                if self.calls == 2:
                    raise OSError("сбой чтения")
                return self.stream.read(count)
        def opening(current, *args, **kwargs):
            if current == path:
                if failure == "open":
                    raise PermissionError("отказ доступа")
                return BrokenReader(original_open(current, *args, **kwargs))
            return original_open(current, *args, **kwargs)
        monkeypatch.setattr(Path, "open", opening)
    result = check_csv(path)
    assert not result.complete and not result.ok and not result.books and not result.errors
    assert result.total_errors is None and str(path) in result.message
    assert result.bytes_read == (65_536 if failure == "read" else 0)
    if failure != "stat":
        assert ("сбой чтения" if failure == "read" else "отказ доступа") in result.message


def assert_cancelled(result):
    assert result.cancelled and not result.complete and not result.ok
    assert not result.books and not result.errors
    assert result.total_errors is None and result.hidden_errors is None
    assert result.report == "Импорт отменён. Каталог не изменён"


def test_cancellation_before_accessing_file_needs_no_file(tmp_path):
    from mylibrary.csv_import import check_csv
    result = check_csv(tmp_path / "does-not-exist.csv", cancelled=lambda: True)
    assert_cancelled(result)
    assert result.bytes_read == 0


def test_cancellation_while_reading_stops_after_actual_first_block(tmp_path):
    cancel = False
    def progress(processed, total):
        nonlocal cancel
        cancel = processed > 0
    result = check_file(tmp_path, HEADER + b'\nA;B;;;;"' + b"X" * 200_000 + b'"',
                        progress=progress, cancelled=lambda: cancel)
    assert_cancelled(result)
    assert result.bytes_read == 65_536


def test_cancellation_inside_large_quoted_record_after_reading_is_still_available(tmp_path):
    content = HEADER + b'\nA;B;;;;"' + b"X" * 200_000 + b'"'
    read_complete = False
    after_read_checks = 0
    def progress(processed, total):
        nonlocal read_complete
        read_complete = processed == len(content)
    def cancelled():
        nonlocal after_read_checks
        if read_complete:
            after_read_checks += 1
        return after_read_checks >= 3
    result = check_file(tmp_path, content, progress=progress, cancelled=cancelled)
    assert_cancelled(result)
    assert result.bytes_read == len(content) and result.record_count == 0


def test_byte_progress_is_monotonic_and_false_cancellation_allows_result(tmp_path):
    updates = []
    content = codecs.BOM_UTF8 + HEADER + b"\n" + ROW
    result = check_file(tmp_path, content, progress=lambda n, size: updates.append((n, size)),
                        cancelled=lambda: False)
    assert result.ok and not result.cancelled and result.report == ""
    assert updates[0] == (0, len(content)) and updates[-1] == (len(content), len(content))
    assert [n for n, _ in updates] == sorted(n for n, _ in updates)


def test_progress_callback_remains_available_during_long_syntax_check(tmp_path):
    content = HEADER + b'\nA;B;;;;;"' + b"X" * 200_000 + b'"'
    updates = []
    result = check_file(tmp_path, content, progress=lambda n, size: updates.append(n))
    assert result.complete and result.total_errors == 1
    assert updates.count(len(content)) > 2


def encode_csv(raw, fields=None):
    fields = fields or HEADER.decode().split(";")
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(fields)
    writer.writerow([raw.get(field, "") for field in fields])
    return output.getvalue().encode("utf-8")


@pytest.mark.parametrize("status,expected", [("", "unread"), (" \u00a0 ", "unread"),
                                            (" READ ", "read"), ("ReAdInG", "reading")])
def test_csv_uses_shared_unicode_author_and_number_normalization(tmp_path, status, expected):
    from mylibrary.validation import validate_book
    raw = {"title": "  Е\u0308ж😀  ", "author": " Первый ;   Второй ", "year": "002000", "genre": " Роман ",
           "status": status, "rating": "005", "note": "\r\nA\u00a0B\u2028C\u2029D\r\n\nE\rF\r"}
    result = check_file(tmp_path, encode_csv(raw))
    assert result.ok and result.books == (validate_book(raw),)
    assert result.books[0].author == "Первый; Второй" and result.books[0].status == expected
    assert result.books[0].note == "A\u00a0B\u2028C\u2029D\n\nE\nF"


def test_actual_form_and_csv_return_identical_normalized_user_fields(tmp_path, qapp):
    from mylibrary.book_dialog import BookDialog
    from mylibrary.catalog import Catalog
    from test_book_dialog import fill
    raw = {"title": " Е\u0308ж😀 ", "author": " Первый ;   Второй ", "year": "002000", "genre": " Роман ",
           "status": "read", "rating": "005", "note": "A\u00a0B\u2028C\u2029D\r\nE"}
    result = check_file(tmp_path, encode_csv(raw))
    store = Catalog(tmp_path / "comparison.sqlite3")
    dialog = BookDialog(store)
    try:
        fill(dialog, **raw)
        dialog.save_button.click()
        assert dialog.saved_book is not None
        assert all(getattr(dialog.saved_book, field) == getattr(result.books[0], field) for field in raw)
    finally:
        dialog.done(0)
        dialog.deleteLater()
        store.close()
        qapp.processEvents()


def test_physical_error_lines_include_skips_multiline_crlf_lf_and_quoted_lone_cr(tmp_path):
    content = HEADER + b'\r\n\nA;B;;;;;"one\r\n\rthree\n"\nA;"First\nSecond";;;;;\r\nA;B;0;;;;'
    result = check_file(tmp_path, content)
    assert result.complete and result.record_count == 3
    assert [(error.record_start, error.field) for error in result.errors] == [(7, "author"), (9, "year")]


def test_literal_bom_inside_data_is_preserved_and_second_header_bom_is_not_removed(tmp_path):
    result = check_file(tmp_path, encode_csv({"title": "\ufeffКнига", "author": "Автор", "note": "A\ufeffB"}))
    assert result.ok and result.books[0].title == "\ufeffКнига" and result.books[0].note == "A\ufeffB"
    other = check_file(tmp_path, codecs.BOM_UTF8 * 2 + HEADER + b"\n" + ROW)
    assert not other.complete and not other.books and "заголов" in other.message.lower()


def test_result_reuses_read_values_after_source_changes_or_disappears(tmp_path):
    result = check_file(tmp_path, HEADER + b"\n" + ROW)
    original = result.books
    path = tmp_path / "книги.csv"
    path.write_bytes(b"wrong content")
    assert result.books == original and result.books[0].title == "Книга"
    path.unlink()
    assert result.books == original and result.ok


def test_check_never_changes_existing_sqlite_even_for_bad_csv(tmp_path):
    from mylibrary.catalog import Catalog
    store = Catalog(tmp_path / "unchanged.sqlite3")
    try:
        original = store.add({"title": "Существующая", "author": "Автор"})
        before = store.path.read_bytes()
        good = check_file(tmp_path, HEADER + b"\n" + ROW)
        bad = check_file(tmp_path, HEADER + b"\n;;;;;;\n" + ROW)
        assert good.ok and not bad.ok and not bad.books
        assert store.all_books() == [original] and store.path.read_bytes() == before
    finally:
        store.close()


def test_cancellation_requested_by_last_progress_callback_cannot_return_success(tmp_path):
    content = HEADER + b"\nA;B;;;;;\n"
    full_updates = 0
    cancel = False
    def progress(processed, total):
        nonlocal full_updates, cancel
        if processed == len(content):
            full_updates += 1
            cancel = full_updates == 3
    result = check_file(tmp_path, content, progress=progress, cancelled=lambda: cancel)
    assert cancel and full_updates == 3
    assert_cancelled(result)
    assert result.record_count == 1
