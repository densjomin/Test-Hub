# -*- coding: utf-8 -*-
"""Сортировщик загрузок: сам раскладывает файлы из чата с ИИ по папкам проектов Unreal.

Умеет несколько проектов сразу (MONASTERY, FIELDTEST, ...).

Режимы:
  sorter_01_main.py install  — проверить настройки, включить автозапуск, запустить в фоне
  sorter_01_main.py run      — работать в фоне (следить за папкой «Загрузки»)
  sorter_01_main.py stop     — остановить (автозапуск остаётся)
  sorter_01_main.py remove   — остановить и убрать из автозапуска
  sorter_01_main.py add      — добавить ещё один проект (перетащить .uproject)
  sorter_01_main.py switch   — выбрать АКТИВНЫЙ проект (куда летит код без имени проекта)
  sorter_01_main.py status   — работает ли, какие проекты, последние строки журнала
  sorter_01_main.py activate ИМЯ — сделать проект активным (зовёт меню ПОМОЩНИК)
  sorter_01_main.py pack ИМЯ     — пересобрать папку ДЛЯ_ЧАТА проекта
  sorter_01_main.py clean ИМЯ    — почистить мусор проекта (логи, падения, старые автосохранения)

Само, в фоне:
  - пришёл архив с RUN_*.bat — справа внизу всплывает окошко «Запустить / Потом»;
  - после того как в проект прилетели код или листочки и «Загрузки» затихли на 15 секунд —
    пересобирается папка <проект>\ДЛЯ_ЧАТА (архив Source + листочки);
  - в папке листочков — по ОДНОЙ свежей версии каждого (правила, словарь, выжимка, напоминалка),
    прежние — в Листочки\\_старые (в чат не идут); имена-кракозябры чинятся сами;
  - раз в сутки, если мусора (логи, отчёты о падениях) больше 1 ГБ и Unreal закрыт — чистка;
  - прилетел код без своего RUN_*.bat — через 15 секунд тишины сборка в фоне
    (Scripts\\Tools\\tools_07_build.py --auto); Unreal открыт — окошко «закрой Unreal — соберу».

Что куда (ИМЯ = имя проекта, как у файла .uproject):
  ИМЯ_*.zip       → в ЭТОТ проект: Source, Scripts, Config — в папку проекта с заменой,
                    листочки (.txt) — в его папку листочков; архив удаляется
  ИМЯ_*.txt       → в папку листочков ЭТОГО проекта (старый — в копилку _Backup)
  *.h / *.cpp / *.cs (без имени проекта) → в Source АКТИВНОГО проекта
  1_ПРАВИЛА.txt и т.п. → в листочки АКТИВНОГО проекта (только если PLAIN_NOTES=1)
  всё остальное — не трогаю, лежит в «Загрузках».
Всё, что заменяется, сначала копируется в _Backup\\<дата_время>; там же _manifest.txt —
список, что пришло (по нему работает машина времени: Scripts\\Tools\\tools_08_history.py).
Скопированным файлам ставится время «сейчас», чтобы сборка их точно заметила.
"""
import os
import re
import sys
import time
import shutil
import socket
import zipfile
import tempfile
import datetime
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
SETTINGS_FILE = os.path.join(HERE, "sorter_settings.txt")
LOG_FILE = os.path.join(OUT, "sorter_log.txt")
STOP_FLAG = os.path.join(OUT, "STOP")
LOCK_PORT = 47613                  # занятый порт = сортировщик уже работает
POLL_SECONDS = 1.5                 # как часто смотреть в «Загрузки»
STABLE_POLLS = 2                   # сколько раз подряд размер файла не менялся
BACKUP_KEEP = 40                   # сколько последних копилок хранить
LOG_MAX_BYTES = 1_000_000
MAX_PROJECTS = 9
UNFINISHED_EXT = (".crdownload", ".tmp", ".part", ".partial", ".download")
CODE_EXT = (".h", ".cpp", ".cs")
ZIP_PROJECT_FOLDERS = ("Source", "Scripts", "Config")
PLAIN_NOTE_RE = re.compile(r"^\d+_[^\\/]+\.txt$", re.IGNORECASE)
COPY_SUFFIX_RE = re.compile(r" ?\(\d+\)(?=\.[^.]+$)")
STARTUP_LINK_NAME = "Sorter_{}.lnk"
STATUS_LOG_LINES = 40
PROJECTS_LIST_FILE = os.path.join(HERE, "pomoshnik_projects.txt")
MENU_PS1 = os.path.join(HERE, "pomoshnik_menu.ps1")
POPUP_PS1 = os.path.join(HERE, "pomoshnik_popup.ps1")
ICON_FILE = os.path.join(HERE, "pomoshnik.ico")
MENU_LINK_NAME = "ПОМОЩНИК.lnk"
OLD_DESKTOP_LINKS = ("УБИТЬ UNREAL.lnk",)
PACK_DIR_NAME = "ДЛЯ_ЧАТА"
PACK_OPTIONAL = "_по_желанию"
PACK_QUIET_SECONDS = 15           # «Загрузки» молчат столько — пересобираем папку для чата
MAIN_NOTE_WORDS = ("ВЫЖИМКА", "СЛОВАРЬ", "НАПОМИНАЛКА", "ПРАВИЛА")
OLD_NOTES_DIR = "_старые"         # прежние версии листочков — в чат не идут
OLD_NOTES_KEEP = 10               # сколько старых версий каждого листочка хранить
NOTE_TAIL_RE = re.compile(r"([ _\-]*(V|ВЕР|ВЕРСИЯ)?[ _\-]*\d+)$", re.IGNORECASE)
BOX_CHARS_RE = re.compile(r"[─-╿]")   # ╗╨╤ и т.п. — признак кракозябр
FIRST_MESSAGE_RE = re.compile(r"ПЕРВОЕ СООБЩЕНИЕ", re.IGNORECASE)
CLEAN_LIMIT_BYTES = 1024 ** 3     # мусора больше — чистим сами
CLEAN_FIRST_DELAY = 120           # первая проверка через 2 минуты после старта
CLEAN_EVERY = 24 * 3600
AUTOSAVE_KEEP_DAYS = 7
NO_WINDOW = 0x08000000
DETACHED = 0x00000008
OBSOLETE_TOOLS = ("RUN_PACK_CHAT.bat", "RUN_CHECK_PC.bat", "RUN_CLEAN.bat", "RUN_CLEAN_DEEP.bat",
                  "RUN_SHOTS.bat", "RUN_KILL_UNREAL.bat", "RUN_TOOLS_INSTALL.bat", "tools_01_pack.py",
                  "tools_04_clean.py", "tools_05_shots.py", "tools_05_shots_job.py",
                  "tools_05_shots_start.py", "tools_06_install.py")
