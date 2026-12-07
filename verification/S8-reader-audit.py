"""Независимый сквозной CSV-аудит после реализации, не TDD программы."""

import codecs
import csv
import io
import itertools
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mylibrary.csv_import import check_csv
from mylibrary.validation import LABELS, validate_book


raws = [
    {'title': ' \ufeffНазвание "книга"; текст😀 ', 'author': ' Первый ; Второй ',
     'year': '0005', 'genre': '\ufffeРоман', 'status': ' ReAd ', 'rating': '005',
     'note': ' 😀A\u00a0B\u2028C\u2029D\nE\r\nF\rG\ufeff\ufdd0\ufffe '},
    {'title': ' Е\u0308ж ', 'author': 'Автор', 'year': '', 'genre': '',
     'status': '', 'rating': '', 'note': ''},
]
expected = tuple(validate_book(raw) for raw in raws)


def row(values, *, quote_all=False):
    target = io.StringIO(newline='')
    writer = csv.writer(target, delimiter=';', lineterminator='\r\n',
                        quoting=csv.QUOTE_ALL if quote_all else csv.QUOTE_MINIMAL)
    writer.writerow(values)
    return target.getvalue()[:-2]


count = 0
with TemporaryDirectory(prefix='personal-library-csv-audit-') as folder:
    path = Path(folder) / 'книги с пробелами.csv'
    for index, header in enumerate(itertools.permutations(LABELS)):
        mode = index % 4
        body = row(header, quote_all=mode == 0) + ('\n' if mode % 2 else '\r\n')
        body += row([raws[0][field] for field in header], quote_all=mode == 1)
        body += '\r\n\n \t\n'
        body += row([raws[1][field] for field in header], quote_all=mode == 3)
        if mode == 2:
            body += '\n'
        content = (codecs.BOM_UTF8 if mode >= 2 else b'') + body.encode('utf-8')
        path.write_bytes(content)
        result = check_csv(path)
        assert result.ok and result.complete, (header, result.report)
        assert result.books == expected, (header, result.books, expected)
        assert result.record_count == 2, (header, result.record_count)
        assert result.bytes_read == len(content), (header, result.bytes_read, len(content))
        count += 1
print(f'Complete CSV reader audit: {count} header permutations, 0 differences')
print('Checked: UTF-8/BOM, quoted headers, mixed CRLF/LF, empty lines, Unicode, authors, normalization, NULL')
