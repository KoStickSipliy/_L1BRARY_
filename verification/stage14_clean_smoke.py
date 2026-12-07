"""Приёмка чистой установки через реальный BAT; не TDD кода приложения.

--ui дополнительно вызывает Windows ShellExecute(Open), тот же обработчик,
что двойной щелчок BAT, и ждёт закрытия окна после визуальной проверки.
Все данные библиотеки временные; проверочная копия исходников остаётся в проекте.
"""

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "verification/Чистая установка с пробелами/MYLIBRARY"
HOOK = ROOT / "verification/stage14_hook"


def wait_state(path, predicate, timeout=35, process=None):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if path.exists():
            value = json.loads(path.read_text(encoding="utf-8"))
            assert "error" not in value, value
            if predicate(value):
                return value
        if process is not None:
            assert process.poll() is None, "Процесс завершился до контрольной точки"
        time.sleep(0.05)
    raise AssertionError(f"Не достигнута контрольная точка: {path}")


def main(ui=False):
    shutil.copy2(ROOT / "run.bat", CLEAN / "run.bat")
    manifest = {}
    for source in [*(ROOT / "mylibrary").glob("*.py"), ROOT / "run.bat", ROOT / "requirements.txt"]:
        relative = source.relative_to(ROOT)
        actual = CLEAN / relative
        assert actual.read_bytes() == source.read_bytes(), relative
        manifest[str(relative)] = hashlib.sha256(source.read_bytes()).hexdigest()
    result = {"manifest": manifest, "clean": str(CLEAN), "phases": []}
    with tempfile.TemporaryDirectory(prefix="mylibrary-stage14-") as temporary:
        folder = Path(temporary)
        unrelated = folder / "Другой текущий каталог"
        unrelated.mkdir()
        expected = folder / "expected.json"
        base_env = dict(os.environ, LOCALAPPDATA=str(folder / "local-app-data"),
                        QT_QPA_PLATFORM="windows", PYTHONPATH=os.pathsep.join([str(HOOK), str(CLEAN)]),
                        MYLIBRARY_STAGE14_CLEAN=str(CLEAN), MYLIBRARY_STAGE14_EXPECTED=str(expected))
        command = [os.environ["COMSPEC"], "/d", "/c", "call", str(CLEAN / "run.bat")]

        def phase(mode):
            state = folder / f"{mode}.json"
            env = dict(base_env, MYLIBRARY_STAGE14_MODE=mode, MYLIBRARY_STAGE14_STATE=str(state))
            process = subprocess.run(command, cwd=unrelated, env=env, input="\n", capture_output=True,
                                     encoding="utf-8", errors="replace", timeout=40)
            assert process.returncode == 0, process.stdout + process.stderr
            value = wait_state(state, lambda item: item.get("ready"))
            assert value["platform"] == "windows"
            result["phases"].append({"name": mode, "exit_code": process.returncode, "state": value})
            print(f"{mode}: real BAT exit=0, clean module, isolated default database, native Windows Qt", flush=True)

        phase("create")
        phase("reopen")
        state = folder / "wait.json"
        env = dict(base_env, MYLIBRARY_STAGE14_MODE="wait", MYLIBRARY_STAGE14_STATE=str(state))
        with (folder / "owner.log").open("w", encoding="utf-8") as owner_log:
            owner = subprocess.Popen(command, cwd=unrelated, env=env, stdout=owner_log, stderr=owner_log,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                ready = wait_state(state, lambda item: item.get("ready"), process=owner)
                secondary_env = dict(base_env, MYLIBRARY_STAGE14_MODE="secondary",
                                     MYLIBRARY_STAGE14_STATE=str(folder / "secondary.json"))
                second = subprocess.run(command, cwd=unrelated, env=secondary_env, input="\n",
                                        capture_output=True, encoding="utf-8", errors="replace", timeout=20)
                assert second.returncode == 0, second.stdout + second.stderr
                activated = wait_state(state, lambda item: item.get("activated"), process=owner)
                assert activated["pid"] == ready["pid"]
                assert not (folder / "secondary.json").exists(), "Второй процесс открыл рабочее окно"
                state.with_suffix(".stop").touch()
                assert owner.wait(timeout=15) == 0
                result["phases"].append({"name": "second-instance", "exit_code": second.returncode,
                                         "same_owner_pid": ready["pid"], "activation": activated})
                print("second-instance: exit=0, one owner, real IPC activation received", flush=True)
            finally:
                if owner.poll() is None:
                    state.with_suffix(".stop").touch()
                    owner.wait(timeout=15)
        phase("offline")
        if ui:
            state = ROOT / "verification/S14-ui-state.json"
            assert not state.exists(), "Предыдущий UI-протокол уже существует"
            os.environ.update(base_env, MYLIBRARY_STAGE14_MODE="ui", MYLIBRARY_STAGE14_STATE=str(state))
            os.chdir(unrelated)
            os.startfile(str(CLEAN / "run.bat"))
            ready = wait_state(state, lambda item: item.get("ready"), timeout=35)
            assert ready["platform"] == "windows"
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            kernel.WaitForSingleObject.restype = wintypes.DWORD
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = kernel.OpenProcess(0x00100000, False, ready["pid"])
            assert handle, ctypes.get_last_error()
            print("UI_READY: ShellExecute(Open) launched the real BAT; inspect and close the library window.", flush=True)
            try:
                closed = wait_state(state, lambda item: item.get("closed"), timeout=180)
                assert kernel.WaitForSingleObject(handle, 10000) == 0, "Приложение не завершилось после закрытия"
            finally:
                kernel.CloseHandle(handle)
                os.chdir(ROOT)
            result["phases"].append({"name": "shell-open", "ready": ready, "closed": closed})
        assert (folder / "local-app-data/PersonalLibrary/library.sqlite3").is_file()
        assert not list((CLEAN / "mylibrary").glob("*.sqlite*"))
    result["temporary_user_data_removed"] = True
    result["ok"] = True
    (ROOT / "verification/S14-clean-smoke.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PASS: clean BAT preparation/start/restart/second instance/offline; temporary data removed.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ui", action="store_true")
    main(parser.parse_args().ui)
