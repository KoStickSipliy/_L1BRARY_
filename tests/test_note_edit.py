"""Сохранение точных Unicode-кодов в стандартном многострочном поле."""

import pytest
from PySide6.QtCore import Qt, QMimeData, QEvent, QCoreApplication
from PySide6.QtGui import QTextCursor, QKeyEvent, QInputMethodEvent
from PySide6.QtTest import QTest


@pytest.fixture
def note(qapp):
    from mylibrary.note_edit import NoteEdit
    widget = NoteEdit()
    widget.show()
    yield widget
    widget.close()
    widget.deleteLater()
    qapp.processEvents()


@pytest.mark.parametrize("value", ["", " ", "a\u00a0b", "a\u2028b", "a\u2029b", "a\nb", "\n\n",
    "😀A\u00a0B\u2028C\u2029D\nE😀\ue000\ufdd0", "a\u2029\u2028\u2029\nb",
    "A\ufdd0B\ufdd1C\ufffcD\ufffdE\ufffeF\uffff\U0010ffff"])
def test_note_roundtrip_preserves_unicode_and_distinguishes_line_separators(note, value):
    note.setPlainText(value)
    assert note.toPlainText() == value


@pytest.mark.parametrize("value", ["a\rb", "a\r\nb", "\r\n\r\n", "😀\rтекст\nещё"])
def test_only_ascii_cr_and_crlf_are_canonicalized_to_lf(note, value):
    note.setPlainText(value)
    assert note.toPlainText() == value.replace("\r\n", "\n").replace("\r", "\n")


@pytest.mark.parametrize("position", [0, 2, 3, 4, 5, 6])
def test_insert_plaintext_before_and_after_marker_preserves_new_plain_separators(note, position):
    initial = "😀A\u2029B\nC"
    note.setPlainText(initial)
    cursor = note.textCursor()
    cursor.setPosition(len(initial[:position].encode("utf-16-le")) // 2)
    note.setTextCursor(cursor)
    insertion = "😀\u2028\u2029\u00a0\ufdd0\ufffe"
    note.insertPlainText(insertion)
    assert note.toPlainText() == initial[:position] + insertion + initial[position:]
    note.undo()
    assert note.toPlainText() == initial
    note.redo()
    assert note.toPlainText() == initial[:position] + insertion + initial[position:]


def test_replace_selection_and_undo_redo_keep_separators_and_emoji(note):
    initial = "😀A\u2029B\u2028C\nD"
    note.setPlainText(initial)
    cursor = note.textCursor()
    cursor.setPosition(2)
    cursor.setPosition(6, QTextCursor.KeepAnchor)
    note.setTextCursor(cursor)
    note.insertPlainText("новый\u2029\u2028")
    assert note.toPlainText() == "😀новый\u2029\u2028C\nD"
    note.undo()
    assert note.toPlainText() == initial
    note.redo()
    assert note.toPlainText() == "😀новый\u2029\u2028C\nD"


@pytest.mark.parametrize("value", ["\ufeff", "a\ufeffb", "\u200b\ufeff\u2028\u2029"])
def test_note_preserves_literal_bom_anywhere(note, value):
    note.setPlainText(value)
    assert note.toPlainText() == value


def test_plain_paste_and_cut_copy_roundtrip_exact_selected_unicode(note, qapp):
    initial = "😀A\u00a0B\u2028C\u2029D\nE\ufeff\ufdd0\ufdd1\ufffe"
    qapp.clipboard().setText(initial)
    note.paste()
    assert note.toPlainText() == initial
    note.selectAll()
    note.copy()
    assert qapp.clipboard().text() == initial
    note.cut()
    assert note.toPlainText() == ""
    assert qapp.clipboard().text() == initial
    note.undo()
    assert note.toPlainText() == initial
    note.redo()
    assert note.toPlainText() == ""


def test_copy_partial_selection_uses_qt_utf16_offsets(note, qapp):
    note.setPlainText("😀A\u2029B😀\nC")
    cursor = note.textCursor()
    cursor.setPosition(2)
    cursor.setPosition(7, QTextCursor.KeepAnchor)
    note.setTextCursor(cursor)
    note.copy()
    assert qapp.clipboard().text() == "A\u2029B😀"


def test_paste_uses_plain_text_even_when_rich_text_is_available(note):
    source = QMimeData()
    source.setText("A\u2029B\u2028C")
    source.setHtml("<b>Совсем другой HTML</b>")
    note.insertFromMimeData(source)
    assert note.toPlainText() == "A\u2029B\u2028C"


@pytest.mark.parametrize("shift", [False, True])
def test_enter_and_shift_enter_after_marker_insert_distinct_normal_breaks(note, shift):
    note.setPlainText("A\u2029B")
    cursor = note.textCursor()
    cursor.setPosition(2)
    note.setTextCursor(cursor)
    QTest.keyClick(note, Qt.Key_Return, Qt.ShiftModifier if shift else Qt.NoModifier)
    assert note.toPlainText() == "A\u2029" + ("\u2028" if shift else "\n") + "B"
    QTest.keyClick(note, Qt.Key_Z, Qt.ControlModifier)
    assert note.toPlainText() == "A\u2029B"
    QTest.keyClick(note, Qt.Key_Y, Qt.ControlModifier)
    assert note.toPlainText() == "A\u2029" + ("\u2028" if shift else "\n") + "B"


@pytest.mark.parametrize("text", ["\u2029", "\u2028", "\ufffd", "\ufeff", "\ufdd0", "\ufffe"])
def test_literal_unicode_key_input_does_not_inherit_previous_marker(note, text):
    note.setPlainText("A\u2029B")
    cursor = note.textCursor()
    cursor.setPosition(2)
    note.setTextCursor(cursor)
    # QString construction through PySide strips a leading BOM/noncharacter;
    # prefix keeps the test event itself faithful before it reaches the widget.
    event = QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, "X" + text)
    assert event.text() == "X" + text
    QCoreApplication.sendEvent(note, event)
    assert note.toPlainText() == "A\u2029X" + text + "B"


