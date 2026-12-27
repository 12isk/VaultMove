"""Cleanup in the app: weekly scan, automatic items, and the Cleanup page (fake AppData only)."""

import os
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
pytest.importorskip("PySide6")
pytestmark = pytest.mark.ui

from tests.helpers import DAY  # noqa: E402
from tests.test_cleanup import Pc  # noqa: E402
from tests.test_ui_smoke import shot  # noqa: E402
from vaultmove.core import cleanup, config as cfgmod  # noqa: E402

real_scan, real_clean, real_due = cleanup.scan, cleanup.clean, cleanup.scan_due


@pytest.fixture
def pc(tmp_path, monkeypatch):
    p = Pc(tmp_path / "fakepc")
    p.uv()
    p.npm()
    p.write("CrashDumps/app.exe.1.dmp", 5000)
    p.write("Temp/old/a.txt", 3000)
    kw = {"local": p.local, "now": p.now, "running": [], "cloud_roots": []}
    monkeypatch.setattr(cleanup, "scan", lambda **k: real_scan(roaming=p.roaming, **kw, **k))
    monkeypatch.setattr(cleanup, "clean", lambda ids, log, **k: real_clean(ids, log, **kw, **k))
    monkeypatch.setattr(cleanup, "scan_due", real_due)
    monkeypatch.setattr(cleanup, "BIG_FOLDER", 5000)
    p.write("Some App/data.bin", 9000)
    return p


@pytest.fixture
def ctrl(qapp, env, pc):
    from vaultmove.app import theme
    from vaultmove.app.controller import AppController
    theme.apply(qapp, False)
    env.write("a.txt", b"hello")
    env.cfg.wizard_done = True
    env.cfg.vault.allow_same_drive = True
    env.cfg.last_run_at = time.time()
    env.save_cfg()
    c = AppController(qapp, env.cfg_dir, enable_tray=False, enable_watch=False, enable_timer=False)
    yield c
    if c.window is not None:
        c.window.hide()
        c.window.deleteLater()


class FakeTray:
    def __init__(self):
        self.shown = []

    def notify(self, key, title, *_a, **_k):
        self.shown.append((key, title))
        return True

    def set_state(self, *_a):
        pass


def idle(qtbot, ctrl):
    qtbot.waitUntil(lambda: not ctrl.service.busy, timeout=15000)


def open_page(qtbot, ctrl):
    ctrl.show_window(tab=2)
    qtbot.waitUntil(lambda: ctrl.cleanup_scan is not None and not ctrl.service.busy, timeout=15000)
    return ctrl.window.cleanup_tab


def test_settings_without_cleanup_load_with_auto_off(env):
    import json
    env.save_cfg()
    p = os.path.join(env.cfg_dir, cfgmod.CONFIG_NAME)
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    del d["cleanup_auto"], d["cleanup_last_scan_at"]
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)
    c = cfgmod.load(env.cfg_dir)
    assert c.cleanup_auto == [] and c.cleanup_last_scan_at is None


def test_weekly_scan_runs_without_the_drive_and_removes_nothing(qtbot, ctrl, env, pc):
    os.rename(env.vault, env.vault + "-unplugged")
    ctrl.tray = FakeTray()
    ctrl.tick()
    assert ctrl.service.job == "scan" and ctrl.status()[0] == "running"
    idle(qtbot, ctrl)
    assert ctrl.cleanup_scan.bytes == 3010 + 2100 + 5000 + 3000
    assert os.path.exists(pc.path("uv/cache/archive-v0/AAA/lib/mod.py"))
    assert ctrl.tray.shown == [], "below 1 GB: no notification"
    ctrl.tick()
    assert not ctrl.service.busy, "not due again for a week"


def test_notification_from_the_threshold(qtbot, ctrl, monkeypatch):
    monkeypatch.setattr(cleanup, "NOTIFY_BYTES", 10_000)
    ctrl.tray = FakeTray()
    assert ctrl.maybe_cleanup()
    idle(qtbot, ctrl)
    assert [k for k, _t in ctrl.tray.shown] == ["cleanup"]


def test_only_items_switched_to_auto_are_cleaned(qtbot, ctrl, pc):
    ctrl.cfg.cleanup_auto = ["dumps", "documents"]
    with qtbot.waitSignal(ctrl.service.cleanupDone, timeout=15000) as b:
        assert ctrl.maybe_cleanup()
    assert b.args[1] is True and [i.id for i in b.args[0].items] == ["dumps"]
    assert os.listdir(pc.path("CrashDumps")) == []
    assert os.path.exists(pc.path("Temp/old/a.txt"))
    assert os.path.exists(pc.path("npm-cache/_cacache/index-v5/a"))


