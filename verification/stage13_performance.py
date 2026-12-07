r"""Воспроизводимый полный GUI-замер НФТ-03; только временная база.

Дополнительная проверка существующей реализации, не TDD. Без coverage.
Запуск: .venv\Scripts\python.exe -X utf8 verification/stage13_performance.py
"""

import argparse
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import sqlite3
import sys
import tempfile
from time import perf_counter
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCollator, QEvent, QLocale, QObject, Qt, qVersion
from PySide6.QtWidgets import QApplication

from mylibrary.catalog import Book, Catalog
from mylibrary.main_window import MainWindow
from mylibrary.validation import validate_book


SEED = 20261124


def fixture_books():
    """Фиксированные UUID/даты, дубликаты ключей и NULL; seed перестановки."""
    titles = ["Мастер", "Ёлка", "Елка", "Книга 10", "Книга 2", "A", "А", "аб", "а-б"]
    authors = ["Михаил Булгаков", "Аркадий Стругацкий; Борис Стругацкий", "Straße", "Автор"]
    books = [Book(
        title=f"{titles[i % 9]} {i % 101}",
        author=("Редкий автор" if i == 9999 else authors[i % 4]),
        year=[None, 1, 1900, 1967, 2000, 2026][(i // 7) % 6],
        genre=[None, "Роман", "РОМАН", "Все", "Всё", "Фантастика"][(i // 3) % 6],
        status=["unread", "reading", "read"][i % 3],
        rating=[None, 1, 2, 3, 4, 5][(i // 11) % 6],
        note="Кириллица 😀\nВторая строка" if i % 13 == 0 else None,
        id=str(UUID(int=i + 1)),
        added_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=i % 300),
    ) for i in range(10000)]
    random.Random(SEED).shuffle(books)
    return books


def scenarios():
    # base задаётся до таймера. timed — одно реальное изменение элемента GUI.
    cases = [
        ("search-title-common", {}, ("search", "книга")),
        ("search-title-rare", {}, ("search", "Мастер 100")),
        ("search-title-none", {}, ("search", "несуществующее название")),
        ("search-author-common", {}, ("search", "БОРИС")),
        ("search-author-rare", {}, ("search", "Редкий автор")),
        ("search-author-none", {}, ("search", "несуществующий автор")),
        ("genre", {}, ("genre", "Роман")),
        ("status-unread", {}, ("status", "unread")),
        ("status-reading", {}, ("status", "reading")),
        ("status-read", {}, ("status", "read")),
        ("year-lower", {}, ("year_from", "1967")),
        ("year-upper", {}, ("year_to", "1967")),
        ("year-range", {"year_from": "1900"}, ("year_to", "2000")),
        ("combined", {"search": "книга", "genre": "Роман", "year_from": "1900", "year_to": "2026"},
         ("status", "reading")),
    ]
    for field in ("title", "author", "year", "rating", "added_at"):
        for descending in (False, True):
            alternate = "year" if field == "title" else "title"
            cases.append((f"sort-{field}-{'desc' if descending else 'asc'}",
                          {"sort_field": alternate, "descending": descending}, ("sort_field", field)))
    cases.append(("reset-preserving-sort", {"search": "нет совпадений", "genre": "Роман",
                  "status": "read", "year_from": "1900", "year_to": "2000",
                  "sort_field": "rating", "descending": True}, ("reset", None)))
    return cases


def set_control(window, name, value):
    control = {"search": window.search, "genre": window.genre_filter,
               "status": window.status_filter, "year_from": window.year_from,
               "year_to": window.year_to, "sort_field": window.sort_field,
               "descending": window.sort_direction}[name]
    if name in ("search", "year_from", "year_to"):
        control.setText(value)
    else:
        index = control.findData(value)
        assert index >= 0, (name, value)
        control.setCurrentIndex(index)


def prepare(window, base):
    configuration = dict(search="", genre="", status="", year_from="", year_to="",
                         sort_field="title", descending=False)
    configuration.update(base)
    controls = [window.search, window.genre_filter, window.status_filter,
                window.year_from, window.year_to, window.sort_field, window.sort_direction]
    for control in controls:
        control.blockSignals(True)
    for name, value in configuration.items():
        set_control(window, name, value)
    for control in controls:
        control.blockSignals(False)
    window.state.sort_field = configuration["sort_field"]
    window.state.descending = configuration["descending"]
    window.refresh()


class PaintCounter(QObject):
    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Paint:
            self.count += 1
        return False


def flush_paint(app, window):
    app.processEvents()
    # repaint синхронно заканчивает реальный paintEvent видимой таблицы.
    window.repaint()
    window.table.viewport().repaint()
    app.processEvents()


def verify(window, source, expected):
    """Независимые предикаты, смежные пары и статистика; вне таймера."""
    text = expected.get("search", "").casefold()
    genre = expected.get("genre", "").casefold()
    status = expected.get("status", "")
    lower, upper = expected.get("year_from", ""), expected.get("year_to", "")
    wanted = {b.id for b in source
              if (text in b.title.casefold() or text in b.author.casefold())
              and (not genre or (b.genre or "").casefold() == genre)
              and (not status or b.status == status)
              and (not lower or b.year is not None and b.year >= int(lower))
              and (not upper or b.year is not None and b.year <= int(upper))}
    actual = window.model.books
    assert {b.id for b in actual} == wanted
    assert len(actual) == len(wanted) == window.model.rowCount()
    field = expected.get("sort_field", "title")
    descending = expected.get("descending", False)
    collator = QCollator(QLocale("ru_RU"))
    collator.setCaseSensitivity(Qt.CaseInsensitive)
    collator.setNumericMode(False)
    collator.setIgnorePunctuation(False)
    for left, right in zip(actual, actual[1:]):
        a, b = getattr(left, field), getattr(right, field)
        if a is None or b is None:
            order = (a is None) - (b is None)
        else:
            order = collator.compare(a, b) if field in ("title", "author") else (a > b) - (a < b)
            if descending:
                order = -order
        assert order <= 0
        if order == 0:
            assert UUID(left.id).int < UUID(right.id).int
    ratings = [b.rating for b in source if b.rating is not None]
    average = (Decimal(sum(ratings)) / len(ratings)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    assert window.statistics_label.text() == (
        f"Всего книг: 10000 | Не прочитана: {sum(b.status == 'unread' for b in source)} | "
        f"Читаю: {sum(b.status == 'reading' for b in source)} | "
        f"Прочитана: {sum(b.status == 'read' for b in source)} | "
        f"Средняя оценка: {str(average).replace('.', ',')}")
    return hashlib.sha256("\n".join(b.id for b in actual).encode()).hexdigest()


def run(output):
    assert sys.gettrace() is None, "Отключите отладчик/coverage"
    assert not any(key.startswith("COV_CORE") or key == "COVERAGE_PROCESS_START" for key in os.environ)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    source = fixture_books()
    for book in source:
        raw = {key: "" if value is None else str(value) for key, value in asdict(book).items()
               if key not in ("id", "added_at")}
        assert asdict(validate_book(raw)) == {key: value for key, value in asdict(book).items()
                                               if key not in ("id", "added_at")}
    fixture_json = json.dumps([asdict(b) for b in source], default=str, ensure_ascii=False, sort_keys=True)
    result = dict(seed=SEED, books=len(source), fixture_sha256=hashlib.sha256(fixture_json.encode()).hexdigest(),
                  runs_per_scenario=6, python=sys.version, qt=qVersion(), sqlite=sqlite3.sqlite_version,
                  os=platform.platform(), logical_cpus=os.cpu_count(),
                  processor=os.environ.get("PROCESSOR_IDENTIFIER"), qt_platform=app.platformName(),
                  measurement="single UI change to updated model and completed native viewport repaint; no coverage",
                  hardware_acceptance="OPEN: requires a separately documented 2-core/4GB/SSD control machine",
                  completed=False, scenarios=[])
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="mylibrary-performance-") as folder:
        path = Path(folder) / "library.sqlite3"
        catalog = Catalog(path)
        catalog.replace_all(source)
        catalog.close()
        for name, base, (changed, value) in scenarios():
            catalog = Catalog(path)
            window = MainWindow(catalog)
            window.show()
            window.raise_()
            counter = PaintCounter()
            window.table.viewport().installEventFilter(counter)
            flush_paint(app, window)
            times, hashes, paint_counts = [], [], []
            for repetition in range(6):
                prepare(window, base)
                flush_paint(app, window)
                if repetition == 0:
                    verify(window, source, base)
                before = counter.count
                started = perf_counter()
                if changed == "reset":
                    window.reset_button.click()
                else:
                    set_control(window, changed, value)
                flush_paint(app, window)
                times.append(perf_counter() - started)
                paint_counts.append(counter.count - before)
                assert paint_counts[-1] > 0
                expected = dict(base)
                if changed == "reset":
                    expected = {key: val for key, val in base.items() if key in ("sort_field", "descending")}
                else:
                    expected[changed] = value
                hashes.append(verify(window, source, expected))
            assert len(set(hashes)) == 1
            row = dict(scenario=name, base=base, changed_control=changed, value=value,
                       rows=window.model.rowCount(), seconds=times, maximum=max(times),
                       result_id_order_sha256=hashes[0], viewport_paint_events=paint_counts)
            result["scenarios"].append(row)
            result["maximum_seconds"] = max(item["maximum"] for item in result["scenarios"])
            result["all_measured_under_2_seconds"] = result["maximum_seconds"] <= 2
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"{name}: rows={row['rows']} seconds=" + ", ".join(f"{x:.6f}" for x in times), flush=True)
            window.close()
            catalog.close()
            window.deleteLater()
            app.processEvents()
    result["maximum_seconds"] = max(row["maximum"] for row in result["scenarios"])
    result["all_measured_under_2_seconds"] = result["maximum_seconds"] <= 2
    result["completed"] = True
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Verified {len(source)} books; {len(result['scenarios'])} scenarios x6; "
          f"maximum={result['maximum_seconds']:.6f}s; report={output}")
    assert result["all_measured_under_2_seconds"], "Измеренные действия превышают 2 секунды"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "verification" / "S13-performance.json")
    run(parser.parse_args().output)
