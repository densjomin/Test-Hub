# -*- coding: utf-8 -*-
"""Машина времени: что поменялось за последние прилёты и откат последнего архива.

Работает по копилке сортировщика <проект>\\_Backup\\<дата_время>: там старые версии файлов
и _manifest.txt — список, что пришло (ЗАМЕНЁН / НОВЫЙ). Ничего ставить не надо.

  tools_08_history.py changes   — листочек «что поменялось» (Блокнот + буфер)
  tools_08_history.py preview   — текст вопроса «откатить …?» в out\\undo_preview.txt (код 2 — откатывать нечего)
  tools_08_history.py undo      — откатить последний не откаченный прилёт (сам откат тоже ложится в копилку)
"""
import os
import sys
import shutil
import difflib
import datetime

from tools_00_common import (Report, OUT, PROJECT_DIR, PROJECT_NAME, BACKUP_ROOT, HERE, now_text,
                             read_text, ago, to_clipboard_file, open_in_notepad, run_detached,
                             find_sorter_file)

MANIFEST = "_manifest.txt"
UNDONE = "_undone.txt"
UNDO_SOURCE = "ОТКАТ "
SHOW_ARRIVALS = 10
DIFF_LINES_MAX = 600
PREVIEW_NAME = "undo_preview.txt"
SERVICE_FILES = (MANIFEST, UNDONE)


class Arrival:
    def __init__(self, folder):
        self.dir = folder
        self.stamp = os.path.basename(folder)
        self.source = ""
        self.time = ""
        self.entries = []          # (вид, путь в копилке, путь в проекте)
        self.has_manifest = False
        self.undone = os.path.isfile(os.path.join(folder, UNDONE))
        path = os.path.join(folder, MANIFEST)
        if os.path.isfile(path):
            self.has_manifest = True
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                for raw in f:
                    parts = raw.rstrip("\r\n").split("\t")
                    if parts[0] == "ИСТОЧНИК" and len(parts) > 1:
                        self.source = parts[1]
                    elif parts[0] == "ВРЕМЯ" and len(parts) > 1:
                        self.time = parts[1]
                    elif parts[0] in ("ЗАМЕНЁН", "НОВЫЙ") and len(parts) > 2:
                        self.entries.append((parts[0], parts[1], parts[2]))
        else:                       # копилка до машины времени — знаем только заменённые файлы
            for root, _dirs, files in os.walk(folder):
                for f in files:
                    if f in SERVICE_FILES:
                        continue
                    rel = os.path.relpath(os.path.join(root, f), folder)
                    target = "" if rel.startswith("_outside") else os.path.join(PROJECT_DIR, rel)
                    self.entries.append(("ЗАМЕНЁН", rel, target))
        if not self.time:
            parts = self.stamp.split("_")
            self.time = parts[0] + (" " + parts[1].replace("-", ":") if len(parts) > 1 else "")

    @property
    def is_undo(self):
        return self.source.startswith(UNDO_SOURCE)

    def title(self):
        name = self.source or "(архив без списка — пришёл до машины времени)"
        if self.is_undo:
            name = "откат прилёта " + self.source[len(UNDO_SOURCE):]
        mark = "   [ОТКАЧЕН]" if self.undone else ""
        return "{}  {}{}".format(self.time, name, mark)


def arrivals():
    try:
        names = sorted(d for d in os.listdir(BACKUP_ROOT)
                       if d[:2] == "20" and os.path.isdir(os.path.join(BACKUP_ROOT, d)))
    except OSError:
        return []
    return [Arrival(os.path.join(BACKUP_ROOT, d)) for d in names]


def short(path):
    if not path:
        return "?"
    rel = os.path.relpath(path, PROJECT_DIR)
    return path if rel.startswith("..") else rel


def text_or_empty(path):
    if not path or not os.path.isfile(path):
        return ""
    t = read_text(path)
    return None if t is None else t


def after_text(all_arr, i, target):
    """Каким файл стал после прилёта i: старая версия из следующей копилки, где он заменён, иначе нынешний."""
    key = os.path.normcase(target)
    for a in all_arr[i + 1:]:
        for kind, rel, t in a.entries:
            if kind == "ЗАМЕНЁН" and os.path.normcase(t) == key:
                return text_or_empty(os.path.join(a.dir, rel))
    return text_or_empty(target)


def count_changes(old, new):
    a, b = old.splitlines(), new.splitlines()
    plus = minus = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag in ("replace", "delete"):
            minus += i2 - i1
        if tag in ("replace", "insert"):
            plus += j2 - j1
    return plus, minus


def file_pair(all_arr, i, kind, rel, target):
    old = "" if kind == "НОВЫЙ" else text_or_empty(os.path.join(all_arr[i].dir, rel))
    new = after_text(all_arr, i, target) if target else ""
    return old, new