def test_a_manual_scan_never_cleans(qtbot, ctrl, pc):
    ctrl.cfg.cleanup_auto = ["dumps"]
    assert ctrl.service.start_cleanup_scan()
    idle(qtbot, ctrl)
    qtbot.wait(50)
    assert not ctrl.service.busy and os.path.exists(pc.path("CrashDumps/app.exe.1.dmp"))


def test_backup_and_cleanup_never_overlap(qtbot, ctrl):
    ctrl.cfg.last_run_at = time.time() - DAY
    assert ctrl.service.start_cleanup_scan()
    ctrl.tick()
    assert ctrl.service.job == "scan" and not ctrl.service.start_backup()
    idle(qtbot, ctrl)
    with qtbot.waitSignal(ctrl.service.finished, timeout=30000) as b:
        ctrl.tick()
        assert ctrl.service.job == "backup" and not ctrl.service.start_clean(["dumps"])
    assert b.args[0]["status"] == "ok"


def test_stopping_the_weekly_scan_does_not_restart_it(qtbot, ctrl, monkeypatch):
    from vaultmove.core.errors import Cancelled

    def slow(cancel, avoid, big):
        cancel.wait(10)
        raise Cancelled()
    monkeypatch.setattr(cleanup, "scan", slow)
    ctrl.tick()
    ctrl.service.cancel("user")
    idle(qtbot, ctrl)
    ctrl.tick()
    assert not ctrl.service.busy


def test_paused_or_low_battery_skips_the_weekly_scan(ctrl, monkeypatch):
    ctrl.cfg.paused = True
    ctrl.tick()
    assert not ctrl.service.busy
    ctrl.cfg.paused = False
    monkeypatch.setattr(ctrl, "power_ok", lambda: False)
    ctrl.tick()
    assert not ctrl.service.busy


def test_page_scans_on_first_visit_and_cleans_only_after_yes(qtbot, ctrl, pc, monkeypatch):
    from vaultmove.app import cleanup_tab
    from vaultmove.app.cleanup_tab import QMessageBox
    tab = open_page(qtbot, ctrl)
    qtbot.wait(300)
    shot(ctrl.window, "20_cleanup")
    assert set(tab.selected()) == {"uv", "npm", "dumps"}, "temporary files start unticked"
    assert len(tab._folder_buttons) == 1
    asked = []
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or QMessageBox.No)
    tab.btn_clean.click()
    assert len(asked) == 1 and not ctrl.service.busy
    assert os.path.exists(pc.path("CrashDumps/app.exe.1.dmp"))
    tab._checks["uv"].setChecked(False)
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    with qtbot.waitSignal(ctrl.service.cleanupDone, timeout=15000):
        tab.btn_clean.click()
    idle(qtbot, ctrl)
    assert os.listdir(pc.path("CrashDumps")) == [] and not os.path.exists(pc.path("npm-cache/_cacache"))
    assert os.path.exists(pc.path("uv/cache/archive-v0/AAA/lib/mod.py")) and os.path.exists(pc.path("Temp/old/a.txt"))
    assert set(tab._checks) == {"uv", "temp"}
    assert not tab._checks["uv"].isChecked(), "a choice survives the refresh"
    assert "freed on this PC" in ctrl.window.toast.text()


def test_auto_switch_is_off_until_used_and_is_saved(qtbot, ctrl):
    tab = open_page(qtbot, ctrl)
    assert not any(s.isChecked() for s in tab._switches.values())
    tab._switches["npm"].click()
    assert cfgmod.load(ctrl.cfg_dir).cleanup_auto == ["npm"]
    tab._switches["npm"].click()
    assert cfgmod.load(ctrl.cfg_dir).cleanup_auto == []


def test_page_when_there_is_nothing_to_clean(qtbot, ctrl, monkeypatch):
    monkeypatch.setattr(cleanup, "scan", lambda **k: cleanup.ScanResult(finished_at=time.time()))
    tab = open_page(qtbot, ctrl)
    assert tab.empty.isVisible() and not tab.btn_clean.isVisible() and not tab.big_card.isVisible()


