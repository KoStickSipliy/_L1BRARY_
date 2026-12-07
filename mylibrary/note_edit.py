"""Стандартный QTextEdit с сохранением значимых Unicode-разделителей.

QTextEdit.toPlainText теряет NBSP и U+2028, а в документе U+2029 неотличим
от обычного Enter. Буквальный U+2029 показываем тем же стандартным переносом
U+2028, помеченным свойством формата. Qt хранит метку вместе с символом.
"""

from PySide6.QtGui import QTextCursor, QTextCharFormat, QTextFormat, QInputMethodEvent
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTextEdit
import re


SOURCE_CHARACTER = int(QTextFormat.UserProperty) + 1
DISPLAY_CHARACTER = {"\u2029": "\u2028", "\ufdd0": "\ufffd", "\ufdd1": "\ufffd",
                     "\ufffe": "\ufffd", "\ufeff": "\u200b"}


class NoteEdit(QTextEdit):
    def canInsertFromMimeData(self, source):
        return source.hasText()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.insertPlainText("\u2028" if event.modifiers() & Qt.ShiftModifier else "\n")
        elif any(character in DISPLAY_CHARACTER or character in ("\u2028", "\ufffd", "\u200b")
                 for character in event.text()):
            self.insertPlainText(event.text())
        else:
            super().keyPressEvent(event)

    def inputMethodEvent(self, event):
        if any(character in DISPLAY_CHARACTER or character in ("\u2028", "\ufffd", "\u200b")
               for character in event.commitString()):
            cursor = self.textCursor()
            cursor.beginEditBlock()
            cursor.removeSelectedText()
            if event.replacementStart() or event.replacementLength():
                cursor.setPosition(cursor.position() + event.replacementStart())
                cursor.setPosition(cursor.position() + event.replacementLength(), QTextCursor.KeepAnchor)
            self.setTextCursor(cursor)
            self.insertPlainText(event.commitString())
            cursor.endEditBlock()
            super().inputMethodEvent(QInputMethodEvent(event.preeditString(), event.attributes()))
            event.accept()
        else:
            super().inputMethodEvent(event)

    def insertFromMimeData(self, source):
        self.insertPlainText(source.text())

    def createMimeDataFromSelection(self):
        cursor = self.textCursor()
        # Qt positions count UTF-16 units; source/display replacements keep that length.
        encoded = self.toPlainText().encode("utf-16-le", errors="surrogatepass")
        selected = encoded[cursor.selectionStart() * 2:cursor.selectionEnd() * 2]
        mime = super().createMimeDataFromSelection()
        mime.text()  # Материализовать ленивые данные Qt перед заменой plain text.
        text = selected.decode("utf-16-le", errors="surrogatepass")
        # Транспортный BOM декодер Qt снимает; буквальный ведущий BOM остаётся.
        # Байтовый путь также не даёт QString converter принять U+FFFE за BOM.
        mime.setData("text/plain", b"\xef\xbb\xbf" + text.encode("utf-8", errors="surrogatepass"))
        return mime

    def setPlainText(self, text):
        blocked = self.blockSignals(True)
        super().setPlainText("")
        self.insertPlainText(text)
        self.document().clearUndoRedoStacks()
        self.moveCursor(QTextCursor.Start)
        self.blockSignals(blocked)
        self.textChanged.emit()

    def insertPlainText(self, text):
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.removeSelectedText()
        normal = QTextCharFormat()
        parts = re.split("([\u2029\ufdd0\ufdd1\ufffe\ufeff])", text.replace("\r\n", "\n").replace("\r", "\n"))
        for character in parts:
            if character in DISPLAY_CHARACTER:
                marked = QTextCharFormat()
                marked.setProperty(SOURCE_CHARACTER, ord(character))
                cursor.insertText(DISPLAY_CHARACTER[character], marked)
            else:
                cursor.insertText(character, normal)
        cursor.endEditBlock()
        cursor.setCharFormat(normal)
        self.setTextCursor(cursor)

    def toPlainText(self):
        paragraphs = []
        block = self.document().begin()
        while block.isValid():
            pieces = []
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                text = fragment.text()
                source = fragment.charFormat().property(SOURCE_CHARACTER)
                if source:
                    source = chr(source)
                    text = text.replace(DISPLAY_CHARACTER[source], source)
                pieces.append(text)
                iterator += 1
            paragraphs.append("".join(pieces))
            block = block.next()
        return "\n".join(paragraphs)
