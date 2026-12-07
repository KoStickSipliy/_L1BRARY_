"""Стандартные файловые диалоги с русскими типами независимо от языка Windows."""

from pathlib import Path
from PySide6.QtWidgets import QFileDialog, QFileIconProvider, QLineEdit


class RussianFileIcons(QFileIconProvider):
    def type(self, info):
        return "Папка" if info.isDir() else "Файл"


class FileDialog(QFileDialog):
    def __init__(self, *args):
        super().__init__(*args)
        self.setOption(QFileDialog.DontUseNativeDialog)
        self._icons = RussianFileIcons()
        self.setIconProvider(self._icons)

    def accept(self):
        field = self.findChild(QLineEdit, "fileNameEdit")
        if (self.acceptMode() == QFileDialog.AcceptSave and self.defaultSuffix() and field.text()
                and not Path(self.directory().absolutePath(), field.text()).is_dir()):
            path = self.selectedFiles()[0]
            suffix = "." + self.defaultSuffix()
            if not path.casefold().endswith(suffix.casefold()):
                field.setText(path + suffix)
        super().accept()

    @classmethod
    def getSaveFileName(cls, parent, caption, directory, file_filter):
        return cls._choose(parent, caption, directory, file_filter, True)

    @classmethod
    def getOpenFileName(cls, parent, caption, directory, file_filter):
        return cls._choose(parent, caption, directory, file_filter, False)

    @classmethod
    def _choose(cls, parent, caption, directory, file_filter, save):
        dialog = cls(parent, caption, directory, file_filter)
        if save:
            dialog.setAcceptMode(QFileDialog.AcceptSave)
            dialog.setDefaultSuffix(Path(directory).suffix.lstrip("."))
        else:
            dialog.setFileMode(QFileDialog.ExistingFile)
        accepted = dialog.exec()
        result = (dialog.selectedFiles()[0] if accepted else "", dialog.selectedNameFilter())
        dialog.deleteLater()
        return result
