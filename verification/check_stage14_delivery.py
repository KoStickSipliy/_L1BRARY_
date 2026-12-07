"""Проверить комплект поставки и документы без пользовательской базы; инфраструктура."""

from importlib.metadata import version
import json
from pathlib import Path
import re
import sys
import unicodedata


ROOT = Path(__file__).resolve().parents[1]
required = ["run.bat", "requirements.txt", "pyproject.toml", "README.md", "USER_GUIDE.md",
            "DEVELOPMENT_PLAN.md", "REQUIREMENTS_MATRIX.md", "DECISIONS.md", "TDD_LOG.md",
            "mylibrary/__main__.py", "examples/valid_books.csv", "examples/invalid_author_newline.csv",
            "verification/STAGE_13_REPORT.md", "verification/STAGE_14_REPORT.md",
            "verification/TDD_STAGE13_PERFORMANCE.md", "verification/TDD_STAGE14_LAUNCHER.md"]
assert all((ROOT / path).is_file() for path in required)
data = (ROOT / "run.bat").read_bytes()
assert not data.startswith(b"\xef\xbb\xbf")
assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
data.decode("utf-8")
assert not list((ROOT / "mylibrary").glob("*.sqlite*"))
assert not list((ROOT / "tests").glob("*.sqlite*"))
assert not list((ROOT / "examples").glob("*.sqlite*"))
assert sys.version_info[:3] == (3, 13, 11)
assert unicodedata.unidata_version == "15.1.0"
packages = {}
for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
    name, pinned = line.split("==")
    assert version(name) == pinned, (name, version(name), pinned)
    packages[name] = version(name)
cfg = (Path(sys.prefix) / "pyvenv.cfg").read_text(encoding="utf-8")
assert "include-system-site-packages = false" in cfg
smoke = json.loads((ROOT / "verification/S14-clean-smoke.json").read_text(encoding="utf-8"))
assert smoke["ok"] and smoke["temporary_user_data_removed"]
assert len(smoke["phases"]) == 5
for relative, expected_hash in smoke["manifest"].items():
    import hashlib
    assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected_hash
for filename in (ROOT / "mylibrary").glob("*.py"):
    source = filename.read_text(encoding="utf-8")
    assert not re.search(r"\bTODO\b|NotImplementedError", source), filename
result = dict(python=sys.version, executable=sys.executable, unicode=unicodedata.unidata_version,
              packages=packages, required_files=len(required), source_hashes_verified=len(smoke["manifest"]),
              bat="UTF-8/no BOM/CRLF", temporary_data_removed=True, ok=True)
(ROOT / "verification/S14-delivery.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"PASS: {len(required)} required files; {len(packages)} pinned dependencies; "
      f"{len(smoke['manifest'])} clean-copy hashes; no system site packages; BAT UTF-8/CRLF; no stubs or source databases")
