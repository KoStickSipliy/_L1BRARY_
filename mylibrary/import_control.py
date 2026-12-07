"""Согласование отмены импорта и начала фиксации между потоками."""

from threading import Lock


class ImportCancelled(Exception):
    pass


class ImportControl:
    def __init__(self):
        self._lock = Lock()
        self._cancelled = False
        self._committing = False

    def cancel(self):
        with self._lock:
            if self._committing:
                return False
            self._cancelled = True
            return True

    def checkpoint(self):
        with self._lock:
            if self._cancelled:
                raise ImportCancelled()

    def begin_commit(self):
        with self._lock:
            if self._cancelled:
                raise ImportCancelled()
            self._committing = True


def add_checked_books(catalog, books, control, progress=None, finalizing=None):
    """Записать проверенные книги, проверяя отмену до начала COMMIT."""
    def added(done, total):
        if progress is not None:
            progress(done, total)
        control.checkpoint()

    def before_commit():
        control.begin_commit()
        if finalizing is not None:
            finalizing()

    control.checkpoint()
    return catalog.add_checked(books, progress=added, before_commit=before_commit)
