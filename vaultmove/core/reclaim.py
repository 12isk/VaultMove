"""Finds what else could be deleted on this PC and ranks it (invariant 11).

The folder search is done by the Rust program in scanner/, which can only read. This module decides what the
results mean:

    score = 100 x replaceable x idle x rare
      replaceable  how easily it comes back: 1 = an app makes it again, 0.4 = your own file
      idle         0 when used today, rising with the days since it was last used
      rare         1 when never used, falling with the number of (recent) uses

Results are ordered by size x score, the space a deletion is likely to give back without regret. Only things that
can be made again reach the "delete" verdict. Everything else is "check": the user can pick it, but then your own
files go to the Recycle Bin (to_bin), and apps are removed by their own uninstaller.

What counts as "last used":
  * files: the newest of created, written and opened. Backups and virus scans open files too, so this can only be
    too recent, never too old.
  * projects: the newest change to their code, or the last time any of its packages or build output was read,
    whichever is later.
  * apps: Windows' own records and VaultMove's count (core/usage.py). File dates are useless here, because
    scanners open every program. An app without a record is "unknown", not "unused".

clean() takes paths but trusts none of them: _rule() or _own() is worked out again from the disk, then the same
checks as core/cleanup.py apply.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field

from . import cleanup, fsutil, winapi
from .errors import Cancelled

DAY = 86400.0
MIN_BYTES = 50_000_000
CREATE_NO_WINDOW, BELOW_NORMAL = 0x08000000, 0x4000

CACHES = {"cache": .95, "code cache": .95, "gpucache": .95, "dawncache": .95, "cacheddata": .95, "crashpad": .95,
          "media cache files": .95, "_cacache": .95, "npm-cache": .95,
          "cachestorage": .8, "service worker": .8}   # these two can hold pages saved for offline use
LOCKFILES = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb")
PYFILES = ("requirements.txt", "pyproject.toml", "pipfile.lock", "uv.lock", "setup.py")
INSTALLERS = {".exe", ".msi", ".iso", ".img", ".zip", ".7z", ".rar", ".dmg", ".msix"}
OWN_FILES = {".mp4", ".mov", ".mkv", ".avi", ".mxf", ".wav", ".mp3", ".flac", ".psd", ".psb", ".ai", ".tif", ".tiff",
             ".png", ".jpg", ".jpeg", ".heic", ".raw", ".dng", ".arw", ".pdf", ".blend", ".fbx", ".obj", ".abc"} | INSTALLERS
VERSION = re.compile(r"v?\d+(\.\d+)+$")
LEFTOVER = re.compile(re.escape(cleanup.TRASH) + r"[0-9a-f]{8}$")
NOT_APPS = re.compile(r"webview|redistributable|runtime|driver|subsystem for linux|visual studio (build tools|installer)"
                      r"|physx|common components|development kit|^python \d|^node\.js|^nvm |plug-?in|-source ", re.I)
GENERIC = {"microsoft", "windows", "squirrel", "adobe", "application", "google", "setup", "program", "files", "launcher"}
UNKNOWN_DAYS = 90   # assumed for an app without a known last start
BUILD = ("node_modules", ".next", ".turbo", "venv", ".venv", "target")

# kind -> (idle even when used today, half-life in days)
IDLE = {"cache": (.7, 30), "leftover": (.5, 30), "build": (0, 45), "download": (0, 60), "old version": (0, 60),
        "installer": (0, 30), "duplicate": (.6, 60), "app": (0, 90), "personal": (0, 180)}
MIN_AGE = {"cache": DAY, "leftover": 7 * DAY, "build": DAY}   # the kinds that can reach "delete"
# When the user picked something from "check": an app just closed has written its cache a moment ago.
PICKED_AGE = {"cache": 0, "leftover": 7 * DAY, "build": cleanup.FRESH, "download": cleanup.FRESH}
OWN_FOLDERS = ("desktop", "documents", "downloads", "music", "pictures", "videos", "onedrive", "appdata", "contacts",
               "favorites", "links", "saved games", "searches")   # never as a whole
NOT_YOURS = ("users", "recovery", "boot", "efi", "perflogs", "system volume information", "config.msi", "msocache")
CHECKING = ".vaultmove-check"
KEPT_IN_USE, KEPT_TOO_BIG, KEPT_ADMIN = "in use", "too big", "needs admin"
SURE = .85

NOTE_IN_USE = "In use"
NOTE_OPEN_APP = "Used in the last 2 days: close the app first"
NOTE_NO_LIST = "No list of packages to reinstall from"
NOTE_PNPM = "May free less: pnpm shares files between projects"
NOTE_COMPARE = "Compare them before deleting"
NOTE_PROTECTED = "In a folder you back up or sync"
NOTE_ADMIN = "Needs administrator rights"
NOTE_UNKNOWN = "Windows has no record of its last start"


@dataclass
class Suggestion:
    path: str
    kind: str
    bytes: int
    days: float            # since last used
    replaceable: float
    name: str = ""         # app name, or the file this one looks like a copy of
    uses: int = 0
    score: float = 0.0
    verdict: str = "check"
    notes: list = field(default_factory=list)
    files: int = 1
    uninstall: str = ""    # apps: the command Windows runs to remove it

    @property
    def can_delete(self) -> bool:
        return self.kind != "app" and NOTE_PROTECTED not in self.notes and NOTE_ADMIN not in self.notes

    @property
    def to_bin(self) -> bool:
        return _to_bin(self.kind, self.replaceable)


def _to_bin(kind: str, replaceable: float) -> bool:
    """Can't be made again, so it must be possible to get it back."""
    return kind not in PICKED_AGE or kind == "cache" and replaceable < .7


