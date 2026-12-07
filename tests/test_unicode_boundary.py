"""Ведущие FEFF/FFFE проходят Python↔Qt без потери или смены endian."""

from dataclasses import replace
import pytest
from test_form_integration import window


@pytest.mark.parametrize("prefix", ["\ufeff", "\ufffe"])
def test_form_load_and_noop_save_preserve_leading_unicode(window, prefix):
    original = window.catalog.add({"title": prefix + "Название", "author": prefix + "Автор",
                                   "genre": prefix + "Жанр", "note": "A\u00a0B\u2028C\u2029D"})
    window._show_book_form(original.id)
    dialog = window._book_dialog
    assert {field: dialog.raw_data()[field] for field in ("title", "author", "genre")} == {
        field: getattr(original, field) for field in ("title", "author", "genre")}
    dialog.save_button.click()
    assert window.catalog.get(original.id) == original


@pytest.mark.parametrize("prefix", ["\ufeff", "\ufffe"])
def test_genre_data_filter_and_native_table_roles_preserve_leading_unicode(window, prefix):
    book = window.catalog.add({"title": prefix + "Название", "author": prefix + "Автор", "genre": prefix + "Жанр"})
    window.refresh()
    assert window.genre_filter.itemText(1) == book.genre
    window.genre_filter.setCurrentIndex(1)
    assert window.genre_filter.currentData() == book.genre
    assert [item.id for item in window.model.books] == [book.id]
    assert window.state.conditions.genre == book.genre.casefold()
    assert [window.model.index(0, column).data() for column in (0, 1, 3)] == [book.title, book.author, book.genre]


def test_sort_does_not_turn_ffff_endian_marker_into_another_title(window):
    first, second = window.catalog.add_many([
        {"title": "\ufffeX", "author": "Автор", "genre": "\ufffeX"},
        {"title": "堀", "author": "Автор", "genre": "堀"}])
    first = replace(first, id="ffffffff-ffff-4fff-8fff-ffffffffffff")
    second = replace(second, id="00000000-0000-4000-8000-000000000001")
    window.catalog.replace_all([first, second])
    window.refresh()
    assert [item.id for item in window.model.books] == [first.id, second.id]
    assert [window.genre_filter.itemText(i) for i in (1, 2)] == [first.genre, second.genre]
