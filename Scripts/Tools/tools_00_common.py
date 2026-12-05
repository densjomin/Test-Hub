# -*- coding: utf-8 -*-
"""Общие помощники для скриптов Scripts\\Tools (любой проект Unreal).

Папка Tools лежит в <проект>\\Scripts\\Tools — проект находится сам, на два уровня выше.
"""
import os
import re
import sys
import glob
import shutil
import datetime
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
PROJECT_DIR = os.path.abspath(os.path.join(HERE, "..", ".."))
SETTINGS_FILE = os.path.join(HERE, "tools_settings.txt")
NO_WINDOW = 0x08000000
UNREAL_PROCESSES = ("UnrealEditor.exe", "UnrealEditor-Cmd.exe", "ShaderCompileWorker.exe")


def now_text():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def find_project_file():
    found = sorted(glob.glob(os.path.join(PROJECT_DIR, "*.uproject")))
    return found[0] if found else ""


PROJECT_FILE = find_project_file()
PROJECT_NAME = os.path.splitext(os.path.basename(PROJECT_FILE))[0] if PROJECT_FILE else ""


def read_settings(path=SETTINGS_FILE):
    data = {}
    if not os.path.isfile(path):
        return data
    with open(path, "r", encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data[k.strip().upper()] = v.strip().strip('"')
    return data


SETTINGS = read_settings()


class Report:
    """Отчёт пишется по ходу работы, строка за строкой (упадёт — видно, где)."""

    def __init__(self, name):
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, name)
        self.f = open(self.path, "w", encoding="utf-8")

    def w(self, line=""):
        self.f.write(line + "\n")
        self.f.flush()
        try:
            print(line)
        except UnicodeEncodeError:
            print(line.encode("ascii", "replace").decode())

    def close(self):
        self.f.close()


def running_processes():
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             timeout=20, creationflags=NO_WINDOW, errors="replace").stdout
    except Exception:
        return {}
    counts = {}
    for line in out.splitlines():
        name = line.split('","')[0].strip('"').lower()
        if name:
            counts[name] = counts.get(name, 0) + 1
    return counts


def unreal_running():
    procs = running_processes()
    return [p for p in UNREAL_PROCESSES if p.lower() in procs]


def editor_exe():
    """Python лежит в <UE>\\Engine\\Binaries\\ThirdParty\\Python3\\Win64 — редактор рядом."""
    py_dir = os.path.dirname(sys.executable)
    engine_bin = os.path.abspath(os.path.join(py_dir, "..", "..", ".."))
    exe = os.path.join(engine_bin, "Win64", "UnrealEditor.exe")
    if os.path.isfile(exe):
        return exe
    for root in glob.glob(r"C:\Program Files\Epic Games\UE_5*") + glob.glob(r"?:\Epic Games\UE_5*"):
        exe = os.path.join(root, "Engine", "Binaries", "Win64", "UnrealEditor.exe")
        if os.path.isfile(exe):
            return exe
    return ""


def project_log():
    return os.path.join(PROJECT_DIR, "Saved", "Logs", PROJECT_NAME + ".log")


def notes_dir():
    """Папка листочков: tools_settings → настройки сортировщика → <проект>\\Листочки."""
    if SETTINGS.get("NOTES_FOLDER"):
        return SETTINGS["NOTES_FOLDER"]
    candidates = glob.glob(os.path.join(PROJECT_DIR, "Scripts", "Sorter", "sorter_settings.txt"))
    candidates += glob.glob(os.path.join(PROJECT_DIR, "..", "*", "Scripts", "Sorter", "sorter_settings.txt"))
    me = os.path.normcase(os.path.abspath(PROJECT_FILE)) if PROJECT_FILE else ""
    for path in candidates:
        data = read_settings(path)
        for key, value in data.items():
            m = re.match(r"^PROJECT_FILE(_\d+)?$", key)
            if m and value and os.path.normcase(os.path.abspath(value)) == me:
                folder = data.get("NOTES_FOLDER" + (m.group(1) or ""), "")
                if folder:
                    return folder
    return os.path.join(PROJECT_DIR, "Листочки")