def test_page_fits_the_smallest_window_dark_and_french(qtbot, qapp, ctrl):
    from vaultmove.app import theme
    from vaultmove.app.i18n import I18N_DIR, TsTranslator
    t = TsTranslator(os.path.join(I18N_DIR, "vaultmove_fr.ts"))
    qapp.installTranslator(t)
    theme.apply(qapp, True)
    try:
        open_page(qtbot, ctrl)
        w = ctrl.window
        w.resize(w.minimumSize())
        qtbot.wait(300)
        shot(w, "21_cleanup_small_dark_french")
        bar = w.top
        assert bar.tabs.geometry().right() < bar.search.geometry().left()
        for b in bar.tabs.buttons:
            assert b.width() >= b.fontMetrics().horizontalAdvance(b.text()), b.text()
    finally:
        theme.apply(qapp, False)
        qapp.removeTranslator(t)


# ------------------------------------------------------------------ suggestions (core/reclaim.py)


@pytest.fixture
def more(monkeypatch, pc):
    """Three things to delete and four to look at; clean() works on the fake PC only."""
    from vaultmove.core import reclaim
    home = pc.base
    real = reclaim.clean

    def make(rel):
        d = os.path.join(home, "AppData", "Roaming", rel, "Cache")
        os.makedirs(d)
        with open(os.path.join(d, "f"), "wb") as f:
            f.write(b"x" * 100)
        return d
    dirs = [make(n) for n in ("Figma & Co", "Editor", "Player")]
    copy = home + r"\Videos\holiday copy.mp4"
    os.makedirs(os.path.dirname(copy))
    os.makedirs(os.path.join(home, "Old"))
    with open(copy, "wb") as f:
        f.write(b"x" * 100)
    S = reclaim.Suggestion

    def suggest(exe, **kw):
        return [S(d, "cache", (3 - i) * 10 ** 9, 40 + i, .95, verdict="delete") for i, d in enumerate(dirs)] + [
            S(r"C:\Program Files\Old CAD", "app", 27 * 10 ** 8, 419, .65, "Old CAD", 2),
            S(r"C:\Program Files\Paint", "app", 10 ** 9, 90, .65, "Paint", notes=[reclaim.NOTE_UNKNOWN]),
            S(copy, "duplicate", 5 * 10 ** 8, 60, .8, home + r"\Videos\holiday.mp4",
              notes=[reclaim.NOTE_COMPARE]),
            S(home + r"\Old", "personal", 4 * 10 ** 8, 365, .4, notes=[reclaim.NOTE_PROTECTED])]
    monkeypatch.setattr(reclaim, "scanner_path", lambda: "scanner")
    monkeypatch.setattr(reclaim, "suggest", suggest)
    monkeypatch.setattr(reclaim, "clean", lambda paths, log, **k: real(
        paths, log, home=home, now=pc.now, running=[], cloud_roots=[], room=lambda p: 10 ** 9,
        recycle=lambda p: (pc.bin.append(p), os.remove(p)), **k))
    pc.bin = []
    return dirs


def test_suggestions_are_listed_and_deleted_only_after_ticking_and_yes(qtbot, ctrl, pc, more, monkeypatch):
    from vaultmove.app import cleanup_tab
    from vaultmove.app.cleanup_tab import QMessageBox
    tab = open_page(qtbot, ctrl)
    ctrl.window.resize(900, 1250)
    qtbot.wait(300)
    shot(ctrl.window, "22_cleanup_more")
    assert list(tab._more_checks) == more and not any(c.isChecked() for c in tab._more_checks.values())
    assert not tab.btn_delete.isEnabled() and tab.check_card.isVisible() and not tab.big_card.isVisible()
    tab._more_checks[more[0]].setChecked(True)
    tab._more_checks[more[1]].setChecked(True)
    asked = []
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or QMessageBox.No)
    tab.btn_delete.click()
    assert "5.0 GB" in asked[0] and "%" not in asked[0] and all(map(os.path.exists, more))
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    with qtbot.waitSignal(ctrl.service.cleanupDone, timeout=15000):
        tab.btn_delete.click()
    idle(qtbot, ctrl)
    assert [os.path.exists(p) for p in more] == [False, False, True]
    assert list(tab._more_checks) == [more[2]] and os.path.exists(pc.path("CrashDumps/app.exe.1.dmp"))


