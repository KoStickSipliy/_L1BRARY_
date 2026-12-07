"""Правила данных: разделы 2–3 ТЗ, ФТ-46."""

from mylibrary.validation import ValidationError, normalize_text, validate_book
import pytest
from datetime import date


def test_minimal_book_and_defaults():
    book = validate_book({"title": "Книга", "author": "Автор"})
    assert book.title == "Книга"
    assert book.author == "Автор"
    assert book.status == "unread"
    assert (book.year, book.genre, book.rating, book.note) == (None, None, None, None)


@pytest.mark.parametrize("field", ["title", "author"])
def test_required_fields(field):
    raw = {"title": "Книга", "author": "Автор", field: ""}
    with pytest.raises(ValueError) as error:
        validate_book(raw)
    assert field in error.value.errors
    assert "обязательное поле" in error.value.errors[field]


def test_all_field_errors_are_returned():
    with pytest.raises(ValueError) as error:
        validate_book({})
    assert set(error.value.errors) == {"title", "author"}


@pytest.mark.parametrize("status", ["unread", "reading", "read"])
def test_status_and_optional_text(status):
    book = validate_book({"title": "Книга", "author": "Автор", "status": status,
                          "genre": "Роман", "note": "Заметка"})
    assert book.status == status
    assert book.genre == "Роман"
    assert book.note == "Заметка"


@pytest.mark.parametrize("status", ["прочитана", "unknown"])
def test_unknown_status_rejected(status):
    with pytest.raises(ValueError) as error:
        validate_book({"title": "Книга", "author": "Автор", "status": status})
    assert "status" in error.value.errors


FIELDS = ["title", "author", "year", "genre", "status", "rating", "note"]


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value,reason", [("x\x00", "U+0000"), ("\ud800", "Unicode"),
                                         ("\udfff", "Unicode"), ("\ud83d\ude00", "Unicode")])
def test_invalid_unicode_is_not_replaced(field, value, reason):
    raw = {"title": "Книга", "author": "Автор", field: value}
    with pytest.raises(ValueError) as error:
        validate_book(raw)
    assert reason in error.value.errors[field]
    assert raw[field] == value


@pytest.mark.parametrize("value", [None, 5, b"text"])
def test_raw_fields_require_strings(value):
    with pytest.raises(ValueError) as error:
        validate_book({"title": value, "author": "Автор"})
    assert "строка" in error.value.errors["title"]


WHITE_SPACE_POINTS = [*range(0x0009, 0x000E), 0x0020, 0x0085, 0x00A0, 0x1680,
                      *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F, 0x3000]


@pytest.mark.parametrize("point", WHITE_SPACE_POINTS)
def test_exact_white_space_removed_at_edges(point):
    char = chr(point)
    assert normalize_text(char + "А  Б" + char, "title") == "А  Б"


@pytest.mark.parametrize("point", [0x001C, 0x001D, 0x001E, 0x001F, 0x200B, 0xFEFF])
def test_other_characters_are_not_trimmed(point):
    text = chr(point) + "Книга" + chr(point)
    assert normalize_text(text, "title") == text


def test_whitespace_required_and_optional_fields():
    with pytest.raises(ValueError) as error:
        validate_book({"title": " \t", "author": "Автор"})
    assert "title" in error.value.errors
    book = validate_book({"title": "Книга", "author": "Автор", "genre": " \t", "note": "\n"})
    assert book.genre is book.note is None


@pytest.mark.parametrize("raw,expected", [(" е\u0308 ", "ё"), ("A\u030a", "Å"), ("x\u0301", "x\u0301")])
def test_nfc_normalization(raw, expected):
    assert normalize_text(raw, "title") == expected


def test_nfc_applies_to_all_text_fields():
    book = validate_book({"title": "е\u0308", "author": "е\u0308", "genre": "е\u0308", "note": "е\u0308"})
    assert (book.title, book.author, book.genre, book.note) == ("ё",) * 4


@pytest.mark.parametrize("ending", ["\r\n", "\r", "\n"])
def test_note_line_endings_before_trim(ending):
    value = ending + "строка 1" + ending + ending + "строка 2" + ending
    book = validate_book({"title": "Книга", "author": "Автор", "note": value})
    assert book.note == "строка 1\n\nстрока 2"
    assert len(book.note) == 18


@pytest.mark.parametrize("raw,expected", [
    ("Иванов ;Петров", "Иванов; Петров"),
    (" Иванов \t;\u00a0Петров ", "Иванов; Петров"),
    ("Иванов;Иванов", "Иванов; Иванов"),
    ("ООО  Книга; Псевдоним", "ООО  Книга; Псевдоним"),
])
def test_author_list_normalization(raw, expected):
    book = validate_book({"title": "Книга", "author": raw})
    assert book.author == expected


@pytest.mark.parametrize("author", ["Иванов;;Петров", ";Иванов", "Иванов;", "Иванов; \t;Петров", ";"])
def test_empty_author_elements_rejected(author):
    with pytest.raises(ValueError) as error:
        validate_book({"title": "Книга", "author": author})
    assert "пустые элементы" in error.value.errors["author"]


