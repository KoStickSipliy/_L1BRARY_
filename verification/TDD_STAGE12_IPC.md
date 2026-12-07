# Этап 12: локальный единственный экземпляр — фактический журнал TDD

Дата: 24.11.2026. Реализация начата только после сообщения root об успешном gate этапа 11: 964 passed, 100% строк и ветвей. Владение: `mylibrary/single_instance.py`, `tests/test_single_instance.py`, данный журнал и `S12I*`. Отдельный SID-компонент делегирован субагенту; его честные циклы находятся в [TDD_STAGE12_SID.md](TDD_STAGE12_SID.md).

Команды ниже выполнялись из `MYLIBRARY` в PowerShell. `P` в таблице обозначает точный префикс `.venv/Scripts/python.exe -X utf8 -m pytest`. При каждом запуске stdout/stderr перенаправлялись в указанный файл, затем фиксировался `$LASTEXITCODE`, вывод читался `Get-Content <файл> -Encoding UTF8`, команда завершалась `exit $result`. Например:

```powershell
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_single_instance.py -q *> verification/S12I-01-RED.txt
$result=$LASTEXITCODE
Get-Content verification/S12I-01-RED.txt -Encoding UTF8
exit $result
```

## Инфраструктура Windows и сохранённые неудачные запуски

Sandbox запрещает создание настоящего Windows named pipe с `UserAccessOption`: диагностический `QLocalServer.listen()` вернул `False`, `UnknownSocketError`, `QLocalServerPrivate::addListener: Отказано в доступе.` Поэтому все последующие настоящие IPC-запуски выполнены через `exec_command(sandbox_permissions="require_escalated")`. Автоматическое разрешение получено; доступ Qt к каналу оставлен только текущему пользователю. Ошибка sandbox не выдаётся за RED поведения приложения. [Исходный неуспех](S12I-02-RED.txt).

## Реальные циклы

