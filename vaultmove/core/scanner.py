"""Source tree walker (invariant 7).

* Never follows symlinks, junctions or mount points (so no loops, no escaping
  the source tree).
* Skips protected system locations, the vault, excluded globs and *.vmtmp.
* Folder listings come from the Rust scanner (scanner/src/list.rs), which reads
  many folders at once, or from os.scandir. Both take size and time from the
  directory listing itself (no extra syscall per file).

The Rust scanner only saves time. Everything about what is backed up is decided
here, and any folder it has no listing for (unreadable, skipped, or because it
stopped halfway) is read with os.scandir. So a broken scanner can make a backup
slower, but can't make files look deleted.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass

from . import fsutil, winapi
from .errors import Cancelled
from .excludes import Matcher


class _WithTag:
    """A stat result with the reparse tag filled in from FindFirstFileW."""

    def __init__(self, st, tag):
        self._st = st
        self.st_reparse_tag = tag

    def __getattr__(self, name):
        return getattr(self._st, name)


class _Listed:
    """One item of a listing from the Rust scanner, shaped like a stat result."""

    __slots__ = ("st_size", "st_mtime_ns", "st_file_attributes", "st_reparse_tag")
    st_mode = 0         # links are recognised by their reparse tag

    def __init__(self, size, mtime_ns, attrs, tag):
        self.st_size, self.st_mtime_ns, self.st_file_attributes, self.st_reparse_tag = size, mtime_ns, attrs, tag


@dataclass
class Entry:
    rel: str            # relative path with os.sep separators, original case
    size: int
    mtime_ns: int
    attrs: int
    cloud: bool         # OneDrive-style placeholder: back up, never offload
    online_only: bool   # content not on this PC: skip (reading would download it)


@dataclass
class ScanReport:
    dir_errors: list    # (rel_dir, message)
    skipped_links: int = 0
    skipped_online_only: int = 0
    skipped_protected: int = 0


THREADS = 8             # more gains little and would keep a hard disk's head jumping
_MAX_HINTS = 200        # a command line has a maximum length
# Read-only, hidden, system, folder, archive, normal, sparse, compressed, not indexed, encrypted: a file with
# nothing but these is neither a link nor a cloud file, so the questions about those can be left out.
_ORDINARY = 0x1 | 0x2 | 0x4 | 0x10 | 0x20 | 0x80 | 0x200 | 0x800 | 0x2000 | 0x4000


def _listings(root: str, matcher: Matcher, avoid: list[str], cancel) -> dict[str, bytes]:
    """Relative folder -> its listing (JSON), as far as the Rust scanner could read them."""
    from . import reclaim
    exe = reclaim.scanner_path()
    if exe is None:
        return {}
    cmd = [exe, "--list", fsutil.lp(root), "--threads", str(min(THREADS, os.cpu_count() or 4))]
    for name in (sorted(fsutil.PROTECTED_NAMES) + matcher.plain_names)[:_MAX_HINTS]:
        cmd += ["--skip-name", name]
    cut = len(fsutil.join(root, "x")) - 1
    for a in avoid[:_MAX_HINTS]:
        cmd += ["--skip", a[cut:]]
    found = {}
    try:
        for line in reclaim.run_exe(cmd, cancel).split(b"\n"):
            rel, tab, items = line.partition(b"\t")
            if tab and items.endswith(b"]"):
                found[json.loads(rel)] = items
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        pass            # what is missing is read by os.scandir
    return found


def _scandir(root: str, rel_dir: str, report: ScanReport):
    """Yield (name, stat, is_dir, is_file) with os.scandir."""
    try:
        it = os.scandir(fsutil.lp(fsutil.join(root, rel_dir)))
    except OSError as e:
        report.dir_errors.append((rel_dir, str(e)))
        return
    with it:
        while True:
            try:
                entry = next(it)
            except StopIteration:
                return
            except OSError as e:
                report.dir_errors.append((rel_dir, str(e)))
                return
            rel = (rel_dir + os.sep + entry.name) if rel_dir else entry.name
            try:
                st = entry.stat(follow_symlinks=False)
                if (fsutil.attrs_of(st) & fsutil.FILE_ATTRIBUTE_REPARSE_POINT
                        and not getattr(st, "st_reparse_tag", 0)):
                    # os.lstat hides non-link reparse tags; ask Windows directly.
                    fd = winapi.find_data(fsutil.join(root, rel))
                    if fd is not None and fd[1]:
                        st = _WithTag(st, fd[1])
            except OSError as e:
                report.dir_errors.append((rel, str(e)))
                continue
            yield entry.name, st, entry.is_dir(follow_symlinks=False), entry.is_file(follow_symlinks=False)


def _from_listing(items: bytes):
    """The same from the Rust scanner's listing, or None if it is damaged."""
    try:
        return [(name, _Listed(size, mtime_ns, attrs, tag), bool(folder), not folder)
                for name, size, mtime_ns, attrs, tag, folder in json.loads(items)]
    except (ValueError, TypeError):
        return None


def walk(root: str, matcher: Matcher, avoid: list[str], cancel=None, report: ScanReport | None = None):
    """Yield Entry objects for every regular file under `root`."""
    report = report if report is not None else ScanReport([])
    avoid = [os.path.normcase(a).rstrip("\\/") for a in list(avoid) + fsutil.protected_roots()]
    root_nc = os.path.normcase(root).rstrip("\\/")
    # Only keep protected locations that are inside this source; comparing against
    # the others is wasted work for every folder.
    avoid = [a for a in avoid if a.startswith(root_nc + os.sep)]
    listings = _listings(root, matcher, avoid, cancel)
    stack = [""]
    while stack:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        rel_dir = stack.pop()
        items = listings.pop(rel_dir, None)
        items = _from_listing(items) if items is not None else None
        subdirs = []
        for name, st, is_dir, is_file in _scandir(root, rel_dir, report) if items is None else items:
            rel = (rel_dir + os.sep + name) if rel_dir else name
            plain = isinstance(st, _Listed) and not st.st_file_attributes & ~_ORDINARY
            if not plain and fsutil.is_link_like(st):
                report.skipped_links += 1
                continue
            if is_dir:
                full_nc = os.path.normcase(fsutil.join(root, rel))
                if (name.lower() in fsutil.PROTECTED_NAMES
                        or any(full_nc == a or full_nc.startswith(a + os.sep) for a in avoid)):
                    report.skipped_protected += 1
                    continue
                if matcher.excluded(rel, True):
                    continue
                subdirs.append(rel)
                continue
            if not is_file:
                continue
            if name.lower().endswith(fsutil.TMP_SUFFIX) or matcher.excluded(rel, False):
                continue
            if plain:
                yield Entry(rel, st.st_size, st.st_mtime_ns, st.st_file_attributes, False, False)
                continue
            if fsutil.is_online_only(st):
                report.skipped_online_only += 1
                continue
            yield Entry(rel, st.st_size, st.st_mtime_ns, fsutil.attrs_of(st),
                        fsutil.is_cloud_placeholder(st), False)
        stack.extend(reversed(subdirs))