def score(kind: str, replaceable: float, days: float, uses: int = 0) -> float:
    floor, half = IDLE[kind]
    idle = floor + (1 - floor) * (1 - .5 ** (max(days, 0) / half))
    rare = 1 / (1 + uses * .5 ** (max(days, 0) / 90) / 5)
    return 100 * replaceable * idle * rare


def rate(it: Suggestion) -> Suggestion:
    it.score = score(it.kind, it.replaceable, it.days, it.uses)
    if NOTE_IN_USE in it.notes or it.score < 30:
        it.verdict = "keep"
    elif it.kind in MIN_AGE and it.replaceable >= SURE and it.score >= 60 \
            and not {NOTE_OPEN_APP, NOTE_PROTECTED, NOTE_ADMIN} & set(it.notes):
        it.verdict = "delete"
    else:
        it.verdict = "check"
    return it


# ---------------------------------------------------------------------- the scanner


def scanner_path() -> str | None:
    base = getattr(sys, "_MEIPASS", None) or os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "scanner", "target", "release")
    exe = os.path.join(base, "vaultmove-scan.exe")
    return exe if os.path.isfile(exe) else None


def run_exe(cmd: list[str], cancel=None) -> bytes:
    """The scanner's output. Raises Cancelled or OSError."""
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         creationflags=CREATE_NO_WINDOW | BELOW_NORMAL if os.name == "nt" else 0)
    while True:
        try:
            stdout, stderr = p.communicate(timeout=.2)
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                p.kill()
                p.communicate()
                raise Cancelled()
    if p.returncode:
        raise OSError(stderr.decode("utf-8", "replace").strip() or f"scanner stopped with code {p.returncode}")
    return stdout


def run_scanner(exe: str, roots, skip=(), min_bytes: int = MIN_BYTES, cancel=None):
    """(folders by lower-case path, files, counters). Raises Cancelled or OSError."""
    cmd = [exe, *roots, "--min-dir", str(min_bytes), "--min-file", str(min_bytes)]
    for s in skip:
        cmd += ["--skip", s]
    stdout = run_exe(cmd, cancel)
    dirs, files, end = {}, [], None
    for line in stdout.decode("utf-8").splitlines():
        d = json.loads(line)
        if d["t"] == "d":
            dirs[d["p"].lower()] = d
        elif d["t"] == "f":
            files.append(d)
        else:
            end = d
    if end is None:
        raise OSError("the scanner stopped early")
    return dirs, files, end


