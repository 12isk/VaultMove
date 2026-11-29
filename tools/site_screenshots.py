"""Render the website screenshots (website/assets/shots/*.png) at 2x from a demo setup.

    set QT_QPA_PLATFORM=offscreen
    python tools/site_screenshots.py [out_dir]

The UI is the real one. Only presentation details of the demo are staged so no real
machine data ends up on the website: the temp folder paths are shown as
C:\\Users\\Alex\\..., and drive sizes are fixed demo numbers.
"""

from __future__ import annotations

import os
import shutil as _shutil
import sys
import tempfile
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
os.environ["QT_SCALE_FACTOR"] = "2"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication, QListWidget  # noqa: E402

from tests.helpers import Env  # noqa: E402

FILES = [
    ("Projects/Budget 2026.xlsx", 180_000, 2), ("Projects/Quarterly report.docx", 240_000, 12),
    ("Projects/Client brief.pdf", 520_000, 41), ("Projects/Logo final.png", 310_000, 64),
    ("Photos/Lisbon/IMG_2041.jpg", 900_000, 95), ("Photos/Lisbon/IMG_2042.jpg", 870_000, 95),
    ("Photos/Birthday/IMG_1188.jpg", 760_000, 180), ("Notes/ideas.txt", 4_000, 1),
    ("Notes/Recipes.md", 9_000, 33), ("Taxes/2025 return.pdf", 410_000, 220),
]


def main(out: str):
    os.makedirs(out, exist_ok=True)
    base = tempfile.mkdtemp(prefix="vm-shots-", dir=os.path.join(ROOT, ".pytest-tmp")
                            if os.path.isdir(os.path.join(ROOT, ".pytest-tmp")) else None)
    app = QApplication.instance() or QApplication(sys.argv)
    from vaultmove.app import backup_tab, theme
    from vaultmove.app.controller import AppController
    from vaultmove.core import update

    GB = 1024 ** 3
    TB = 1000 ** 4
    sizes = {"pc": (512 * 10 ** 9, 227 * 10 ** 9), "vault": (2 * TB, 1.31 * TB)}

    env = Env(base)

    def fake_usage(p):
        total, free = sizes["vault"] if os.path.normcase(p).startswith(os.path.normcase(env.vault)) or \
            os.path.normcase(p).startswith(os.path.normcase(os.path.dirname(env.vault))) else sizes["pc"]
        return SimpleNamespace(total=total, free=free, used=total - free)
    backup_tab.shutil = SimpleNamespace(disk_usage=fake_usage)
    backup_tab.BackupTab.pc_drives = lambda self, c: [(env.src[:3], "Local Disk (C:)")]

    pics = os.path.join(base, "pc", "Pictures")
    os.makedirs(pics)
    from vaultmove.core.config import SourceCfg, make_source_id
    env.cfg.sources.append(SourceCfg(path=pics, id=make_source_id(pics)))
    for rel, size, age in FILES:
        env.write(rel, os.urandom(size), age_days=age)
    with open(os.path.join(pics, "Wallpaper.jpg"), "wb") as f:
        f.write(os.urandom(400_000))
    env.cfg.wizard_done = True
    env.cfg.vault.allow_same_drive = True
    env.cfg.vault.label = "Backup"
    env.arm_offload(days=30, recycle="auto")
    env.save_cfg()

    shown = {env.src: r"C:\Users\Alex\Documents", pics: r"C:\Users\Alex\Pictures"}

    def stage(w):
        for lw in w.findChildren(QListWidget):
            for i in range(lw.count()):
                it = lw.item(i)
                for real, fake in shown.items():
                    it.setText(it.text().replace(real, fake))
        if hasattr(w, "backup_tab"):
            w.backup_tab.lb_drive.setText("Backup (E:)")

    def shot(w, name):
        for _ in range(5):
            app.processEvents()
            time.sleep(0.02)
        stage(w)
        app.processEvents()
        w.grab().save(os.path.join(out, name + ".png"))
        print("wrote", name)

    theme.apply(app, False)
    c = AppController(app, env.cfg_dir, enable_tray=False, enable_watch=False, enable_timer=False)

    def backup():
        done = []
        c.service.finished.connect(lambda d: done.append(d))
        assert c.backup_now()
        t0 = time.time()
        while not done and time.time() - t0 < 60:
            app.processEvents()
            time.sleep(0.02)
        c.service.finished.disconnect()

    backup()
    time.sleep(1.1)
    env.write("Notes/ideas.txt", b"ideas, second version")
    env.write("Projects/Budget 2026.xlsx", os.urandom(181_000))
    backup()

    c.show_window()
    w = c.window
    w.resize(1060, 720)
    shot(w, "backup-light")
    w.set_tab(1)
    t0 = time.time()
    rt = w.restore_tab
    while rt.model.rowCount() < 3 and time.time() - t0 < 10:
        app.processEvents()
    rows = [rt.model.row(i)["name"] for i in range(rt.model.rowCount())]
    rt._open(rt.model.index(rows.index("Projects"), 0))
    t0 = time.time()
    while (rt.model.rowCount() < 4 or rt.model.row(0)["kind"] == "dir") and time.time() - t0 < 10:
        app.processEvents()
    from PySide6.QtCore import QItemSelectionModel
    rt.view.selectionModel().select(rt.model.index(0, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
    shot(w, "restore-light")

    theme.apply(app, True)
    w._theme_changed(True)
    shot(w, "restore-dark")
    w.set_tab(0)
    shot(w, "backup-dark")
    theme.apply(app, False)
    w._theme_changed(False)

    rel = update.Release("1.3.0", "v1.3.0", "", "", {})
    w.banner.show_release(rel)
    shot(w, "update-banner")
    theme.apply(app, True)
    w._theme_changed(True)
    shot(w, "update-banner-dark")
    theme.apply(app, False)
    w._theme_changed(False)
    w.banner.hide()

    from vaultmove.app import icon
    icon.render(512).save(os.path.join(out, "..", "icon-512.png"))
    icon.render(64).save(os.path.join(out, "..", "favicon-64.png"))
    w.hide()
    _shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "website", "assets", "shots"))