@pytest.mark.parametrize("text", ["\u2029", "\u2028", "\ufffd", "\ufeff", "\ufdd0", "\ufffe"])
def test_input_method_commit_preserves_unicode_and_replacement(note, text):
    note.setPlainText("😀A\u2029B")
    cursor = note.textCursor()
    cursor.setPosition(5)
    note.setTextCursor(cursor)
    event = QInputMethodEvent()
    event.setCommitString("X" + text, -1, 1)
    assert event.commitString() == "X" + text
    QCoreApplication.sendEvent(note, event)
    assert note.toPlainText() == "😀A\u2029X" + text


@pytest.mark.parametrize("editing", [False, True])
def test_form_new_edit_and_noop_save_preserve_note_and_count_exact_codepoints(qapp, tmp_path, editing):
    from mylibrary.book_dialog import BookDialog
    from mylibrary.catalog import Catalog
    from mylibrary.validation import normalize_text
    source = "😀A\u00a0B\u2028C\u2029D\nE\ufeff\ufdd0\ufdd1\ufffe"
    catalog = Catalog(tmp_path / "library.sqlite3")
    original = catalog.add({"title": "До", "author": "Автор", "note": source}) if editing else None
    dialog = BookDialog(catalog, original)
    try:
        dialog.show()
        if editing:
            assert dialog.raw_data()["note"] == source
            assert dialog.discard_changes() is True
        else:
            dialog.fields["title"].setText("Новая")
            dialog.fields["author"].setText("Автор")
            dialog.fields["note"].setPlainText(source)
        assert dialog.raw_data()["note"] == source
        assert dialog.counters["note"].text() == f"{len(normalize_text(source, 'note'))} / 2000"
        QTest.mouseClick(dialog.save_button, Qt.LeftButton)
        assert not dialog.isVisible()
        assert dialog.saved_book.note == source
        assert catalog.get(dialog.saved_book.id).note == source
    finally:
        dialog.done(0)
        dialog.deleteLater()
        qapp.processEvents()
        catalog.close()


def test_mime_availability_and_input_method_with_and_without_replacement(note):
    plain, empty = QMimeData(), QMimeData()
    plain.setText("текст")
    assert note.canInsertFromMimeData(plain) is True
    assert note.canInsertFromMimeData(empty) is False
    note.setPlainText("AB")
    cursor = note.textCursor()
    cursor.setPosition(1)
    note.setTextCursor(cursor)
    event = QInputMethodEvent()
    event.setCommitString("обычный")
    QCoreApplication.sendEvent(note, event)
    assert note.toPlainText() == "AобычныйB"
    event = QInputMethodEvent()
    event.setCommitString("\u2029")
    QCoreApplication.sendEvent(note, event)
    assert note.toPlainText() == "Aобычный\u2029B"


def test_set_plaintext_respects_preexisting_signal_blocking_and_long_input(note):
    from PySide6.QtTest import QSignalSpy
    changes = QSignalSpy(note.textChanged)
    note.blockSignals(True)
    note.setPlainText("текст\u2029ещё")
    assert note.signalsBlocked() is True
    assert changes.count() == 0
    note.blockSignals(False)
    note.setPlainText("Я" * 40000)
    assert note.toPlainText() == "Я" * 40000
    assert changes.count() == 1


@pytest.mark.parametrize("value", ["\ufeff", "\ufeffX", "\ufffe", "\ufffeX", "ab"])
def test_clipboard_transport_preserves_leading_literal_bom_and_noncharacter(note, qapp, value):
    note.setPlainText(value)
    note.selectAll()
    note.copy()
    assert qapp.clipboard().text() == value
    note.clear()
    note.paste()
    assert note.toPlainText() == value


@pytest.mark.parametrize("replacement_start,replacement_length,expected", [
    (0, 1, "AX\u2028"), (-1, 0, "X\u2028AE"), (0, 0, "AX\u2028E"),
])
def test_input_method_replaces_selection_before_relative_replacement(note, replacement_start, replacement_length, expected):
    note.setPlainText("ABCDE")
    cursor = note.textCursor()
    cursor.setPosition(1)
    cursor.setPosition(4, QTextCursor.KeepAnchor)
    note.setTextCursor(cursor)
    event = QInputMethodEvent()
    event.setCommitString("X\u2028", replacement_start, replacement_length)
    QCoreApplication.sendEvent(note, event)
    assert note.toPlainText() == expected
    note.undo()
    assert note.toPlainText() == "ABCDE"
