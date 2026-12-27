"""Cleanup: remove re-creatable files that apps leave behind (invariant 10).

Separate from offload on purpose. Offload removes personal files after a verified backup and never touches
AppData; this module only touches the fixed places in ITEMS, all inside %LOCALAPPDATA%, and needs no backup
because apps make these files again. Nothing outside this file (settings, scan results) can add a place.

An item yields units: a file or folder that is removed whole or not at all. clean() works the units out again
instead of trusting an earlier scan. A folder is renamed next to itself before it is deleted: Windows refuses
the rename while anything inside is open, so a folder in use is never half-deleted.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import fsutil, winapi
from .errors import Cancelled

DAY = 86400
SCAN_EVERY = 7 * DAY
MIN_AGE = 7 * DAY              # Temp files and crash dumps
FRESH = 3600                   # package caches: an install may still be running
NOTIFY_BYTES = 10 ** 9
BIG_FOLDER = 10 ** 9
BIG_FOLDERS_MAX = 12
TRASH = ".vaultmove-cleaning-"


@dataclass
class Unit:
    path: str
    after: bool = False        # remove only once every unit without this flag is gone


@dataclass(frozen=True)
class Item:
    id: str
    folder: str                               # below %LOCALAPPDATA%
    units: Callable[[str], list]              # root -> [Unit]
    marker: Callable[[str], bool]             # does the folder look like what we expect?
    min_age: int = 0
    programs: bool = True                     # may contain programs, so it needs the list of running ones
    shares_files: bool = False                # hard-links files into projects


@dataclass
class ItemScan:
    id: str
    bytes: int = 0
    kept: int = 0              # units left alone because they are in use, too recent or unreadable
    files: int = 0             # for the progress of a clean


@dataclass
class BigFolder:
    path: str
    bytes: int


@dataclass
class ScanResult:
    items: list = field(default_factory=list)
    big: list = field(default_factory=list)
    finished_at: float = 0.0
    more: list = field(default_factory=list)      # core.reclaim.Suggestion, when the scanner ran

    @property
    def bytes(self) -> int:
        return sum(i.bytes for i in self.items) + sum(s.bytes for s in self.more if s.verdict == "delete")


@dataclass
class ItemClean:
    id: str
    removed: int = 0
    kept: int = 0
    freed: int = 0             # change in free disk space, not the size of the files
    binned: int = 0            # bytes moved to the Recycle Bin, which frees nothing until it is emptied
    skipped: dict = field(default_factory=dict)   # path -> KEPT_* (core.reclaim)


@dataclass
class CleanResult:
    items: list = field(default_factory=list)
    cancelled: bool = False

    @property
    def freed(self) -> int:
        return sum(i.freed for i in self.items)


class Progress:
    """Turns work on files into a fraction. Files, not bytes, because 1 GB in 100,000 files takes far longer to
    delete than 8 GB in ten. Looking at a file is quick, deleting it is slow, hence the weights."""

    LOOK, DELETE = 1, 8

    def __init__(self, steps: dict, emit: Callable[[dict], None]):
        """steps: what is cleaned -> about how many files it has, in any order."""
        self.steps = {k: max(1, n) * (self.LOOK + self.DELETE) for k, n in steps.items()}
        self.total = max(1, sum(self.steps.values()))
        self.emit = emit
        self.results: dict = {}
        self.done, self.part, self.size, self.name, self.last = 0, 0, 0, "", 0.0

    def begin(self, name: str):
        self.name, self.part, self.size = name, 0, self.steps.get(name, 0)
        self._send()

    def looked(self, n: int):
        self._add(n * self.LOOK)

    def deleted(self, n: int):
        self._add(n * self.DELETE)

    def _add(self, n: int):
        self.part = min(self.part + n, self.size)
        if time.monotonic() - self.last >= .1:
            self._send()

    def end(self, ok: bool):
        self.results[self.name] = ok
        self.done += self.size
        self.part = self.size = 0
        self._send()

    def _send(self):
        self.last = time.monotonic()
        self.emit({"fraction": (self.done + self.part) / self.total, "current": self.name,
                   "number": min(len(self.results) + 1, len(self.steps)), "count": len(self.steps),
                   "results": dict(self.results)})


# ---------------------------------------------------------------------- the list


def _entries(folder: str) -> list:
    try:
        with os.scandir(fsutil.lp(folder)) as it:
            return sorted(it, key=lambda e: e.name)
    except OSError:
        return []


def _is_real_dir(path: str) -> bool:
    try:
        st = os.lstat(fsutil.lp(path))
    except OSError:
        return False
    return os.path.isdir(fsutil.lp(path)) and not fsutil.is_link_like(st)


def _children(folder: str, after: bool = False) -> list:
    if not _is_real_dir(folder):
        return []
    return [Unit(fsutil.join(folder, e.name), after) for e in _entries(folder)]


def _uv(root: str) -> list:
    """Index folders first, then the archives they point to. Saved environments and unknown names stay."""
    out = []
    for e in _entries(root):
        p = fsutil.join(root, e.name)
        if re.fullmatch(r"(archive|builds)-v\d+", e.name):
            out += _children(p, after=True)
        elif re.fullmatch(r"(wheels|simple|sdists|flat-index|git|interpreter)-v\d+", e.name):
            out.append(Unit(p))
        elif e.name.startswith((".tmp", TRASH)):
            out.append(Unit(p, after=True))
    return out


def _npm(root: str) -> list:
    out = [Unit(fsutil.join(root, e.name)) for e in _entries(root)
           if e.name == "_cacache" or e.name.startswith(TRASH)]
    return out + _children(fsutil.join(root, "_npx"))


def _pip(root: str) -> list:
    names = ("http", "http-v2", "wheels", "selfcheck")
    return [Unit(fsutil.join(root, e.name)) for e in _entries(root) if e.name in names or e.name.startswith(TRASH)]


def _notion(root: str) -> list:
    found = []
    for e in _entries(root):
        m = re.fullmatch(r"Notion(?: Setup |-)(\d+(?:\.\d+)+)(?:-\w+)?\.(?:exe|msix)", e.name)
        if m:
            found.append((tuple(int(x) for x in m.group(1).split(".")), e.name))
    newest = max((v for v, _n in found), default=None)
    return [Unit(fsutil.join(root, n)) for v, n in found if v != newest]


def _dumps(root: str) -> list:
    return [Unit(fsutil.join(root, e.name)) for e in _entries(root) if e.name.lower().endswith(".dmp")]


ITEMS = (
    Item("uv", r"uv\cache", _uv, lambda r: fsutil.isfile(fsutil.join(r, "CACHEDIR.TAG")), min_age=FRESH,
         shares_files=True),
    Item("npm", "npm-cache", _npm, lambda r: any(_is_real_dir(fsutil.join(r, n)) for n in ("_cacache", "_npx")),
         min_age=FRESH),
    Item("pip", r"pip\cache", _pip, lambda r: True, min_age=FRESH, programs=False),
    Item("notion", r"notion-updater\pending", _notion, lambda r: True, programs=False),
    Item("dumps", "CrashDumps", _dumps, lambda r: True, min_age=MIN_AGE, programs=False),
    Item("temp", "Temp", _children, lambda r: True, min_age=MIN_AGE),
)
ITEM_IDS = tuple(i.id for i in ITEMS)


# ---------------------------------------------------------------------- checks


class _Unreadable(Exception):
    pass


@dataclass
class _Tree:
    bytes: int = 0
    files: int = 0
    longest: int = 0           # characters in the longest path
    newest: float = 0.0
    links: dict = field(default_factory=dict)     # (volume, file id) -> [links on disk, links seen, size]


def _measure(path: str, cancel=None, count_links: bool = False, progress: Optional[Progress] = None) -> _Tree:
    """Size and newest creation/modification time of a file or a whole folder. Links are not followed."""
    t = _Tree()
    try:
        st = os.lstat(fsutil.lp(path))
        t.newest = max(st.st_mtime, st.st_ctime)
        if not os.path.isdir(fsutil.lp(path)) or fsutil.is_link_like(st):
            t.bytes, t.files = st.st_size, 1
            return t
        todo = [fsutil.lp(path)]
        while todo:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            before = t.files
            with os.scandir(todo.pop()) as it:
                for e in it:
                    st = e.stat(follow_symlinks=False)
                    t.newest = max(t.newest, st.st_mtime, st.st_ctime)
                    t.longest = max(t.longest, len(fsutil.strip_lp(e.path)))
                    if fsutil.is_link_like(st):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
                        continue
                    t.files += 1
                    if count_links:   # scandir doesn't report links; this opens the file, so only where needed
                        st = os.lstat(e.path)
                        if st.st_nlink > 1:
                            t.links.setdefault((st.st_dev, st.st_ino), [st.st_nlink, 0, st.st_size])[1] += 1
                            continue
                    t.bytes += st.st_size
            if progress is not None:
                progress.looked(t.files - before)
    except OSError as ex:
        raise _Unreadable(str(ex)) from ex
    return t


def _root(item: Item, local: str) -> Optional[str]:
    """The item's folder, or None unless every step to it is a real folder and it has the expected content."""
    p = local
    for name in item.folder.split("\\"):
        p = fsutil.join(p, name)
        if not _is_real_dir(p):
            return None
    return p if item.marker(p) else None


