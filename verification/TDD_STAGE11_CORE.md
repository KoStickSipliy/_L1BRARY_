
## S11C-01-RED

ФТ-41/42: тесты до реализации: местное имя и UTF-8 JSON с точными ключами, null, UTC до секунды; пустой каталог.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **1**.

```text

    def test_write_backup_has_all_keys_types_and_exact_utc(tmp_path):
>       from mylibrary.backup import write_backup
E       ModuleNotFoundError: No module named 'mylibrary.backup'

tests\test_backup.py:44: ModuleNotFoundError
=========================== short test summary info ===========================
FAILED tests/test_backup.py::test_backup_name_uses_local_second_precision - M...
FAILED tests/test_backup.py::test_write_backup_has_all_keys_types_and_exact_utc
2 failed in 0.59s
```

## S11C-01-GREEN

Минимальная реализация: имя из местного datetime, JSON UTF-8 семи полей плюс UUID/UTC.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **0**.

```text
..                                                                       [100%]
2 passed in 0.35s
```

## S11C-02-RED

ФТ-43/45: до реализации чтения — валидные книги/пустой books, строгие типы корня/версии/массива/книги и точные наборы ключей.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **1**.

```text
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content11]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content12]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content13]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content14]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content15]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content16]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content17]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content18]
FAILED tests/test_backup.py::test_invalid_root_version_and_key_sets_are_rejected[content19]
21 failed, 2 passed in 0.96s
```

## S11C-02-GREEN

Минимальная реализация чтения объектов, строгой версии и наборов ключей; UTC разобран общим parse_utc, идентичность сохранена.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **0**.

```text
.......................                                                  [100%]
23 passed in 0.78s
```

## S11C-03-RED

ФТ-43: до реализации строгого парсинга — повреждённый/пустой JSON, запрещённые константы и повторные ключи корня/книги/вложенного объекта.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **1**.

```text

tests\test_backup.py:104: Failed
=========================== short test summary info ===========================
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{} trailing]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{"format_version":1,"format_version":1,"books":[]}]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{"format_version":1,"books":[],"books":[]}]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[text8]
6 failed, 27 passed in 1.24s
```

## S11C-03-RED-constants

Уточнение теста до реализации: NaN/Infinity именно в поле книги, чтобы отказ не сводился к неверному типу корня.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **1**.

```text
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{} trailing]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{"format_version":1,"format_version":1,"books":[]}]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[{"format_version":1,"books":[],"books":[]}]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[text8]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[text9]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[text10]
FAILED tests/test_backup.py::test_json_syntax_constants_and_duplicate_keys_are_rejected[text11]
9 failed, 27 passed in 1.27s
```

## S11C-03-GREEN

Минимальная реализация: object_pairs_hook отвергает дубли на любой глубине; parse_constant запрещает NaN/Infinity; синтаксическая ошибка JSON показана по-русски с позицией.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **0**.

```text
....................................                                     [100%]
36 passed in 0.77s
```

## S11C-04-RED

ФТ-43: до реализации типов полей — bool/float/string не int, строки/null, UUID/UTC и дубли UUID без учёта регистра.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **1**.

```text
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[year-value15]
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[rating-5]
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[rating-5.0]
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[rating-False]
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[rating-value19]
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[id-None]
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[id-1]
FAILED tests/test_backup.py::test_wrong_field_types_uuid_and_utc_are_rejected[id-not-uuid]
FAILED tests/test_backup.py::test_duplicate_uuid_is_case_insensitive - Failed...
24 failed, 41 passed in 1.96s
```

## S11C-04-GREEN

Минимальная реализация: строгие типы семи полей, общие parse_uuid/parse_utc; UUID сравниваются по значению, исходное написание остаётся.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **0**.

```text
.................................................................        [100%]
65 passed in 1.17s
```

## S11C-05-RED

ФТ-43/46,ПР-01/02/03: до реализации общей validation и normalized equality: обязательность/границы/Unicode/авторы/числа и ненормализованные строки; неверная последняя книга.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **1**.

```text
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[author-\u0418\u0432\u0430\u043d\u043e\u0432 ;\u041f\u0435\u0442\u0440\u043e\u0432]
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[author-\u0418\u0432\u0430\u043d\u043e\u0432;\u041f\u0435\u0442\u0440\u043e\u0432]
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[status-READ]
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[status-]
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[status- unread ]
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[genre-]
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[note-]
FAILED tests/test_backup.py::test_invalid_or_not_normalized_fields_are_rejected_without_fixing[note- \u041e\u0434\u043d\u0430\n\u0414\u0440\u0443\u0433\u0430\u044f ]
FAILED tests/test_backup.py::test_last_invalid_book_prevents_complete_result
34 failed, 65 passed in 2.68s
```

## S11C-05-GREEN

Минимальная реализация: единый validate_book и точное сравнение нормализованных данных с исходными; копия не меняется, результат только после проверки последней книги.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **0**.

```text
........................................................................ [ 72%]
...........................                                              [100%]
99 passed in 1.56s
```

## S11C-06-RED

