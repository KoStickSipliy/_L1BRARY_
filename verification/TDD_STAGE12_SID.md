# TDD этапа 12: SID пользователя Windows

Дата: 24.11.2026. Независимый компонент единственного экземпляра. Все проверки
выполняются из MYLIBRARY проектным Python 3.13.11. Проверки после реализации
отмечаются отдельно. Полные фактические выводы сохраняются рядом как S12W*.txt.

## S12W-01-RED

НФТ-09: отсутствующий SID-компонент; настоящий SID должен совпасть с независимой командой whoami.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py::test_current_user_sid_matches_independent_windows_whoami -q`. Код возврата: **1**.

Фактический вывод: [S12W-01-RED.txt](S12W-01-RED.txt).

```text
F                                                                        [100%]
================================== FAILURES ===================================
__________ test_current_user_sid_matches_independent_windows_whoami ___________

    def test_current_user_sid_matches_independent_windows_whoami():
>       from mylibrary.windows_identity import current_user_sid
E       ModuleNotFoundError: No module named 'mylibrary.windows_identity'

tests\test_windows_identity.py:10: ModuleNotFoundError
=========================== short test summary info ===========================
FAILED tests/test_windows_identity.py::test_current_user_sid_matches_independent_windows_whoami
1 failed in 0.40s
```

## S12W-01-GREEN

Минимальная реализация нативного SID с точными x64-прототипами и освобождением строки/токена.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py::test_current_user_sid_matches_independent_windows_whoami -q`. Код возврата: **0**.

Фактический вывод: [S12W-01-GREEN.txt](S12W-01-GREEN.txt).

```text
.                                                                        [100%]
1 passed in 0.17s
```

## S12W-02-RED

Отказ OpenProcessToken должен давать русскую IdentityError и не использовать неоткрытый токен.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py::test_open_token_failure_has_russian_error_without_using_or_closing_token -q`. Код возврата: **1**.

Фактический вывод: [S12W-02-RED.txt](S12W-02-RED.txt).

```text
    def test_open_token_failure_has_russian_error_without_using_or_closing_token(native):
        from mylibrary.windows_identity import IdentityError, current_user_sid
    
        native.failure = "open"
>       with pytest.raises(IdentityError, match="пользователя Windows.*5"):
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       Failed: DID NOT RAISE IdentityError

tests\test_windows_identity.py:83: Failed
=========================== short test summary info ===========================
FAILED tests/test_windows_identity.py::test_open_token_failure_has_russian_error_without_using_or_closing_token
1 failed in 0.36s
```

## S12W-02-GREEN

Проверяется BOOL OpenProcessToken; при отказе токен не используется.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py -q`. Код возврата: **0**.

Фактический вывод: [S12W-02-GREEN.txt](S12W-02-GREEN.txt).

```text
..                                                                       [100%]
2 passed in 0.19s
```

## S12W-03-RED

Отказ запроса размера TOKEN_USER не должен продолжать чтение; открытый токен закрывается.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py::test_token_size_failure_closes_open_handle_and_reports_error -q`. Код возврата: **1**.

Фактический вывод: [S12W-03-RED.txt](S12W-03-RED.txt).

```text
    def test_token_size_failure_closes_open_handle_and_reports_error(native):
        from mylibrary.windows_identity import IdentityError, current_user_sid
    
        native.failure = "size"
>       with pytest.raises(IdentityError, match="пользователя Windows.*5"):
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       Failed: DID NOT RAISE IdentityError

tests\test_windows_identity.py:93: Failed
=========================== short test summary info ===========================
FAILED tests/test_windows_identity.py::test_token_size_failure_closes_open_handle_and_reports_error
1 failed in 0.36s
```

## S12W-03-GREEN

Первый GetTokenInformation допускает только ожидаемый ERROR_INSUFFICIENT_BUFFER 122.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py -q`. Код возврата: **0**.

Фактический вывод: [S12W-03-GREEN.txt](S12W-03-GREEN.txt).

```text
...                                                                      [100%]
3 passed in 0.18s
```

## S12W-04-RED

Неуспешное чтение TOKEN_USER не должно возвращать SID; токен закрывается.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py::test_token_read_failure_closes_handle_without_converting_sid -q`. Код возврата: **1**.

Фактический вывод: [S12W-04-RED.txt](S12W-04-RED.txt).

```text
    def test_token_read_failure_closes_handle_without_converting_sid(native):
        from mylibrary.windows_identity import IdentityError, current_user_sid
    
        native.failure = "information"
>       with pytest.raises(IdentityError, match="пользователя Windows.*5"):
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       Failed: DID NOT RAISE IdentityError

tests\test_windows_identity.py:104: Failed
=========================== short test summary info ===========================
FAILED tests/test_windows_identity.py::test_token_read_failure_closes_handle_without_converting_sid
1 failed in 0.43s
```

## S12W-04-GREEN

Проверяется результат второго GetTokenInformation; finally закрывает токен.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py -q`. Код возврата: **0**.

Фактический вывод: [S12W-04-GREEN.txt](S12W-04-GREEN.txt).

```text
....                                                                     [100%]
4 passed in 0.22s
```

## S12W-05-RED

Отказ преобразования SID должен дать IdentityError и закрыть токен без использования выходной строки.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py::test_sid_conversion_failure_closes_token_without_freeing_unallocated_output -q`. Код возврата: **1**.

Фактический вывод: [S12W-05-RED.txt](S12W-05-RED.txt).

```text
    def test_sid_conversion_failure_closes_token_without_freeing_unallocated_output(native):
        from mylibrary.windows_identity import IdentityError, current_user_sid
    
        native.failure = "convert"
>       with pytest.raises(IdentityError, match="пользователя Windows.*5"):
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       Failed: DID NOT RAISE IdentityError

tests\test_windows_identity.py:115: Failed
=========================== short test summary info ===========================
FAILED tests/test_windows_identity.py::test_sid_conversion_failure_closes_token_without_freeing_unallocated_output
1 failed in 0.36s
```

## S12W-05-GREEN

Проверяется результат ConvertSidToStringSidW; локальная строка освобождается лишь после успешного выделения.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py -q`. Код возврата: **0**.

Фактический вывод: [S12W-05-GREEN.txt](S12W-05-GREEN.txt).

```text
.....                                                                    [100%]
5 passed in 0.24s
```

## S12W-FINAL

Дополнительные проверки уже реализованных очистки и ctypes-прототипов явно не TDD. Полный SID-набор и покрытие исполняемого модуля.

Команда: `.venv\Scripts\python.exe -X utf8 -m pytest tests/test_windows_identity.py --cov=mylibrary.windows_identity --cov-branch --cov-report=term-missing --cov-fail-under=100 -q`. Код возврата: **0**.

Фактический вывод: [S12W-FINAL.txt](S12W-FINAL.txt).

```text
.......                                                                  [100%]
=============================== tests coverage ================================
______________ coverage: platform win32, python 3.13.11-final-0 _______________

Name                            Stmts   Miss Branch BrPart  Cover   Missing
---------------------------------------------------------------------------
mylibrary\windows_identity.py      44      0      8      0   100%
---------------------------------------------------------------------------
TOTAL                              44      0      8      0   100%
Required test coverage of 100% reached. Total coverage: 100.00%
7 passed in 0.43s
```
