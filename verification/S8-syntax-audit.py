"""Независимая проверка готового парсера; инфраструктура, не TDD программы."""

import csv
import io
import itertools
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mylibrary.csv_syntax import records, CsvSyntaxError
from mylibrary.validation import WHITE_SPACE


# Независимая декларативная грамматика; одиночный CR разрешён только в кавычках.
field = r'(?:[^";\r\n]*|"(?:[^"]|"")*")'
record = field + '(?:;' + field + ')*'
grammar = re.compile('(?:' + record + r'(?:\r\n|\n))*(?:' + record + ')?')
count = 0
for length in range(8):
    for characters in itertools.product('a;"\n\r', repeat=length):
        source = ''.join(characters)
        expected = grammar.fullmatch(source) is not None
        try:
            parsed = list(records(source))
            accepted = True
        except CsvSyntaxError:
            parsed = []
            accepted = False
        assert accepted == expected, ('grammar', repr(source), expected, accepted)
        if accepted:
            standard = [row or [''] for row in csv.reader(
                io.StringIO(source, newline=''), delimiter=';', strict=True)]
            assert [row.fields for row in parsed] == standard, ('fields', repr(source))
            previous_end = 0
            for row in parsed:
                prefix = source[:previous_end]
                expected_line = 1 + prefix.count('\r') + prefix.count('\n') - prefix.count('\r\n')
                assert row.start_line == expected_line, ('line', repr(source), row)
                assert previous_end < row.end_offset <= len(source), ('offset', repr(source), row)
                raw = source[previous_end:row.end_offset]
                assert row.blank == (not raw.strip(WHITE_SPACE)), ('blank', repr(source), row)
                previous_end = row.end_offset
            assert not parsed or previous_end == len(source), ('final offset', repr(source))
        count += 1
print(f'Exhaustive syntax audit: {count} inputs, 0 differences')
print('Checked: grammar, fields, physical start lines, offsets, blank flags')
