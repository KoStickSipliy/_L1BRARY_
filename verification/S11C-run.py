"""Сохранение фактических проверок ядра этапа 11 в отдельный журнал."""

from pathlib import Path
import subprocess
import sys

label, description, *arguments = sys.argv[1:]
command = [sys.executable, "-X", "utf8", "-m", "pytest", *arguments]
result = subprocess.run(command, capture_output=True, encoding="utf-8")
output = result.stdout + result.stderr
display = ".venv\\Scripts\\python.exe -X utf8 -m pytest " + " ".join(arguments)
Path("verification/" + label + ".txt").write_text(
    "Command: " + display + "\nExit code: " + str(result.returncode) + "\n\n" + output,
    encoding="utf-8")
with Path("verification/TDD_STAGE11_CORE.md").open("a", encoding="utf-8") as log:
    log.write("\n## " + label + "\n\n" + description + "\n\nКоманда: `" + display +
              "`. Код возврата: **" + str(result.returncode) + "**.\n\n```text\n" +
              "\n".join(output.strip().splitlines()[-10:]) + "\n```\n")
print(output)
sys.exit(result.returncode)
