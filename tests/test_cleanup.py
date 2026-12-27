"""Invariant 10: Cleanup only removes re-creatable files from a fixed list of places.

Everything runs against a fake LOCALAPPDATA inside the test folder; the real one is never touched.
"""

import json
import os
import stat
import subprocess
import sys
import time

import pytest

from tests.helpers import DAY
from vaultmove.core import cleanup, winapi
from vaultmove.core.config import Config

pytestmark = pytest.mark.skipif(not winapi.IS_WIN, reason="Windows only")


class Pc:
    def __init__(self, base):
        self.base = str(base)
        self.local = os.path.join(self.base, "Local")
        self.roaming = os.path.join(self.base, "Roaming")
        self.log = os.path.join(self.base, "cfg", "cleanup.jsonl")
        os.makedirs(self.local)
        os.makedirs(self.roaming)
        self.now = time.time() + 30 * DAY   # everything created by the test is 30 days old

    def path(self, rel):
        return os.path.join(self.local, *rel.split("/"))

    def write(self, rel, size=1000):
        p = self.path(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b"x" * size)
        return p

    def scan(self, **kw):
        kw.setdefault("now", self.now)
        kw.setdefault("running", [])
        return cleanup.scan(local=self.local, roaming=self.roaming, cloud_roots=[], **kw)

    def clean(self, ids, **kw):
        kw.setdefault("now", self.now)
        kw.setdefault("running", [])
        return cleanup.clean(ids, self.log, local=self.local, cloud_roots=[], **kw)

    def item(self, id_, **kw):
        return {i.id: i for i in self.scan(**kw).items}[id_]

    def uv(self):
        self.write("uv/cache/CACHEDIR.TAG", 43)
        self.write("uv/cache/wheels-v6/index/a.msgpack", 10)
        self.write("uv/cache/archive-v0/AAA/lib/mod.py", 1000)
        self.write("uv/cache/archive-v0/BBB/Scripts/tool.exe", 2000)
        self.write("uv/cache/environments-v2/env/pyvenv.cfg", 5)

    def npm(self):
        self.write("npm-cache/_cacache/index-v5/a", 500)
        self.write("npm-cache/_npx/aaa/node_modules/x.js", 700)
        self.write("npm-cache/_npx/bbb/node_modules/y.js", 900)


@pytest.fixture
def pc(tmp_path):
    return Pc(tmp_path)


def junction(link, target):
    subprocess.run(["cmd", "/c", "mklink", "/J", link, target], check=True, capture_output=True)


# ------------------------------------------------------------------ Windows helpers


