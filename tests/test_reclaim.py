"""Ranking of what could be deleted (core/reclaim.py). Made-up scan results; nothing is ever deleted."""

import os

import pytest

from vaultmove.core import reclaim
from vaultmove.core.reclaim import DAY, Suggestion, find, rate, score

NOW = 1_800_000_000.0
GB = 10 ** 9
HOME = r"C:\Users\me"


def d(path, gb=1.0, days=200, cold=0.0, src=None):
    t = NOW - days * DAY
    b = int(gb * GB)
    return {"p": path, "b": b, "n": 1, "w": t, "u": t, "s": t if src is None else NOW - src * DAY,
            "c90": int(b * cold), "c365": int(b * cold)}


def run(dirs=(), files=(), **kw):
    return {i.path: i for i in find({x["p"].lower(): x for x in dirs}, list(files), NOW, home=HOME, **kw)}


def test_longer_unused_scores_higher_and_more_launches_lower():
    for kind in reclaim.IDLE:
        s = [score(kind, .9, n) for n in (0, 10, 100, 1000)]
        assert s == sorted(s) and s[0] < s[-1] <= 90
    assert score("app", .65, 30, 0) > score("app", .65, 30, 5) > score("app", .65, 30, 50)
    assert score("app", .65, 400, 50) > score("app", .65, 30, 50), "old launches count for less"


@pytest.mark.parametrize("kind", sorted(set(reclaim.IDLE) - set(reclaim.MIN_AGE)))
def test_apps_and_personal_files_never_get_the_delete_verdict(kind):
    assert rate(Suggestion("x", kind, GB, 5000, 1.0)).verdict == "check"


def test_caches_only_count_where_apps_keep_them():
    r = run([d(HOME + r"\AppData\Roaming\App\Cache"), d(HOME + r"\Documents\Cache"),
             d(HOME + r"\AppData\Local\Packages\Py\LocalCache\Local\pip\cache"), d(r"C:\ProgramData\Package Cache")])
    assert {p for p, i in r.items() if i.verdict == "delete"} == {
        HOME + r"\AppData\Roaming\App\Cache", HOME + r"\AppData\Local\Packages\Py\LocalCache\Local\pip\cache"}
    assert not any("Package Cache" in p for p in r), "needed to repair or uninstall apps"


def test_nothing_is_counted_twice():
    r = run([d(HOME + r"\AppData\Roaming\App\Cache", 2), d(HOME + r"\AppData\Roaming\App\Cache\Code Cache", 1)])
    assert sum(i.bytes for i in r.values()) == 2 * GB


def test_packages_need_a_lockfile_and_an_idle_project(tmp_path):
    home = str(tmp_path)
    for name, files in {"old": ["package-lock.json"], "active": ["package-lock.json"], "nolock": ["package.json"]}.items():
        (tmp_path / name).mkdir()
        for f in files:
            (tmp_path / name / f).write_text("{}")
    dirs = []
    for name, src in (("old", 300), ("active", 1), ("nolock", 900)):
        p = os.path.join(home, name)
        dirs += [d(p, 1.1, days=0, src=src), d(p + r"\node_modules", 1, days=max(src, 300))]
    r = {i.path: i.verdict for i in find({x["p"].lower(): x for x in dirs}, [], NOW, home=home)}
    assert r == {os.path.join(home, "old", "node_modules"): "delete", os.path.join(home, "nolock", "node_modules"): "check"}


def test_packages_read_recently_are_in_use_even_if_the_code_is_old(tmp_path):
    (tmp_path / "tool").mkdir()
    (tmp_path / "tool" / "yarn.lock").write_text("")
    p = str(tmp_path / "tool")
    dirs = {x["p"].lower(): x for x in (d(p, 1.1, 0, src=300), d(p + r"\node_modules", 1, days=0),
                                        d(p + r"\.next", 1, days=300))}
    assert find(dirs, [], NOW, home=str(tmp_path)) == []


def test_caches_of_open_apps_and_offline_pages_need_a_look():
    a = HOME + r"\AppData\Roaming"
    r = run([d(a + r"\Open\Cache", days=0), d(a + r"\Notion\Service Worker"),
             d(a + r"\zen\Profiles\x\storage\default\https+++site\cache")])
    assert len(r) == 3 and {i.verdict for i in r.values()} == {"check"}


def test_program_and_tool_folders_are_not_projects():
    assert run([d(r"C:\Program Files\App\node_modules"), d(HOME + r"\.vscode\extensions\x\node_modules"),
                d(HOME + r"\AppData\Roaming\nvm\v22.11.0\node_modules")]) == {}


