"""How often apps and files are used. Everything is read on this PC and stays on it; no admin rights needed.

  * UserAssist: last start of a program, sometimes a count.
  * FeatureUsage: how often each app was started from or switched to on the taskbar.
  * Jump lists: how often each recent file or folder was opened, and when.
  * Tracker: VaultMove's own count of app starts, only while the user has it switched on.

Windows' own records are undocumented, so anything unexpected in them is skipped, never fatal.
"""

from __future__ import annotations

import codecs
import json
import os
import struct
import time

from . import winapi

EXPLORER = r"Software\Microsoft\Windows\CurrentVersion\Explorer"
SWITCHES_PER_USE = 10      # bringing a window to the front is not a start
END = 0xFFFFFFFA           # first special value in an OLE sector chain


def _unix(filetime: int):
    return filetime / 1e7 - 11644473600 if filetime else None


def _expand(name: str) -> str:
    """Lower case, with the known-folder ids Explorer writes turned into paths."""
    env = os.environ
    known = {"{6d809377-6af0-444b-8957-a3773f02200e}": env.get("ProgramFiles", ""),
             "{7c5a40ef-a0fb-4bfc-874a-c0f2e0b9fa8e}": env.get("ProgramFiles(x86)", ""),
             "{1ac14e77-02e7-4e5d-b744-2eb1ae5198b7}": env.get("SystemRoot", "") + "\\system32",
             "{f38bf404-1d43-42f2-9305-67de0b28fc23}": env.get("SystemRoot", "")}
    name = name.lower()
    return known[name[:38]].lower() + name[38:] if name[:38] in known else name


def _values(key: str):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return [winreg.EnumValue(k, i)[:2] for i in range(winreg.QueryInfoKey(k)[1])]
    except OSError:
        return []


def _subkeys(key: str):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return []


def app_uses() -> list[tuple[str, int, float | None]]:
    """(program path, shortcut or app id in lower case; about how many times used; last start or None)"""
    out = []
    for sub in _subkeys(EXPLORER + r"\UserAssist"):
        for name, data in _values(EXPLORER + "\\UserAssist\\" + sub + r"\Count"):
            name = codecs.decode(name, "rot13")
            if isinstance(data, bytes) and len(data) >= 68 and not name.startswith("UEME_"):
                runs, last = struct.unpack_from("<I", data, 4)[0], struct.unpack_from("<Q", data, 60)[0]
                if runs or last:
                    out.append((_expand(name), runs, _unix(last)))
    for sub, per in (("AppLaunch", 1), ("AppSwitched", SWITCHES_PER_USE)):
        for name, n in _values(EXPLORER + "\\FeatureUsage\\" + sub):
            if isinstance(n, int) and n > 0:
                out.append((_expand(name), -(-n // per), None))
    return out


# ---------------------------------------------------------------------- jump lists


def _ole_streams(b: bytes) -> dict:
    """The streams of an OLE compound file (the format of jump lists)."""
    if b[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return {}
    ss, ms = 1 << struct.unpack_from("<H", b, 30)[0], 1 << struct.unpack_from("<H", b, 32)[0]
    n_fat, first_dir = struct.unpack_from("<II", b, 44)
    first_minifat = struct.unpack_from("<I", b, 60)[0]

    def sector(n):
        return b[(n + 1) * ss:(n + 2) * ss]

    fat = []
    for s in struct.unpack_from("<109I", b, 76)[:n_fat]:
        fat += struct.unpack(f"<{ss // 4}I", sector(s))

    def chain(start, table, get):
        parts = []
        while start < END:
            if len(parts) > len(table):
                raise ValueError("loop in the sector chain")
            parts.append(get(start))
            start = table[start]
        return b"".join(parts)

    folder = chain(first_dir, fat, sector)
    mini = chain(first_minifat, fat, sector)
    minifat = struct.unpack(f"<{len(mini) // 4}I", mini)
    out, root = {}, b""
    for i in range(0, len(folder) - 127, 128):
        e = folder[i:i + 128]
        n = struct.unpack_from("<H", e, 64)[0]
        if not 2 <= n <= 64:
            continue
        start, size = struct.unpack_from("<IQ", e, 116)
        if e[66] == 5:
            root = chain(start, fat, sector)
        elif e[66] == 2:
            data = chain(start, fat, sector) if size >= 4096 else \
                chain(start, minifat, lambda q: root[q * ms:(q + 1) * ms])
            out[e[:n - 2].decode("utf-16le")] = data[:size]
    return out


def _dest_list(d: bytes) -> list[tuple[str, int, float]]:
    if len(d) < 32:
        return []
    version, count = struct.unpack_from("<II", d)
    if version < 3:   # before Windows 10
        return []
    out, o = [], 32
    for _ in range(count):
        if o + 130 > len(d):
            break
        last, uses = struct.unpack_from("<Q", d, o + 100)[0], struct.unpack_from("<I", d, o + 116)[0]
        n = struct.unpack_from("<H", d, o + 128)[0] * 2
        path = d[o + 130:o + 130 + n].decode("utf-16le", "replace")
        if path[1:3] == ":\\" and last:
            out.append((path.rstrip("\\").lower(), uses, _unix(last)))
        o += 130 + n + 4
    return out


def file_opens(folder: str | None = None) -> dict[str, tuple[int, float]]:
    """path in lower case -> (times opened, last time), for files and folders apps list as recent."""
    folder = folder or os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Recent\AutomaticDestinations")
    out: dict = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for n in names:
        try:
            with open(os.path.join(folder, n), "rb") as f:
                rows = _dest_list(_ole_streams(f.read()).get("DestList", b""))
        except (OSError, ValueError, IndexError, struct.error, UnicodeDecodeError):
            continue
        for path, uses, last in rows:   # the same file can be in the lists of several apps
            u, t = out.get(path, (0, 0.0))
            out[path] = (u + uses, max(t, last))
    return out


# ---------------------------------------------------------------------- our own count


class Tracker:
    """Counts app starts from now on by looking at the running programs once a minute.

    A start is counted when the oldest process of a program is newer than the previous look, so helper
    processes of a running app don't count, and neither does a restart of VaultMove. Apps that open and close
    between two looks are missed.
    """

    def __init__(self, path: str):
        self.path = path
        self.apps: dict[str, list] = {}   # exe path -> [starts, last seen]
        self.since = self.last_look = None
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            self.apps = {str(k): [int(v[0]), float(v[1])] for k, v in d["apps"].items()}
            self.since, self.last_look = float(d["since"]), float(d["last_look"])
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            pass

    def look(self, now: float | None = None, processes=None):
        now = time.time() if now is None else now
        processes = winapi.process_starts() if processes is None else processes
        windows = os.environ.get("SystemRoot", r"C:\Windows").lower() + "\\"
        oldest: dict[str, float] = {}
        for path, started in processes:
            path = path.lower()
            if not path.startswith(windows):
                oldest[path] = min(started, oldest.get(path, started))
        for path, started in oldest.items():
            a = self.apps.setdefault(path, [0, now])
            if not a[0] or self.last_look is None or started > self.last_look:
                a[0] += 1
            a[1] = now
        self.since = self.since or now
        self.last_look = now
        self._save()

    def _save(self):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"since": self.since, "last_look": self.last_look, "apps": self.apps}, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass   # the next look tries again

    def uses(self) -> list[tuple[str, int, float]]:
        return [(p, n, t) for p, (n, t) in self.apps.items()]

    def forget(self):
        self.apps, self.since, self.last_look = {}, None, None
        try:
            os.remove(self.path)
        except OSError:
            pass
