"""Инфраструктура приёмки: новая изолированная установка, не код приложения/TDD."""

import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "verification" / "Чистая установка с пробелами" / "MYLIBRARY"


def main():
    assert CLEAN.is_relative_to(ROOT)
    CLEAN.mkdir(parents=True, exist_ok=True)
    assert not (CLEAN / ".venv").exists(), "Для чистой проверки требуется ещё не созданное окружение"
    shutil.copytree(ROOT / "mylibrary", CLEAN / "mylibrary", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "requirements.txt", CLEAN / "requirements.txt")
    command = [str(Path(sys.base_prefix) / "python.exe"), "-m", "venv", str(CLEAN / ".venv")]
    print("Command:", subprocess.list2cmdline(command), flush=True)
    subprocess.run(command, check=True)
    python = CLEAN / ".venv/Scripts/python.exe"
    probe = """import importlib.util, json, sys, unicodedata
print(json.dumps(dict(python=sys.version, executable=sys.executable,
    unicode=unicodedata.unidata_version, base_prefix=sys.base_prefix,
    pyside_installed=importlib.util.find_spec('PySide6') is not None,
    pytest_installed=importlib.util.find_spec('pytest') is not None)))
assert importlib.util.find_spec('PySide6') is None
assert importlib.util.find_spec('pytest') is None
assert sys.version_info[:3] == (3,13,11)
assert unicodedata.unidata_version == '15.1.0'
"""
    result = subprocess.run([str(python), "-X", "utf8", "-c", probe], capture_output=True,
                            text=True, encoding="utf-8", check=True)
    metadata = json.loads(result.stdout)
    (ROOT / "verification/S14-clean-before-install.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(result.stdout, end="")
    print("Clean runtime source:", CLEAN)


if __name__ == "__main__":
    main()