def test_anything_a_running_program_uses_is_left_out():
    p = HOME + r"\AppData\Local\App\Cache"
    assert p in run([d(p)])
    assert run([d(p)], running=[p.lower() + r"\tool\index.js"]) == {}


def test_newest_version_folder_is_kept():
    b = HOME + r"\AppData\Roaming\Blender"
    assert set(run([d(b + r"\4.0"), d(b + r"\4.2"), d(b + r"\4.10")])) == {b + r"\4.0", b + r"\4.2"}


def test_apps_use_launch_records():
    apps = [{"name": "Old CAD", "dir": r"C:\Program Files\Old CAD", "bytes": GB},
            {"name": "Daily Editor", "dir": r"C:\Program Files\Editor", "bytes": GB},
            {"name": "Edge WebView2 Runtime", "dir": "", "bytes": GB}]
    launched = [(r"c:\program files\editor\e.exe", 40, NOW - DAY), (r"c:\old.exe", 1, NOW - 300 * DAY)]
    r = run(apps=apps, uses=launched)
    assert list(r) == [r"C:\Program Files\Old CAD"] and reclaim.NOTE_UNKNOWN in r[r"C:\Program Files\Old CAD"].notes


def test_shortcuts_ids_and_unregistered_programs():
    pf = r"C:\Program Files"
    apps = [{"name": "Brave", "dir": pf + r"\BraveSoftware\App", "bytes": GB}]
    r = run([d(pf + r"\Big Tool", 2), d(pf + r"\BraveSoftware", 2), d(pf + r"\Common Files", 9)], apps=apps,
            uses=[("brave", 6, NOW - DAY), (r"{guid}\big tool.lnk", 0, NOW - 200 * DAY)])
    assert list(r) == [pf + r"\Big Tool"] and r[pf + r"\Big Tool"].days == pytest.approx(200)


def test_personal_files():
    v = HOME + r"\Videos"
    files = [d(v + r"\a.mp4", 3, 400), d(v + r"\new.mp4", 3, 5), d(v + r"\copy\a.mp4", 3, 390),
             d(HOME + r"\Downloads\setup.exe", 1, 100)]
    r = run(files=files)
    assert r[v + r"\copy\a.mp4"].kind == "duplicate" or r[v + r"\a.mp4"].kind == "duplicate"
    assert r[HOME + r"\Downloads\setup.exe"].kind == "installer"
    assert all(i.verdict == "check" for i in r.values())


def test_cold_folder_does_not_count_what_is_listed_on_its_own():
    f = HOME + r"\Old"
    r = run([d(f, 5, 500, cold=1), d(f + r"\sub", 4, 500, cold=1)], [d(f + r"\big.bin", 1, 500)])
    assert set(r) == {f} and r[f].bytes == 5 * GB


SCANNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "scanner", "target", "release", "vaultmove-scan.exe")


@pytest.mark.skipif(not os.path.exists(SCANNER), reason="scanner not built")
def test_scanner_agrees_with_python(tmp_path):
    sizes = {}
    for i in range(300):
        p = tmp_path / f"d{i % 7}" / "\u00e9t\u00e9 'x'" / f"{i % 13}" / f"{i}.bin"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * (i + 1))
        for a in p.parents:
            sizes[str(a).lower()] = sizes.get(str(a).lower(), 0) + i + 1
            if a == tmp_path:
                break
    dirs, files, end = reclaim.run_scanner(SCANNER, [str(tmp_path)], min_bytes=1)
    assert {p: x["b"] for p, x in dirs.items()} == sizes
    assert len(files) == 300 and end["denied"] == 0


# ------------------------------------------------------------------ usage records


def test_often_opened_files_and_projects_rank_lower_or_drop_out(tmp_path):
    f = HOME + r"\Videos\a.mp4"
    assert f in run(files=[d(f, 3, 400)])
    assert run(files=[d(f, 3, 400)], opens={f.lower(): (40, NOW - 2 * DAY)}) == {}
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "yarn.lock").write_text("")
    p = str(tmp_path / "web")
    dirs = {x["p"].lower(): x for x in (d(p, 1.1, 300), d(p + r"\node_modules", 1, 300))}
    assert find(dirs, [], NOW, home=str(tmp_path))[0].verdict == "delete"
    assert find(dirs, [], NOW, home=str(tmp_path), opens={p.lower(): (3, NOW - DAY)}) == [], "opened in an editor"