def installed_apps() -> list[dict]:
    import winreg
    out = {}
    u = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, u), (winreg.HKEY_CURRENT_USER, u),
                       (winreg.HKEY_LOCAL_MACHINE, u.replace("Software", r"Software\WOW6432Node"))):
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    k = winreg.OpenKey(root, winreg.EnumKey(root, i))
                except OSError:
                    continue
                with k:
                    def get(n):
                        try:
                            return winreg.QueryValueEx(k, n)[0]
                        except OSError:
                            return None
                    name = get("DisplayName")
                    if name and not get("SystemComponent"):
                        loc = str(get("InstallLocation") or "").strip('" ').rstrip("\\")
                        command = str(get("UninstallString") or "")
                        loc = _app_folder(loc, command)
                        if loc is None:
                            continue
                        size = get("EstimatedSize")
                        out[name] = {"name": str(name), "dir": loc, "bytes": size * 1024 if isinstance(size, int) else 0,
                                     "uninstall": command}
    return list(out.values())


def _app_folder(folder: str, command: str) -> str | None:
    """Where an app is installed ("" if unknown), or None if only its entry in the registry is left, or if it is a web
    page that a browser installed as an app: those report the browser's own folder."""
    if "--uninstall-app-id" in command:
        return None
    m = re.match(r'\s*"?([a-z]:\\[^"]+?\.exe)', command, re.I)
    if not m or folder and os.path.isdir(folder):
        return folder
    exe = os.path.expandvars(m.group(1))
    if not os.path.isfile(exe):
        return None
    places = (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"))
    up = os.path.dirname(exe)
    ours = any(p and _inside(up.lower(), p.lower()) and up.lower() != p.lower() for p in places)
    return up if ours and "installshield" not in up.lower() and "common files" not in up.lower() else folder


def uninstaller(command: str) -> tuple[str, str] | None:
    """(program, arguments) of an uninstall command from the registry, or None if it can't be run as it is."""
    m = re.match(r'\s*"([^"]+)"\s*(.*)$', command) or re.match(r"\s*(.+?\.exe)(?:\s+(.*))?$", command, re.I)
    if not m:
        return None
    exe, args = os.path.expandvars(m.group(1)), m.group(2) or ""
    if os.path.basename(exe).lower() == "msiexec.exe":
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "msiexec.exe")
        args = re.sub(r"/I(?=\s*\{)", "/X", args, flags=re.I)   # many apps register "change" instead of "remove"
    return (exe, args) if os.path.isabs(exe) and os.path.isfile(exe) else None


# ---------------------------------------------------------------------- rules


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip("\\") + "\\")


def _has(folder: str, names) -> bool:
    try:
        have = {n.lower() for n in os.listdir(folder)}
    except OSError:
        return False
    return any(n in have for n in names)


def _is_uv_cache(folder: str) -> bool:
    try:
        return any(re.match(r"(archive|environments)-v\d+$", n) for n in os.listdir(folder))
    except OSError:
        return False


class _Places:
    def __init__(self, home: str, drive: str):
        self.home, self.drive = home.lower().rstrip("\\"), drive.lower().rstrip("\\")
        self.appdata = self.home + "\\appdata"
        local = self.appdata + "\\local\\"
        self.apps = (self.appdata, self.drive + "\\programdata", self.home + "\\.cache")
        self.programs = (self.drive + "\\program files", self.drive + "\\program files (x86)")
        self.system = (*self.programs, self.drive + "\\programdata", self.drive + "\\windows",
                       self.drive + "\\$recycle.bin")
        # Cleaned by core/cleanup.py, which knows more about them.
        self.catalogue = tuple(local + i.folder.split("\\")[0].lower() for i in cleanup.ITEMS if i.id != "pip") \
            + (local + "pip\\cache",)

    def in_dot_folder(self, p: str) -> bool:   # .vscode, .cargo ...: tools, not projects
        return _inside(p, self.home) and p[len(self.home) + 1:].startswith(".")


