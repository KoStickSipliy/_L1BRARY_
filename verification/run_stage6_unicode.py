"""Фактический протокол TDD исправления Unicode в многострочном Widget."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
label, description, *arguments = sys.argv[1:]
command = [sys.executable, "-X", "utf8", "-m", "pytest", *arguments]
result = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8")
output = result.stdout + result.stderr
display = ".venv\\Scripts\\python.exe -X utf8 -m pytest " + " ".join(arguments)
relative = f"verification/{label}.txt"
(root / relative).write_text(f"Command: {display}\nExit code: {result.returncode}\n\n{output}", encoding="utf-8")
with (root / "TDD_STAGE6_UNICODE.md").open("a", encoding="utf-8") as log:
    log.write(f"\n### {label}\n\n{description}\n\nКоманда: `{display}`. Код возврата: **{result.returncode}**.\n\n")
    log.write(f"[Полный фактический вывод]({relative}).\n\n```text\n")
    log.write("\n".join(output.strip().splitlines()[-9:]) + "\n```\n")
print(output, end="")
sys.exit(result.returncode)