| Цикл | Правило и исходное состояние | RED: точная команда после P, реальный результат | Минимальная реализация | GREEN: точная команда после P, реальный результат |
|---|---|---|---|---|
| S12I-01 | НФТ-09/D-08: один SID даёт одно имя pipe/lock, другой SID — другое; первый удерживает lock, `close()` освобождает его. Модуля ещё нет. | `tests/test_single_instance.py -q` → [S12I-01-RED.txt](S12I-01-RED.txt), exit 1, 1 failed: `ModuleNotFoundError` отсутствующего модуля. | QObject guard, SHA-256 SID, QLockFile с `staleLockTime(0)`, QLocalServer с `UserAccessOption`, захват и освобождение. | `tests/test_single_instance.py -q` → [S12I-01-GREEN.txt](S12I-01-GREEN.txt), exit 0, 1 passed. |
| S12I-02 | НФТ-09: неполный запрос не активирует; после полной `activate\n` приходит ровно один сигнал и `ok\n`. До изменения сервер слушает, но не принимает команды. | `tests/test_single_instance.py::test_pipe_accepts_activation_after_complete_line_and_acknowledges -q` вне sandbox → [S12I-02-RED-unsandboxed.txt](S12I-02-RED-unsandboxed.txt), exit 1, 1 failed: ACK не получен за 5s. | `newConnection`, чтение целой строки, сигнал, ACK, отключение сокета. | Первый `tests/test_single_instance.py -q` дал оба успешных теста, но реальный exit -1073741819 при освобождении Qt: [S12I-02-GREEN.txt](S12I-02-GREEN.txt). Native-повтор `tests/test_single_instance.py -q -p no:faulthandler --gui-real` также завершился access violation: [S12I-02-GREEN-native.txt](S12I-02-GREEN-native.txt). Исправление: явно отсоединить обработчики readyRead/disconnected перед deleteLater. Повтор `tests/test_single_instance.py -q` → [S12I-02-GREEN-lifecycle.txt](S12I-02-GREEN-lifecycle.txt), exit 0, 2 passed. Первые два прогона не считаются GREEN. |
| S12I-03 | НФТ-09: по умолчанию настоящий SID Windows и LOCALAPPDATA; ошибка SID/каталога даёт понятную InstanceError. В модуле ещё нет получения SID/стандартного каталога. | `tests/test_single_instance.py -k 'default_identity or sid_and_directory' -q` → [S12I-03-RED.txt](S12I-03-RED.txt), exit 1, 2 failed: отсутствует current_user_sid. | Реэкспорт SID-функции, стандартный пользовательский каталог, создание папки, преобразование IdentityError/OSError в InstanceError. | `tests/test_single_instance.py -q` → [S12I-03-GREEN.txt](S12I-03-GREEN.txt), exit 0, 4 passed. Позже проверка default SID оставлена без listen, чтобы тесты не занимали реальный пользовательский pipe во время ручной проверки; все слушающие тесты используют отдельные SID/папки. |
| S12I-04 | Отказ listen должен освобождать lock, ошибки прав/диска — сообщаться без запуска сервера. Исходная реализация игнорирует результаты. | `tests/test_single_instance.py -k 'listen_failure or lock_io' -q` → [S12I-04-RED.txt](S12I-04-RED.txt), exit 1, 3 failed: не возникла ожидаемая InstanceError. | Проверка listen/lock.error(), освобождение lock при отказе listen. | `tests/test_single_instance.py -q` → [S12I-04-GREEN.txt](S12I-04-GREEN.txt), exit 0, 7 passed. |
| S12I-05 | НФТ-09: настоящий вторичный процесс должен доставить сигнал/дождаться ACK и завершиться; штатное закрытие допускает следующий первичный. Ранее вторичный возвращал None без сигнала. | `tests/test_single_instance.py::test_real_secondary_exits_after_ack_and_normal_close_allows_restart -q` → [S12I-05-RED.txt](S12I-05-RED.txt), exit 1, 1 failed: файл фактической обработки активации отсутствует. | Клиент QLocalSocket, команда, ожидание ACK, False только после правильного ACK; при отказе InstanceError. | `tests/test_single_instance.py -q` → [S12I-05-GREEN.txt](S12I-05-GREEN.txt), exit 0, 8 passed. |
| S12I-06 | НФТ-09: старт между lock и listen ждёт готовности; смерть владельца допускает переход ожидающего процесса в первичный. Исходная реализация пробует подключиться один раз. | `tests/test_single_instance.py -k 'between_lock' -q` → [S12I-06-RED.txt](S12I-06-RED.txt), exit 1, 1 failed/1 passed: обнаружена недостаточная синхронизация самого теста. Добавлен marker `starting` перед acquire, затем та же команда → [S12I-06-RED-synchronized.txt](S12I-06-RED-synchronized.txt), exit 1, 2 failed: вторичные процессы преждевременно завершились с InstanceError. | Ограниченный monotonic timeout, повторы начиная с tryLock, краткий sleep только во вторичном процессе; stale-проверку выполняет Qt, чужой lock вручную не удаляется. | `tests/test_single_instance.py -q` → [S12I-06-GREEN.txt](S12I-06-GREEN.txt), exit 0, 10 passed. |
| S12I-07 | НФТ-09: Windows foreground-разрешение должно передаваться PID владельца перед отправкой команды. Ранее API не вызывался. | `tests/test_single_instance.py::test_secondary_grants_foreground_to_owner_before_activation -q` → [S12I-07-RED.txt](S12I-07-RED.txt), exit 1, 1 failed: перед write список вызовов allow пуст. | PID из getLockInfo, AllowSetForegroundWindow с DWORD/BOOL и use_last_error; отказ права не создаёт второй экземпляр, обычная Qt-активация остаётся доступной. | `tests/test_single_instance.py -q` → [S12I-07-GREEN.txt](S12I-07-GREEN.txt), exit 0, 11 passed. |

