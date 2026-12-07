"""Только приёмочный hook для настоящей точки входа чистой копии приложения."""

import os


if os.environ.get("MYLIBRARY_STAGE14_MODE"):
    from dataclasses import asdict
    import json
    from pathlib import Path
    import sys
    import traceback

    mode = os.environ["MYLIBRARY_STAGE14_MODE"]
    state_file = Path(os.environ["MYLIBRARY_STAGE14_STATE"])
    clean = Path(os.environ["MYLIBRARY_STAGE14_CLEAN"])
    expected_file = Path(os.environ["MYLIBRARY_STAGE14_EXPECTED"])
    if mode == "offline":
        import socket
        def deny(*args, **kwargs):
            raise AssertionError("Внешняя сеть запрещена в приёмочном процессе")
        socket.socket = deny
        def audit(event, args):
            if event.startswith("socket."):
                deny()
        sys.addaudithook(audit)

    import mylibrary
    from mylibrary import app
    from mylibrary.metadata import format_utc
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMainWindow

    assert Path(mylibrary.__file__).resolve().is_relative_to(clean.resolve())
    OriginalApplication = app.QApplication
    OriginalGuard = app.SingleInstance

    def write_state(**values):
        values.update(mode=mode, pid=os.getpid(), module=str(Path(mylibrary.__file__).resolve()))
        temporary = state_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(state_file)

    def snapshot(books):
        result = []
        for book in books:
            raw = asdict(book)
            raw["added_at"] = format_utc(book.added_at)
            result.append(raw)
        return result

    class ObservedGuard(OriginalGuard):
        def __init__(self):
            super().__init__()
            self.activation_requested.connect(lambda: write_state(ready=True, activated=True))

    class ObservedApplication(OriginalApplication):
        def __init__(self, args):
            super().__init__(args)
            QTimer.singleShot(300, self.exercise)
            QTimer.singleShot(180000 if mode == "ui" else 30000, lambda: self.exit(3))

        def exercise(self):
            try:
                window = next(w for w in self.topLevelWidgets() if isinstance(w, QMainWindow))
                expected_path = Path(os.environ["LOCALAPPDATA"]) / "PersonalLibrary/library.sqlite3"
                assert window.catalog.path == expected_path
                if mode == "create":
                    assert window.catalog.all_books() == []
                    window.add_button.click()
                    form = window._book_dialog
                    for key, value in {"title": "Чистая установка", "author": "Автор; Второй автор",
                                       "year": "2000", "genre": "Роман", "rating": "5"}.items():
                        form.fields[key].setText(value)
                    form.fields["note"].setPlainText("Первая строка\nВторая 😀")
                    form.fields["status"].setCurrentIndex(form.fields["status"].findData("read"))
                    form.save_button.click()
                    assert window._book_dialog is None
                    assert len(window.model.books) == 1
                    expected_file.write_text(json.dumps(snapshot(window.catalog.all_books()), ensure_ascii=False),
                                             encoding="utf-8")
                else:
                    assert snapshot(window.catalog.all_books()) == json.loads(expected_file.read_text(encoding="utf-8"))
                if mode == "offline":
                    from mylibrary.backup import read_backup, write_backup
                    from mylibrary.csv_export import export_csv
                    from mylibrary.csv_import import check_csv
                    folder = window.catalog.path.parent
                    before = window.catalog.all_books()
                    window.search.setText("Чистая")
                    assert window.model.books == before
                    export_csv(folder / "check.csv", before, window.state)
                    checked = check_csv(folder / "check.csv")
                    assert checked.ok and len(checked.books) == 1
                    window.catalog.add_checked(checked.books)
                    assert len(window.catalog.all_books()) == 2
                    write_backup(folder / "check.plbackup", before)
                    window.catalog.replace_all(read_backup(folder / "check.plbackup"))
                    assert window.catalog.all_books() == before
                write_state(ready=True, activated=False, database=str(expected_path),
                            rows=len(window.model.books), platform=self.platformName(), hwnd=int(window.winId()))
                if mode == "wait":
                    self.stop_timer = QTimer(self)
                    self.stop_timer.timeout.connect(lambda: window.close() if state_file.with_suffix(".stop").exists() else None)
                    self.stop_timer.start(100)
                elif mode == "ui":
                    self.aboutToQuit.connect(lambda: write_state(ready=True, closed=True))
                else:
                    window.close()
            except BaseException:
                traceback.print_exc()
                write_state(error=traceback.format_exc())
                self.exit(2)

    app.QApplication = ObservedApplication
    app.SingleInstance = ObservedGuard