def test_running_programs_lists_paths_and_command_lines(tmp_path):
    script = tmp_path / "Some Folder" / "tool.py"
    script.parent.mkdir()
    script.write_text("import time; print('up', flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE)
    try:
        p.stdout.readline()
        seen = winapi.running_programs()
        assert any(os.path.basename(sys.executable).lower() in s for s in seen)
        assert any(str(script).lower() in s for s in seen), "scripts are found through the command line"
        assert any(s.endswith("kernel32.dll") for s in seen), "loaded modules are listed"
    finally:
        p.kill()
        p.wait()


def test_is_open(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"x")
    assert not winapi.is_open(str(f))
    with open(f, "rb"):
        assert winapi.is_open(str(f))
    assert not winapi.is_open(str(f))


def test_delete_file_leaves_the_other_hard_link_read_only(tmp_path):
    a, b = tmp_path / "cache.py", tmp_path / "project.py"
    a.write_bytes(b"shared")
    os.link(a, b)
    os.chmod(a, stat.S_IREAD)
    winapi.delete_file(str(a))
    assert not a.exists()
    assert b.read_bytes() == b"shared"
    assert not os.stat(b).st_mode & stat.S_IWRITE, "the project's copy keeps its read-only flag"
    os.chmod(b, stat.S_IWRITE)


# ------------------------------------------------------------------ scan


def test_scan_only_reads_and_sizes_each_item(pc):
    pc.uv()
    pc.npm()
    pc.write("pip/cache/http-v2/a", 300)
    pc.write("CrashDumps/app.exe.1.dmp", 400)
    before = sorted(os.path.join(d, f) for d, _s, fs in os.walk(pc.local) for f in fs)
    r = pc.scan()
    got = {i.id: i.bytes for i in r.items}
    assert got == {"uv": 3010, "npm": 2100, "pip": 300, "dumps": 400}
    assert sorted(os.path.join(d, f) for d, _s, fs in os.walk(pc.local) for f in fs) == before


def test_missing_items_are_not_listed(pc):
    assert pc.scan().items == []


def test_hard_links_into_a_project_are_not_counted(pc):
    pc.uv()
    shared = pc.write("uv/cache/archive-v0/AAA/lib/shared.py", 50_000)
    project = os.path.join(pc.base, "project.py")
    os.link(shared, project)
    both = pc.write("uv/cache/archive-v0/AAA/lib/twice.py", 4000)
    os.link(both, pc.path("uv/cache/archive-v0/BBB/twice.py"))
    assert pc.item("uv").bytes == 3010 + 4000, "shared with a project: 0; both links in the cache: once"
    pc.clean(["uv"])
    assert os.path.getsize(project) == 50_000


def test_big_folders_are_listed_largest_first(pc, monkeypatch):
    monkeypatch.setattr(cleanup, "BIG_FOLDER", 5000)
    pc.write("Small/a", 100)
    pc.write("Big/a", 6000)
    pc.write("uv/cache/x", 9000)
    os.makedirs(os.path.join(pc.roaming, "Bigger"))
    with open(os.path.join(pc.roaming, "Bigger", "a"), "wb") as f:
        f.write(b"x" * 8000)
    assert [(os.path.basename(b.path), b.bytes) for b in pc.scan().big] == [("Bigger", 8000), ("Big", 6000)]


def test_scan_can_be_cancelled(pc):
    import threading
    from vaultmove.core.errors import Cancelled
    pc.uv()
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        pc.scan(cancel=ev)


# ------------------------------------------------------------------ rules


def test_clean_removes_only_what_the_item_lists(pc):
    pc.uv()
    pc.npm()
    other = pc.write("Other App/data.db")
    stray = pc.write("uv/cache/something-new/keep.txt")
    r = pc.clean(["uv", "npm"])
    assert sorted(os.listdir(pc.path("uv/cache"))) == sorted(
        ["CACHEDIR.TAG", "archive-v0", "environments-v2", "something-new"])
    assert os.listdir(pc.path("uv/cache/archive-v0")) == []
    assert os.listdir(pc.path("npm-cache/_npx")) == []
    assert not os.path.exists(pc.path("npm-cache/_cacache"))
    assert os.path.exists(other) and os.path.exists(stray)
    assert {i.id: (i.removed, i.kept) for i in r.items} == {"uv": (3, 0), "npm": (3, 0)}


def test_only_the_chosen_items_are_cleaned_and_unknown_ids_do_nothing(pc):
    pc.uv()
    pc.npm()
    pc.clean(["npm", "documents", "..", ""])
    assert os.path.exists(pc.path("uv/cache/archive-v0/AAA/lib/mod.py"))
    assert not os.path.exists(pc.path("npm-cache/_cacache"))


def test_cache_without_its_marker_is_skipped(pc):
    pc.uv()
    os.remove(pc.path("uv/cache/CACHEDIR.TAG"))
    assert pc.scan().items == []
    pc.clean(["uv"])
    assert os.path.exists(pc.path("uv/cache/archive-v0/AAA/lib/mod.py"))


@pytest.mark.parametrize("where", ["uv", "uv/cache"])
def test_cache_that_is_a_junction_is_skipped(pc, where):
    pc.uv()
    target = os.path.join(pc.base, "elsewhere")
    os.rename(pc.path(where), target)
    junction(pc.path(where), target)
    assert pc.scan().items == []
    pc.clean(["uv"])
    inside = "cache/archive-v0" if where == "uv" else "archive-v0"
    assert os.path.exists(os.path.join(target, *inside.split("/"), "AAA", "lib", "mod.py"))


def test_junction_inside_a_cache_never_reaches_its_target(pc):
    pc.uv()
    docs = os.path.join(pc.base, "Documents")
    os.makedirs(docs)
    with open(os.path.join(docs, "thesis.docx"), "wb") as f:
        f.write(b"x" * 99_999)
    junction(pc.path("uv/cache/archive-v0/AAA/link"), docs)
    junction(pc.path("uv/cache/archive-v0/direct"), docs)
    assert pc.item("uv").bytes == 3010
    pc.clean(["uv"])
    assert os.listdir(docs) == ["thesis.docx"]
    assert not os.path.exists(pc.path("uv/cache/archive-v0/AAA"))


def test_running_program_inside_a_cache_is_kept(pc):
    pc.uv()
    run = [pc.path("uv/cache/archive-v0/BBB/Scripts/tool.exe").lower()]
    it = pc.item("uv", running=run)
    assert (it.bytes, it.kept) == (1010, 1)
    pc.clean(["uv"], running=run)
    assert os.path.exists(pc.path("uv/cache/archive-v0/BBB/Scripts/tool.exe"))
    assert not os.path.exists(pc.path("uv/cache/archive-v0/AAA"))


def test_npx_tool_run_through_node_is_kept(pc):
    pc.npm()
    script = pc.path("npm-cache/_npx/bbb/node_modules/.bin").lower()
    run = [f'"node" "{script}\\\\..\\pkg\\mcp.js" --edit']
    assert pc.item("npm", running=run).kept == 1
    pc.clean(["npm"], running=run)
    assert os.listdir(pc.path("npm-cache/_npx")) == ["bbb"]


def test_when_programs_cannot_be_listed_only_plain_files_are_cleaned(pc, monkeypatch):
    pc.uv()
    pc.npm()
    pc.write("Temp/old/a.txt")
    pc.write("CrashDumps/a.dmp")
    monkeypatch.setattr(winapi, "running_programs", lambda: None)
    r = pc.clean(["uv", "npm", "temp", "dumps"], running=None)
    assert os.path.exists(pc.path("uv/cache/archive-v0/AAA/lib/mod.py"))
    assert os.path.exists(pc.path("npm-cache/_cacache/index-v5/a"))
    assert os.path.exists(pc.path("Temp/old/a.txt"))
    assert not os.path.exists(pc.path("CrashDumps/a.dmp"))
    assert {i.id for i in r.items if i.removed} == {"dumps"}


def test_folder_with_an_open_file_is_kept_whole(pc):
    pc.uv()
    pc.write("uv/cache/archive-v0/AAA/lib/second.py")
    with open(pc.path("uv/cache/archive-v0/AAA/lib/mod.py"), "rb"):
        r = pc.clean(["uv"])
        assert sorted(os.listdir(pc.path("uv/cache/archive-v0/AAA/lib"))) == ["mod.py", "second.py"]
        assert os.listdir(pc.path("uv/cache/archive-v0")) == ["AAA"]
    assert r.items[0].kept == 1


def test_uv_archives_stay_when_its_index_is_in_use(pc):
    pc.uv()
    with open(pc.path("uv/cache/wheels-v6/index/a.msgpack"), "rb"):
        pc.clean(["uv"])
    assert os.path.exists(pc.path("uv/cache/wheels-v6/index/a.msgpack"))
    assert os.path.exists(pc.path("uv/cache/archive-v0/AAA/lib/mod.py")), "the index still points at it"


def test_cache_written_in_the_last_hour_is_kept(pc):
    pc.npm()
    r = pc.clean(["npm"], now=time.time())
    assert os.path.exists(pc.path("npm-cache/_cacache/index-v5/a"))
    assert (r.items[0].removed, r.items[0].kept) == (0, 3)


def test_clean_works_the_list_out_again(pc):
    pc.write("Temp/old/a.txt")
    assert pc.item("temp").bytes == 1000
    t = pc.now - 60   # the app writes to it again after the scan
    p = pc.write("Temp/old/new.txt")
    os.utime(p, (t, t))
    pc.clean(["temp"])
    assert os.path.exists(pc.path("Temp/old/a.txt"))


def test_backup_sources_vault_and_cloud_folders_are_never_cleaned(pc):
    pc.uv()
    pc.npm()
    pc.write("Temp/mine/a.txt")
    avoid = [pc.path("uv"), pc.path("npm-cache/_npx/aaa/node_modules"), pc.path("Temp/mine")]
    pc.clean(["uv", "npm", "temp"], avoid=avoid)
    assert os.path.exists(pc.path("uv/cache/archive-v0/AAA/lib/mod.py"))
    assert os.listdir(pc.path("npm-cache/_npx")) == ["aaa"]
    assert os.path.exists(pc.path("Temp/mine/a.txt"))
    cleanup.clean(["temp"], pc.log, local=pc.local, now=pc.now, running=[], cloud_roots=[pc.path("Temp")])
    assert os.path.exists(pc.path("Temp/mine/a.txt"))


# ------------------------------------------------------------------ ages and versions


def test_temp_and_dumps_younger_than_7_days_are_kept(pc):
    pc.write("Temp/a.txt")
    pc.write("Temp/dir/b.txt")
    pc.write("CrashDumps/a.dmp")
    pc.write("CrashDumps/notes.txt")
    pc.clean(["temp", "dumps"], now=time.time() + 6 * DAY)
    assert os.path.exists(pc.path("Temp/a.txt")) and os.path.exists(pc.path("CrashDumps/a.dmp"))
    pc.clean(["temp", "dumps"], now=time.time() + 8 * DAY)
    assert os.listdir(pc.path("Temp")) == []
    assert os.listdir(pc.path("CrashDumps")) == ["notes.txt"]


def test_freshly_extracted_old_files_count_as_new(pc):
    p = pc.write("Temp/unzipped/a.txt")
    os.utime(p, (1_000_000_000, 1_000_000_000))
    pc.clean(["temp"], now=time.time() + DAY)
    assert os.path.exists(p)


def test_notion_keeps_the_newest_version(pc):
    d = "notion-updater/pending/"
    for n in ("Notion Setup 7.34.0.exe", "Notion-7.9.0.msix", "Notion-7.44.1.msix", "update-info.json", "other.exe"):
        pc.write(d + n)
    assert pc.item("notion").bytes == 2000
    pc.clean(["notion"])
    assert sorted(os.listdir(pc.path(d))) == ["Notion-7.44.1.msix", "other.exe", "update-info.json"]


# ------------------------------------------------------------------ log, leftovers


def test_every_removal_is_logged(pc):
    pc.npm()
    pc.write("CrashDumps/a.dmp", 400)
    pc.clean(["npm"])
    pc.clean(["dumps"], auto=True)
    with open(pc.log, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    assert len(rows) == 4
    last = rows[-1]
    assert (last["item"], last["path"], last["size"], last["auto"]) == (
        "dumps", pc.path("CrashDumps/a.dmp"), 400, True)
    assert last["ts"] and not rows[0]["auto"]


def test_nothing_is_cleaned_when_the_log_cannot_be_written(pc):
    pc.write("CrashDumps/a.dmp")
    os.makedirs(pc.log)   # a folder where the log file should be
    with pytest.raises(OSError):
        pc.clean(["dumps"])
    assert os.path.exists(pc.path("CrashDumps/a.dmp"))


def test_leftovers_of_an_interrupted_clean_are_removed_next_time(pc):
    pc.npm()
    pc.write("npm-cache/_npx/.vaultmove-cleaning-1a2b/x.js", 50)
    pc.write("uv/cache/CACHEDIR.TAG", 43)
    pc.write("uv/cache/.vaultmove-cleaning-3c4d/x", 60)
    assert pc.item("uv").bytes == 60
    pc.clean(["npm", "uv"])
    assert os.listdir(pc.path("npm-cache/_npx")) == []
    assert os.listdir(pc.path("uv/cache")) == ["CACHEDIR.TAG"]


def test_read_only_files_and_long_paths_are_removed(pc):
    from vaultmove.core import fsutil
    deep = pc.path("Temp/old/" + "/".join(["d" * 60] * 5))
    fsutil.makedirs(deep)
    f = os.path.join(deep, "a.txt")
    with open(fsutil.lp(f), "wb") as h:
        h.write(b"x")
    os.chmod(fsutil.lp(f), stat.S_IREAD)
    pc.clean(["temp"])
    assert os.listdir(pc.path("Temp")) == []


# ------------------------------------------------------------------ schedule


def test_scan_due_weekly(monkeypatch):
    monkeypatch.undo()   # conftest switches the schedule off for every other test
    c = Config()
    now = 1_800_000_000.0
    assert cleanup.scan_due(c, now)
    c.cleanup_last_scan_at = now - 6 * DAY
    assert not cleanup.scan_due(c, now)
    c.cleanup_last_scan_at = now - 7 * DAY
    assert cleanup.scan_due(c, now)
    c.cleanup_last_scan_at = now + DAY   # clock was set back
    assert cleanup.scan_due(c, now)
