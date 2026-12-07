"""Строгий CSV-разбор: реальные строки без окон и SQLite."""

import pytest


def parse(text, checkpoint=None):
    from mylibrary.csv_syntax import records
    return list(records(text, checkpoint))


@pytest.mark.parametrize("text,expected", [
    ("", []),
    ("a;b;c", [(1, ["a", "b", "c"], False, 5)]),
    ("a;b;", [(1, ["a", "b", ""], False, 4)]),
    (";", [(1, ["", ""], False, 1)]),
    ("a;b\nc;d", [(1, ["a", "b"], False, 4), (2, ["c", "d"], False, 7)]),
    ("a;b\n", [(1, ["a", "b"], False, 4)]),
])
def test_unquoted_records_fields_lf_eof_and_original_offsets(text, expected):
    actual = parse(text)
    assert [(row.start_line, row.fields, row.blank, row.end_offset) for row in actual] == expected


def test_crlf_and_lf_can_mix_and_count_one_physical_line_each():
    text = "a;b\r\nc;d\ne;f\r\n"
    assert [(r.start_line, r.fields, r.end_offset) for r in parse(text)] == [
        (1, ["a", "b"], 5), (2, ["c", "d"], 9), (3, ["e", "f"], 14)]


@pytest.mark.parametrize("text,line", [("a\rb", 1), ("a\r", 1), ("a\nb\rc", 2),
                                       ("a\r\n \t\r ", 2)])
def test_lone_cr_outside_quotes_is_syntax_error_even_in_whitespace_line(text, line):
    with pytest.raises(ValueError) as raised:
        parse(text)
    error = raised.value
    assert type(error).__name__ == "CsvSyntaxError"
    assert (error.detection_line, error.record_start) == (line, line)
    assert "CR" in error.reason
    assert f"Строка {line}" in str(error)
    assert f"начало записи {line}" in str(error)


@pytest.mark.parametrize("text,expected", [
    ('"a;b";"c""d";""', [["a;b", 'c"d', ""]]),
    ('"""a"""', [['"a"']]),
    ('""', [[""]]),
    ('";"', [[";"]]),
    ('a;"b\nc";d\nz;q', [["a", "b\nc", "d"], ["z", "q"]]),
    ('" \t\u00a0 "', [[" \t\u00a0 "]]),
])
def test_strict_quoted_fields_semicolons_doubled_quotes_and_lf(text, expected):
    actual = parse(text)
    assert [row.fields for row in actual] == expected
    assert all(not row.blank for row in actual)
    assert actual[-1].end_offset == len(text)


def test_multiline_quoted_preserves_all_breaks_and_counts_physical_lines():
    text = 'a;"b\r\nc\rd\n\ne";x\r\nz'
    actual = parse(text)
    assert [(r.start_line, r.fields) for r in actual] == [
        (1, ["a", "b\r\nc\rd\n\ne", "x"]), (6, ["z"])]
    assert actual[0].end_offset == text.index("z")


@pytest.mark.parametrize("text,detection,start", [
    ('a"b', 1, 1), (' "a"', 1, 1), ('\t"a"', 1, 1),
    ('a;"b" ', 1, 1), ('"a"x', 1, 1), ('"a""', 1, 1),
    ('"a', 1, 1), ('"a\n', 2, 1), ('"a\nb"x', 2, 1),
    ('a;"b"\n"c"d', 2, 2), ('"a"\rX', 1, 1),
])
def test_strict_quote_errors_report_detection_and_record_start(text, detection, start):
    from mylibrary.csv_syntax import CsvSyntaxError
    with pytest.raises(CsvSyntaxError) as raised:
        parse(text)
    assert (raised.value.detection_line, raised.value.record_start) == (detection, start)
    assert raised.value.reason


@pytest.mark.parametrize("text,offsets", [("", [0]), ("a;b", [0, 3]),
    ("a" * 10000, [0, 4096, 8192, 10000]), ('"' + "a" * 10000 + '"', [0, 4096, 8192, 10002])])
def test_checkpoint_reports_character_offsets_for_cancellation_inside_long_records(text, offsets):
    observed = []
    parse(text, observed.append)
    assert observed == offsets


def test_checkpoint_exception_stops_before_later_syntax_error_and_is_not_wrapped():
    class Cancelled(Exception):
        pass
    observed = []
    def cancel(offset):
        observed.append(offset)
        if offset >= 4096:
            raise Cancelled("Стоп")
    with pytest.raises(Cancelled, match="Стоп"):
        parse("a" * 5000 + '"', cancel)
    assert observed == [0, 4096]


def test_checkpoint_exception_before_first_record_keeps_generator_lazy():
    from mylibrary.csv_syntax import records
    def cancel(_offset):
        raise InterruptedError("Отмена")
    iterator = records("a;b", cancel)
    with pytest.raises(InterruptedError, match="Отмена"):
        next(iterator)


@pytest.mark.parametrize("character", list("\u0009\u000b\u000c\u0020\u0085\u00a0\u1680\u2000\u2001\u2002"
    "\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"))
def test_only_physical_white_space_rows_are_blank_and_are_still_yielded(character):
    actual = parse(character + "\r\n\n" + '"' + character + '"')
    assert [(r.start_line, r.fields, r.blank) for r in actual] == [
        (1, [character], True), (2, [""], True), (3, [character], False)]


@pytest.mark.parametrize("text", ["\x1c", "\x1d", "\x1e", "\x1f", "\u200b", "\ufeff", "\x00",
                                  '""', ";;;;;;", " ; "])
def test_special_nonblank_records_are_not_skipped_or_normalized(text):
    actual = parse(text)
    assert len(actual) == 1
    assert actual[0].blank is False
    assert actual[0].fields == ([""] if text == '""' else text.split(";"))


def test_unicode_and_very_long_field_are_returned_literally_without_csv_default_limit():
    value = "😀A\u00a0B\u2028C\u2029D\ufeff\ufdd0\ufffe" + "Я" * 200000
    row, = parse('"' + value + '";tail')
    assert row.fields == [value, "tail"]
    assert row.end_offset == len(value) + 7


def test_syntax_error_stops_generator_after_prior_valid_records():
    from mylibrary.csv_syntax import records, CsvSyntaxError
    iterator = records('a;b\n\n"c\nd"x\nlater;record')
    first = next(iterator)
    blank = next(iterator)
    assert first.fields == ["a", "b"]
    assert blank.blank and blank.start_line == 2
    with pytest.raises(CsvSyntaxError) as raised:
        next(iterator)
    assert (raised.value.detection_line, raised.value.record_start) == (4, 3)
    with pytest.raises(StopIteration):
        next(iterator)
