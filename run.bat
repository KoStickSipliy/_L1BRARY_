@echo off
setlocal
"%SystemRoot%\System32\chcp.com" 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Не найдено окружение .venv. Выполните подготовку по README.md.
    echo Нажмите любую клавишу, чтобы закрыть окно.
    pause >nul
    exit /b 1
)
".venv\Scripts\python.exe" -m mylibrary
set "launcher_result=%errorlevel%"
if not "%launcher_result%"=="0" (
    echo Приложение завершилось с ошибкой. Код: %launcher_result%
    echo Нажмите любую клавишу, чтобы закрыть окно.
    pause >nul
)
exit /b %launcher_result%