PENDING_PACK = {}                 # имя проекта → проект, ждёт пересборки папки для чата
PENDING_BUILD = {}                # имя проекта → проект, ждёт сборки кода в фоне
MANIFEST_NAME = "_manifest.txt"
BUILD_SCRIPT = "tools_07_build.py"
BUILD_LOCK_MAX_AGE = 2 * 3600     # замок сборки старше — сборка давно умерла, не ждём


# ---------------------------------------------------------------- общее

def now_text():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(line):
    os.makedirs(OUT, exist_ok=True)
    try:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX_BYTES:
            shutil.move(LOG_FILE, LOG_FILE + ".old")
    except OSError:
        pass
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write("{}  {}\n".format(now_text(), line))


def beep(ok=True):
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK if ok else winsound.MB_ICONHAND)
    except Exception:
        pass


def suffix(i):
    """Номер проекта → окончание ключа: 1 → '', 2 → '_2'."""
    return "" if i == 1 else "_{}".format(i)


def read_settings():
    """Файл настроек: строки КЛЮЧ=значение, # — комментарий."""
    data = {}
    if not os.path.exists(SETTINGS_FILE):
        return data
    with open(SETTINGS_FILE, "r", encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            data[key.strip().upper()] = value.strip().strip('"')
    return data


def write_settings(data):
    lines = [
        "# Настройки сортировщика. Меняй только то, что после знака =",
        "# Проекты (файлы .uproject). Первый — PROJECT_FILE, следующие — PROJECT_FILE_2, _3 ...",
        "# Папка листочков проекта — NOTES_FOLDER (для первого), NOTES_FOLDER_2 ... (пусто — <проект>\\Листочки)",
    ]
    for i in range(1, MAX_PROJECTS + 1):
        pf = data.get("PROJECT_FILE" + suffix(i), "")
        if i > 1 and not pf:
            continue
        lines.append("PROJECT_FILE{}={}".format(suffix(i), pf))
        lines.append("NOTES_FOLDER{}={}".format(suffix(i), data.get("NOTES_FOLDER" + suffix(i), "")))
    lines += [
        "# Активный проект: туда летят файлы кода без имени проекта (Door.h) и листочки 1_ПРАВИЛА.txt.",
        "# Пусто — первый. Поменять проще всего файлом RUN_SORTER_SWITCH.bat",
        "ACTIVE_PROJECT={}".format(data.get("ACTIVE_PROJECT", "")),
        "# 1 — раскладывать и листочки без имени проекта (1_ПРАВИЛА.txt), 0 — только ИМЯ_*.txt:",
        "PLAIN_NOTES={}".format(data.get("PLAIN_NOTES", "0")),
        "# Папка загрузок (пусто — найти самой):",
        "DOWNLOADS_FOLDER={}".format(data.get("DOWNLOADS_FOLDER", "")),
        "# Приставка файлов из чата (пусто — имя проекта). Например LUBITEL: берутся только LUBITEL_*,",
        "# приставка при раскладке срезается (LUBITEL_Door.h → Door.h). Файлы без неё не трогаются:",
        "FILE_PREFIX={}".format(data.get("FILE_PREFIX", "")),
        "# Python, которым меню ПОМОЩНИК зовёт сортировщик (ставит установка):",
        "PYTHON={}".format(data.get("PYTHON", "")),
    ]
    with open(SETTINGS_FILE, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")


class Project:
    def __init__(self, project_file, notes_folder, index):
        self.index = index
        self.project_file = project_file
        self.project_dir = os.path.dirname(project_file)
        self.project_name = os.path.splitext(os.path.basename(project_file))[0]
        self.notes_dir = notes_folder or os.path.join(self.project_dir, "Листочки")
        self.backup_root = os.path.join(self.project_dir, "_Backup")
        self.source_module = os.path.join(self.project_dir, "Source", self.project_name)

    def ok(self):
        return bool(self.project_file) and os.path.isfile(self.project_file)


class Config:
    def __init__(self, data):
        self.data = data
        self.projects = []
        self.missing = []
        for i in range(1, MAX_PROJECTS + 1):
            pf = data.get("PROJECT_FILE" + suffix(i), "")
            if not pf:
                continue
            p = Project(pf, data.get("NOTES_FOLDER" + suffix(i), ""), i)
            (self.projects if p.ok() else self.missing).append(p)
        self.plain_notes = data.get("PLAIN_NOTES", "0").strip() == "1"
        self.file_prefix = data.get("FILE_PREFIX", "").strip().strip("_")
        if self.file_prefix:
            # режим «одна приставка»: только первый проект, без активного и без 1_ПРАВИЛА.txt
            self.projects = self.projects[:1]
            self.plain_notes = False
        self.downloads = data.get("DOWNLOADS_FOLDER") or find_downloads()
        wanted = data.get("ACTIVE_PROJECT", "").casefold()
        self.active = next((p for p in self.projects if p.project_name.casefold() == wanted), None)
        if self.active is None and self.projects:
            self.active = self.projects[0]

    def problems(self):
        found = []
        if not self.projects:
            found.append("в настройках нет ни одного рабочего проекта (PROJECT_FILE)")
        if not os.path.isdir(self.downloads):
            found.append("не найдена папка загрузок: {}".format(self.downloads))
        return found

    def owner(self, name):
        """Проект, чьё имя стоит в начале файла (ИМЯ_...). Самое длинное совпадение побеждает."""
        if self.file_prefix:
            ok = name.casefold().startswith((self.file_prefix + "_").casefold())
            return self.projects[0] if ok and self.projects else None
        best = None
        for p in self.projects:
            if name.casefold().startswith((p.project_name + "_").casefold()):
                if best is None or len(p.project_name) > len(best.project_name):
                    best = p
        return best


def find_downloads():
    """Настоящая папка «Загрузки» из настроек Windows (её могли перенести на другой диск)."""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        value, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
        path = os.path.expandvars(value)
        if os.path.isdir(path):
            return path
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


def clean_name(name):
    """«MONASTERY_СЛОВАРЬ (1).txt» → «MONASTERY_СЛОВАРЬ.txt» (браузер плодит копии)."""
    return COPY_SUFFIX_RE.sub("", name)


def is_plain_note(name, cfg):
    return cfg.plain_notes and name.lower().endswith(".txt") and bool(PLAIN_NOTE_RE.match(name))


def classify(name, cfg):
    """Возвращает (вид, проект) или (None, None) — не моё."""
    low = name.lower()
    if low.endswith(UNFINISHED_EXT):
        return None, None
    clean = clean_name(name)
    owner = cfg.owner(clean)
    if low.endswith(".zip"):
        return ("zip", owner) if owner else (None, None)
    if low.endswith(".txt"):
        if owner:
            return "note", owner
        if is_plain_note(clean, cfg) and cfg.active:
            return "note", cfg.active
        return None, None
    if low.endswith(CODE_EXT):
        target = owner if cfg.file_prefix else (owner or cfg.active)
        return ("code", target) if target else (None, None)
    return None, None


def strip_prefix(name, cfg):
    """LUBITEL_Door.h → Door.h (только в режиме FILE_PREFIX)."""
    if cfg.file_prefix and name.casefold().startswith((cfg.file_prefix + "_").casefold()):
        return name[len(cfg.file_prefix) + 1:]
    return name


def unreal_running():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq UnrealEditor.exe", "/NH"],
                             capture_output=True, text=True, errors="replace", timeout=15,
                             creationflags=0x08000000).stdout
        return "unrealeditor.exe" in out.lower()
    except Exception:
        return False


# ---------------------------------------------------------------- копилка

class Backup:
    """Копилка одного прилёта: старые версии + _manifest.txt (что заменено, что новое)."""

    def __init__(self, project, source=""):
        self.p = project
        self.dir = None
        self.count = 0
        self.source = source
        self.entries = []

    def _ensure_dir(self):
        if self.dir is None:
            stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            d, n = os.path.join(self.p.backup_root, stamp), 2
            while os.path.exists(d):
                d = os.path.join(self.p.backup_root, "{}_{}".format(stamp, n))
                n += 1
            self.dir = d
            os.makedirs(d, exist_ok=True)

    def save(self, target):
        """Перед заменой кладёт старый файл в _Backup\\<дата_время>\\<тот же путь>."""
        self._ensure_dir()
        if not os.path.isfile(target):
            self.entries.append(("НОВЫЙ", "", target))
            return
        rel = os.path.relpath(target, self.p.project_dir)
        if rel.startswith(".."):
            rel = os.path.join("_outside", os.path.basename(target))
        dest = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(target, dest)
        self.count += 1
        self.entries.append(("ЗАМЕНЁН", rel, target))

    def finish(self):
        """Список прилёта для машины времени."""
        if self.dir is None or not self.entries:
            return
        with open(os.path.join(self.dir, MANIFEST_NAME), "w", encoding="utf-8") as f:
            f.write("ИСТОЧНИК\t{}\n".format(self.source))
            f.write("ВРЕМЯ\t{}\n".format(now_text()))
            for kind, rel, target in self.entries:
                f.write("{}\t{}\t{}\n".format(kind, rel, target))


def prune_backups(project):
    try:
        stamps = sorted(d for d in os.listdir(project.backup_root)
                        if os.path.isdir(os.path.join(project.backup_root, d)) and d[:2] == "20")
    except OSError:
        return
    for old in stamps[:-BACKUP_KEEP]:
        shutil.rmtree(os.path.join(project.backup_root, old), ignore_errors=True)


def place(src, target, backup):
    """Копирует с заменой и ставит время «сейчас» (иначе UHT может пропустить файл)."""
    backup.save(target)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(src, target)
    os.utime(target, None)


def code_target(filename, project):
    """Файл кода — на место такого же в Source\\ИМЯ, иначе в корень модуля."""
    for root, _dirs, files in os.walk(project.source_module):
        for f in files:
            if f.casefold() == filename.casefold():
                return os.path.join(root, f)
    return os.path.join(project.source_module, filename)


def short(path, project):
    rel = os.path.relpath(path, project.project_dir)
    return path if rel.startswith("..") else "{}\\{}".format(project.project_name, rel)


# ---------------------------------------------------------------- обработка

def zip_member_name(info):
    """Имя файла внутри архива по-человечески.
    Без флага UTF-8 архив может быть и в UTF-8 (так пакуют Linux и многие программы),
    и в старой досовской cp866 (старый «Сжать» Windows). Сначала пробуем UTF-8, потом cp866."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        raw = info.filename.encode("cp437")
    except UnicodeEncodeError:
        return info.filename
    for enc in ("utf-8", "cp866"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return info.filename


def extract_zip(path, dest):
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            name = zip_member_name(info).replace("\\", "/")
            parts = [p for p in name.split("/") if p not in ("", ".", "..")]
            if not parts:
                continue
            out = os.path.join(dest, *parts)
            if info.is_dir():
                os.makedirs(out, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(info) as s, open(out, "wb") as d:
                shutil.copyfileobj(s, d)


def handle_zip(path, p, cfg):
    backup = Backup(p, os.path.basename(path))
    placed, skipped, placed_full = [], [], []
    tmp = tempfile.mkdtemp(prefix="sorter_")
    try:
        extract_zip(path, tmp)   # сначала целиком во временную папку — битый архив не оставит полпроекта
        for root, dirs, files in os.walk(tmp):
            rel_root = os.path.relpath(root, tmp)
            parts = [] if rel_root == "." else rel_root.split(os.sep)
            # где внутри архива начинается Source/Scripts/Config (можно в обёртке-папке)
            anchor = next((i for i, x in enumerate(parts) if x in ZIP_PROJECT_FOLDERS), None)
            for f in files:
                src = os.path.join(root, f)
                if anchor is not None:
                    target = os.path.join(p.project_dir, *parts[anchor:], f)
                elif any(x == "Content" for x in parts):
                    skipped.append(f + " (Content не трогаю — только скриптом)")
                    continue
                elif f.lower().endswith(".txt") and (cfg.owner(clean_name(f)) or is_plain_note(clean_name(f), cfg)):
                    target = os.path.join(p.notes_dir, strip_prefix(clean_name(f), cfg))
                elif f.lower().endswith(CODE_EXT):
                    if not os.path.isdir(p.source_module):
                        skipped.append(f + " (у проекта нет папки Source)")
                        continue
                    target = code_target(strip_prefix(f, cfg), p)
                else:
                    skipped.append(os.path.join(*(parts + [f])))
                    continue
                place(src, target, backup)
                placed.append(short(target, p))
                placed_full.append(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        backup.finish()
    if not placed:
        log("НЕ ПОНЯЛА архив {} — внутри нет Source/Scripts/листочков, оставила в Загрузках".format(
            os.path.basename(path)))
        return False
    os.remove(path)
    log("{} → {} файл(ов): {}{}".format(
        os.path.basename(path), len(placed), ", ".join(placed[:12]),
        " …" if len(placed) > 12 else ""))
    if skipped:
        log("   пропущено: {}".format(", ".join(skipped[:12])))
    if backup.count:
        log("   старые версии ({}) — в {}".format(backup.count, short(backup.dir, p)))
    if any("\\Source\\" in x for x in placed) and unreal_running():
        log("   ВНИМАНИЕ: Unreal открыт — перед сборкой закрой его")
    if any("\\Source\\" in x or p.notes_dir in x for x in placed_full):
        PENDING_PACK[p.project_name] = p
    bats = [x for x in placed_full if os.path.basename(x).upper().startswith("RUN_")
            and x.lower().endswith(".bat") and "\\scripts\\" in x.lower()
            and "\\scripts\\tools\\" not in x.lower()
            and ("\\scripts\\sorter\\" not in x.lower() or "POMOSHNIK" in os.path.basename(x).upper())]
    code_came = any("\\Source\\" in x for x in placed)
    if bats:
        PENDING_BUILD.pop(p.project_name, None)   # скрипт из архива соберёт сам
        show_popup(p, bats)
    elif code_came:
        PENDING_BUILD[p.project_name] = p
    return True


def handle_single(path, kind, p, cfg):
    name = strip_prefix(clean_name(os.path.basename(path)), cfg)
    if kind == "code" and not os.path.isdir(p.source_module):
        log("{} — у активного проекта {} нет папки Source, оставила в Загрузках".format(name, p.project_name))
        return False
    target = os.path.join(p.notes_dir, name) if kind == "note" else code_target(name, p)
    backup = Backup(p, os.path.basename(path))
    try:
        place(path, target, backup)
    finally:
        backup.finish()
    os.remove(path)
    extra = " (старый — в {})".format(short(backup.dir, p)) if backup.count else ""
    log("{} → {}{}".format(os.path.basename(path), short(target, p), extra))
    if kind == "code":
        PENDING_BUILD[p.project_name] = p
    PENDING_PACK[p.project_name] = p
    return True


# ---------------------------------------------------------------- окошко «Запустить»

def popup_startupinfo():
    si = subprocess.STARTUPINFO()
    si.dwFlags |= 1          # STARTF_USESHOWWINDOW
    si.wShowWindow = 1       # SW_SHOWNORMAL — окно Windows Forms показать, а не спрятать
    return si


def show_popup(p, bats):
    """Справа внизу: «Пришёл новый скрипт — Запустить / Потом» (окно рисует PowerShell)."""
    if not os.path.isfile(POPUP_PS1):
        return
    env = dict(os.environ, POMOSHNIK_PROJECT=p.project_name, POMOSHNIK_BATS=";".join(bats))
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA",
                          "-File", POPUP_PS1], env=env, cwd=HERE, creationflags=NO_WINDOW | 0x00000200,
                         startupinfo=popup_startupinfo(), close_fds=True)
        log("   окошко «Запустить»: {}".format(", ".join(os.path.basename(b) for b in bats)))
    except Exception as ex:
        log("   окошко не открылось: {}".format(ex))


# ---------------------------------------------------------------- сборка в фоне

def build_lock(p):
    return os.path.join(p.project_dir, "Scripts", "Tools", "out", "build.lock")


def build_busy(p):
    lock = build_lock(p)
    try:
        return time.time() - os.path.getmtime(lock) < BUILD_LOCK_MAX_AGE
    except OSError:
        return False


def start_build(p):
    """Сборка кода в фоне: сама проверит Unreal, соберёт, при ошибке — листочек в Блокнот."""
    script = os.path.join(p.project_dir, "Scripts", "Tools", BUILD_SCRIPT)
    if not os.path.isfile(script):
        log("   сборка {}: нет {} — запусти RUN_POMOSHNIK_INSTALL.bat".format(p.project_name, BUILD_SCRIPT))
        return
    if not os.path.isdir(p.source_module):
        return
    env = dict(os.environ, POMOSHNIK_POPUP=POPUP_PS1)
    try:
        subprocess.Popen([windowless_python(), script, "--auto"], env=env, cwd=os.path.dirname(script),
                         creationflags=NO_WINDOW | DETACHED, close_fds=True)
        log("СБОРКА {}: пошла в фоне".format(p.project_name))
    except Exception as ex:
        log("СБОРКА {} не запустилась: {}".format(p.project_name, ex))


# ---------------------------------------------------------------- порядок в листочках

def repair_name(name):
    """«ПРОЕКТ_╨б╨╗╨╛╨▓╨░╤А╤М.txt» → «ПРОЕКТ_Словарь.txt» (UTF-8, прочитанный как cp866)."""
    if not BOX_CHARS_RE.search(name):
        return name
    try:
        fixed = name.encode("cp866").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name
    return fixed if re.search("[А-Яа-яЁё]", fixed) else name


def note_kind(filename, p, cfg):
    """Какой это главный листочек: «1_ПРАВИЛА», «LUBITEL_ПРАВИЛА_v2», «ПРОЕКТ_ПРАВИЛА» → ПРАВИЛА.
    «ПРАВИЛА_БОЯ» — это другой листочек, не трогаем (None)."""
    stem = os.path.splitext(clean_name(filename))[0].upper()
    for pre in (cfg.file_prefix, p.project_name):
        if pre and stem.startswith(pre.upper() + "_"):
            stem = stem[len(pre) + 1:]
    stem = re.sub(r"^\d+_", "", stem)
    stem = NOTE_TAIL_RE.sub("", stem).strip(" _-")
    return stem if stem in MAIN_NOTE_WORDS else None


def move_to_old(full, old_dir):
    os.makedirs(old_dir, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(full))
    stamp = datetime.datetime.fromtimestamp(os.path.getmtime(full)).strftime("%Y-%m-%d_%H-%M")
    dest = os.path.join(old_dir, "{}__{}{}".format(base, stamp, ext))
    n = 2
    while os.path.exists(dest):
        dest = os.path.join(old_dir, "{}__{}_{}{}".format(base, stamp, n, ext))
        n += 1
    shutil.move(full, dest)


def prune_old_notes(old_dir, p, cfg):
    """В _старые держим по OLD_NOTES_KEEP последних версий каждого главного листочка."""
    if not os.path.isdir(old_dir):
        return
    groups = {}
    for f in os.listdir(old_dir):
        full = os.path.join(old_dir, f)
        kind = note_kind(f.split("__")[0] + ".txt", p, cfg)
        if kind and os.path.isfile(full):
            groups.setdefault(kind, []).append(full)
    for files in groups.values():
        files.sort(key=os.path.getmtime, reverse=True)
        for old in files[OLD_NOTES_KEEP:]:
            try:
                os.remove(old)
            except OSError:
                pass


def tidy_notes(p, cfg):
    """Порядок в папке листочков:
    1) чинит имена-кракозябры;
    2) каждого главного листочка (правила, словарь, выжимка, напоминалка) оставляет
       ОДНУ самую свежую версию, прежние убирает в Листочки\\_старые.
    Возвращает список строк для журнала."""
    done = []
    d = p.notes_dir
    if not os.path.isdir(d):
        return done
    old_dir = os.path.join(d, OLD_NOTES_DIR)
    # 1) кракозябры
    for f in os.listdir(d):
        full = os.path.join(d, f)
        fixed = repair_name(f)
        if fixed == f or not os.path.isfile(full):
            continue
        target = os.path.join(d, fixed)
        if os.path.exists(target):
            # такой уже есть: свежий остаётся, второй — в _старые
            if os.path.getmtime(full) > os.path.getmtime(target):
                move_to_old(target, old_dir)
                shutil.move(full, target)
            else:
                move_to_old(full, old_dir)
        else:
            shutil.move(full, target)
        done.append("имя починено: {}".format(fixed))
    # 2) по одной свежей версии
    groups = {}
    for f in os.listdir(d):
        full = os.path.join(d, f)
        if not (os.path.isfile(full) and f.lower().endswith(".txt")):
            continue
        kind = note_kind(f, p, cfg)
        if kind:
            groups.setdefault(kind, []).append(full)
    for kind, files in groups.items():
        if len(files) < 2:
            continue
        files.sort(key=os.path.getmtime, reverse=True)
        for old in files[1:]:
            move_to_old(old, old_dir)
            done.append("{} — старая {} убрана в {}".format(kind, os.path.basename(old), OLD_NOTES_DIR))
    prune_old_notes(old_dir, p, cfg)
    return done


def tidy_and_log(p, cfg):
    try:
        for line in tidy_notes(p, cfg):
            log("   листочки {}: {}".format(p.project_name, line))
    except Exception as ex:
        log("   листочки {}: порядок не навела ({})".format(p.project_name, ex))


# ---------------------------------------------------------------- папка для чата

def first_message(text):
    """Текст после заголовка «ПЕРВОЕ СООБЩЕНИЕ» до конца напоминалки."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if FIRST_MESSAGE_RE.search(line):
            body = [x for x in lines[i + 1:] if not (x.strip() and set(x.strip()) <= set("=-"))]
            return "\n".join(body).strip()
    return ""


