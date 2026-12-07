# Этап 14: TDD запуска через BAT

Дата: 24.11.2026. Начат после gate этапа 13: 1042 passed, 100% строк/ветвей.
Контроль НФТ-03 на требуемом оборудовании остаётся открытым; переход к этапу 14
явно разрешён пользователем.

Область: [run.bat](../run.bat), [tests/test_launcher.py](../tests/test_launcher.py).
Для каждого правила тест написан и реально выполнен **до** соответствующего
изменения BAT. Код приложения и зависимости в этих циклах не менялись.

Тесты выполняют настоящий `cmd.exe` и временное окружение, созданное реальным
Python через `venv --without-pip`. В него копируется проверяемый BAT и помещается
маленький `mylibrary`, записывающий фактические cwd/интерпретатор/точку входа.
Личная база не открывается. Во всех сценариях BAT находится в папке с пробелами
и кириллицей, текущая папка другая, PATH содержит несуществующий каталог.

Все команды ниже выполнены из `MYLIBRARY`.

## S14L-01. Собственное окружение и независимость от cwd/PATH

Тест: `test_bat_launches_own_venv_from_other_cwd_with_broken_path`.
Исходное состояние: `run.bat` отсутствует.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_launcher.py::test_bat_launches_own_venv_from_other_cwd_with_broken_path -q
```

RED: код **1**, `1 error in 0.67s`; `FileNotFoundError` при попытке скопировать
отсутствующий `run.bat` в временную поставку. Это отсутствие проверяемого
артефакта, а не ошибка зависимостей/команды. [Фактический вывод](S14L-01-RED.txt).

Минимальная реализация: `@echo off`, `cd /d "%~dp0"`, запуск
`".venv\Scripts\python.exe" -m mylibrary`.

Повтор **той же команды**: код **0**, **1 passed in 1.78s**.
[GREEN](S14L-01-GREEN.txt). Проверены фактические путь интерпретатора,
папка выполнения и `__main__`.

## S14L-02. Отсутствие подготовленного окружения

Тест: `test_bat_reports_missing_environment_in_russian_and_fails`.
После подготовки временной поставки удаляется её `python.exe`.
Ожидаются ненулевой код, русское сообщение с указанием `README.md`,
приглашение закрыть окно клавишей; приложение не запускается.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_launcher.py::test_bat_reports_missing_environment_in_russian_and_fails -q
```

RED: код **1**, **1 failed in 1.05s** — русского сообщения нет, вместо него
сырое сообщение CMD о неизвестной команде. [Фактический вывод](S14L-02-RED.txt).

Минимальное изменение: явная проверка существования проектного Python,
русская инструкция, `pause >nul`, `exit /b 1`. Перед русскими строками включён
UTF-8 через полный путь `%SystemRoot%\System32\chcp.com`, чтобы не зависеть от
PATH; изменения переменных ограничены `setlocal`.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_launcher.py -q
```

Первый повтор: код **1**, **2 failed in 1.71s** — CMD неправильно разобрал
UTF-8 BAT с окончаниями LF. Ошибочный прогон сохранён как
[S14L-02-GREEN.txt](S14L-02-GREEN.txt), он **не считается GREEN**.

Исправление формата поставки: сохранить BAT как UTF-8 без BOM с CRLF.
Фактически выполненная команда:

```powershell
.venv\Scripts\python.exe -c "from pathlib import Path; p=Path('run.bat'); p.write_bytes(p.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))"
```

Повтор всего файла: код **0**, **2 passed in 2.12s**.
[Действительный GREEN](S14L-02-GREEN-crlf.txt).

## S14L-03. Ошибка приложения и сохранение кода возврата

Тест: `test_bat_keeps_application_error_code_and_russian_message`.
Временное приложение штатно возвращает `37`; BAT должен вернуть тот же код,
вывести русское сообщение с числом и оставить его видимым до нажатия клавиши.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_launcher.py::test_bat_keeps_application_error_code_and_russian_message -q
```

RED: код **1**, **1 failed in 1.96s** — код `37` уже сохраняется последней
командой, но русского сообщения об ошибке нет. [Фактический вывод](S14L-03-RED.txt).

Минимальная реализация: немедленно сохранить `%errorlevel%` в
`launcher_result`; при ненулевом значении показать русское сообщение и
`pause >nul`, затем `exit /b %launcher_result%`. BAT снова сохранён с CRLF
той же командой преобразования, приведённой выше.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_launcher.py -q
```

GREEN: код **0**, **3 passed in 2.67s**.
[Фактический вывод](S14L-03-GREEN.txt). Все три поведения проверены совместно,
пропусков нет. Дополнительный рефакторинг не потребовался.

Сам BAT запускает настоящее приложение; подмена пакета применяется только
в автоматических тестах поставки. Чистая установка, запуск настоящего Qt и
общий финальный gate описываются в общем протоколе этапа 14.
