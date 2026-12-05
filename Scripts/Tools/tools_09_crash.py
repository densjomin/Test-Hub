# -*- coding: utf-8 -*-
"""«Что сломалось»: последнее падение Unreal, ошибки и хвост лога, последняя сборка — одним листочком.

Листочек сразу в буфер и в Блокнот: в чате только Ctrl+V. Ничего не меняет, только читает.
"""
import os
import re
import html
import glob
import time

from tools_00_common import (Report, OUT, PROJECT_DIR, PROJECT_NAME, project_log, editor_open, read_text, ago,
                             now_text, to_clipboard_file, open_in_notepad)

LOG_TAIL = 80
LOG_ERRORS_MAX = 50
CRASH_LOG_TAIL = 60
CALLSTACK_MAX = 30
BUILD_FRESH_SECONDS = 24 * 3600
ERROR_RE = re.compile(r"(Error:|Fatal error|Assertion failed|Ensure condition failed|Unhandled Exception|"
                      r"EXCEPTION_|Out of memory|Ran out of memory|D3D Device Removed|GPU Crashed)", re.IGNORECASE)


def xml_tag(text, tag):
    m = re.search(r"<{0}>(.*?)</{0}>".format(tag), text, re.DOTALL)
    return html.unescape(m.group(1)).strip() if m else ""


def newest_crash():
    folders = [d for d in glob.glob(os.path.join(PROJECT_DIR, "Saved", "Crashes", "*")) if os.path.isdir(d)]
    return max(folders, key=os.path.getmtime) if folders else ""


def crash_part(r):
    r.w("ПОСЛЕДНЕЕ ПАДЕНИЕ")
    r.w("-" * 60)
    folder = newest_crash()
    if not folder:
        r.w("Отчётов о падениях нет (Saved\\Crashes пустая).")
        return
    r.w("Когда: {}  ({})".format(time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(folder))),
                                 ago(os.path.getmtime(folder))))
    ctx = next(iter(glob.glob(os.path.join(folder, "CrashContext.runtime-xml"))), "")
    if ctx:
        text = read_text(ctx) or ""
        for tag, title in (("ErrorMessage", "Ошибка"), ("CrashType", "Вид"), ("GameName", "Проект")):
            value = xml_tag(text, tag)
            if value:
                r.w("{}: {}".format(title, value))
        stack = [x.strip() for x in xml_tag(text, "CallStack").splitlines() if x.strip()]
        if stack:
            r.w("")
            r.w("Где упало (стек, сверху — самое свежее):")
            for line in stack[:CALLSTACK_MAX]:
                r.w("  " + line)
    logs = glob.glob(os.path.join(folder, "*.log"))
    if logs:
        text = read_text(logs[0]) or ""
        r.w("")
        r.w("Хвост лога падения ({} строк):".format(CRASH_LOG_TAIL))
        for line in text.splitlines()[-CRASH_LOG_TAIL:]:
            r.w(line)


def log_part(r):
    r.w("ЛОГ UNREAL")
    r.w("-" * 60)
    path = project_log()
    if not os.path.isfile(path):
        r.w("Лога нет: " + path)
        return
    r.w("Файл: {}  (обновлён {})".format(path, ago(os.path.getmtime(path))))
    lines = (read_text(path) or "").splitlines()
    errors, seen = [], set()
    for line in lines:
        if ERROR_RE.search(line):
            key = re.sub(r"^\[[^\]]*\]\[[^\]]*\]", "", line).strip()   # без времени — одинаковые склеиваются
            if key not in seen:
                seen.add(key)
                errors.append(line.strip())
    r.w("")
    if errors:
        r.w("Ошибки (последние {}):".format(min(len(errors), LOG_ERRORS_MAX)))
        for line in errors[-LOG_ERRORS_MAX:]:
            r.w("  " + line)
    else:
        r.w("Строк с ошибками нет.")
    r.w("")
    r.w("Хвост лога ({} строк):".format(LOG_TAIL))
    for line in lines[-LOG_TAIL:]:
        r.w(line)


def build_part(r):
    r.w("ПОСЛЕДНЯЯ СБОРКА КОДА")
    r.w("-" * 60)
    path = os.path.join(OUT, "build_report.txt")
    if not os.path.isfile(path) or time.time() - os.path.getmtime(path) > BUILD_FRESH_SECONDS:
        r.w("За сутки сборок через ПОМОЩНИК не было.")
        return
    text = read_text(path) or ""
    if "BUILD_FAILED" in text:
        r.w("Упала ({}):".format(ago(os.path.getmtime(path))))
        for line in text.splitlines()[2:]:
            r.w(line)
    else:
        r.w("Собралась нормально ({}).".format(ago(os.path.getmtime(path))))


def main():
    r = Report("crash_report.txt")
    r.w("ЧТО СЛОМАЛОСЬ — {}  ({})".format(PROJECT_NAME, now_text()))
    r.w("=" * 60)
    r.w("Unreal сейчас: " + ("открыт" if editor_open() else "закрыт"))
    r.w("")
    for part in (crash_part, build_part, log_part):
        try:
            part(r)
        except Exception as ex:
            r.w("(не прочиталось: {})".format(ex))
        r.w("")
    r.w("FINISHED")
    r.close()
    to_clipboard_file(r.path)
    open_in_notepad(r.path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