@pytest.mark.parametrize("field", ["title", "author", "genre"])
@pytest.mark.parametrize("ending", ["\r\n", "\r", "\n"])
def test_internal_line_breaks_rejected(field, ending):
    with pytest.raises(ValueError) as error:
        validate_book({"title": "Книга", "author": "Автор", field: "А" + ending + "Б"})
    assert "переносы строк" in error.value.errors[field]


@pytest.mark.parametrize("author", ["Иванов\n;Петров", "Иванов;\r\nПетров"])
def test_author_trimming_cannot_hide_internal_newline(author):
    with pytest.raises(ValueError) as error:
        validate_book({"title": "Книга", "author": author})
    assert "переносы строк" in error.value.errors["author"]


@pytest.mark.parametrize("field", ["title", "author", "genre"])
def test_edge_line_breaks_trimmed_before_restriction(field):
    book = validate_book({"title": "Книга", "author": "Автор", field: "\r\n А \r\n"})
    assert getattr(book, field) == "А"


@pytest.mark.parametrize("field,limit", [("title", 200), ("author", 200), ("genre", 100), ("note", 2000)])
def test_codepoint_length_boundary_and_error(field, limit):
    raw = {"title": "Книга", "author": "Автор", field: "😀" * limit}
    assert getattr(validate_book(raw), field) == raw[field]
    raw[field] += "😀"
    with pytest.raises(ValueError) as error:
        validate_book(raw)
    assert str(limit + 1) + " кодовых точек" in error.value.errors[field]
    assert "максимуме " + str(limit) in error.value.errors[field]
    assert len(raw[field]) == limit + 1


@pytest.mark.parametrize("title", ["е\u0308" * 200, "👍🏽" * 100, "👩‍💻" * 66 + "аб", "x\u0301" * 100])
def test_normalized_codepoints_define_limit(title):
    book = validate_book({"title": title, "author": "Автор"})
    assert len(book.title) == 200
    with pytest.raises(ValueError):
        validate_book({"title": title + "а", "author": "Автор"})


def test_entire_author_field_includes_join_separator():
    raw = {"title": "Книга", "author": "А" * 99 + ";" + "Б" * 99}
    assert len(validate_book(raw).author) == 200
    with pytest.raises(ValueError) as error:
        validate_book({**raw, "author": raw["author"] + "Б"})
    assert "201 кодовых точек" in error.value.errors["author"]


def test_note_length_uses_normalized_lf():
    note = "x\r\n" * 999 + "xy"
    assert len(validate_book({"title": "Книга", "author": "Автор", "note": note}).note) == 2000
    with pytest.raises(ValueError):
        validate_book({"title": "Книга", "author": "Автор", "note": note + "z"})


@pytest.mark.parametrize("field,value,expected", [("year", "1", 1), ("year", "2026", 2026),
    ("year", " 0005 ", 5), ("rating", "1", 1), ("rating", "005", 5),
    ("year", " \t", None), ("rating", "", None)])
@pytest.mark.parametrize("status", ["unread", "reading", "read"])
def test_integer_values_and_null(field, value, expected, status, fixed_today):
    book = validate_book({"title": "Книга", "author": "Автор", field: value, "status": status}, today=fixed_today)
    assert getattr(book, field) == expected
    assert expected is None or type(getattr(book, field)) is int


@pytest.mark.parametrize("field", ["year", "rating"])
@pytest.mark.parametrize("value", ["١", "５", "+1", "-1", "1.0", "1,000", "1 000", "1_0", "0x10", "NaN", "1\n2"])
def test_numbers_only_ascii_digits(field, value, fixed_today):
    with pytest.raises(ValidationError) as error:
        validate_book({"title": "Книга", "author": "Автор", field: value}, today=fixed_today)
    assert field in error.value.errors
    assert "ASCII" in error.value.errors[field]


@pytest.mark.parametrize("field,value,maximum", [("year", "0", 2026), ("year", "2027", 2026),
                                                ("rating", "0", 5), ("rating", "6", 5)])
def test_number_range(field, value, maximum, fixed_today):
    with pytest.raises(ValidationError) as error:
        validate_book({"title": "Книга", "author": "Автор", field: value}, today=fixed_today)
    assert f"от 1 до {maximum}" in error.value.errors[field]


def test_current_year_is_obtained_for_each_validation():
    year = [2026]
    today = lambda: date(year[0], 1, 1)
    raw = {"title": "Книга", "author": "Автор", "year": "2027"}
    with pytest.raises(ValidationError):
        validate_book(raw, today=today)
    year[0] = 2027
    assert validate_book(raw, today=today).year == 2027


@pytest.mark.parametrize("field", ["year", "rating"])
def test_very_long_numeric_input_does_not_escape_validation(field, fixed_today):
    raw = {"title": "Книга", "author": "Автор", field: "0" * 5000 + "5"}
    assert getattr(validate_book(raw, today=fixed_today), field) == 5
    with pytest.raises(ValidationError) as error:
        validate_book({**raw, field: "9" * 5000}, today=fixed_today)
    assert field in error.value.errors


@pytest.mark.parametrize("value,expected", [(" READ ", "read"), ("ReAdInG", "reading"),
                                          ("UNREAD", "unread"), ("", "unread"), (" \t", "unread")])
def test_technical_status_is_normalized(value, expected):
    book = validate_book({"title": "Книга", "author": "Автор", "status": value})
    assert book.status == expected
