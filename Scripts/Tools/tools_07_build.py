# -*- coding: utf-8 -*-
"""Сборка кода проекта (C++), как в ручной сборке из сиэмди, только сама.

  tools_07_build.py          — из RUN_BUILD.bat: Unreal открыт — ждёт, пока закроют; отчёт потом откроет _finish.bat
  tools_07_build.py --auto   — из сортировщика (прилетел код): Unreal открыт — окошко «закрой — соберу»;
                               собралось — окошко «Код собран»; упало — листочек с ошибками в Блокнот и в буфер
Сборка упала — один раз чистит Intermediate\\Build и собирает начисто (лечит «сотни ошибок в *.gen.cpp»).
"""
import os
import re
import sys
import time
import shutil
import subprocess

from tools_00_common import (Report, OUT, PROJECT_DIR, PROJECT_FILE, PROJECT_NAME, NO_WINDOW, BUILD_LOCK, HERE,
                             editor_exe, editor_open, popup, beep, now_text, to_clipboard_file, open_in_notepad)

REPORT_NAME = "build_report.txt"
OUTPUT_NAME = "build_output.txt"
WAIT_EDITOR_SECONDS = 15 * 60
WAIT_LOCK_SECONDS = 20 * 60
LOCK_MAX_AGE = 2 * 3600
ERROR_LINES_MAX = 60
TAIL_LINES = 40
NOTE_SECONDS = 10
TAIL_MARK = "=== ПОСЛЕДНИЕ СТРОКИ ЛОГА"     # тот же знак, что в tools_02_finish: второй раз хвост не приложит
ERROR_RE = re.compile(r"(\): (fatal )?error |: (fatal )?error [A-Z]*\d*|^\s*error[ :]|Error: |ERROR: |fatal error)",
                      re.IGNORECASE)
NOT_ERROR_RE = re.compile(r"\b0 error\(s\)|warning", re.IGNORECASE)
LIVE_CODING_RE = re.compile(r"Live Coding", re.IGNORECASE)


def build_bat():
    exe = editor_exe()                       # <UE>\Engine\Binaries\Win64\UnrealEditor.exe
    if not exe:
        return ""
    engine = os.path.dirname(os.path.dirname(os.path.dirname(exe)))
    bat = os.path.join(engine, "Build", "BatchFiles", "Build.bat")
    return bat if os.path.isfile(bat) else ""


def decode(raw):
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp866", errors="replace")


def say(line):
    try:
        print(line)
    except Exception:
        pass


def run_build(bat, auto):
    """Один проход Build.bat. Возвращает (код выхода, строки вывода)."""
    cmd = 'cmd /s /c ""{}" {}Editor Win64 Development "-Project={}" -WaitMutex -FromMsBuild"'.format(
        bat, PROJECT_NAME, PROJECT_FILE)
    lines = []
    with open(os.path.join(OUT, OUTPUT_NAME), "a", encoding="utf-8") as out:
        out.write("\n===== {}  {}\n".format(now_text(), cmd))
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=PROJECT_DIR,
                             creationflags=NO_WINDOW if auto else 0)
        for raw in p.stdout:
            line = decode(raw).rstrip("\r\n")
            lines.append(line)
            out.write(line + "\n")
            out.flush()
            if not auto:
                say(line)
        code = p.wait()
    return code, lines


def error_lines(lines):
    found, seen = [], set()
    for line in lines:
        s = line.strip()
        if s and ERROR_RE.search(s) and not NOT_ERROR_RE.search(s) and s not in seen:
            seen.add(s)
            found.append(s)
    return found[:ERROR_LINES_MAX]


def wait_lock(auto):
    """Сборка уже идёт (из сортировщика или вторым окном) — подождать её."""
    end = time.time() + WAIT_LOCK_SECONDS
    while os.path.isfile(BUILD_LOCK) and time.time() - os.path.getmtime(BUILD_LOCK) < LOCK_MAX_AGE:
        if auto or time.time() > end:
            return False
        say("Another build is running - waiting...")
        time.sleep(5)
    return True


