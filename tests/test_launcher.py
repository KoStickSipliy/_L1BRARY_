"""TDD BAT-поставки: настоящий cmd.exe/venv, без личной библиотеки."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def launcher_project(tmp_path):
    project = tmp_path / "Учебная библиотека с пробелами"
    project.mkdir()
    shutil.copyfile(ROOT / "run.bat", project / "run.bat")
    created = subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", str(project / ".venv")],
        capture_output=True, text=True, encoding="utf-8", timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert created.returncode == 0, created.stdout + created.stderr
    package = project / "mylibrary"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "__main__.py").write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "Path(os.environ['LAUNCHER_REPORT']).write_text(json.dumps({"
        "'cwd': str(Path.cwd()), 'python': sys.executable, 'entry': __name__"
        "}), encoding='utf-8')\n"
        "sys.exit(int(os.environ.get('LAUNCHER_EXIT_CODE', '0')))\n",
        encoding="utf-8",
    )
    return project


def run_launcher(project, tmp_path, **extra_environment):
    elsewhere = tmp_path / "Другой рабочий каталог"
    elsewhere.mkdir(exist_ok=True)
    environment = dict(os.environ, PATH=str(tmp_path / "no-path"),
                       PYTHONUTF8="1", LAUNCHER_REPORT=str(tmp_path / "launch.json"),
                       **extra_environment)
    environment.pop("PYTHONPATH", None)
    command_processor = Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe"
    command = f'"{command_processor}" /d /s /c ""{project / "run.bat"}""'
    return subprocess.run(
        command, input="\n", cwd=elsewhere, env=environment,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def test_bat_launches_own_venv_from_other_cwd_with_broken_path(launcher_project, tmp_path):
    result = run_launcher(launcher_project, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((tmp_path / "launch.json").read_text(encoding="utf-8"))
    assert Path(report["cwd"]) == launcher_project
    assert Path(report["python"]) == launcher_project / ".venv" / "Scripts" / "python.exe"
    assert report["entry"] == "__main__"


def test_bat_reports_missing_environment_in_russian_and_fails(launcher_project, tmp_path):
    (launcher_project / ".venv" / "Scripts" / "python.exe").unlink()
    result = run_launcher(launcher_project, tmp_path)
    assert result.returncode != 0
    assert "Не найдено окружение .venv" in result.stdout
    assert "README.md" in result.stdout
    assert "Нажмите любую клавишу" in result.stdout
    assert not (tmp_path / "launch.json").exists()


def test_bat_keeps_application_error_code_and_russian_message(launcher_project, tmp_path):
    result = run_launcher(launcher_project, tmp_path, LAUNCHER_EXIT_CODE="37")
    assert result.returncode == 37, result.stdout + result.stderr
    assert (tmp_path / "launch.json").exists()
    assert "Приложение завершилось с ошибкой. Код: 37" in result.stdout
    assert "Нажмите любую клавишу" in result.stdout
