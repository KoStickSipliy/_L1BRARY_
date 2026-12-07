"""Сохранить реальный вывод проверки и добавить запись в журнал (инфраструктура)."""

from pathlib import Path
import subprocess
import sys


root = Path(__file__).resolve().parents[1]
label, description, *arguments = sys.argv[1:]
command = [sys.executable, "-X", "utf8", "-m", "pytest", *arguments]
result = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8")
output = result.stdout + result.stderr
relative = f"verification/{label}.txt"
display_command = subprocess.list2cmdline(command)
(root / relative).write_text(
    f"Command: {display_command}\nExit code: {result.returncode}\n\n{output}",
    encoding="utf-8",
)
with (root / "TDD_LOG.md").open("a", encoding="utf-8") as log:
    log.write(f"\n### {label}\n\n{description}\n\n")
    log.write(f"Команда: `{display_command}`. Код возврата: **{result.returncode}**.\n\n")
    log.write(f"Полный фактический вывод: [{label}.txt]({relative}).\n\n```text\n")
    log.write("\n".join(output.strip().splitlines()[-7:]))
    log.write("\n```\n")
print(output, end="")
sys.exit(result.returncode)
