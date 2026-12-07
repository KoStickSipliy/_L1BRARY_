"""Ручная проверка Windows на временном каталоге; рабочая база не открывается."""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QVBoxLayout
from mylibrary import app
from mylibrary.catalog import Catalog
from mylibrary.single_instance import SingleInstance, current_user_sid

STATE = ROOT / 'verification/S12-manual-state.json'
LOG = ROOT / 'verification/S12-manual-activation.jsonl'
foreground = ctypes.WinDLL('user32', use_last_error=True).GetForegroundWindow
foreground.argtypes = []
foreground.restype = wintypes.HWND


def append_log(value):
    with LOG.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(value, ensure_ascii=False) + '\n')


if '--secondary' in sys.argv:
    state = json.loads(STATE.read_text(encoding='utf-8'))
    qapp = QApplication([])
    translator = app.configure_language(qapp)
    app.SingleInstance = lambda: SingleInstance(directory=state['directory'], sid=state['sid'])
    def forbidden_catalog():
        append_log({'error': 'Второй процесс открыл Catalog'})
        raise AssertionError('Второй процесс не должен открывать каталог')
    app.Catalog = forbidden_catalog
    dialog = QDialog()
    dialog.setWindowTitle('Проверка повторного запуска')
    button = QPushButton('Активировать библиотеку')
    button.setDefault(True)
    layout = QVBoxLayout(dialog)
    layout.addWidget(button)
    def repeat():
        result = app.run(qapp)
        append_log({'secondary_exit': result})
        dialog.accept()
    button.clicked.connect(repeat)
    dialog.show()
    raise SystemExit(qapp.exec())

with TemporaryDirectory(prefix='S12-manual-', dir=ROOT / 'verification') as folder:
    directory = Path(folder) / 'PersonalLibrary'
    os.environ['LOCALAPPDATA'] = folder
    sid = current_user_sid() + '-manual-stage12'
    STATE.write_text(json.dumps({'directory': str(directory), 'sid': sid}, ensure_ascii=False), encoding='utf-8')
    catalog = Catalog()
    catalog.add_many([
        {'title': 'Азбука', 'author': 'Автор'},
        {'title': 'Мастер и Маргарита', 'author': 'Михаил Булгаков', 'genre': 'Роман', 'year': '1967'},
    ])
    catalog.close()
    app.SingleInstance = lambda: SingleInstance(directory=directory, sid=sid)
    original_activate = app.activate_window
    def checked_activate(window):
        target = QApplication.activeModalWidget() or window
        original_activate(window)
        def check():
            expected = int(target.winId())
            actual = int(foreground() or 0)
            append_log({'title': target.windowTitle(), 'expected_hwnd': expected,
                        'foreground_hwnd': actual, 'match': actual == expected,
                        'main_minimized': window.isMinimized(), 'target_minimized': target.isMinimized()})
        QTimer.singleShot(200, check)
    app.activate_window = checked_activate
    raise SystemExit(app.main([]))
