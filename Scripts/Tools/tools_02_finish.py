# -*- coding: utf-8 -*-
"""Конец любого скрипта: отчёт → (если FAILED) хвост лога Unreal → буфер обмена → Блокнот.

Зовётся из .bat:  call "<...>\\Scripts\\Tools\\_finish.bat" "<отчёт.txt>" ["<свой лог.txt>"]
Без второго пути берётся лог проекта Saved\\Logs\\<ИМЯ>.log.
"""
import os
import sys
import time

from tools_00_common import project_log, to_clipboard_file, open_in_notepad

LOG_TAIL_LINES = 150
LOG_FRESH_SECONDS = 6 * 3600       # лог старше — не про этот запуск, не прикладываем
TAIL_MARK = "=== ПОСЛЕДНИЕ СТРОКИ ЛОГА"


def is_failed(text):
    for line in text.splitlines()[-30:]:
        s = line.strip().upper()
        if s == "FAILED" or s.endswith("_FAILED") or s.startswith("FAILED"):
            return True
    return False


def read_tail(path, n):
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16", errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    return text.splitlines()[-n:]


def main():
    if len(sys.argv) < 2:
        print("usage: tools_02_finish.py <report> [log]")
        return 1
    report = sys.argv[1]
    if not os.path.isfile(report):
        print("FAILED: report not found: " + report)
        return 1
    with open(report, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    failed = is_failed(text)
    if failed and TAIL_MARK not in text:
        log = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else project_log()
        with open(report, "a", encoding="utf-8") as f:
            if os.path.isfile(log) and time.time() - os.path.getmtime(log) < LOG_FRESH_SECONDS:
                f.write("\n{} {} ({}) ===\n".format(TAIL_MARK, os.path.basename(log), LOG_TAIL_LINES))
                for line in read_tail(log, LOG_TAIL_LINES):
                    f.write(line + "\n")
            else:
                f.write("\n{}: лог {} не найден или старый ===\n".format(TAIL_MARK, log))
    copied = to_clipboard_file(report)
    open_in_notepad(report)
    print()
    print("==================  {}  ==================".format("FAILED" if failed else "FINISHED"))
    if copied:
        print("Report is already copied - just press Ctrl+V in the chat.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