def _overlaps(path: str, others: list) -> bool:
    return any(fsutil.is_within(path, o) or fsutil.is_within(o, path) for o in others)


def _in_use(path: str, running: list) -> bool:
    p = path.lower()
    for s in running:
        i = s.find(p)
        while i >= 0:
            if s[i + len(p):i + len(p) + 1] in ("", "\\", '"', "'", " "):
                return True
            i = s.find(p, i + 1)
    return False


@dataclass
class _Context:
    local: str
    now: float
    running: Optional[list]
    avoid: list
    cancel: object
    progress: Optional[Progress] = None


def _context(local, now, running, avoid, cloud_roots, cancel) -> _Context:
    local = fsutil.normroot(local or os.environ["LOCALAPPDATA"])
    if running is None:
        running = winapi.running_programs()
    if running is not None:
        full, short = local.lower(), winapi.short_path(local).lower()
        running = [s.replace(short, full) for s in running if full in s or short in s]
    roots = fsutil.cloud_sync_roots() if cloud_roots is None else cloud_roots
    return _Context(local, time.time() if now is None else now, running,
                    [fsutil.normroot(p) for p in list(avoid or []) + list(roots) if p], cancel)


def _units(item: Item, cx: _Context) -> Optional[list]:
    root = _root(item, cx.local)
    if root is None or any(fsutil.is_within(root, a) for a in cx.avoid):
        return None
    return sorted(item.units(root), key=lambda u: u.after)