ФТ-41/43/45: до реализации обработки файловых ошибок — чтение/открытие/запись, неверный UTF-8 и русская причина.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py -q`. Код возврата: **1**.

```text
    def fail(*args, **kwargs):
>       raise OSError("Отказ записи")
E       OSError: Отказ записи

tests\test_backup.py:200: OSError
=========================== short test summary info ===========================
FAILED tests/test_backup.py::test_file_read_and_write_errors_have_path_and_reason
FAILED tests/test_backup.py::test_invalid_utf8_is_reported_in_russian - Asser...
FAILED tests/test_backup.py::test_write_failure_after_open_is_not_success - O...
3 failed, 99 passed in 1.96s
```

## S11C-06-GREEN

Минимальная реализация: ошибки чтения/записи обёрнуты BackupError, неверный UTF-8 имеет русское сообщение; возврат успеха после закрытия файла.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py --cov=mylibrary.backup --cov-branch --cov-report=term-missing --cov-fail-under=100 -q`. Код возврата: **0**.

```text
=============================== tests coverage ================================
______________ coverage: platform win32, python 3.13.11-final-0 _______________

Name                  Stmts   Miss Branch BrPart  Cover   Missing
-----------------------------------------------------------------
mylibrary\backup.py      82      0     30      0   100%
-----------------------------------------------------------------
TOTAL                    82      0     30      0   100%
Required test coverage of 100% reached. Total coverage: 100.00%
102 passed in 2.27s
```

## S11C-07-SUPPLEMENTARY

После реализации, не TDD: каждый обязательный ключ, положительные Unicode/границы, 10001 книга и >20MiB; создание-восстановление SQLite полностью сохраняет поля/UUID/дату и очищает по пустой копии.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py --cov=mylibrary.backup --cov-branch --cov-report=term-missing --cov-fail-under=100 -q`. Код возврата: **0**.

```text
=============================== tests coverage ================================
______________ coverage: platform win32, python 3.13.11-final-0 _______________

Name                  Stmts   Miss Branch BrPart  Cover   Missing
-----------------------------------------------------------------
mylibrary\backup.py      82      0     30      0   100%
-----------------------------------------------------------------
TOTAL                    82      0     30      0   100%
Required test coverage of 100% reached. Total coverage: 100.00%
114 passed in 6.03s
```

## S11C-08-RED

Проверка дефекта: json.loads на глубине2000 реально выбрасывает RecursionError. Новый тест до исправления требует русскую BackupError вместо выхода исключения в GUI.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py::test_excessive_json_nesting_has_russian_backup_error -q`. Код возврата: **1**.

```text
>       with pytest.raises(BackupError, match="Слишком большая вложенность JSON"):
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       AssertionError: Regex pattern did not match.
E         Expected regex: 'Слишком большая вложенность JSON'
E         Actual message: 'Резервная копия C:\\Users\\linar\\AppData\\Local\\Packages\\OpenAI.Codex_2p2nqsd0c76g0\\AC\\#!sandbox.{01f77233-7bdd-4e80-8bbd-d4598f6b1ca9}\\Temp\\pytest-of-linar\\pytest-0\\test_excessive_json_nesting_ha0\\nested.plbackup: Корень: отсутствующие или неизвестные ключи либо неверный тип объекта'

tests\test_backup.py:269: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_backup.py::test_excessive_json_nesting_has_russian_backup_error
1 failed in 0.64s
```

## S11C-08-RED-corrected

Уточнение факта: начальный текст предыдущей записи ошибочно заявлял RecursionError глубины2000. Пробник показал:2000 разбирается и даёт корректный отказ по типу корня;10000 и100000 дают RecursionError. Тест исправлен до реализации на10000; этот RED проверяет именно выход RecursionError.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py::test_excessive_json_nesting_has_russian_backup_error -q`. Код возврата: **1**.

```text
        """
        try:
>           obj, end = self.scan_once(s, idx)
                       ^^^^^^^^^^^^^^^^^^^^^^
E           RecursionError: maximum recursion depth exceeded while decoding a JSON array from a unicode string

.python\cpython-3.13.11-windows-x86_64-none\Lib\json\decoder.py:361: RecursionError
=========================== short test summary info ===========================
FAILED tests/test_backup.py::test_excessive_json_nesting_has_russian_backup_error
1 failed in 0.64s
```

## S11C-08-GREEN

Минимальное исправление после доказанного RED: RecursionError парсера обёрнут в русскую BackupError. Полный набор ядра с покрытием.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_backup.py --cov=mylibrary.backup --cov-branch --cov-report=term-missing --cov-fail-under=100 -q`. Код возврата: **0**.

```text
=============================== tests coverage ================================
______________ coverage: platform win32, python 3.13.11-final-0 _______________

Name                  Stmts   Miss Branch BrPart  Cover   Missing
-----------------------------------------------------------------
mylibrary\backup.py      84      0     30      0   100%
-----------------------------------------------------------------
TOTAL                    84      0     30      0   100%
Required test coverage of 100% reached. Total coverage: 100.00%
115 passed in 5.43s
```
