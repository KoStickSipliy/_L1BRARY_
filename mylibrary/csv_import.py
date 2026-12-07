"""Проверка CSV целиком. Каталог и окна здесь не используются."""

from dataclasses import dataclass
from pathlib import Path

from .csv_syntax import records, CsvSyntaxError
from .validation import validate_book, BookData, LABELS, ValidationError


MAX_BYTES = 20_971_520
MAX_RECORDS = 10_000


class _Cancelled(Exception):
    pass


@dataclass(frozen=True)
class CsvIssue:
    record_start: int
    field: str | None
    reason: str

    def __str__(self):
        location = f"Строка {self.record_start}"
        if self.field is not None:
            location += f", поле {self.field}"
        return f"{location}: {self.reason}"


@dataclass(frozen=True)
class CsvResult:
    books: tuple[BookData, ...]
    bytes_read: int
    record_count: int
    complete: bool = True
    errors: tuple[CsvIssue, ...] = ()
    total_errors: int | None = 0
    message: str = ""
    syntax_error: CsvSyntaxError | None = None
    cancelled: bool = False

    @property
    def ok(self):
        return self.complete and self.total_errors == 0 and not self.message

    @property
    def hidden_errors(self):
        return None if self.total_errors is None else self.total_errors - len(self.errors)

    @property
    def report(self):
        lines = [str(error) for error in self.errors]
        if self.message:
            lines.append(self.message)
        if self.complete and self.total_errors:
            lines.extend([f"Всего ошибок: {self.total_errors}", f"Скрыто ошибок: {self.hidden_errors}"])
        return "\n".join(lines)


def _cancel_result(read, count):
    return CsvResult((), read, count, complete=False, total_errors=None, cancelled=True,
                     message="Импорт отменён. Каталог не изменён")


def check_csv(path, progress=None, cancelled=None):
    path = Path(path)
    chunks = []
    read = 0

    def checkpoint(_offset=0):
        if cancelled is not None and cancelled():
            raise _Cancelled()

    try:
        checkpoint()
        size = path.stat().st_size
        if size > MAX_BYTES:
            return CsvResult((), 0, 0, complete=False, total_errors=None,
                             message="Размер CSV превышает 20 971 520 байт")
        if progress is not None:
            progress(0, size)
        with path.open("rb") as source:
            while True:
                checkpoint()
                chunk = source.read(65_536)
                if not chunk:
                    break
                read += len(chunk)
                if read > MAX_BYTES:
                    return CsvResult((), read, 0, complete=False, total_errors=None,
                                     message="Размер CSV превышает 20 971 520 байт")
                chunks.append(chunk)
                if progress is not None:
                    progress(read, size)
    except _Cancelled:
        return _cancel_result(read, 0)
    except OSError as error:
        return CsvResult((), read, 0, complete=False, total_errors=None, message=f"CSV {path}: {error}")
    content = b"".join(chunks)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return CsvResult((), len(content), 0, complete=False, total_errors=None,
                         message="Некорректная кодировка UTF-8")
    books, errors = [], []
    count = 0

    def scan_checkpoint(offset):
        if progress is not None:
            progress(read, size)
        checkpoint(offset)

    try:
        parsed = iter(records(text, checkpoint=scan_checkpoint))
        first = next(parsed, None)
        if first is None or len(first.fields) != 7 or set(first.fields) != set(LABELS):
            return CsvResult((), len(content), 0, complete=False, total_errors=None,
                             message="Заголовки CSV: ожидаются ровно title, author, year, genre, status, rating, note")
        header = first.fields
        for record in parsed:
            if record.blank:
                continue
            count += 1
            if count > MAX_RECORDS:
                return CsvResult((), len(content), count, complete=False, total_errors=None,
                                 message="Число записей CSV превышает 10 000")
            if len(record.fields) != 7:
                errors.append(CsvIssue(record.start_line, None,
                                       f"ожидается 7 полей, получено {len(record.fields)}"))
                continue
            try:
                books.append(validate_book(dict(zip(header, record.fields))))
            except ValidationError as error:
                for field in header:
                    if field in error.errors:
                        errors.append(CsvIssue(record.start_line, field, error.errors[field].partition(": ")[2]))
    except _Cancelled:
        return _cancel_result(read, count)
    except CsvSyntaxError as error:
        return CsvResult((), len(content), count, complete=False, errors=tuple(errors[:100]),
                         total_errors=None, syntax_error=error,
                         message=f"{error}\nПроверка остановлена из-за ошибки формата CSV")
    return CsvResult(tuple(books) if not errors else (), len(content), count,
                     errors=tuple(errors[:100]), total_errors=len(errors),
                     message="В файле нет книг для импорта" if count == 0 else "")