def first_message_file(p):
    return os.path.join(OUT, "first_message_{}.txt".format(p.project_name))


def make_pack(p, cfg=None):
    """<проект>\\ДЛЯ_ЧАТА: Source_<ИМЯ>_<дата>.zip + главные листочки (остальные — в _по_желанию).
    Сначала порядок в листочках: по одной свежей версии, старые — в _старые (в чат не идут)."""
    tidy_and_log(p, cfg or Config(read_settings()))
    pack = os.path.join(p.project_dir, PACK_DIR_NAME)
    if os.path.isdir(pack):
        shutil.rmtree(pack, ignore_errors=True)
    os.makedirs(pack, exist_ok=True)
    made = []
    src = os.path.join(p.project_dir, "Source")
    if os.path.isdir(src):
        stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
        # имя не начинается с ИМЯ_ — сортировщик этот архив никогда не схватит
        zpath = os.path.join(pack, "Source_{}_{}.zip".format(p.project_name, stamp))
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _dirs, files in os.walk(src):
                for f in files:
                    full = os.path.join(root, f)
                    z.write(full, os.path.relpath(full, p.project_dir))
        made.append(os.path.basename(zpath))
    reminder = None
    if os.path.isdir(p.notes_dir):
        for f in sorted(os.listdir(p.notes_dir)):
            full = os.path.join(p.notes_dir, f)
            if not (os.path.isfile(full) and f.lower().endswith(".txt")):
                continue
            main = any(w in f.upper() for w in MAIN_NOTE_WORDS) or bool(PLAIN_NOTE_RE.match(f))
            dest = pack if main else os.path.join(pack, PACK_OPTIONAL)
            os.makedirs(dest, exist_ok=True)
            shutil.copy2(full, os.path.join(dest, f))
            made.append(f)
            if "НАПОМИНАЛКА" in f.upper():
                reminder = full
    msg = ""
    if reminder:
        with open(reminder, "r", encoding="utf-8-sig", errors="replace") as fh:
            msg = first_message(fh.read())
    os.makedirs(OUT, exist_ok=True)
    with open(first_message_file(p), "w", encoding="utf-8") as fh:
        fh.write(msg + "\n" if msg else "")
    return made