def wait_editor():
    end = time.time() + WAIT_EDITOR_SECONDS
    shown = False
    while editor_open():
        if time.time() > end:
            return False
        if not shown:
            say("")
            say("Unreal is open. Close it (Don't Save) - I will wait and build right after.")
            shown = True
        time.sleep(2)
    return True


def build(r, auto):
    """Возвращает 'ok', 'fail', 'skip' (нечего собирать) или 'later' (ждём закрытия Unreal)."""
    if not PROJECT_FILE:
        r.w("Не нашла файл проекта .uproject")
        return "fail"
    if not os.path.isdir(os.path.join(PROJECT_DIR, "Source", PROJECT_NAME)):
        r.w("В проекте нет кода C++ — собирать нечего.")
        return "skip"
    bat = build_bat()
    if not bat:
        r.w("Не нашла Build.bat движка Unreal 5.")
        return "fail"
    if editor_open():
        if auto:
            bat_file = os.path.join(HERE, "RUN_BUILD.bat")
            popup(title="Пришёл код · " + PROJECT_NAME, bats=[bat_file],
                  button="Закрой Unreal и жми — соберу")
            r.w("Unreal открыт — сборка по кнопке в окошке.")
            return "later"
        if not wait_editor():
            r.w("Unreal так и не закрыли за {} мин.".format(WAIT_EDITOR_SECONDS // 60))
            return "fail"
    r.w("Сборка {}Editor ...".format(PROJECT_NAME))
    started = time.time()
    code, lines = run_build(bat, auto)
    errors = error_lines(lines)
    if code != 0 and any(LIVE_CODING_RE.search(x) for x in lines) and editor_open():
        r.w("Unreal открылся во время сборки — закрой его и собери ещё раз.")
        r.w("")
        for e in errors:
            r.w("  " + e)
        return "fail"
    if code != 0:
        r.w("Упала ({} ошибок) — чищу Intermediate\\Build и собираю начисто ...".format(len(errors)))
        shutil.rmtree(os.path.join(PROJECT_DIR, "Intermediate", "Build"), ignore_errors=True)
        code, lines = run_build(bat, auto)
        errors = error_lines(lines)
    minutes = (time.time() - started) / 60
    if code == 0:
        r.w("Собралось за {:.1f} мин.".format(minutes))
        return "ok"
    r.w("НЕ СОБРАЛОСЬ (код {}), {:.1f} мин.".format(code, minutes))
    r.w("")
    r.w("Ошибки:")
    for e in errors or ["(строк с error нет — смотри хвост ниже)"]:
        r.w("  " + e)
    r.w("")
    r.w("{} сборки ({}) ===".format(TAIL_MARK, TAIL_LINES))
    for line in lines[-TAIL_LINES:]:
        r.w(line)
    return "fail"


def main():
    auto = "--auto" in sys.argv
    os.makedirs(OUT, exist_ok=True)
    if not wait_lock(auto):
        say("FAILED: another build is still running")
        return 1
    with open(BUILD_LOCK, "w") as f:
        f.write(str(os.getpid()))
    try:
        open(os.path.join(OUT, OUTPUT_NAME), "w").close()
        r = Report(REPORT_NAME)
        r.w("СБОРКА КОДА — {}  ({})".format(PROJECT_NAME, now_text()))
        r.w("=" * 60)
        try:
            result = build(r, auto)
        except Exception as ex:
            r.w("ОШИБКА: {}".format(ex))
            result = "fail"
        r.w("")
        r.w({"ok": "BUILD_OK", "skip": "BUILD_SKIP", "later": "BUILD_LATER"}.get(result, "BUILD_FAILED"))
        r.w("FAILED" if result == "fail" else "FINISHED")
        r.close()
    finally:
        try:
            os.remove(BUILD_LOCK)
        except OSError:
            pass
    if auto:
        if result == "ok":
            beep(True)
            popup(note="Код собран — можно открывать Unreal 💜", seconds=NOTE_SECONDS)
        elif result == "fail":
            beep(False)
            to_clipboard_file(r.path)
            open_in_notepad(r.path)
    return 1 if result == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