def dir_size(path):
    total = 0
    if os.path.isfile(path):
        return os.path.getsize(path)
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def human(n):
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024 or unit == "ГБ":
            return "{:.1f} {}".format(n, unit) if unit != "Б" else "{} Б".format(n)
        n /= 1024.0
    return str(n)


def to_clipboard_file(path):
    """Кладёт текст файла в буфер обмена (русские буквы не ломаются)."""
    env = dict(os.environ, AI_CLIP_FILE=path)
    ps = "Set-Clipboard -Value (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:AI_CLIP_FILE)"
    try:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       env=env, timeout=30, creationflags=NO_WINDOW, capture_output=True)
        return True
    except Exception:
        return False


def open_in_notepad(path):
    try:
        subprocess.Popen(["notepad", path])
    except Exception:
        pass


def open_folder(path):
    try:
        os.startfile(path)
    except Exception:
        pass


def clear_dir(path):
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)


# ---------------------------------------------------------------- для сборки, машины времени, окошек

DETACHED = 0x00000008
EDITOR_PROCESSES = ("unrealeditor.exe", "unrealeditor-cmd.exe")
BACKUP_ROOT = os.path.join(PROJECT_DIR, "_Backup")
BUILD_LOCK = os.path.join(OUT, "build.lock")


def editor_open():
    """Редактор или скрипт-коммандлет Unreal сейчас работает (ShaderCompileWorker не считаем)."""
    procs = running_processes()
    return any(p in procs for p in EDITOR_PROCESSES)


def find_sorter_file(name):
    """Файл ПОМОЩНИКА (Scripts\\Sorter) — в этом проекте или в соседнем, где он стоит."""
    if name == "pomoshnik_popup.ps1" and os.environ.get("POMOSHNIK_POPUP") and os.path.isfile(os.environ["POMOSHNIK_POPUP"]):
        return os.environ["POMOSHNIK_POPUP"]
    found = glob.glob(os.path.join(PROJECT_DIR, "Scripts", "Sorter", name))
    found += sorted(glob.glob(os.path.join(PROJECT_DIR, "..", "*", "Scripts", "Sorter", name)))
    return os.path.abspath(found[0]) if found else ""


def popup(title="", bats=(), button="", note="", seconds=10):
    """Окошко ПОМОЩНИКА справа внизу: кнопка запуска .bat или просто сообщение (само закроется)."""
    ps1 = find_sorter_file("pomoshnik_popup.ps1")
    if not ps1:
        return False
    env = dict(os.environ, POMOSHNIK_PROJECT=PROJECT_NAME, POMOSHNIK_BATS=";".join(bats),
               POMOSHNIK_TITLE=title, POMOSHNIK_BUTTON=button, POMOSHNIK_NOTE=note,
               POMOSHNIK_SECONDS=str(seconds))
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= 1          # STARTF_USESHOWWINDOW
        si.wShowWindow = 1       # SW_SHOWNORMAL
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA",
                          "-File", ps1], env=env, cwd=os.path.dirname(ps1),
                         creationflags=NO_WINDOW | 0x00000200, startupinfo=si, close_fds=True)
        return True
    except Exception:
        return False


def beep(ok=True):
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK if ok else winsound.MB_ICONHAND)
    except Exception:
        pass


def read_text(path):
    """Текст файла в любой из кодировок Unreal (UTF-8, UTF-8 с BOM, UTF-16). None — двоичный."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if b"\x00" in raw[:4096]:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1251", errors="replace")


def ago(ts):
    """Сколько прошло: «5 мин назад», «3 ч назад», «2 дн назад»."""
    s = max(0, int(datetime.datetime.now().timestamp() - ts))
    if s < 90:
        return "только что"
    if s < 3600:
        return "{} мин назад".format(s // 60)
    if s < 48 * 3600:
        return "{} ч назад".format(s // 3600)
    return "{} дн назад".format(s // 86400)


def run_detached(args):
    """Запустить другой помощник в фоне без окна."""
    py = sys.executable
    w = os.path.join(os.path.dirname(py), "pythonw.exe")
    try:
        subprocess.Popen([w if os.path.isfile(w) else py] + list(args), cwd=HERE,
                         creationflags=NO_WINDOW | DETACHED, close_fds=True)
        return True
    except Exception:
        return False
