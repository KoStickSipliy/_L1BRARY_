"""Запуск изолированной проверки SID и запись фактического TDD-результата."""

from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
label, description, *arguments = sys.argv[1:]
command = [sys.executable, "-X", "utf8", "-m", "pytest", *arguments]
result = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8")
output = result.stdout + result.stderr
display = ".venv\\Scripts\\python.exe -X utf8 -m pytest " + " ".join(arguments)
(root / "verification" / f"{label}.txt").write_text(
    f"Command: {display}\nExit code: {result.returncode}\n\n{output}", encoding="utf-8")
with (root / "verification" / "TDD_STAGE12_SID.md").open("a", encoding="utf-8") as journal:
    journal.write(f"\n## {label}\n\n{description}\n\nКоманда: `{display}`. "
                  f"Код возврата: **{result.returncode}**.\n\n"
                  f"Фактический вывод: [{label}.txt]({label}.txt).\n\n```text\n"
                  + "\n".join(output.strip().splitlines()[-12:]) + "\n```\n")
print(output, end="")
sys.exit(result.returncode)
