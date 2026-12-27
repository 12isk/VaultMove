"""Exclude-glob matching (case-insensitive, Windows semantics).

* A pattern without '/' matches a file or folder *name* at any depth
  ("*.tmp", "node_modules").
* A pattern with '/' matches the path relative to the source root
  ("Projects/build/**", "**/cache/*.bin"). '**' crosses folders, '*' does not.
"""

from __future__ import annotations

import fnmatch
import re


def _translate(pat: str) -> str:
    i, out = 0, []
    n = len(pat)
    while i < n:
        if pat.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pat.startswith("**", i):
            out.append(".*")
            i += 2
        else:
            c = pat[i]
            if c == "*":
                out.append("[^/]*")
            elif c == "?":
                out.append("[^/]")
            else:
                out.append(re.escape(c))
            i += 1
    return "^" + "".join(out) + "$"


class Matcher:
    def __init__(self, patterns):
        names, paths = [], []
        self.plain_names = []       # patterns that are just a name, such as "node_modules"
        for raw in patterns or []:
            p = str(raw).strip().replace("\\", "/")
            if not p or p.startswith("#"):
                continue
            while p.startswith("./"):
                p = p[2:]
            p = p.lstrip("/")
            stripped = p.rstrip("/")
            if "/" not in stripped:
                if set(stripped) & set("*?["):
                    names.append(fnmatch.translate(stripped.lower()))
                else:
                    self.plain_names.append(stripped)
            else:
                paths.append(re.compile(_translate(stripped.lower())))
        # Asked for every file on every backup: one lookup and one expression, however many patterns there are.
        self._exact = {n.lower() for n in self.plain_names}
        self._names = re.compile("|".join(f"(?:{n})" for n in names)) if names else None
        self._paths = paths

    def excluded(self, rel: str, is_dir: bool = False) -> bool:
        r = rel.replace("\\", "/").lower()
        name = r.rsplit("/", 1)[-1]
        if name in self._exact or (self._names is not None and self._names.match(name)):
            return True
        for rx in self._paths:
            if rx.match(r) or (is_dir and rx.match(r + "/")):
                return True
        return False