# ---------------------------------------------------------------- чистка

def clean_project(p, force):
    """Логи (кроме текущего), отчёты о падениях, автосохранения старше недели.
    force=False — только если мусора больше CLEAN_LIMIT_BYTES. Возвращает (освобождено, причина)."""
    if unreal_running():
        return 0, "Unreal открыт — не трогаю"
    saved = os.path.join(p.project_dir, "Saved")
    main_log = os.path.normcase(os.path.join(saved, "Logs", p.project_name + ".log"))
    targets = []
    logs = os.path.join(saved, "Logs")
    if os.path.isdir(logs):
        targets += [os.path.join(logs, f) for f in os.listdir(logs)
                    if os.path.normcase(os.path.join(logs, f)) != main_log]
    if os.path.isdir(os.path.join(saved, "Crashes")):
        targets.append(os.path.join(saved, "Crashes"))
    autos = os.path.join(saved, "Autosaves")
    limit = time.time() - AUTOSAVE_KEEP_DAYS * 24 * 3600
    for root, _dirs, files in os.walk(autos):
        for f in files:
            full = os.path.join(root, f)
            try:
                if os.path.getmtime(full) < limit:
                    targets.append(full)
            except OSError:
                pass
    total = sum(dir_size(t) for t in targets)
    if not force and total < CLEAN_LIMIT_BYTES:
        return 0, "мусора мало ({:.0f} МБ)".format(total / 1024 ** 2)
    freed = 0
    for t in targets:
        size = dir_size(t)
        try:
            shutil.rmtree(t) if os.path.isdir(t) else os.remove(t)
            freed += size
        except OSError:
            pass
    return freed, ""


