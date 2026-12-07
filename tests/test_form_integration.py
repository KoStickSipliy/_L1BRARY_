"""Подключение единственной формы к главному окну."""

import pytest
from PySide6.QtWidgets import QDialog

from mylibrary import main_window
from mylibrary.catalog import Catalog


@pytest.fixture
def window(tmp_path, qapp):
    catalog = Catalog(tmp_path / "library.sqlite3")
    result = main_window.MainWindow(catalog)
    result.show()
    yield result
    result.close()
    result.deleteLater()
    qapp.processEvents()
    catalog.close()


@pytest.fixture
def forms(monkeypatch):
    created = []

    class Form(QDialog):
        def __init__(self, catalog, original=None, parent=None):
            super().__init__(parent)
            self.setModal(True)
            self.catalog = catalog
            self.original = original
            self.saved_book = None
            self.allow_close = True
            created.append(self)

        def closeEvent(self, event):
            event.accept() if self.allow_close else event.ignore()

    monkeypatch.setattr(main_window, "BookDialog", Form, raising=False)
    return created


def test_commands_open_one_form_for_new_or_selected_book(window, forms):
    book = window.catalog.add({"title": "Книга", "author": "Автор"})
    window.refresh()
    window.add_requested.emit()
    assert len(forms) == 1
    assert forms[0].original is None
    assert forms[0].catalog is window.catalog
    assert forms[0].parent() is window
    assert forms[0].isModal() and forms[0].isVisible()
    window.add_requested.emit()
    window.book_open_requested.emit(book.id)
    assert len(forms) == 1
    forms[0].reject()
    window.book_open_requested.emit(book.id)
    assert len(forms) == 2
    assert forms[1].original == book
    forms[1].reject()
    window.book_open_requested.emit("missing")
    assert len(forms) == 2


def test_cancel_preserves_selection_and_save_refreshes_committed_catalog(window, forms):
    book = window.catalog.add({"title": "Книга", "author": "Автор"})
    window.refresh()
    window.table.setCurrentIndex(window.model.index(0, 0))
    window.book_open_requested.emit(book.id)
    forms[0].reject()
    assert window.selected_id == book.id
    window.add_requested.emit()
    saved = window.catalog.add({"title": "Новая", "author": "Автор"})
    forms[1].saved_book = saved
    forms[1].accept()
    assert {item.id for item in window.model.books} == {book.id, saved.id}


@pytest.mark.parametrize("discard", [False, True])
def test_main_window_close_obeys_form_close_decision(window, forms, discard):
    window.add_requested.emit()
    forms[0].allow_close = discard
    assert window.close() == discard
    assert window.isVisible() != discard
    assert forms[0].isVisible() != discard
    forms[0].allow_close = True
    window.close()


@pytest.mark.parametrize("editing", [False, True])
@pytest.mark.parametrize("discard", [False, True])
def test_real_dirty_form_controls_closing_both_windows(window, qapp, editing, discard):
    from test_book_dialog import arrange_confirmation

    book = window.catalog.add({"title": "Книга", "author": "Автор"})
    window.refresh()
    window._show_book_form(book.id if editing else None)
    dialog = window._book_dialog
    assert qapp.activeModalWidget() is dialog
    dialog.fields["title"].setText("Несохранённая правка")
    dialog.fields["year"].setText("+2000")
    before = window.catalog.all_books()
    observed = []
    arrange_confirmation(qapp, "discard" if discard else "continue", observed)
    assert window.close() == discard
    assert len(observed) == 1
    assert window.isVisible() != discard
    assert dialog.isVisible() != discard
    assert dialog.fields["title"].text() == "Несохранённая правка"
    assert window.catalog.all_books() == before
    if not discard:
        arrange_confirmation(qapp, "discard", [])
        window.close()


def test_real_save_updates_main_window_after_committed_add_and_edit(window):
    from test_book_dialog import fill

    window.add_button.click()
    dialog = window._book_dialog
    fill(dialog, title="Книга", author="Автор")
    dialog.save_button.click()
    assert window._book_dialog is None
    book = window.model.books[0]
    assert window.catalog.get(book.id) == book
    window.table.setCurrentIndex(window.model.index(0, 0))
    window.edit_button.click()
    dialog = window._book_dialog
    fill(dialog, title="После", author="Новый", status="read")
    dialog.save_button.click()
    assert window._book_dialog is None
    assert window.model.books[0].title == "После"
    assert window.model.books[0].status == "read"
    assert window.catalog.get(book.id) == window.model.books[0]