def test_taskbar_counts_keep_an_app_off_the_list_and_ids_match_names():
    apps = [{"name": "Discord", "dir": HOME + r"\AppData\Local\Discord", "bytes": GB},
            {"name": "Microsoft 365 Apps", "dir": r"C:\Program Files\Microsoft Office", "bytes": GB},
            {"name": "Microsoft Visual Studio Code (User)", "dir": "", "bytes": GB}]
    rec = [("com.squirrel.discord.discord", 30, None), ("microsoft.office.winword.exe.15", 0, NOW - 400 * DAY),
           ("microsoft.visualstudiocode", 70, NOW)]
    r = run(apps=apps, uses=rec)
    assert list(r) == [r"C:\Program Files\Microsoft Office"]
    assert r[r"C:\Program Files\Microsoft Office"].days == pytest.approx(400)


# ------------------------------------------------------------------ clean (invariant 11)


class Home:
    def __init__(self, base):
        self.home = str(base / "me")
        self.log = str(base / "cfg" / "cleanup.jsonl")
        self.bin = []
        self.now = __import__("time").time() + 30 * DAY

    def put(self, rel, size=1000):
        p = os.path.join(self.home, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b"x" * size)
        return p

    def project(self, name="web", lock=True):
        self.put(f"{name}/src/app.js")
        if lock:
            self.put(f"{name}/package-lock.json")
        self.put(f"{name}/node_modules/x/index.js")
        return os.path.join(self.home, name, "node_modules")

    def clean(self, *paths, **kw):
        kw.setdefault("now", self.now)
        kw.setdefault("running", [])
        kw.setdefault("room", lambda p: 10 ** 9)
        kw.setdefault("recycle", self.recycle)
        return reclaim.clean(paths, self.log, home=self.home, cloud_roots=[], **kw)

    def recycle(self, path):
        self.bin.append(path)
        os.rename(path, os.path.join(os.path.dirname(self.home), f"bin{len(self.bin)}"))


@pytest.fixture
def pc(tmp_path):
    return Home(tmp_path)


def test_clean_removes_packages_and_caches_and_logs_them(pc):
    m, c = pc.project(), os.path.dirname(pc.put("AppData/Roaming/App/Cache/f"))
    r = pc.clean(m, c)
    assert (r.removed, r.kept) == (2, 0) and not os.path.exists(m) and not os.path.exists(c)
    assert os.path.exists(os.path.join(pc.home, "web", "src", "app.js"))
    with open(pc.log, encoding="utf-8") as f:
        assert [__import__("json").loads(x)["path"] for x in f] == [m, c]


def test_clean_ignores_every_path_the_rules_do_not_recognise(pc):
    paths = [os.path.dirname(pc.put(r)) for r in (
        "Documents/f", "Documents/Cache/f", "AppData/Roaming/App/f", "AppData/Roaming/App/Service Worker/f",
        "AppData/Roaming/zen/storage/default/site/cache/f", ".vscode/ext/node_modules/f", ".cache/torch/f",
        "AppData/Local/npm-cache/f", "AppData/Roaming/App/plugins/cache/f")]
    paths.append(os.path.dirname(os.path.dirname(pc.put("AppData/Local/Tool/uv-runtime/cache/archive-v0/f"))))
    paths += [pc.project("nolock", lock=False), pc.home, "C:\\", "C:\\Windows", "", pc.home + "\\missing\\Cache"]
    r = pc.clean(*paths)
    assert r.removed == 0 and r.kept == len(paths)
    assert all(os.path.exists(p) for p in paths[:-2])


def test_clean_checks_again_at_the_moment_of_deleting(pc):
    m = pc.project()
    assert pc.clean(m, now=pc.now - 30 * DAY).removed == 0, "changed today"
    assert pc.clean(m, running=[m.lower() + "\\x\\tool.exe"]).removed == 0
    assert pc.clean(m, running=['node "' + os.path.join(pc.home, "web", "server.js").lower() + '"']).removed == 0
    assert pc.clean(m, avoid=[os.path.join(pc.home, "web")]).removed == 0, "backed-up folder"
    os.remove(os.path.join(pc.home, "web", "package-lock.json"))
    assert pc.clean(m).removed == 0, "no lockfile any more"
    assert os.path.exists(m)


def test_clean_does_nothing_when_programs_cannot_be_listed(pc, monkeypatch):
    m = pc.project()
    monkeypatch.setattr(reclaim.winapi, "running_programs", lambda: None)
    assert pc.clean(m, running=None).removed == 0 and os.path.exists(m)