def dir_size(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


# ---------------------------------------------------------------- фон

def settings_stamp():
    try:
        return os.path.getmtime(SETTINGS_FILE)
    except OSError:
        return 0


def run():
    os.makedirs(OUT, exist_ok=True)
    lock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        return  # уже работает другой экземпляр
    if os.path.exists(STOP_FLAG):
        os.remove(STOP_FLAG)
    stamp = settings_stamp()
    cfg = Config(read_settings())
    log("СТАРТ: слежу за {} → проекты: {}; активный (для кода без имени): {}".format(
        cfg.downloads, ", ".join(p.project_name for p in cfg.projects) or "нет",
        cfg.active.project_name if cfg.active else "нет"))
    for p in cfg.missing:
        log("   НЕ НАЙДЕН проект: {}".format(p.project_file))
    watch = {}          # имя → (размер, время, сколько раз подряд не менялся)
    warned = set()
    last_alive_day = datetime.date.today()
    last_activity = 0.0
    next_clean = time.time() + CLEAN_FIRST_DELAY
    while True:
        if os.path.exists(STOP_FLAG):
            os.remove(STOP_FLAG)
            log("СТОП по просьбе")
            break
        if settings_stamp() != stamp:      # настройки поменяли — перечитать без перезапуска
            stamp = settings_stamp()
            cfg = Config(read_settings())
            log("НАСТРОЙКИ ПЕРЕЧИТАНЫ: проекты {}; активный {}".format(
                ", ".join(p.project_name for p in cfg.projects) or "нет",
                cfg.active.project_name if cfg.active else "нет"))
        if datetime.date.today() != last_alive_day:
            last_alive_day = datetime.date.today()
            log("жива, работаю")
        bad = cfg.problems()
        if bad:
            msg = "; ".join(bad)
            if msg not in warned:
                log("ЖДУ: " + msg)
                warned.add(msg)
            time.sleep(POLL_SECONDS * 4)
            continue
        warned.clear()
        try:
            entries = list(os.scandir(cfg.downloads))
        except OSError:
            entries = []
        seen = set()
        for e in entries:
            if not e.is_file():
                continue
            kind, proj = classify(e.name, cfg)
            if kind is None:
                continue
            # Firefox пишет файл рядом с .part — ждём, пока тот исчезнет
            if os.path.exists(e.path + ".part"):
                continue
            seen.add(e.name)
            try:
                st = e.stat()
            except OSError:
                continue
            size, mtime = st.st_size, st.st_mtime
            old = watch.get(e.name)
            calm = old[2] + 1 if old and old[0] == size and old[1] == mtime else 0
            watch[e.name] = (size, mtime, calm)
            if size == 0 or calm < STABLE_POLLS:
                last_activity = time.time()      # ещё качается — упаковку не начинаем
                continue
            last_activity = time.time()
            try:
                ok = handle_zip(e.path, proj, cfg) if kind == "zip" else handle_single(e.path, kind, proj, cfg)
                beep(ok)
                if not ok:
                    watch[e.name] = (size, mtime, -10 ** 9)   # не понятый файл больше не трогаем
                prune_backups(proj)
            except Exception as ex:   # файл занят, битый архив и т.п. — пробуем позже
                log("ОШИБКА с {}: {}".format(e.name, ex))
                beep(False)
                watch[e.name] = (size, mtime, -20)
        for name in list(watch):
            if name not in seen:
                del watch[name]
        if PENDING_PACK and time.time() - last_activity >= PACK_QUIET_SECONDS:
            for name, proj in list(PENDING_PACK.items()):
                try:
                    made = make_pack(proj, cfg)
                    log("ДЛЯ_ЧАТА {} обновлена ({} файл(ов))".format(name, len(made)))
                except Exception as ex:
                    log("ДЛЯ_ЧАТА {} не обновилась: {}".format(name, ex))
            PENDING_PACK.clear()
        if PENDING_BUILD and time.time() - last_activity >= PACK_QUIET_SECONDS:
            for name, proj in list(PENDING_BUILD.items()):
                if build_busy(proj):
                    continue           # уже собирается — дождёмся и соберём ещё раз
                del PENDING_BUILD[name]
                start_build(proj)
        if time.time() >= next_clean:
            next_clean = time.time() + CLEAN_EVERY
            for proj in cfg.projects:
                try:
                    freed, why = clean_project(proj, force=False)
                    if freed:
                        log("ЧИСТКА {}: освобождено {:.0f} МБ".format(proj.project_name, freed / 1024 ** 2))
                except Exception as ex:
                    log("ЧИСТКА {} не вышла: {}".format(proj.project_name, ex))
        time.sleep(POLL_SECONDS)


def is_running():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
        return False
    except OSError:
        return True
    finally:
        s.close()


def stop_running(wait=8.0):
    if not is_running():
        return True
    os.makedirs(OUT, exist_ok=True)
    open(STOP_FLAG, "w").close()
    end = time.time() + wait
    while time.time() < end:
        if not is_running():
            return True
        time.sleep(0.5)
    return not is_running()


def windowless_python():
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return w if os.path.isfile(w) else exe


def startup_link(cfg):
    folder = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
    first = cfg.projects[0].project_name if cfg.projects else "Sorter"
    return os.path.join(folder, STARTUP_LINK_NAME.format(first))


def make_startup_link(cfg):
    link = startup_link(cfg)
    env = dict(os.environ,
               SORTER_LNK=link,
               SORTER_TGT=windowless_python(),
               SORTER_ARGS='"{}" run'.format(os.path.abspath(__file__)),
               SORTER_WD=HERE)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SORTER_LNK);"
          "$s.TargetPath=$env:SORTER_TGT;$s.Arguments=$env:SORTER_ARGS;"
          "$s.WorkingDirectory=$env:SORTER_WD;$s.WindowStyle=7;$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   env=env, check=True, capture_output=True, timeout=60)
    return os.path.isfile(link)


