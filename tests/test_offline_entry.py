"""Дополнительная системная проверка реализованной точки входа, не TDD."""

import os
from pathlib import Path
import subprocess
import sys


def test_real_module_entry_and_catalog_cycle_with_external_network_blocked(tmp_path):
    script = r'''
import socket
import sys
def denied(*args, **kwargs):
    raise AssertionError("Внешняя сеть недоступна")
socket.socket = denied
def audit(event, args):
    if event.startswith("socket."):
        denied()
sys.addaudithook(audit)
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMainWindow
from mylibrary import app
from mylibrary.backup import write_backup, read_backup
from mylibrary.csv_export import export_csv
from mylibrary.csv_import import check_csv
OriginalApp = QApplication
class OfflineApplication(OriginalApp):
    def __init__(self, args):
        super().__init__(args)
        QTimer.singleShot(100, self.exercise)
        QTimer.singleShot(15000, lambda: self.exit(3))
    def exercise(self):
        try:
            window = next(w for w in self.topLevelWidgets() if isinstance(w, QMainWindow))
            book = window.catalog.add({"title": "Книга", "author": "Автор", "note": "Один\nДва"})
            window.refresh()
            window.search.setText("Книга")
            folder = Path(window.catalog.path).parent
            export_csv(folder / "out.csv", window.catalog.all_books(), window.state)
            assert check_csv(folder / "out.csv").ok
            write_backup(folder / "copy.plbackup", window.catalog.all_books())
            checked = read_backup(folder / "copy.plbackup")
            window.catalog.replace_all(checked)
            assert window.catalog.all_books() == [book]
            print("offline_ok", flush=True)
            window.close()
        except BaseException:
            import traceback
            traceback.print_exc()
            self.exit(2)
app.QApplication = OfflineApplication
import runpy
runpy.run_module("mylibrary", run_name="__main__")
'''
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / 'appdata'))
    result = subprocess.run([sys.executable, '-X', 'utf8', '-c', script],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            capture_output=True, text=True, encoding='utf-8', timeout=25)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'offline_ok' in result.stdout
    assert (tmp_path / 'appdata/PersonalLibrary/library.sqlite3').is_file()