def changes():
    r = Report("history_report.txt")
    r.w("МАШИНА ВРЕМЕНИ — ЧТО ПОМЕНЯЛОСЬ — {}  ({})".format(PROJECT_NAME, now_text()))
    r.w("=" * 60)
    all_arr = arrivals()
    if not all_arr:
        r.w("Копилка пустая — из чата ещё ничего не прилетало.")
    shown = list(range(len(all_arr)))[-SHOW_ARRIVALS:]
    for i in reversed(shown):
        a = all_arr[i]
        r.w("")
        r.w(a.title())
        for kind, rel, target in a.entries:
            old, new = file_pair(all_arr, i, kind, rel, target)
            if old is None or new is None:
                info = "двоичный файл"
            else:
                plus, minus = count_changes(old, new)
                info = "+{} −{}".format(plus, minus)
            word = "новый  " if kind == "НОВЫЙ" else "заменён"
            if a.is_undo:
                word = "откачен"
            r.w("   {}  {}  ({})".format(word, short(target), info))
    last = next((i for i in reversed(range(len(all_arr))) if not all_arr[i].is_undo), None)
    if last is not None:
        a = all_arr[last]
        r.w("")
        r.w("=" * 60)
        r.w("ПОДРОБНО ПОСЛЕДНИЙ ПРИЛЁТ: " + a.title())
        written = 0
        for kind, rel, target in a.entries:
            old, new = file_pair(all_arr, last, kind, rel, target)
            if old is None or new is None or old == new:
                continue
            diff = list(difflib.unified_diff(old.splitlines(), new.splitlines(), "было/" + short(target),
                                             "стало/" + short(target), n=2, lineterm=""))
            for line in diff:
                if written >= DIFF_LINES_MAX:
                    break
                r.w(line)
                written += 1
            if written >= DIFF_LINES_MAX:
                r.w("... (дальше обрезано — слишком длинно)")
                break
    r.w("")
    r.w("FINISHED")
    r.close()
    to_clipboard_file(r.path)
    open_in_notepad(r.path)
    return 0


def last_undoable():
    for a in reversed(arrivals()):
        if a.is_undo or a.undone:
            continue
        return a
    return None


def preview():
    a = last_undoable()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, PREVIEW_NAME)
    if a is None or not a.has_manifest:
        text = "Откатывать нечего" if a is None else "Этот прилёт был до машины времени — его не откатить"
        code = 2
    else:
        back = sum(1 for k, _r, _t in a.entries if k == "ЗАМЕНЁН")
        new = sum(1 for k, _r, _t in a.entries if k == "НОВЫЙ")
        lines = ["Откатить «{}»?".format(a.source), "Пришёл: {} ({})".format(a.time, ago(os.path.getmtime(a.dir))), ""]
        if back:
            lines.append("Вернутся старые версии: {} файл(ов)".format(back))
        if new:
            lines.append("Уберутся новые файлы: {}".format(new))
        lines.append("")
        lines.append("Сам откат тоже ляжет в копилку — ничего не потеряется.")
        text = "\n".join(lines)
        code = 0
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return code


def safe_copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    os.utime(dst, None)


def new_stamp_dir():
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    d, n = os.path.join(BACKUP_ROOT, stamp), 2
    while os.path.exists(d):
        d = os.path.join(BACKUP_ROOT, "{}_{}".format(stamp, n))
        n += 1
    os.makedirs(d)
    return d


def undo():
    r = Report("undo_report.txt")
    r.w("МАШИНА ВРЕМЕНИ — ОТКАТ — {}  ({})".format(PROJECT_NAME, now_text()))
    r.w("=" * 60)
    a = last_undoable()
    ok = True
    source_touched = False
    if a is None:
        r.w("Откатывать нечего.")
    elif not a.has_manifest:
        ok = False
        r.w("Прилёт {} был до машины времени — нет списка, что в нём новое. Не откатываю.".format(a.stamp))
    else:
        r.w("Откатываю: " + a.title())
        r.w("")
        safe = new_stamp_dir()                       # нынешние версии — в копилку, откат тоже откатим руками
        saved = []
        for kind, rel, target in a.entries:
            if not target:
                continue
            if os.path.isfile(target):
                keep_rel = os.path.relpath(target, PROJECT_DIR)
                if keep_rel.startswith(".."):
                    keep_rel = os.path.join("_outside", os.path.basename(target))
                os.makedirs(os.path.dirname(os.path.join(safe, keep_rel)), exist_ok=True)
                shutil.copy2(target, os.path.join(safe, keep_rel))
                saved.append(("ЗАМЕНЁН", keep_rel, target))
            else:
                saved.append(("НОВЫЙ", "", target))
        with open(os.path.join(safe, MANIFEST), "w", encoding="utf-8") as f:
            f.write("ИСТОЧНИК\t{}{}\n".format(UNDO_SOURCE, a.source))
            f.write("ВРЕМЯ\t{}\n".format(now_text()))
            for kind, rel, target in saved:
                f.write("{}\t{}\t{}\n".format(kind, rel, target))
        for kind, rel, target in a.entries:
            if not target:
                continue
            try:
                if kind == "ЗАМЕНЁН":
                    safe_copy(os.path.join(a.dir, rel), target)
                    r.w("   вернула старый  " + short(target))
                elif os.path.isfile(target):
                    os.remove(target)
                    r.w("   убрала новый    " + short(target))
                if "\\Source\\" in target or "/Source/" in target:
                    source_touched = True
            except OSError as ex:
                ok = False
                r.w("   НЕ ВЫШЛО с {}: {}".format(short(target), ex))
        with open(os.path.join(a.dir, UNDONE), "w", encoding="utf-8") as f:
            f.write(now_text() + "\n")
        r.w("")
        r.w("Нынешние версии до отката — в копилке _Backup\\" + os.path.basename(safe))
        if source_touched:
            if run_detached([os.path.join(HERE, "tools_07_build.py"), "--auto"]):
                r.w("Код поменялся — сборка пошла в фоне (Unreal открыт — выскочит окошко).")
        sorter = find_sorter_file("sorter_01_main.py")
        if sorter:
            run_detached([sorter, "pack", PROJECT_NAME])     # папка ДЛЯ_ЧАТА — по откаченному коду
    r.w("")
    r.w("UNDO_OK" if ok else "UNDO_FAILED")
    r.w("FINISHED" if ok else "FAILED")
    r.close()
    to_clipboard_file(r.path)
    open_in_notepad(r.path)
    return 0 if ok else 1


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "changes"
    raise SystemExit({"changes": changes, "preview": preview, "undo": undo}.get(mode, changes)())
