# -*- coding: utf-8 -*-
"""Сторож перед тяжёлой работой: место на дисках, свободная память, прожорливые программы.

  tools_03_guard.py          — проверка с отчётом (RUN_CHECK_PC.bat)
  tools_03_guard.py --ask    — из других скриптов: если есть проблемы, показать и подождать
Ничего не закрывает и не удаляет сам — только предупреждает.
"""
import os
import sys
import time
import ctypes
import shutil

from tools_00_common import Report, PROJECT_DIR, running_processes, human, now_text

MIN_FREE_C_GB = 20          # меньше — Unreal может упасть при нехватке файла подкачки
MIN_FREE_PROJECT_GB = 20
MIN_FREE_RAM_GB = 6
ASK_SECONDS = 30
HEAVY = {
    "chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge", "firefox.exe": "Firefox",
    "opera.exe": "Opera", "browser.exe": "Яндекс Браузер", "obs64.exe": "OBS",
    "code.exe": "VS Code", "devenv.exe": "Visual Studio", "discord.exe": "Discord",
    "telegram.exe": "Telegram", "steamwebhelper.exe": "Steam",
}


class MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def free_ram():
    m = MemoryStatus()
    m.dwLength = ctypes.sizeof(MemoryStatus)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return m.ullAvailPhys, m.ullTotalPhys
    return 0, 0


def check():
    """Возвращает (строки отчёта, предупреждения)."""
    lines, warns = [], []
    drives = []
    for d in ("C:\\", os.path.splitdrive(PROJECT_DIR)[0] + "\\"):
        if d not in drives:
            drives.append(d)
    for d in drives:
        try:
            free = shutil.disk_usage(d).free
        except OSError:
            continue
        need = MIN_FREE_C_GB if d.upper().startswith("C") else MIN_FREE_PROJECT_GB
        lines.append("Диск {}  свободно {}".format(d, human(free)))
        if free < need * 1024 ** 3:
            warns.append("на диске {} мало места ({}), надо от {} ГБ — запусти RUN_CLEAN.bat".format(
                d, human(free), need))
    avail, total = free_ram()
    if total:
        lines.append("Память: свободно {} из {}".format(human(avail), human(total)))
        if avail < MIN_FREE_RAM_GB * 1024 ** 3:
            warns.append("мало свободной памяти ({}) — закрой лишние программы".format(human(avail)))
    procs = running_processes()
    heavy = ["{} ({} шт.)".format(title, procs[exe]) for exe, title in HEAVY.items() if exe in procs]
    if heavy:
        lines.append("Открыто прожорливое: " + ", ".join(heavy))
        warns.append("открыты: {} — для тяжёлой работы лучше закрыть".format(", ".join(heavy)))
    return lines, warns


def ask():
    """Для других скриптов: показать предупреждения и дать время закрыть программы."""
    _lines, warns = check()
    if not warns:
        print("[check] PC ok")
        return 0
    print()
    print("[check] WARNING (see below). Close programs, then press any key.")
    print("        Or just wait {} s - the script will continue anyway.".format(ASK_SECONDS))
    for w in warns:
        try:
            print("   - " + w)
        except UnicodeEncodeError:
            print("   - " + w.encode("ascii", "replace").decode())
    try:
        import msvcrt
        end = time.time() + ASK_SECONDS
        while time.time() < end:
            if msvcrt.kbhit():
                msvcrt.getch()
                break
            time.sleep(0.2)
    except ImportError:
        time.sleep(ASK_SECONDS)
    return 0


def main():
    if "--ask" in sys.argv:
        return ask()
    r = Report("check_pc_report.txt")
    r.w("ПРОВЕРКА КОМПА ПЕРЕД РАБОТОЙ  ({})".format(now_text()))
    r.w("=" * 60)
    lines, warns = check()
    for line in lines:
        r.w(line)
    r.w("")
    if warns:
        r.w("Что поправить:")
        for w in warns:
            r.w("  - " + w)
    else:
        r.w("Всё хорошо, можно работать.")
    r.w("")
    r.w("CHECK_PC_OK" if not warns else "CHECK_PC_WARN")
    r.w("FINISHED")
    r.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