def test_short_paths_say_which_app_or_project():
    from vaultmove.app.cleanup_tab import short_path
    a = r"C:\Users\me\AppData"
    assert short_path(a + r"\Local\BraveSoftware\Brave\User Data\Default\Cache") == "BraveSoftware\\Brave\\…\\Cache"
    assert short_path(a + r"\Local\Packages\Teams_x\LocalCache\EBWebView\Cache") == "Teams_x\\LocalCache\\…\\Cache"
    assert short_path(a + r"\Roaming\discord\Cache") == r"discord\Cache"
    assert short_path(r"C:\Users\me\CODING\web\app\node_modules") == "…\\web\\app\\node_modules"
    assert short_path(r"C:\adobeTemp") == r"C:\adobeTemp"


def test_select_all_shows_every_row_first(qtbot, ctrl, more, monkeypatch):
    from vaultmove.app import cleanup_tab
    monkeypatch.setattr(cleanup_tab, "SHOWN", 1)
    tab = open_page(qtbot, ctrl)
    assert len(tab._more_checks) == 1 and tab.btn_more.isVisible()
    tab.cb_all.click()
    assert len(tab._more_checks) == 3 and all(c.isChecked() for c in tab._more_checks.values())
    assert not tab.btn_more.isVisible()
    tab.cb_all.click()
    assert not any(c.isChecked() for c in tab._more_checks.values())


def test_weekly_cleaning_never_deletes_suggestions(qtbot, ctrl, pc, more):
    ctrl.cfg.cleanup_auto = ["dumps"]
    ctrl.tray = FakeTray()
    with qtbot.waitSignal(ctrl.service.cleanupDone, timeout=15000):
        assert ctrl.maybe_cleanup()
    assert all(map(os.path.exists, more)) and not ctrl.service.start_clean([], auto=True, paths=more) is None
    idle(qtbot, ctrl)
    assert all(map(os.path.exists, more))
    assert [k for k, _t in ctrl.tray.shown] == ["cleanup"]


def test_page_falls_back_when_the_scanner_fails(qtbot, ctrl, more, monkeypatch):
    from vaultmove.core import reclaim

    def broken(*a, **k):
        raise OSError("blocked")
    monkeypatch.setattr(reclaim, "suggest", broken)
    tab = open_page(qtbot, ctrl)
    assert tab.selected() and not tab.more_card.isVisible()


def test_app_starts_are_counted_only_while_switched_on(qtbot, ctrl, more):
    p = os.path.join(ctrl.cfg_dir, "usage.json")
    ctrl.cfg.cleanup_last_scan_at = time.time()
    ctrl.tick()
    idle(qtbot, ctrl)
    assert not os.path.exists(p)
    tab = open_page(qtbot, ctrl)
    tab.sw_usage.click()
    assert os.path.exists(p) and ctrl.usage.uses() and cfgmod.load(ctrl.cfg_dir).usage_tracking
    tab.sw_usage.click()
    assert not os.path.exists(p) and not cfgmod.load(ctrl.cfg_dir).usage_tracking


def test_suggestions_fit_the_smallest_window_in_french(qtbot, qapp, ctrl, more):
    from vaultmove.app import theme
    from vaultmove.app.i18n import I18N_DIR, TsTranslator
    t = TsTranslator(os.path.join(I18N_DIR, "vaultmove_fr.ts"))
    qapp.installTranslator(t)
    theme.apply(qapp, True)
    try:
        tab = open_page(qtbot, ctrl)
        ctrl.window.resize(ctrl.window.minimumWidth(), 1000)
        tab.verticalScrollBar().setValue(420)
        qtbot.wait(300)
        shot(ctrl.window, "23_cleanup_more_french")
        assert tab.widget().minimumSizeHint().width() <= tab.viewport().width()
    finally:
        theme.apply(qapp, False)
        qapp.removeTranslator(t)


def test_your_call_can_be_ticked_and_own_files_go_to_the_recycle_bin(qtbot, ctrl, pc, more, monkeypatch):
    from vaultmove.app import cleanup_tab
    tab = open_page(qtbot, ctrl)
    copy, protected = list(tab._check_checks)
    assert not tab._check_checks[protected].isEnabled(), "in a backed-up or synced folder"
    assert not tab.btn_delete_check.isEnabled() and not tab._check_checks[copy].isChecked()
    tab._check_checks[copy].setChecked(True)
    assert "500 MB" in tab.btn_delete_check.text() and not tab.btn_delete.isEnabled()
    asked, toasts = [], []
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question",
                        lambda *a, **k: asked.append(a[2]) or cleanup_tab.QMessageBox.Yes)
    monkeypatch.setattr(tab, "_toast", toasts.append)
    with qtbot.waitSignal(ctrl.service.cleanupDone, timeout=15000):
        tab.btn_delete_check.click()
    idle(qtbot, ctrl)
    assert "Recycle Bin" in asked[0] and "permanently" not in asked[0]
    assert pc.bin == [copy] and list(tab._check_checks) == [protected] and all(map(os.path.exists, more))
    assert "Recycle Bin" in toasts[-1]


