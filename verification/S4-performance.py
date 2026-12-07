"""Предварительный воспроизводимый замер чистой логики, НЕ приёмка НФТ-03."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import platform
import random
import sqlite3
import sys
from time import perf_counter
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QCollator, QLocale, Qt, qVersion
from mylibrary.catalog import Book
from mylibrary.query import ViewState, genres, statistics


seed = 20261118
rng = random.Random(seed)
titles = ["Мастер", "Ёлка", "Елка", "Книга 10", "Книга 2", "A", "А", "аб", "а-б"]
authors = ["Михаил Булгаков", "Аркадий Стругацкий; Борис Стругацкий", "Straße", "Автор"]
books = [Book(title=f"{titles[i % len(titles)]} {i % 101}", author=authors[i % 4],
              year=[None, 1, 1900, 1967, 2000, 2026][i % 6],
              genre=[None, "Роман", "РОМАН", "Все", "Всё", "Фантастика"][i % 6],
              status=["unread", "reading", "read"][i % 3],
              rating=[None, 1, 2, 3, 4, 5][i % 6],
              id=str(UUID(int=i + 1)),
              added_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=i % 300))
         for i in range(10000)]
rng.shuffle(books)
initial_ids = [item.id for item in books]
collator = QCollator(QLocale("ru_RU"))
collator.setCaseSensitivity(Qt.CaseInsensitive)
collator.setNumericMode(False)
collator.setIgnorePunctuation(False)


def ordered(left, right, field, descending):
    a, b = getattr(left, field), getattr(right, field)
    if a is None or b is None:
        result = (a is None) - (b is None)
    elif field in ("title", "author"):
        result = collator.compare(a, b)
        result = -result if descending else result
    else:
        result = (a > b) - (a < b)
        result = -result if descending else result
    if result == 0:
        result = (UUID(left.id).int > UUID(right.id).int) - (UUID(left.id).int < UUID(right.id).int)
    return result <= 0


scenarios = [
    ("search-title-common", {"search": "книга"}, lambda b: "книга" in b.title.casefold()),
    ("search-title-rare", {"search": "Мастер 100"}, lambda b: "мастер 100" in b.title.casefold()),
    ("search-author", {"search": "БОРИС"}, lambda b: "борис" in b.author.casefold()),
    ("search-none", {"search": "нет совпадений"}, lambda b: False),
    ("genre", {"genre": "роман"}, lambda b: (b.genre or "").casefold() == "роман"),
    ("status", {"status": "read"}, lambda b: b.status == "read"),
    ("year-lower", {"year_from": "1967"}, lambda b: b.year is not None and b.year >= 1967),
    ("year-upper", {"year_to": "1967"}, lambda b: b.year is not None and b.year <= 1967),
    ("year-both", {"year_from": "1900", "year_to": "2000"}, lambda b: b.year is not None and 1900 <= b.year <= 2000),
    ("combined", {"search": "елка", "genre": "роман", "status": "read", "year_from": "1900", "year_to": "2026"},
     lambda b: "елка" in b.title.casefold() and (b.genre or "").casefold() == "роман"
               and b.status == "read" and b.year is not None and 1900 <= b.year <= 2026),
]
results = []
for name, filters, predicate in scenarios:
    expected_ids = {b.id for b in books if predicate(b)}
    times = []
    state = ViewState()
    for repetition in range(6):
        started = perf_counter()
        assert state.set_filters(**filters) is None
        actual = state.select(books)
        times.append(perf_counter() - started)
        assert {b.id for b in actual} == expected_ids
        assert all(ordered(a, b, "title", False) for a, b in zip(actual, actual[1:]))
    results.append(dict(scenario=name, rows=len(expected_ids), seconds=times, maximum=max(times)))

for field in ("title", "author", "year", "rating", "added_at"):
    for descending in (False, True):
        state = ViewState()
        times = []
        for repetition in range(6):
            started = perf_counter()
            state.sort_field, state.descending = field, descending
            actual = state.select(books)
            times.append(perf_counter() - started)
            assert {b.id for b in actual} == set(initial_ids)
            assert all(ordered(a, b, field, descending) for a, b in zip(actual, actual[1:]))
        results.append(dict(scenario=f"sort-{field}-{'desc' if descending else 'asc'}", rows=len(actual), seconds=times, maximum=max(times)))

state = ViewState()
state.sort_field, state.descending = "rating", True
times = []
for repetition in range(6):
    state.set_filters(search="нет совпадений")
    started = perf_counter()
    state.reset()
    actual = state.select(books)
    times.append(perf_counter() - started)
    assert {b.id for b in actual} == set(initial_ids)
    assert all(ordered(a, b, "rating", True) for a, b in zip(actual, actual[1:]))
results.append(dict(scenario="reset-preserving-sort", rows=len(actual), seconds=times, maximum=max(times)))

assert [item.id for item in books] == initial_ids
assert set(genres(books)) == {"Роман", "Все", "Всё", "Фантастика"}
stats = statistics(books)
assert (stats.total, stats.unread + stats.reading + stats.read) == (10000, 10000)
report = dict(seed=seed, books=10000, runs_per_scenario=6,
              scope="Pure logic only; no coverage, no QWidget/painting; not NFR-03 acceptance",
              python=sys.version, qt=qVersion(), sqlite=sqlite3.sqlite_version,
              os=platform.platform(), logical_cpus=os.cpu_count(),
              processor=os.environ.get("PROCESSOR_IDENTIFIER", "unknown"),
              scenarios=results, maximum_seconds=max(item["maximum"] for item in results))
target = Path(__file__).with_suffix(".json")
target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Verified 10000 books, {len(results)} scenarios x6 (first +5 repeats)")
for row in results:
    print(row["scenario"], "rows=", row["rows"], "seconds=", ", ".join(f"{x:.6f}" for x in row["seconds"]))
print(f"Maximum {report['maximum_seconds']:.6f}s; report {target.name}")
assert report["maximum_seconds"] < 2, "Preliminary performance needs improvement"