def start_background():
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED, NEW_GROUP, NO_WINDOW
    subprocess.Popen([windowless_python(), os.path.abspath(__file__), "run"],
                     cwd=HERE, creationflags=flags, close_fds=True)
    for _ in range(20):
        time.sleep(0.5)
        if is_running():
            return True
    return False


def restart():
    stop_running()
    return start_background()


def ask_project_file():
    print()
    print("Перетащи мышкой в это окно файл своего проекта (.uproject)")
    print("и нажми Enter:")
    path = input("> ").strip().strip('"')
    return path


# ---------------------------------------------------------------- отчёты

class Report:
    def __init__(self, name):
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, name)
        self.f = open(self.path, "w", encoding="utf-8")

    def w(self, line=""):
        self.f.write(line + "\n")
        self.f.flush()
        print(line)

    def close(self):
        self.f.close()


def describe(r, cfg):
    for p in cfg.projects:
        mark = "  <- АКТИВНЫЙ" if p is cfg.active else ""
        r.w("Проект {}: {}{}".format(p.index, p.project_name, mark))
        r.w("    файл:      {}".format(p.project_file))
        r.w("    листочки:  {}".format(p.notes_dir))
        r.w("    код:       {}{}".format(p.source_module,
                                         "" if os.path.isdir(p.source_module) else "  (папки нет — проект без C++)"))
    for p in cfg.missing:
        r.w("НЕ НАЙДЕН проект: {}".format(p.project_file))
    r.w("Загрузки:   {}".format(cfg.downloads))


def rules(r, cfg):
    r.w("Правила раскладки:")
    if cfg.file_prefix and cfg.projects:
        p = cfg.projects[0]
        r.w("  {0}_*.zip → код, скрипты, настройки — в проект {1}".format(cfg.file_prefix, p.project_name))
        r.w("  {0}_1_ПРАВИЛА.txt и другие листочки → в {1} (приставка срезается)".format(cfg.file_prefix, p.notes_dir))
        r.w("  {0}_Door.h и другой код → в Source (приставка срезается)".format(cfg.file_prefix))
        r.w("  файлы БЕЗ приставки {}_ сортировщик не трогает — они спокойно лежат в Загрузках".format(cfg.file_prefix))
        r.w("Журнал: ярлык ПОМОЩНИК → Что куда улетело")
        return
    for p in cfg.projects:
        r.w("  {0}_*.zip / {0}_*.txt → в проект {0}".format(p.project_name))
    if cfg.active:
        r.w("  *.h / *.cpp / *.cs без имени проекта → в Source активного ({})".format(cfg.active.project_name))
        if cfg.plain_notes:
            r.w("  1_ПРАВИЛА.txt, 2_СЛОВАРЬ.txt и т.п. → в листочки активного ({})".format(cfg.active.project_name))
    r.w("  остальное (.py, .bat, картинки ...) не трогаю — лежит в Загрузках")
    r.w("Журнал: out\\sorter_log.txt (RUN_SORTER_LOG.bat)")