def test_clean_keeps_a_folder_with_an_open_file_whole(pc):
    m = pc.project()
    with open(os.path.join(m, "x", "index.js")):
        assert pc.clean(m).removed == 0
    assert os.path.exists(os.path.join(m, "x", "index.js"))


def test_clean_never_goes_through_a_link(pc):
    from tests.test_cleanup import junction
    m = pc.project("real")
    link = os.path.join(pc.home, "link")
    junction(link, os.path.join(pc.home, "real"))
    assert pc.clean(link + "\\node_modules").removed == 0 and os.path.exists(m)
    precious = pc.put("Documents/keep.txt")
    junction(os.path.join(m, "out"), os.path.dirname(precious))
    assert pc.clean(m).removed == 1 and os.path.exists(precious)


def test_suggestions_in_protected_folders_are_only_shown(tmp_path):
    p = HOME + r"\AppData\Roaming\App\Cache"
    assert run([d(p)], avoid=[HOME + r"\AppData"])[p].verdict == "check"


# ------------------------------------------------------------------ picked from "Your call"


def test_picked_own_files_go_to_the_recycle_bin(pc):
    f = pc.put("Videos/old.mp4", 5000)
    folder = os.path.dirname(pc.put("Work/2019/a.txt", 300))
    old = os.path.dirname(pc.put("AppData/Roaming/App/1.2/f"))
    pc.put("AppData/Roaming/App/1.10/f")
    r = pc.clean(picked=[f, folder, old])
    assert (r.removed, r.kept, r.binned) == (3, 0, 6300) and pc.bin == [f, folder, old]
    with open(pc.log, encoding="utf-8") as fh:
        assert all('"recycle_bin": true' in x for x in fh)
    assert not [n for _d, ds, _f in os.walk(pc.home) for n in ds if n.endswith(reclaim.CHECKING)]


def test_own_files_are_never_removed_unless_picked(pc):
    f = pc.put("Videos/old.mp4")
    assert pc.clean(f).removed == 0 and os.path.exists(f) and not pc.bin


def test_picked_things_that_can_be_made_again_are_deleted(pc):
    m = pc.project("nolock", lock=False)
    c = os.path.dirname(pc.put("AppData/Roaming/App/Cache/f"))
    r = pc.clean(picked=[m, c], now=pc.now - 30 * DAY + 7200)
    assert r.removed == 2 and not pc.bin and not os.path.exists(m) and not os.path.exists(c)


def test_picked_paths_outside_the_users_own_files_are_refused(pc):
    pc.put("Videos/a.mp4")
    pc.put("AppData/Roaming/App/2.0/f")
    paths = [pc.home, os.path.join(pc.home, "Videos"), os.path.join(pc.home, "AppData"), "C:\\", "C:\\Windows",
             "C:\\Users", "C:\\Program Files", r"C:\Windows\notepad.exe", os.path.dirname(pc.home), "",
             os.path.dirname(pc.put(".ssh/keys/f")), pc.put("Documents/notes.txt"),
             os.path.dirname(pc.put("AppData/Roaming/App/data/f")),
             os.path.join(pc.home, "AppData", "Roaming", "App", "2.0")]
    r = pc.clean(picked=paths)
    assert r.removed == 0 and r.kept == len(paths) and not pc.bin and set(r.skipped) == set(paths)


def test_picked_files_that_do_not_fit_in_the_recycle_bin_are_kept(pc):
    f = pc.put("Videos/old.mp4", 5000)
    r = pc.clean(picked=[f], room=lambda p: 4999)
    assert r.skipped == {f: reclaim.KEPT_TOO_BIG} and os.path.exists(f)
    deep = os.path.join(pc.home, "Work", "deep")
    long = os.path.join(deep, *["x" * 60] * 5)
    os.makedirs("\\\\?\\" + long)
    assert pc.clean(picked=[deep]).skipped == {deep: reclaim.KEPT_TOO_BIG} and os.path.exists(deep)


def test_picked_files_in_use_or_protected_are_kept(pc):
    d = os.path.dirname(pc.put("Work/2019/a.mp4"))
    with open(os.path.join(d, "a.mp4")):
        assert pc.clean(picked=[d]).skipped == {d: reclaim.KEPT_IN_USE}
    assert pc.clean(picked=[d], avoid=[os.path.join(pc.home, "Work")]).removed == 0
    assert pc.clean(picked=[d], now=pc.now - 30 * DAY).removed == 0, "changed a moment ago"
    assert os.path.exists(os.path.join(d, "a.mp4")) and not pc.bin


