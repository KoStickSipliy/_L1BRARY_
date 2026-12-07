"""Проверить существование селекторов и полноту 87 строк отчёта; не тест продукта."""

import ast
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


root = Path(__file__).resolve().parents[1]
document = root / "verification/STAGE13_MATRIX_AUDIT.md"
text = document.read_text(encoding="utf-8")
selectors = sorted(set(re.findall(r"`(tests/[^`]+::test_[^`]+)`", text)))
missing = []
for selector in selectors:
    filename, name = selector.split("::")
    tree = ast.parse((root / filename).read_text(encoding="utf-8"))
    names = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    if name not in names:
        missing.append(selector)
counts = {
    prefix: len(re.findall(r"^\| " + prefix + r"-\d+ \|", text, re.MULTILINE))
    for prefix in ["ФТ", "НФТ", "ПР", "Р"]
}
assert counts == {"ФТ": 53, "НФТ": 9, "ПР": 17, "Р": 8}, counts
assert not missing, missing
print(f"AST selectors verified: {len(selectors)}; missing: {len(missing)}")
print(f"Requirement rows: {counts}")

if len(sys.argv) > 1:
    cases = ET.parse(sys.argv[1]).getroot().findall(".//testcase")
    executed = {
        (case.attrib["classname"].replace(".", "/") + ".py", case.attrib["name"].split("[")[0])
        for case in cases if not any(case.find(tag) is not None for tag in ("failure", "error", "skipped"))
    }
    unexecuted = [selector for selector in selectors if tuple(selector.split("::")) not in executed]
    assert not unexecuted, unexecuted
    print(f"JUnit passed cases: {len(cases)}; all {len(selectors)} selectors actually passed")