def test_buttons_show_that_they_run_and_how_far(qtbot, ctrl, pc, more, monkeypatch):
    from vaultmove.app import cleanup_tab
    from vaultmove.core import reclaim
    tab = open_page(qtbot, ctrl)
    ctrl.window.resize(900, 1250)
    for c in tab._more_checks.values():
        c.setChecked(True)
    go, half = threading.Event(), threading.Event()

    def slow(paths, log, *, picked, cancel, avoid, progress):
        got = cleanup.ItemClean("more")
        progress.begin(paths[0])
        progress.end(True)
        progress.begin(paths[1])
        progress.looked(1)
        progress._send()
        half.set()
        go.wait(20)
        got.skipped = {paths[1]: reclaim.KEPT_IN_USE}
        return got
    monkeypatch.setattr(reclaim, "clean", slow)
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question", lambda *a, **k: cleanup_tab.QMessageBox.Yes)
    tab.btn_delete.click()
    try:
        assert tab.btn_delete.loading and not tab.btn_delete.isEnabled()
        half.wait(10)
        qtbot.waitUntil(lambda: "37%" in tab.btn_delete.text(), timeout=5000)
        ctrl._clean_started -= 100
        ctrl.update_status()
        assert "2 of 3" in tab._footers["delete"][0].text() and "min left" in tab._footers["delete"][0].text()
        assert "37%" in tab.lb_title.text() and tab.progress.maximum() == 1000 and tab.progress.value() == 370
        assert [tab._sizes[p].text() for p in more] == ["Deleted", "Deleting…", "1.0 GB"]
        assert not tab.btn_clean.loading and not tab.btn_clean.isEnabled() and not tab.btn_scan.isVisible()
        qtbot.wait(200)
        shot(ctrl.window, "24_cleanup_deleting")
        tab._footers["delete"][1].click()
        assert "Stopping" in tab.btn_delete.text() and not tab._footers["delete"][1].isEnabled()
    finally:
        go.set()
    idle(qtbot, ctrl)
    assert not tab.btn_delete.loading and tab.btn_delete.icon().isNull()
    assert "Kept" in tab._describe(ctrl.cleanup_scan.more[1])


def test_scan_button_shows_that_it_runs(qtbot, ctrl, monkeypatch):
    go = threading.Event()
    real = cleanup.scan
    monkeypatch.setattr(cleanup, "scan", lambda **k: (go.wait(20), real(**k))[1])
    ctrl.show_window()
    ctrl.window.set_tab(2)
    tab = ctrl.window.cleanup_tab
    try:
        assert tab.btn_scan.isVisible() and tab.btn_scan.loading and tab.btn_scan.text() == "Scanning…"
    finally:
        go.set()
    idle(qtbot, ctrl)
    assert not tab.btn_scan.loading and tab.btn_scan.isEnabled() and tab.btn_scan.text() == "Scan Now"


def test_uninstall_asks_first_and_opens_the_apps_own_uninstaller(qtbot, ctrl, more, tmp_path, monkeypatch):
    from vaultmove.app import cleanup_tab
    exe = tmp_path / "uninst.exe"
    exe.write_bytes(b"")
    tab = open_page(qtbot, ctrl)
    app = next(s for s in ctrl.cleanup_scan.more if s.kind == "app")
    app.uninstall = f'"{exe}" /remove'
    tab._rebuild()
    started = []
    monkeypatch.setattr(cleanup_tab.os, "startfile", lambda *a: started.append(a), raising=False)
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question", lambda *a, **k: cleanup_tab.QMessageBox.No)
    tab._open(app)
    assert not started
    monkeypatch.setattr(cleanup_tab.QMessageBox, "question", lambda *a, **k: cleanup_tab.QMessageBox.Yes)
    tab._open(app)
    assert started == [(str(exe), "open", "/remove", str(tmp_path))]
