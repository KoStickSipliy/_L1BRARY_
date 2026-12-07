
## S10C-01-RED

ФТ-33/36: тест до реализации — BOM, точный заголовок, CRLF пустого каталога.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **1**.

```text
tmp_path = WindowsPath('C:/Users/linar/AppData/Local/Packages/OpenAI.Codex_2p2nqsd0c76g0/AC/#!sandbox.{071cc775-df7d-44bc-b5b1-453aded6a6f7}/Temp/pytest-of-linar/pytest-0/test_empty_export_has_bom_exac0')

    def test_empty_export_has_bom_exact_header_and_crlf(tmp_path):
>       from mylibrary.csv_export import export_csv
E       ModuleNotFoundError: No module named 'mylibrary.csv_export'

tests\test_csv_export.py:19: ModuleNotFoundError
=========================== short test summary info ===========================
FAILED tests/test_csv_export.py::test_empty_export_has_bom_exact_header_and_crlf
1 failed in 0.72s
```

## S10C-01-GREEN

Минимальная реализация: запись точного заголовка стандартным csv.writer без перевода LF на уровне файла.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **0**.

```text
.                                                                        [100%]
1 passed in 0.51s
```

## S10C-02-RED

ФТ-34/35: тесты до реализации записей: технические статусы, NULL, отсутствие метаданных, кавычки/разделители/внутренние LF.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **1**.

```text
E        +  where 0 = <function export_csv at 0x000001D708658180>(WindowsPath('C:/Users/linar/AppData/Local/Packages/OpenAI.Codex_2p2nqsd0c76g0/AC/#!sandbox.{3dc8e2f1-3660-4642-94ce-9ec276bd882e}/Temp/pytest-of-linar/pytest-0/test_missing_values_are_empty_0/empty_fields.csv'), [Book(title='Книга', author='Автор', year=None, genre=None, status='unread', rating=None, note=None, id='00000000-0000-4000-8000-000000000001', added_at=datetime.datetime(2020, 1, 1, 0, 0, tzinfo=datetime.timezone.utc))], <mylibrary.query.ViewState object at 0x000001D7085A5BA0>)
E        +    where <mylibrary.query.ViewState object at 0x000001D7085A5BA0> = ViewState()

tests\test_csv_export.py:46: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_csv_export.py::test_exact_record_bytes_and_escaping[unread]
FAILED tests/test_csv_export.py::test_exact_record_bytes_and_escaping[reading]
FAILED tests/test_csv_export.py::test_exact_record_bytes_and_escaping[read]
FAILED tests/test_csv_export.py::test_missing_values_are_empty_fields_without_metadata
4 failed, 1 passed in 0.82s
```

## S10C-02-GREEN

Минимальная реализация: csv.writer пишет семь пользовательских полей; None превращается в пустое поле, внутренние LF сохранены.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **0**.

```text
.....                                                                    [100%]
5 passed in 0.53s
```

## S10C-03-RED

ФТ-32/36: тесты до реализации выбора области, сортировки, последнего корректного фильтра и пустой выборки.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **1**.

```text
>       assert export_csv(path, [book()], view, selection=True) == 0
E       AssertionError: assert 1 == 0
E        +  where 1 = <function export_csv at 0x000002388F768860>(WindowsPath('C:/Users/linar/AppData/Local/Packages/OpenAI.Codex_2p2nqsd0c76g0/AC/#!sandbox.{30c96a29-aed5-4da0-b5ef-70b40e54c6b4}/Temp/pytest-of-linar/pytest-0/test_empty_selection_exports_h0/selection.csv'), [Book(title='Книга', author='Автор', year=None, genre=None, status='unread', rating=None, note=None, id='00000000-0000-4000-8000-000000000001', added_at=datetime.datetime(2020, 1, 1, 0, 0, tzinfo=datetime.timezone.utc))], <mylibrary.query.ViewState object at 0x000002388EAEF240>, selection=True)

tests\test_csv_export.py:82: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_csv_export.py::test_scope_current_sorting_and_last_valid_filters[False-expected0]
FAILED tests/test_csv_export.py::test_scope_current_sorting_and_last_valid_filters[True-expected1]
FAILED tests/test_csv_export.py::test_empty_selection_exports_header_only - A...
3 failed, 5 passed in 0.98s
```

## S10C-03-GREEN

Минимальная реализация: выборка использует исходный ViewState; для всего каталога пустые условия с тем же порядком. Исходное состояние не меняется.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **0**.

```text
........                                                                 [100%]
8 passed in 0.52s
```

## S10C-04-RED

ФТ-37: тесты до реализации пользовательской ошибки открытия/записи CSV.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **1**.

```text

    def test_write_error_after_open_is_wrapped(tmp_path, monkeypatch):
>       from mylibrary.csv_export import ExportError, export_csv
E       ImportError: cannot import name 'ExportError' from 'mylibrary.csv_export' (C:\Users\linar\Desktop\_KoStick_folder\__STUDY\_4_SEM\Тестирование ПО\Задание 3\MYLIBRARY\mylibrary\csv_export.py)

tests\test_csv_export.py:99: ImportError
=========================== short test summary info ===========================
FAILED tests/test_csv_export.py::test_write_error_contains_path_and_reason - ...
FAILED tests/test_csv_export.py::test_write_error_after_open_is_wrapped - Imp...
2 failed, 8 passed in 1.14s
```

## S10C-04-GREEN

Минимальная реализация: OSError при открытии, записи и закрытии оборачивается ExportError с путём и причиной; успех возвращается после закрытия файла.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py -q`. Код возврата: **0**.

```text
..........                                                               [100%]
10 passed in 0.49s
```

## S10C-05-SUPPLEMENTARY

ПР-15: дополнительный тест после реализации, не TDD: реальный экспорт-проверка CSV-вставка SQLite, все пользовательские поля равны; управляемые UUID/UTC новые.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_csv_export.py --cov=mylibrary.csv_export --cov-branch --cov-report=term-missing --cov-fail-under=100 -q`. Код возврата: **0**.

```text
=============================== tests coverage ================================
______________ coverage: platform win32, python 3.13.11-final-0 _______________

Name                      Stmts   Miss Branch BrPart  Cover   Missing
---------------------------------------------------------------------
mylibrary\csv_export.py      24      0      2      0   100%
---------------------------------------------------------------------
TOTAL                        24      0      2      0   100%
Required test coverage of 100% reached. Total coverage: 100.00%
11 passed in 1.05s
```
