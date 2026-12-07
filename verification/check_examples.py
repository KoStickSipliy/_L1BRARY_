"""Проверить примеры настоящих CSV; инструмент проверки, не код приложения."""

from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from mylibrary.csv_import import check_csv

good = check_csv(root / "examples" / "valid_books.csv")
bad = check_csv(root / "examples" / "invalid_author_newline.csv")
assert good.ok and len(good.books) == 2
assert good.books[1].author == "Аркадий Стругацкий; Борис Стругацкий"
assert "\n" not in good.books[1].author
assert bad.complete and not bad.ok and not bad.books and bad.total_errors == 1
assert bad.errors[0].field == "author" and bad.errors[0].record_start == 2
print(f"valid_books.csv: ok={good.ok}, books={len(good.books)}, bytes={good.bytes_read}")
print(f"invalid_author_newline.csv: {bad.report}")
