import pytest

from mylibrary.import_control import ImportCancelled, ImportControl
from mylibrary.catalog import Catalog
from mylibrary.csv_import import check_csv
from mylibrary.import_control import add_checked_books


def test_cancellation_before_commit_is_observed_at_checkpoint():
    control = ImportControl()
    assert control.cancel()
    with pytest.raises(ImportCancelled):
        control.checkpoint()
    with pytest.raises(ImportCancelled):
        control.begin_commit()


def test_cancellation_after_commit_begins_is_refused():
    control = ImportControl()
    control.checkpoint()
    control.begin_commit()
    assert not control.cancel()
    control.checkpoint()


def test_cancellation_during_addition_rolls_back(tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\nC;D;;;;;\n", encoding="utf-8")
    checked = check_csv(source)
    assert checked.ok
    store = Catalog(tmp_path / "db")
    original = store.add({"title": "До", "author": "Автор"})
    control = ImportControl()
    def cancel_on_first(done, total):
        if done == 1:
            control.cancel()
    with pytest.raises(ImportCancelled):
        add_checked_books(store, checked.books, control, progress=cancel_on_first)
    assert store.all_books() == [original]
    store.close()


def test_successful_addition_announces_finalization_and_refuses_late_cancel(tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    control = ImportControl()
    late_cancel = []
    books = add_checked_books(store, check_csv(source).books, control,
                              finalizing=lambda: late_cancel.append(control.cancel()))
    assert late_cancel == [False]
    assert store.all_books() == books
    store.close()


def test_successful_addition_without_callbacks(tmp_path):
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    books = add_checked_books(store, check_csv(source).books, ImportControl())
    assert store.all_books() == books
    store.close()


def test_cancel_stops_metadata_creation_without_preparing_remaining_books(tmp_path, monkeypatch):
    from mylibrary import catalog
    source = tmp_path / "books.csv"
    source.write_text("title;author;year;genre;status;rating;note\nA;B;;;;;\nC;D;;;;;\n", encoding="utf-8")
    store = Catalog(tmp_path / "db")
    control = ImportControl()
    original_metadata = catalog.new_metadata
    calls = []
    def cancel_after_metadata():
        calls.append(1)
        control.cancel()
        return original_metadata()
    monkeypatch.setattr(catalog, "new_metadata", cancel_after_metadata)
    with pytest.raises(ImportCancelled):
        add_checked_books(store, check_csv(source).books, control)
    assert len(calls) == 1
    assert store.all_books() == []
    store.close()