def test_recycle_bin_room_is_known_on_this_pc_or_zero():
    assert reclaim.winapi.recycle_bin_room(os.path.expanduser("~")) >= 0
    assert reclaim.winapi.recycle_bin_room("Q:\\missing") == 0


# ------------------------------------------------------------------ progress


def test_progress_follows_the_number_of_files_and_only_goes_up(pc, monkeypatch):
    big, small = pc.project("big"), pc.project("small")
    for i in range(50):
        pc.put(f"big/node_modules/m{i}/index.js", 10)
    kept = pc.put("Documents/notes.txt")
    seen = []
    monkeypatch.setattr(reclaim.cleanup.time, "monotonic", lambda c=[0]: c.__setitem__(0, c[0] + 1) or c[0])
    p = reclaim.cleanup.Progress({big: 51, small: 1, kept: 1}, seen.append)
    pc.clean(big, small, kept, progress=p)
    f = [s["fraction"] for s in seen]
    assert f == sorted(f) and f[0] == 0 and f[-1] == 1 and len(set(f)) > 50
    assert max(s["fraction"] for s in seen if s["current"] == big) == pytest.approx(51 / 53)
    assert seen[-1]["results"] == {big: True, small: True, kept: False}
    assert (seen[0]["number"], seen[0]["count"]) == (1, 3)


def test_uninstall_commands_are_understood_or_refused(tmp_path):
    exe = tmp_path / "My App" / "uninst.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    assert reclaim.uninstaller(f'"{exe}" /S') == (str(exe), "/S")
    assert reclaim.uninstaller(f"{exe} --remove x") == (str(exe), "--remove x")
    assert reclaim.uninstaller(str(exe)) == (str(exe), "")
    m = reclaim.uninstaller("MsiExec.exe /I{12-AB}")
    assert m[0].lower().endswith("system32\\msiexec.exe") and m[1] == "/X{12-AB}"
    for bad in ("", "uninst.exe /S", r"C:\gone\uninst.exe", "rundll32 x,y"):
        assert reclaim.uninstaller(bad) is None


def test_what_needs_administrator_rights_is_left_exactly_as_it_was(pc):
    """The real case: an installer's folder that may be renamed, with files inside that may not be deleted."""
    import subprocess
    c = os.path.dirname(pc.put("AppData/Roaming/App/Cache/f"))
    inner = os.path.dirname(pc.put("AppData/Roaming/App/Cache/sub/setup.pimx"))
    own = pc.put("Videos/old.mp4")
    subprocess.run(["icacls", inner, "/deny", "*S-1-1-0:(OI)(CI)(DE,DC)"], check=True, capture_output=True)
    subprocess.run(["icacls", os.path.dirname(own), "/deny", "*S-1-1-0:(OI)(CI)(DE,DC)"], check=True, capture_output=True)
    try:
        r = pc.clean(c, picked=[own])
        assert r.skipped == {c: reclaim.KEPT_ADMIN, own: reclaim.KEPT_ADMIN} and not pc.bin
        assert os.path.exists(os.path.join(c, "f")) and os.path.exists(os.path.join(inner, "setup.pimx"))
        assert os.listdir(os.path.dirname(c)) == ["Cache"]
    finally:
        for d in (inner, os.path.dirname(own)):
            subprocess.run(["icacls", d, "/remove:d", "*S-1-1-0"], check=True, capture_output=True)
    assert pc.clean(c).removed == 1


def test_suggestions_that_need_administrator_rights_are_only_shown():
    from vaultmove.core.reclaim import NOTE_ADMIN
    s = rate(Suggestion("x", "cache", GB, 400, .95))
    assert s.verdict == "delete" and s.can_delete
    s.notes.append(NOTE_ADMIN)
    assert rate(s).verdict == "check" and not s.can_delete


def test_the_folder_of_an_app_comes_from_its_uninstaller_and_removed_apps_are_dropped(tmp_path, monkeypatch):
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    exe = tmp_path / "CAD" / "Uninstall.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    f = reclaim._app_folder
    assert f("", f'"{exe}" /S') == str(exe.parent)
    assert f(str(tmp_path), f'"{exe}"') == str(tmp_path), "what the app says itself comes first"
    assert f("", f'"{tmp_path}\\Gone\\Uninstall.exe" /S') is None
    assert f("", f'"{exe}" --uninstall-app-id=abc') is None, "a web page, not the browser"
    assert f("", "MsiExec.exe /X{1}") == "" and f("", "") == ""


def test_nothing_outside_the_windows_drive_is_removed(pc):
    m = pc.project()
    assert pc.clean(m, drive="Q:\\").removed == 0 and os.path.exists(m)