def desktop_dir():
    """Рабочий стол (его могли перенести в OneDrive)."""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        path = os.path.expandvars(winreg.QueryValueEx(key, "Desktop")[0])
        if os.path.isdir(path):
            return path
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def make_menu_link():
    link = os.path.join(desktop_dir(), MENU_LINK_NAME)
    env = dict(os.environ,
               SORTER_LNK=link,
               SORTER_TGT=os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                       r"System32\WindowsPowerShell\v1.0\powershell.exe"),
               SORTER_ARGS='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{}"'.format(MENU_PS1),
               SORTER_WD=HERE, SORTER_ICON=ICON_FILE + ",0")
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SORTER_LNK);"
          "$s.TargetPath=$env:SORTER_TGT;$s.Arguments=$env:SORTER_ARGS;"
          "$s.WorkingDirectory=$env:SORTER_WD;$s.IconLocation=$env:SORTER_ICON;$s.WindowStyle=7;$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   env=env, check=True, capture_output=True, timeout=60, creationflags=NO_WINDOW)
    for old in OLD_DESKTOP_LINKS:
        try:
            os.remove(os.path.join(desktop_dir(), old))
        except OSError:
            pass
    return os.path.isfile(link)


def projects_from_list(data):
    """pomoshnik_projects.txt: по папке проекта на строку → ключи PROJECT_FILE…; листочки не теряем."""
    if not os.path.isfile(PROJECTS_LIST_FILE):
        return None
    old_notes = {}
    for i in range(1, MAX_PROJECTS + 1):
        pf = data.get("PROJECT_FILE" + suffix(i), "")
        if pf:
            old_notes[os.path.normcase(os.path.abspath(pf))] = data.get("NOTES_FOLDER" + suffix(i), "")
    found, missing = [], []
    with open(PROJECTS_LIST_FILE, "r", encoding="utf-8-sig") as f:
        for raw in f:
            folder = raw.strip().strip('"')
            if not folder or folder.startswith("#"):
                continue
            ups = sorted(x for x in os.listdir(folder) if x.lower().endswith(".uproject")) if os.path.isdir(folder) else []
            (found.append(os.path.join(folder, ups[0])) if ups else missing.append(folder))
    for k in list(data):
        if re.match(r"^(PROJECT_FILE|NOTES_FOLDER)(_\d+)?$", k):
            del data[k]
    for i, pf in enumerate(found[:MAX_PROJECTS], 1):
        data["PROJECT_FILE" + suffix(i)] = pf
        data["NOTES_FOLDER" + suffix(i)] = old_notes.get(os.path.normcase(os.path.abspath(pf)), "")
    return missing


def spread_tools(cfg, r):
    """Scripts\\Tools рядом с сортировщиком → во все проекты; старые ненужные помощники — убрать."""
    tools_src = os.path.abspath(os.path.join(HERE, "..", "Tools"))
    for p in cfg.projects:
        dst = os.path.join(p.project_dir, "Scripts", "Tools")
        if os.path.isdir(tools_src) and os.path.normcase(dst) != os.path.normcase(tools_src):
            os.makedirs(dst, exist_ok=True)
            for f in os.listdir(tools_src):
                full = os.path.join(tools_src, f)
                if os.path.isfile(full) and not f.startswith("out"):
                    shutil.copy2(full, os.path.join(dst, f))
        removed = 0
        for f in OBSOLETE_TOOLS:
            try:
                os.remove(os.path.join(dst, f))
                removed += 1
            except OSError:
                pass
        r.w("      {}: помощники на месте{}".format(p.project_name,
                                                   ", убрано старых: {}".format(removed) if removed else ""))


def install():
    r = Report("sorter_install_report.txt")
    r.w("ПОМОЩНИК И СОРТИРОВЩИК — УСТАНОВКА  ({})".format(now_text()))
    r.w("=" * 60)
    ok = True
    try:
        data = read_settings()
        missing = projects_from_list(data)
        if missing is None and not os.path.isfile(data.get("PROJECT_FILE", "")):
            data["PROJECT_FILE"] = ask_project_file()
        for m in missing or []:
            r.w("НЕ НАЙДЕН проект в папке: {}".format(m))
        data["PYTHON"] = sys.executable
        write_settings(data)
        cfg = Config(read_settings())
        if cfg.active is not None and data.get("ACTIVE_PROJECT") != cfg.active.project_name:
            data["ACTIVE_PROJECT"] = cfg.active.project_name
            write_settings(data)
        describe(r, cfg)
        r.w("")
        bad = cfg.problems()
        if bad:
            for b in bad:
                r.w("ОШИБКА: " + b)
            raise RuntimeError("настройки неверные — поправь sorter_settings.txt и запусти снова")
        for p in cfg.projects:
            os.makedirs(p.notes_dir, exist_ok=True)
            os.makedirs(p.backup_root, exist_ok=True)

        r.w("[1/5] Старый сортировщик ... " +
            (("остановлен" if stop_running() else "НЕ ОСТАНОВИЛСЯ") if is_running() else "не работал"))
        try:
            r.w("[2/5] Автозапуск вместе с Windows ... " + ("ok" if make_startup_link(cfg) else "НЕ ВЫШЛО"))
        except Exception as ex:
            r.w("[2/5] Автозапуск НЕ ВЫШЕЛ ({})".format(ex))
        r.w("[3/5] Помощники во все проекты")
        spread_tools(cfg, r)
        try:
            r.w("[4/5] Ярлык ПОМОЩНИК на рабочем столе ... " + ("ok" if make_menu_link() else "НЕ ВЫШЛО"))
        except Exception as ex:
            ok = False
            r.w("[4/5] Ярлык НЕ ВЫШЕЛ ({})".format(ex))
        started = start_background()
        r.w("[5/5] Запуск в фоне ... " + ("ok" if started else "НЕ ЗАПУСТИЛСЯ"))
        if not started:
            ok = False
        for p in cfg.projects:
            try:
                make_pack(p, cfg)
                r.w("      папка {}\\{} готова".format(p.project_name, PACK_DIR_NAME))
            except Exception as ex:
                r.w("      папка для чата {} не собралась: {}".format(p.project_name, ex))
        r.w("")
        rules(r, cfg)
    except Exception as ex:
        ok = False
        r.w("")
        r.w("ОШИБКА: {}".format(ex))
    r.w("")
    r.w("SORTER_INSTALL_OK" if ok else "SORTER_INSTALL_FAILED")
    r.w("FINISHED" if ok else "FAILED")
    r.close()
    return 0 if ok else 1


def find_project(name):
    cfg = Config(read_settings())
    return cfg, next((p for p in cfg.projects if p.project_name.casefold() == (name or "").casefold()), None)


def activate(name):
    data = read_settings()
    cfg, p = find_project(name)
    if p is None:
        return 1
    if data.get("ACTIVE_PROJECT") != p.project_name:
        data["ACTIVE_PROJECT"] = p.project_name
        write_settings(data)     # фоновый сортировщик перечитает сам
        log("АКТИВНЫЙ проект: {} (выбран в меню)".format(p.project_name))
    return 0


