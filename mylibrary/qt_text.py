"""Передача строк через UTF-16-конвертер установленного PySide6."""


def qt_text(value):
    # Конвертер принимает ведущие FEFF/FFFE за BOM. Служебный FEFF будет
    # поглощён только при передаче в Qt; исходный символ останется данными.
    return "\ufeff" + value if value.startswith(("\ufeff", "\ufffe")) else value