## Дополнительные проверки после реализации — не TDD

Добавлены: три повтора одновременного старта двух настоящих процессов через общий барьер; kill уже слушающего владельца и следующий старт; таймаут связи с живым владельцем без кражи lock; отсутствие ложного успеха при неправильном/отсутствующем ACK; неизвестная/незавершённая команда и закрытие с подключённым клиентом. Настоящий silent-server отдельно доказывает, что одно успешное соединение без ACK не считается успешным вторичным запуском.

Первый запуск дополнительных тестов завершился ошибкой сбора из-за зарезервированного pytest-имени параметра `request`: [S12I-coverage-initial.txt](S12I-coverage-initial.txt), exit 2. Параметр переименован в `payload`; это исправление теста, не RED приложения.

Команда после переименования:

```powershell
$env:COVERAGE_FILE='verification/.coverage-S12I'
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_single_instance.py --cov=mylibrary.single_instance --cov-branch --cov-report=term-missing --cov-report=json:verification/S12I-coverage.json --cov-fail-under=100 -q
```

[S12I-coverage-corrected.txt](S12I-coverage-corrected.txt): exit 0, **22 passed**, 100% строк/ветвей модуля. Порог не снижался, исключения покрытия не добавлялись.

Итог после silent-server и SID-компонента:

```powershell
$env:COVERAGE_FILE='verification/.coverage-S12I'
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_single_instance.py tests/test_windows_identity.py --cov=mylibrary.single_instance --cov=mylibrary.windows_identity --cov-branch --cov-report=term-missing --cov-report=json:verification/S12I-coverage.json --cov-fail-under=100 -q
```

[S12I-FINAL.txt](S12I-FINAL.txt): exit 0, **30 passed за 18,76s**, 0 failed/skipped; `single_instance.py` — **91 строка, 28 ветвей, 100%**; `windows_identity.py` — **44 строки, 8 ветвей, 100%**. [JSON покрытия](S12I-coverage.json). Все subprocess-тесты используют временные каталоги и отдельные тестовые имена, пользовательский Catalog не открывается.

## Принятые технические решения и границы проверки

- Идентичность pipe — стабильный SHA-256 SID текущего пользователя; lock с тем же digest в пользовательском каталоге. UserAccessOption устанавливается до listen. Никаких TCP/HTTP вызовов.
- Повтор acquire на собственном guard возвращает True без повторной рекурсивной блокировки QLockFile. close идемпотентен.
- Сервер выдаёт ACK после синхронного сигнала активации. Единственный процесс, получивший lock, может открыть Catalog; точка входа и этот порядок проверены root отдельно.
- Время ожидания ограничено; одиночная попытка connect/read может добавить до 300ms к настроенному общему сроку. Если живой владелец не отвечает, второй сообщает об ошибке и не создаёт рабочее окно.
- Не вызывается removeStaleLockFile после неудачного соединения: это мог бы быть живой процесс между захватом lock и listen. Нормальный/crash recovery доказан реальными процессами на текущем Windows-компьютере `LINARDESKTOP`.
- Qt документирует ограничение stale-проверки на Windows с не-ASCII hostname; текущий компьютер имеет ASCII hostname. Нельзя выдавать текущие запуски за проверку других имён компьютера.
- Настоящая активация main/modal/minimized HWND, клавиатура, русификация, офлайн-запуск, полный пакет и общий gate этапа 12 выполняются root. Этот журнал их не объявляет проведёнными.

Технические первоисточники: [Qt QLockFile 6.10](https://doc.qt.io/qt-6.10/qlockfile.html), [Qt QLocalServer 6.10](https://doc.qt.io/qt-6.10/qlocalserver.html), [Qt QLocalSocket 6.10](https://doc.qt.io/qt-6.10/qlocalsocket.html), [AllowSetForegroundWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-allowsetforegroundwindow). Использованы для проверки поведения Qt/Windows, версия окружения не менялась.
