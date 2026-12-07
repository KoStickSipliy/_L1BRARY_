"""Проверка локальных ссылок и структуры матрицы, вспомогательный инструмент."""

from pathlib import Path
import re


root = Path(__file__).resolve().parents[1]
checked = 0
missing = []
for document in [*root.glob("*.md"), *(root / "verification").glob("*.md")]:
    for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", document.read_text(encoding="utf-8")):
        if "://" in target or target.startswith("#"):
            continue
        checked += 1
        target = target.split("#")[0]
        if not (document.parent / target).exists():
            missing.append(f"{document.name}: {target}")
matrix = (root / "REQUIREMENTS_MATRIX.md").read_text(encoding="utf-8")
for prefix, expected in [("ФТ", 53), ("НФТ", 9), ("ПР", 17), ("Р", 8)]:
    actual = len(re.findall(rf"^\| {prefix}-\d+ \|", matrix, re.MULTILINE))
    print(f"{prefix}: {actual}/{expected}")
    assert actual == expected
print(f"Local links checked: {checked}; missing: {len(missing)}")
for item in missing:
    print(item)
assert not missing