def _check(item: Item, u: Unit, cx: _Context) -> Optional[_Tree]:
    """The unit's measurements if it may be removed now, else None."""
    if not fsutil.is_within(u.path, cx.local) or _overlaps(u.path, cx.avoid):
        return None
    if item.programs and (cx.running is None or _in_use(u.path, cx.running)):
        return None
    try:
        if fsutil.is_link_like(os.lstat(fsutil.lp(u.path))):
            return None
        t = _measure(u.path, cx.cancel, item.shares_files, cx.progress)
    except (_Unreadable, OSError):
        return None
    leftover = os.path.basename(u.path).startswith(TRASH)
    return t if leftover or t.newest <= cx.now - item.min_age else None


# ---------------------------------------------------------------------- scan


def scan(*, local: str | None = None, roaming: str | None = None, now: float | None = None,
         running: list | None = None, avoid: list | None = None, cloud_roots: list | None = None,
         cancel=None, big: bool = True) -> ScanResult:
    """What could be cleaned, and other large AppData folders. Only reads. Raises Cancelled.

    avoid: folders that must never be touched (backup sources, the vault). The other arguments default to
    this PC and are there for tests.
    """
    cx = _context(local, now, running, avoid, cloud_roots, cancel)
    res = ScanResult()
    for item in ITEMS:
        units = _units(item, cx)
        if not units:
            continue
        got = ItemScan(item.id)
        links: dict = {}
        blocked = False
        for u in units:
            _raise_if(cancel)
            t = None if u.after and blocked else _check(item, u, cx)
            if t is None:
                got.kept += 1
                blocked = blocked or not u.after
                continue
            got.bytes += t.bytes
            got.files += t.files
            for key, (total, seen, size) in t.links.items():
                links.setdefault(key, [total, 0, size])[1] += seen
        # A file shared with a project frees nothing until its last link goes.
        got.bytes += sum(size for total, seen, size in links.values() if seen >= total)
        res.items.append(got)
    roaming = roaming or os.environ.get("APPDATA") or ""
    if big:
        res.big = _big_folders([p for p in (cx.local, roaming) if p], cancel)
    res.finished_at = cx.now
    return res


