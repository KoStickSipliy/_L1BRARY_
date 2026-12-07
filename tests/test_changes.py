"""Логическая часть ФТ-47 без окон."""

import pytest
import mylibrary.validation as rules


BASE = {"title": "ёлка", "author": "Иванов; Петров", "year": "5", "genre": "",
        "status": "unread", "rating": "5", "note": "а\nб"}


def test_new_form_without_edits_has_no_changes():
    assert not rules.has_changes({}, {})


@pytest.mark.parametrize("field,value", [("title", " е\u0308лка "), ("author", " Иванов ;Петров "),
    ("year", "005"), ("rating", "0005"), ("genre", " \t"), ("note", "а\r\nб"),
    ("status", "UNREAD"), ("id", "другой UUID"), ("added_at", "другая дата")])
def test_equivalent_normalized_values_do_not_count_as_changes(field, value):
    current = {**BASE, field: value}
    assert not rules.has_changes(current, BASE)
    assert current[field] == value


@pytest.mark.parametrize("field,value", [("title", "другая книга"), ("author", "другой автор"),
    ("year", "6"), ("rating", "4"), ("genre", "Роман"), ("status", "read"), ("note", "другая заметка"),
    ("year", "abc"), ("year", "0"), ("rating", "6"), ("title", "\ud800"), ("title", "x\x00"),
    ("author", "Иванов;;Петров"), ("title", "а" * 201)])
def test_substantial_or_invalid_edits_count_as_changes(field, value):
    current = {**BASE, field: value}
    assert rules.has_changes(current, BASE)
    assert current[field] == value


def test_return_to_initial_values_clears_changes():
    initial = {"title": "", "author": "", "status": "unread"}
    current = {**initial, "title": "Новая книга"}
    assert rules.has_changes(current, initial)
    current["title"] = " \t"
    assert not rules.has_changes(current, initial)


def test_invalid_input_is_not_replaced_by_original():
    current = {**BASE, "year": "не число"}
    before = current.copy()
    assert rules.has_changes(current, BASE)
    assert current == before