def pack_mode(name):
    cfg, p = find_project(name)
    if p is None:
        return 1
    make_pack(p, cfg)
    return 0


def clean_mode(name):
    r = Report("clean_report.txt")
    r.w("ЧИСТКА МУСОРА — {}  ({})".format(name, now_text()))
    r.w("=" * 60)
    _cfg, p = find_project(name)
    ok = p is not None
    if not ok:
        r.w("нет такого проекта: {}".format(name))
    else:
        freed, why = clean_project(p, force=True)
        if why:
            ok = False
            r.w(why)
        else:
            r.w("Удалены старые логи, отчёты о падениях и автосохранения старше {} дней.".format(AUTOSAVE_KEEP_DAYS))
            r.w("Освобождено: {:.0f} МБ".format(freed / 1024 ** 2))
            r.w("Код, карты, ассеты и скрипты не тронуты.")
    r.w("")
    r.w("FINISHED" if ok else "FAILED")
    r.close()
    return 0 if ok else 1


def add():
    r = Report("sorter_add_report.txt")
    r.w("СОРТИРОВЩИК — ДОБАВИТЬ ПРОЕКТ  ({})".format(now_text()))
    r.w("=" * 60)
    ok = True
    try:
        data = read_settings()
        cfg = Config(data)
        r.w("Уже есть: {}".format(", ".join(p.project_name for p in cfg.projects) or "ничего"))
        path = ask_project_file()
        if not path.lower().endswith(".uproject") or not os.path.isfile(path):
            raise RuntimeError("это не файл .uproject: {}".format(path))
        name = os.path.splitext(os.path.basename(path))[0]
        taken = [i for i in range(1, MAX_PROJECTS + 1) if data.get("PROJECT_FILE" + suffix(i))]
        for i in taken:
            if os.path.normcase(os.path.abspath(data["PROJECT_FILE" + suffix(i)])) == os.path.normcase(os.path.abspath(path)):
                raise RuntimeError("проект {} уже есть в списке".format(name))
        free = next((i for i in range(1, MAX_PROJECTS + 1) if i not in taken), None)
        if free is None:
            raise RuntimeError("больше {} проектов не умею".format(MAX_PROJECTS))
        data["PROJECT_FILE" + suffix(free)] = path
        print()
        print("Сделать {} активным (туда полетит код без имени проекта)? Напиши y или n и Enter:".format(name))
        if input("> ").strip().lower().startswith(("y", "д")):
            data["ACTIVE_PROJECT"] = name
        write_settings(data)
        cfg = Config(read_settings())
        for p in cfg.projects:
            os.makedirs(p.notes_dir, exist_ok=True)
            os.makedirs(p.backup_root, exist_ok=True)
        r.w("Добавлен: {}".format(name))
        r.w("")
        describe(r, cfg)
        r.w("")
        r.w("Перезапуск сортировщика ... " + ("ok" if restart() else "НЕ ЗАПУСТИЛСЯ"))
        r.w("")
        rules(r, cfg)
    except Exception as ex:
        ok = False
        r.w("")
        r.w("ОШИБКА: {}".format(ex))
    r.w("")
    r.w("SORTER_ADD_OK" if ok else "SORTER_ADD_FAILED")
    r.w("FINISHED" if ok else "FAILED")
    r.close()
    return 0 if ok else 1


def switch():
    r = Report("sorter_switch_report.txt")
    r.w("СОРТИРОВЩИК — АКТИВНЫЙ ПРОЕКТ  ({})".format(now_text()))
    r.w("=" * 60)
    ok = True
    try:
        data = read_settings()
        cfg = Config(data)
        if not cfg.projects:
            raise RuntimeError("проектов нет — сначала RUN_SORTER_INSTALL.bat")
        print()
        for n, p in enumerate(cfg.projects, 1):
            print("  {} — {}{}".format(n, p.project_name, "   (сейчас активный)" if p is cfg.active else ""))
        print()
        print("Напиши номер проекта и нажми Enter:")
        pick = input("> ").strip()
        if not pick.isdigit() or not 1 <= int(pick) <= len(cfg.projects):
            raise RuntimeError("нет такого номера: {}".format(pick))
        data["ACTIVE_PROJECT"] = cfg.projects[int(pick) - 1].project_name
        write_settings(data)
        cfg = Config(read_settings())
        r.w("Активный теперь: {}".format(cfg.active.project_name))
        r.w("Перезапуск сортировщика ... " + ("ok" if restart() else "НЕ ЗАПУСТИЛСЯ"))
        r.w("")
        rules(r, cfg)
    except Exception as ex:
        ok = False
        r.w("")
        r.w("ОШИБКА: {}".format(ex))
    r.w("")
    r.w("SORTER_SWITCH_OK" if ok else "SORTER_SWITCH_FAILED")
    r.w("FINISHED" if ok else "FAILED")
    r.close()
    return 0 if ok else 1


def status():
    r = Report("sorter_status.txt")
    running = is_running()
    r.w("СОРТИРОВЩИК — СОСТОЯНИЕ  ({})".format(now_text()))
    r.w("=" * 60)
    r.w("Сейчас: " + ("РАБОТАЕТ" if running else "НЕ РАБОТАЕТ — запусти RUN_SORTER_INSTALL.bat"))
    cfg = Config(read_settings())
    describe(r, cfg)
    r.w("")
    r.w("Последние строки журнала:")
    r.w("-" * 60)
    try:
        with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            for line in f.readlines()[-STATUS_LOG_LINES:]:
                r.w(line.rstrip("\n"))
    except OSError:
        r.w("(журнал пока пустой)")
    r.close()
    return 0


def stop(remove_autostart=False):
    r = Report("sorter_stop_report.txt")
    r.w("СОРТИРОВЩИК — {}  ({})".format("УДАЛЕНИЕ" if remove_autostart else "ОСТАНОВКА", now_text()))
    r.w("=" * 60)
    stopped = stop_running()
    r.w("Остановлен ... " + ("ok" if stopped else "НЕ ОСТАНОВИЛСЯ"))
    if remove_autostart:
        cfg = Config(read_settings())
        link = startup_link(cfg)
        if os.path.isfile(link):
            os.remove(link)
        r.w("Убран из автозапуска ... ok")
        r.w("Файлы сортировщика можно удалить вместе с папкой Scripts\\Sorter.")
    else:
        r.w("Автозапуск остался: после перезагрузки компа сортировщик включится сам.")
    r.w("")
    r.w("FINISHED" if stopped else "FAILED")
    r.close()
    return 0 if stopped else 1


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    arg = sys.argv[2] if len(sys.argv) > 2 else ""
    modes = {"install": install, "add": add, "switch": switch, "status": status,
             "activate": lambda: activate(arg), "pack": lambda: pack_mode(arg), "clean": lambda: clean_mode(arg),
             "stop": lambda: stop(False), "remove": lambda: stop(True)}
    if mode in modes:
        sys.exit(modes[mode]())
    run()