def _raise_if(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def _big_folders(parents: list, cancel) -> list:
    """Other large folders directly inside AppData, for information only."""
    listed = {i.folder.split("\\")[0].lower() for i in ITEMS}
    out = []
    for parent in parents:
        for e in _entries(parent):
            _raise_if(cancel)
            p = fsutil.join(parent, e.name)
            if e.name.lower() in listed or not _is_real_dir(p):
                continue
            size = _folder_size(p, cancel)
            if size >= BIG_FOLDER:
                out.append(BigFolder(p, size))
    return sorted(out, key=lambda b: -b.bytes)[:BIG_FOLDERS_MAX]


def _folder_size(path: str, cancel) -> int:
    """Like _measure, but skips what it can't read: this number is only shown, never acted on."""
    total, todo = 0, [fsutil.lp(path)]
    while todo:
        _raise_if(cancel)
        try:
            with os.scandir(todo.pop()) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if fsutil.is_link_like(st) or fsutil.is_online_only(st):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
                    else:
                        total += st.st_size
        except OSError:
            continue
    return total


# ---------------------------------------------------------------------- clean


def clean(ids, log_path: str, *, auto: bool = False, local: str | None = None, now: float | None = None,
          running: list | None = None, avoid: list | None = None, cloud_roots: list | None = None,
          cancel=None, progress: Optional[Progress] = None) -> CleanResult:
    """Permanently remove the chosen items. Every removal is logged first; without a log nothing is removed."""
    cx = _context(local, now, running, avoid, cloud_roots, cancel)
    cx.progress = progress
    res = CleanResult()
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as log:
        for item in ITEMS:
            if item.id not in ids:
                continue
            units = _units(item, cx)
            if not units:
                continue
            got = ItemClean(item.id)
            res.items.append(got)
            before = _free(cx.local)
            blocked = False
            if progress is not None:
                progress.begin(item.id)
            for u in units:
                if cancel is not None and cancel.is_set():
                    res.cancelled = True
                    break
                if not (u.after and blocked) and _remove(item, u, cx, log, auto):
                    got.removed += 1
                else:
                    got.kept += 1
                    blocked = blocked or not u.after
            got.freed = max(0, _free(cx.local) - before)
            if progress is not None:
                progress.end(got.removed > 0)
            if res.cancelled:
                break
    return res


def _free(path: str) -> int:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return 0


def needs_admin(path: str) -> bool:
    """Would deleting this fail for lack of rights? Tries a sample: the folder, and one file and one folder in each of
    the first 40 folders. Installers that run as administrator leave whole folders like that."""
    if winapi.delete_denied(path):
        return True
    todo, seen = [path] if _is_real_dir(path) else [], 0
    while todo and seen < 40:
        seen += 1
        file = folder = None
        try:
            with os.scandir(fsutil.lp(todo.pop(0))) as it:
                for e in it:   # what scandir already knows; asking per file takes 20 s in a big cache
                    p = fsutil.strip_lp(e.path)
                    if not e.is_dir(follow_symlinks=False):
                        file = file or p
                    elif not fsutil.is_link_like(e.stat(follow_symlinks=False)):
                        folder = folder or p
                        if len(todo) < 40:
                            todo.append(p)
        except OSError:
            continue
        if any(p and winapi.delete_denied(p) for p in (file, folder)):
            return True
    return False


def _remove(item: Item, u: Unit, cx: _Context, log, auto: bool) -> bool:
    try:
        t = _check(item, u, cx)
    except Cancelled:
        return False
    if t is None or needs_admin(u.path):   # before the rename, so a refusal leaves everything as it was
        return False
    size = t.bytes + sum(size for _total, _seen, size in t.links.values())
    line = json.dumps({"ts": time.time(), "item": item.id, "path": u.path, "size": size, "auto": auto},
                      ensure_ascii=False) + "\n"
    try:
        if not _is_real_dir(u.path):
            if winapi.is_open(u.path):
                return False
            _write(log, line)
            winapi.delete_file(u.path)
            return True
        trash = fsutil.join(os.path.dirname(u.path), TRASH + secrets.token_hex(4))
        os.rename(fsutil.lp(u.path), fsutil.lp(trash))   # refused while anything inside is open
    except OSError:
        return False
    try:
        _write(log, line)
    except OSError:
        os.rename(fsutil.lp(trash), fsutil.lp(u.path))
        raise
    return _delete_tree(fsutil.lp(trash), cx.progress)


def _write(log, line: str):
    log.write(line)
    log.flush()


def _delete_tree(folder: str, progress: Optional[Progress] = None) -> bool:
    """Delete a renamed folder. Links are removed themselves, never followed. False if something stayed; the
    next clean picks the leftover up by its name."""
    ok = True
    try:
        with os.scandir(folder) as it:
            entries = list(it)
    except OSError:
        return False
    for e in entries:
        try:
            st = e.stat(follow_symlinks=False)
            is_dir = bool(fsutil.attrs_of(st) & 0x10)   # FILE_ATTRIBUTE_DIRECTORY, also set on junctions
            if is_dir and fsutil.is_link_like(st):
                os.rmdir(e.path)
            elif is_dir:
                ok = _delete_tree(e.path, progress) and ok
            else:
                winapi.delete_file(e.path)
                if progress is not None:
                    progress.deleted(1)
        except OSError:
            ok = False
    try:
        os.rmdir(folder)
    except OSError:
        return False
    return ok


# ---------------------------------------------------------------------- schedule


def scan_due(cfg, now: float | None = None) -> bool:
    """Weekly, by wall clock; also when the clock went backwards past the last scan."""
    now = time.time() if now is None else now
    last = cfg.cleanup_last_scan_at
    return last is None or now - last >= SCAN_EVERY or now < last