def _rule(path: str, pl: _Places):
    """(kind, replaceable, notes) if the name and place of this folder say what it is, else None."""
    p = path.lower()
    parent, _, name = p.rpartition("\\")
    if any(_inside(p, c) for c in pl.catalogue) or _inside(p, pl.drive + "\\windows"):
        return None
    if p == pl.drive + "\\adobetemp" or LEFTOVER.match(name):
        return "leftover", .95, []
    if parent.endswith("\\huggingface\\hub") or p == pl.home + "\\.cache\\torch":
        return "download", .7, []
    if name in CACHES and any(_inside(p, a) for a in pl.apps):
        # Firefox and Zen keep what websites saved below storage\default: not a browser cache.
        if "\\storage\\default\\" in p:
            return "cache", .6, []
        # These hold installed tools and plugins that programs run from.
        if name == "cache" and (parent.endswith("\\plugins") or _is_uv_cache(path)):
            return "cache", .8, []
        return "cache", CACHES[name], []
    if name in BUILD and not any(_inside(p, s) for s in (*pl.system, pl.appdata)) and not pl.in_dot_folder(p):
        folder = path.rpartition("\\")[0]
        if name == "target":
            return ("build", .9, []) if _has(folder, ("cargo.toml",)) else None
        if name in ("venv", ".venv"):   # often a tool you run, and slow to set up again
            repl = .8 if _has(folder, PYFILES) else .5
        elif name == "node_modules":
            repl = .9 if _has(folder, LOCKFILES) else .5
        else:
            repl = .95 if _has(folder, ("package.json",)) else .5
        notes = [NOTE_NO_LIST] if repl == .5 else []
        if os.path.isdir(path + "\\.pnpm"):
            notes.append(NOTE_PNPM)
        return "build", repl, notes
    return None


def _own(path: str, pl: _Places) -> bool:
    """May this file or folder of the user go to the Recycle Bin when they pick it?"""
    p = path.lower()
    parent, _, name = p.rpartition("\\")
    if any(_inside(p, s) or _inside(s, p) for s in (*pl.system, *pl.catalogue)):
        return False
    if not _inside(p, pl.home):   # only whole folders directly on the drive
        return parent == pl.drive and name not in NOT_YOURS and not name.startswith("$") and not _inside(pl.home, p) \
            and os.path.isdir(path)
    if p == pl.home or parent == pl.home and (name in OWN_FOLDERS or name.startswith("onedrive")):
        return False
    if _inside(p, pl.appdata):   # only settings that a newer version has replaced
        v = _version(name)
        return bool(v) and os.path.isdir(path) and any(v < _version(e.name) for e in cleanup._entries(path[:len(parent)]))
    return not pl.in_dot_folder(p) and (os.path.isdir(path) or os.path.splitext(p)[1] in OWN_FILES)


def _version(name: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", name)) if VERSION.match(name) else ()


def _names(entry: str, app: str, folder: str) -> bool:
    """Does a usage record (a path in the app's folder, a shortcut or an app id) belong to this app?"""
    if folder and _inside(entry, folder):
        return True
    name = entry.rpartition("\\")[2]
    if name.endswith(".lnk"):
        name = name[:-4]
        return len(name) > 4 and (name in app or app in name)
    if "\\" in entry:
        return False
    if name.startswith("microsoft.office."):
        return folder.endswith("\\microsoft office")
    compact = re.sub(r"[^a-z0-9]", "", app)
    return any(len(t) > 4 and t not in GENERIC and t in compact for t in re.split(r"[^a-z0-9]+", name))


def find(dirs: dict, files: list, now: float, *, home: str, drive: str = "C:\\", uses=(), opens=None, apps=(),
         running=(), avoid=(), min_bytes: int = MIN_BYTES) -> list[Suggestion]:
    """Rank the scanner's results. Reads folder names next to projects, nothing else."""
    pl = _Places(home, drive)
    opens = opens or {}
    avoid = [a.lower() for a in avoid if a]
    out: list[Suggestion] = []
    taken: list[str] = []

    def age(t):
        return max(0.0, (now - t) / DAY)

    def add(d, kind, repl, days, notes=(), name=""):
        n, last = opens.get(d["p"].lower(), (0, 0.0))
        if kind == "build":
            n, last = opens.get(d["p"].rpartition("\\")[0].lower(), (0, 0.0))
        out.append(Suggestion(d["p"], kind, d["b"], min(days, age(last)) if last else days, repl, name, n,
                              notes=list(notes), files=d.get("n", 1)))
        taken.append(d["p"].lower())

    def free(p):
        return not any(_inside(p, t) for t in taken)

    versions: dict[str, list] = {}
    for p in sorted(dirs, key=lambda p: p.count("\\")):   # a folder comes before what is in it
        d = dirs[p]
        parent, _, name = p.rpartition("\\")
        if d["b"] < min_bytes or not free(p):
            continue
        r = _rule(d["p"], pl)
        if r:
            kind, repl, notes = r
            days = age(d["u"] if kind == "download" else d["w"])
            if kind == "build":
                days = min([age(dirs.get(parent, d)["s"] or d["w"])]
                           + [age(dirs[k]["u"]) for k in (parent + "\\" + b for b in BUILD) if k in dirs])
            elif kind == "cache" and days < 2:
                notes = notes + [NOTE_OPEN_APP]
            add(d, kind, repl, days, notes)
        elif VERSION.match(name) and _inside(p, pl.appdata) and not any(_inside(p, c) for c in pl.catalogue):
            versions.setdefault(parent, []).append((_version(name), d))

    for group in versions.values():
        for _v, d in sorted(group, key=lambda g: g[0])[:-1]:
            if free(d["p"].lower()):
                add(d, "old version", .6, age(d["u"]))

    # Your own files: big and not opened for a long time, old downloads, likely copies.
    mine = [f for f in files if _inside(f["p"].lower(), pl.home) and not _inside(f["p"].lower(), pl.appdata)
            and "\\." not in f["p"] and f["b"] >= min_bytes and free(f["p"].lower())
            and os.path.splitext(f["p"])[1].lower() in OWN_FILES]
    same: dict[tuple, list] = {}
    for f in mine:
        same.setdefault((f["b"], os.path.splitext(f["p"])[1].lower()), []).append(f)
    for group in same.values():
        group.sort(key=lambda f: f["w"])
        for f in group[1:]:
            add(f, "duplicate", .8, age(f["u"]), [NOTE_COMPARE], group[0]["p"])
    for f in mine:
        p = f["p"].lower()
        if free(p) and os.path.splitext(p)[1] in INSTALLERS and _inside(p, pl.home + "\\downloads"):
            add(f, "installer", .7, age(f["u"]))
    recent = [p for p, (_n, last) in opens.items() if age(last) < 365]
    cold = [d for p, d in dirs.items() if p not in (pl.home, pl.drive, pl.drive + "\\users")
            and (_inside(p, pl.home) or p.count("\\") == 1) and not any(_inside(p, s) for s in (*pl.system, pl.appdata))
            and not pl.in_dot_folder(p) and p.rpartition("\\")[2] not in NOT_YOURS
            and not (p.rpartition("\\")[0] == pl.home and p.rpartition("\\")[2] in OWN_FOLDERS) and d["b"] >= 10 * min_bytes and d["c365"] >= .9 * d["b"]]
    for d in sorted(cold, key=lambda d: d["p"].count("\\")):
        p = d["p"].lower()
        if free(p) and not any(_inside(r, p) for r in recent):
            left = d["b"] - sum(i.bytes for i in out if _inside(i.path.lower(), p))
            if left >= 10 * min_bytes:
                add({**d, "b": left}, "personal", .4, 365)
    for f in mine:
        if free(f["p"].lower()) and age(f["u"]) > 180:
            add(f, "personal", .4, age(f["u"]))

    out += _apps(dirs, list(apps), uses, age, pl, min_bytes)
    for it in out:
        p = it.path.lower()
        if cleanup._in_use(p, list(running)) or it.kind == "build" and cleanup._in_use(p.rpartition("\\")[0], list(running)):
            it.notes.append(NOTE_IN_USE)
        if it.kind != "app" and any(_inside(p, a) or _inside(a, p) for a in avoid):
            it.notes.append(NOTE_PROTECTED)
        rate(it)
    return sorted((i for i in out if i.verdict != "keep"), key=lambda i: -i.bytes * i.score)


def _apps(dirs, apps, uses, age, pl, min_bytes) -> list[Suggestion]:
    known = [a["dir"].lower() for a in apps if a["dir"]]
    for p, x in dirs.items():   # programs that registered no folder
        if p.rpartition("\\")[0] in pl.programs and p.rpartition("\\")[2] != "common files" \
                and x["b"] >= 10 * min_bytes and not any(_inside(k, p) for k in known):
            apps.append({"name": x["p"].rpartition("\\")[2], "dir": x["p"], "bytes": x["b"]})
    out, listed = [], set()
    for a in apps:
        folder, name = a["dir"].lower(), a["name"].lower()
        size = dirs[folder]["b"] if folder in dirs else a["bytes"]
        if size < min_bytes or NOT_APPS.search(name) or "\\plug-ins\\" in folder or folder and folder in listed:
            continue
        listed.add(folder)
        hits = [(n, t) for e, n, t in uses if _names(e, name, folder)]
        last = max((t for _n, t in hits if t), default=None)
        out.append(Suggestion(a["dir"] or a["name"], "app", size, UNKNOWN_DAYS if last is None else age(last), .65,
                              a["name"], max((n for n, _t in hits), default=0),
                              notes=[NOTE_UNKNOWN] if last is None else [], uninstall=a.get("uninstall", "")))
    return out


def suggest(exe: str, *, uses=(), opens=None, avoid=(), cancel=None, home: str | None = None) -> list[Suggestion]:
    """Scan the system drive and rank what could go. Only reads. Raises Cancelled or OSError."""
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    skip = [drive + n for n in ("Windows", "$Recycle.Bin", "System Volume Information")]
    dirs, files, _end = run_scanner(exe, [drive], skip, cancel=cancel)
    out = find(dirs, files, time.time(), home=home or os.path.expanduser("~"), drive=drive, uses=uses, opens=opens,
               apps=installed_apps(), running=winapi.running_programs() or [],
               avoid=list(avoid) + list(fsutil.cloud_sync_roots()))
    for it in out:
        cleanup._raise_if(cancel)
        if it.can_delete and cleanup.needs_admin(it.path):
            it.notes.append(NOTE_ADMIN)
            rate(it)
    return out


# ---------------------------------------------------------------------- clean


def clean(paths, log_path: str, *, picked=(), home: str | None = None, drive: str | None = None,
          now: float | None = None, running: list | None = None, avoid=(), cloud_roots: list | None = None, cancel=None,
          progress: cleanup.Progress | None = None, recycle=None, room=None) -> cleanup.ItemClean:
    """Remove `paths`, which _rule() must recognise as made again, and `picked`, which the user chose from "check".

    What can be made again is removed permanently, the user's own files go to the Recycle Bin. Anything that is
    neither is ignored. recycle and room replace the Recycle Bin in tests.
    """
    home = fsutil.normroot(home or os.path.expanduser("~"))
    drive = drive or os.environ.get("SystemDrive", "C:") + "\\"
    pl = _Places(home, drive)
    running = winapi.running_programs() if running is None else running
    if running is not None:
        short = winapi.short_path(home).lower()
        running = [s.replace(short, home.lower()) for s in running]
    roots = fsutil.cloud_sync_roots() if cloud_roots is None else cloud_roots
    cx = cleanup._Context(drive, time.time() if now is None else now, running,
                          [fsutil.normroot(p) for p in [*avoid, *roots] if p], cancel, progress)
    got = cleanup.ItemClean("more")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    before = cleanup._free(drive)
    with open(log_path, "a", encoding="utf-8") as log:
        for given, by_hand in [(p, False) for p in paths] + [(p, True) for p in picked]:
            if cancel is not None and cancel.is_set():
                break
            if progress is not None:
                progress.begin(given)
            path = fsutil.normroot(given)
            why = _clean_one(path, by_hand, pl, cx, log, got, recycle or winapi.send_to_recycle_bin,
                             room or winapi.recycle_bin_room)
            got.removed += not why
            got.kept += bool(why)
            if why:
                got.skipped[given] = why
            if progress is not None:
                progress.end(not why)
    got.freed = max(0, cleanup._free(drive) - before)
    return got


def _clean_one(path: str, by_hand: bool, pl: _Places, cx, log, got, recycle, room) -> str:
    """"" when removed, else a KEPT_* reason."""
    if cx.running is None or not _real_folders(path if os.path.isdir(fsutil.lp(path)) else os.path.dirname(path)):
        return KEPT_IN_USE
    if cleanup.needs_admin(path):
        return KEPT_ADMIN
    r = _rule(path, pl) if os.path.isdir(path) else None
    if r and r[0] == "build" and cleanup._in_use(os.path.dirname(path), cx.running):
        return KEPT_IN_USE
    if r and not _to_bin(r[0], r[1]):
        ages = PICKED_AGE if by_hand else MIN_AGE
        if r[0] not in ages or not by_hand and r[1] < SURE:
            return KEPT_IN_USE
        item = cleanup.Item(r[0], "", None, None, min_age=ages[r[0]])
        return "" if cleanup._remove(item, cleanup.Unit(path), cx, log, False) else KEPT_IN_USE
    if not by_hand or not r and not _own(path, pl):
        return KEPT_IN_USE
    try:
        t = cleanup._check(cleanup.Item("own", "", None, None, min_age=cleanup.FRESH), cleanup.Unit(path), cx)
    except Cancelled:
        return KEPT_IN_USE
    if t is None:
        return KEPT_IN_USE
    # Windows deletes for good what doesn't fit in the Recycle Bin, or has a path too long for it.
    if t.bytes > room(path) or len(path) > winapi.RECYCLE_MAX_PATH or t.longest > winapi.RECYCLE_MAX_PATH:
        return KEPT_TOO_BIG
    try:
        if not _closed(path):
            return KEPT_IN_USE
        cleanup._write(log, json.dumps({"ts": time.time(), "item": "own", "path": path, "size": t.bytes, "auto": False,
                                        "recycle_bin": True}, ensure_ascii=False) + "\n")
        recycle(path)
    except OSError:
        return KEPT_IN_USE
    got.binned += t.bytes
    return ""


def _closed(path: str) -> bool:
    """Is nothing in it open? Windows refuses to rename a folder with an open file inside."""
    if not os.path.isdir(path):
        return not winapi.is_open(path)
    try:
        os.rename(path, path + CHECKING)
    except OSError:
        return False
    for wait in (0, .1, .5, 2):   # a scanner may look at the renamed folder for a moment
        time.sleep(wait)
        try:
            os.rename(path + CHECKING, path)
            return True
        except OSError as ex:
            error = ex
    raise error


def _real_folders(path: str) -> bool:
    """Is every step of the path a real folder? A link anywhere could lead somewhere else."""
    while True:
        if not cleanup._is_real_dir(path):
            return False
        up = os.path.dirname(path)
        if up == path:
            return True
        path = up
