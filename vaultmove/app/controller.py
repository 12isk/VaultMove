"""The single owner of settings, tray, scheduler, drive watcher and engine service.

The main window is created lazily (first time it is opened) to keep idle
memory low; closing it only hides it.
"""

from __future__ import annotations

import logging
import os
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from ..core import cleanup, config as cfgmod, update, usage, vault, winapi
from ..core.config import Config
from ..core.errors import ConfigError
from . import startup
from .i18n import tr
from .service import BackupService
from .tray import Tray
from .widgets import human_ago, human_size

log = logging.getLogger("vaultmove")

TICK_MS = 60_000


class AppController(QObject):
    stateChanged = Signal()
    progressChanged = Signal(dict)
    updateAvailable = Signal(object)   # core.update.Release, from the opt-in daily check

    def __init__(self, app: QApplication, cfg_dir: str, *, portable: bool = False, theme_mgr=None,
                 enable_tray: bool = True, enable_watch: bool = True, enable_timer: bool = True):
        super().__init__()
        self.app = app
        self.cfg_dir = cfg_dir
        self.cache_dir = os.path.join(cfg_dir, "cache")
        self.portable = portable
        self.theme_mgr = theme_mgr
        self.cfg_error = ""
        try:
            self.cfg = cfgmod.load(cfg_dir)
        except ConfigError as e:
            # Never overwrite a settings file we could not read.
            self.cfg = Config()
            self.cfg_error = str(e)
        if self.cfg.first_use_at is None:
            self.cfg.first_use_at = time.time()
            self.save()
        if self.cfg.start_with_windows and cfgmod.is_frozen():
            # Keep the Run entry pointing at this exe (a portable update changes its name).
            try:
                startup.set_enabled(True, portable)
            except OSError:
                pass
        self.window = None
        self.vault_root: str | None = None
        self.last_result: dict | None = None
        self.progress_info: dict = {}
        self.clean_progress: dict = {}
        self._clean_started = 0.0
        self._quitting = False
        self._plug_pending = False
        self.usage = usage.Tracker(os.path.join(cfg_dir, "usage.json"))
        self.cleanup_scan = None       # last core.cleanup.ScanResult
        self.update_available = None   # newer Release found by the automatic check

        self.service = BackupService(self)
        self.service.progress.connect(self._on_progress)
        self.service.busyChanged.connect(self._on_busy_cleanup)
        self.service.cleanupProgress.connect(self._on_clean_progress)
        self.service.finished.connect(self._on_finished)
        self.service.cleanupScanned.connect(self._on_cleanup_scanned)
        self.service.cleanupDone.connect(self._on_cleanup_done)
        self.service.busyChanged.connect(lambda _b: self.update_status())

        self.tray = None
        if enable_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = Tray(self)
            self.tray.show()

        self.watch = None
        if enable_watch:
            from .devicewatch import DeviceWatcher
            self.watch = DeviceWatcher()
            self.watch.volumesChanged.connect(self._on_volumes)
            self.watch.resumed.connect(lambda: QTimer.singleShot(20_000, self.tick))
            self.watch.powerChanged.connect(self._check_power_midrun)

        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)
        if enable_timer:
            self.timer.start()
            QTimer.singleShot(4000, self.tick)
        self.refresh_vault()

    # ------------------------------------------------------------------ settings

    def save(self):
        if self.cfg_error:
            return
        try:
            cfgmod.save(self.cfg, self.cfg_dir)
        except OSError as e:
            log.error("cannot save settings: %s", e)

    def set_start_with_windows(self, on: bool):
        self.cfg.start_with_windows = on
        try:
            startup.set_enabled(on, self.portable)
        except OSError as e:
            log.error("start with Windows: %s", e)
        self.save()

    # ------------------------------------------------------------------ status

    def refresh_vault(self) -> str | None:
        root = vault.locate_vault(self.cfg.vault) if self.cfg.vault.uuid else None
        if root:
            self.cfg.last_vault_seen_at = time.time()
        self.vault_root = root
        self.update_status()
        return root

    def status(self) -> tuple[str, str, str]:
        """(state, title, subtitle) for the tray and the status card."""
        c = self.cfg
        if self.service.job == "scan":
            return "running", tr("Looking for files to clean…"), tr("Nothing is removed during a scan.")
        if self.service.job == "clean":
            title = tr("Deleting… %1") if self.service.source in ("delete", "check") else tr("Cleaning… %1")
            return "running", title.replace("%1", self.clean_percent()), self.clean_details()
        if self.service.busy:
            p = self.progress_info
            phase = p.get("phase", "")
            if phase == "offload":
                title = tr("Freeing up space…")
            elif phase == "preview":
                title = tr("Preparing preview…")
            else:
                title = tr("Backing up…")
            sub = tr("%1 files checked, %2 copied").replace("%1", f"{p.get('done', 0):,}").replace(
                "%2", human_size(p.get("bytes", 0)))
            return "running", title, sub
        if not c.wizard_done or not c.vault.uuid:
            return "missing", tr("Set up VaultMove"), tr("Choose a backup drive to get started.")
        last = (tr("Last backup: %1").replace("%1", human_ago(c.last_run_at))) if c.last_run_at else \
            tr("Not backed up yet")
        if c.paused:
            return "paused", tr("Backups paused"), last
        if not self.vault_root:
            return "missing", tr("Backup drive not connected"), \
                tr("Connect “%1” to back up.").replace("%1", c.vault.label or c.vault.path) + "  " + last
        if c.last_run_status == "error":
            return "error", tr("Last backup needs attention"), c.last_run_error or ""
        if not c.last_run_at:
            return "idle", tr("Ready to back up"), tr("Your first backup will start soon.")
        nxt = max(0, (c.last_run_at + c.schedule_minutes * 60) - time.time())
        sub = tr("Next backup in %1 min").replace("%1", str(int(nxt // 60) + 1)) if nxt else tr("Next backup soon")
        return "idle", tr("Backed up %1").replace("%1", human_ago(c.last_run_at)), sub

    def clean_percent(self) -> str:
        return f"{int(100 * self.clean_progress.get('fraction', 0))}%"

    def clean_details(self) -> str:
        """Which one of how many, and about how long it still takes."""
        if self.service.cancel_reason:
            return tr("Stopping after the current folder")
        p = self.clean_progress
        if not p:
            return ""
        parts = [tr("%1 of %2").replace("%1", str(p["number"])).replace("%2", str(p["count"]))]
        spent, f = time.monotonic() - self._clean_started, p["fraction"]
        if spent >= 3 and .03 < f < 1:
            left = spent * (1 - f) / f
            parts.append(tr("less than a minute left") if left < 60 else
                         tr("about %1 min left").replace("%1", str(round(left / 60))))
        return " · ".join(parts)

    def _on_clean_progress(self, d: dict):
        old, self.clean_progress = self.clean_progress, d
        if self.service.job != "clean":
            return
        if not old or d["results"] != old["results"] or int(100 * d["fraction"]) != int(100 * old["fraction"]):
            self.update_status()

    def _on_busy_cleanup(self, busy: bool):
        if busy:
            self.clean_progress, self._clean_started = {}, time.monotonic()

    def update_status(self):
        state, title, sub = self.status()
        if self.tray is not None:
            prog = None
            if state == "running" and self.service.job == "backup":
                exp = max(1, self.cfg.last_scanned)
                prog = min(0.97, self.progress_info.get("done", 0) / exp)
            self.tray.set_state(state, title + ("\n" + sub if sub else ""), prog)
        self.stateChanged.emit()

    # ------------------------------------------------------------------ scheduling

    def power_ok(self) -> bool:
        if not self.cfg.pause_on_battery:
            return True
        on_ac, pct = winapi.power_status()
        return not (on_ac is False and pct is not None and pct < self.cfg.battery_min_percent)

    def _check_power_midrun(self):
        if self.service.busy and not self.power_ok():
            self.service.cancel("battery")

    def tick(self):
        if self.cfg.usage_tracking:
            self.usage.look()
        self.maybe_check_updates()
        root = self.refresh_vault()
        self._check_power_midrun()
        c = self.cfg
        if not c.wizard_done or c.paused or self.service.busy:
            return
        now = time.time()
        if not root:
            seen = c.last_vault_seen_at or c.last_run_at
            if seen and c.notify_missing_days and now - seen > c.notify_missing_days * 86400 and self.tray:
                if not c.last_missing_notice_at or now - c.last_missing_notice_at > 86400:
                    days = int((now - seen) // 86400)
                    self.tray.notify("missing", tr("Backup drive not connected"),
                                     tr("Your files haven't been backed up for %1 days. Connect your backup "
                                        "drive.").replace("%1", str(days)), "warning")
                    c.last_missing_notice_at = now
                    self.save()
            self.maybe_cleanup(now)   # needs no backup drive
            return
        due = c.last_run_at is None or now - c.last_run_at >= c.schedule_minutes * 60 or now < c.last_run_at
        if (due or self._plug_pending) and self.power_ok():
            self._plug_pending = False
            self.service.start_backup(manual=False)
        else:
            self.maybe_cleanup(now)

    def _on_volumes(self):
        was = self.vault_root
        root = self.refresh_vault()
        if root and not was and self.cfg.run_on_plug and self.cfg.wizard_done and not self.cfg.paused:
            log.info("backup drive connected at %s", root)
            self._plug_pending = True
            if not self.service.busy and self.power_ok():
                self._plug_pending = False
                self.service.start_backup(manual=False)

    # ------------------------------------------------------------------ cleanup

    def set_usage_tracking(self, on: bool):
        """Off also deletes what was counted."""
        self.cfg.usage_tracking = on
        self.save()
        if on:
            self.usage.look()
        else:
            self.usage.forget()

    def maybe_cleanup(self, now: float | None = None) -> bool:
        """Weekly scan. It only reads; afterwards the items switched to Auto are cleaned."""
        if self.service.busy or not self.power_ok() or not cleanup.scan_due(self.cfg, now):
            return False
        return self.service.start_cleanup_scan(weekly=True)

    def _on_cleanup_scanned(self, res, weekly: bool):
        if res is not None or (weekly and self.service.cancel_reason in ("", "user")):
            # Also recorded after a failed or stopped scan, so it doesn't start again a minute later.
            self.cfg.cleanup_last_scan_at = time.time()
            self.save()
        if res is not None:
            self.cleanup_scan = res
        if self._after_cleanup_job() or res is None or not weekly:
            return
        auto = [i.id for i in res.items if i.id in self.cfg.cleanup_auto and i.bytes]
        left = res.bytes - sum(i.bytes for i in res.items if i.id in auto)
        if left >= cleanup.NOTIFY_BYTES and self.tray is not None:
            self.tray.notify("cleanup", tr("%1 can be cleaned").replace("%1", human_size(left)),
                             tr("Click to see what it is. Nothing is removed until you choose."))
        if auto:
            self.service.start_clean(auto, auto=True)

    def _on_cleanup_done(self, res, auto: bool):
        if res is not None:
            log.info("Cleanup%s freed %s: %s", " (automatic)" if auto else "", human_size(res.freed),
                     ", ".join(f"{i.id} {i.removed} removed, {i.kept} kept" for i in res.items))
            if self.cleanup_scan is not None:
                done = {i.id for i in res.items if i.removed}
                for i in self.cleanup_scan.items:
                    if i.id in done:
                        i.bytes = 0
                self.cleanup_scan.more = [s for s in self.cleanup_scan.more
                                          if s.kind == "app" or os.path.lexists(s.path)]
        self._after_cleanup_job()

    def _after_cleanup_job(self) -> bool:
        """Finish a quit, or a backup that had to wait. True if quitting."""
        if self._quitting:
            self.app.quit()
            return True
        if self._plug_pending:
            QTimer.singleShot(1000, self.tick)
        return False

    # ------------------------------------------------------------------ updates

    def maybe_check_updates(self, now: float | None = None, fetch=None) -> bool:
        """Opt-in automatic check: one GET to api.github.com at most once a day. Never downloads."""
        if not update.auto_check_due(self.cfg, now):
            return False
        # Recorded before the request, so a failing network is not retried every minute.
        self.cfg.last_update_check_at = time.time() if now is None else now
        self.save()
        from .workers import run_async
        fn = update.check_latest if fetch is None else (lambda: update.check_latest(fetch=fetch))
        run_async(fn, self._auto_update_checked,
                  lambda m: log.info("automatic update check failed: %s", m.splitlines()[0]))
        return True

    def _auto_update_checked(self, rel):
        if not update.is_newer(rel.version):
            self.update_available = None
            return
        self.update_available = rel
        log.info("VaultMove %s is available", rel.version)
        self.updateAvailable.emit(rel)
        if self.tray is not None and self.cfg.update_notified_version != rel.version:
            self.tray.notify("update", tr("VaultMove %1 is available").replace("%1", rel.version),
                             tr("Click here or open VaultMove, then click Update. Nothing is downloaded "
                                "until you do."))
        if self.cfg.update_notified_version != rel.version:
            self.cfg.update_notified_version = rel.version
            self.save()

    def show_update_dialog(self):
        """The existing Check for Updates dialog (it checks again, then waits for Download and Install)."""
        self.show_window()
        from .updates import UpdateDialog
        UpdateDialog(self, self.window).exec()

    # ------------------------------------------------------------------ actions

    def backup_now(self) -> bool:
        if not self.cfg.wizard_done:
            self.show_window()
            return False
        if not self.refresh_vault():
            if self.tray:
                self.tray.notify("nodrive", tr("Backup drive not connected"),
                                 tr("Connect your backup drive, then try again."), "warning")
            return False
        return self.service.start_backup(manual=True)

    def toggle_pause(self):
        self.cfg.paused = not self.cfg.paused
        if self.cfg.paused and self.service.busy:
            self.service.cancel("paused")
        self.save()
        self.update_status()

    def _on_progress(self, d: dict):
        self.progress_info = d
        self.progressChanged.emit(d)
        if self.tray is not None:
            exp = max(1, self.cfg.last_scanned)
            frac = min(0.97, d.get("done", 0) / exp)
            state, title, sub = self.status()
            self.tray.set_state("running", title + "\n" + sub, frac)

    def _on_finished(self, d: dict):
        self.last_result = d
        self.progress_info = {}
        c = self.cfg
        st = d.get("stats") or {}
        status = d.get("status")
        if status in ("ok", "partial", "error", "refused"):
            c.last_run_at = d.get("finished_at") or time.time()
            c.last_run_status = "error" if status in ("error", "refused") else status
            c.last_run_error = d.get("error", "")
            if st.get("scanned"):
                c.last_scanned = st["scanned"]
            self.save()
        self.refresh_vault()
        window_up = self.window is not None and self.window.isVisible()
        if window_up and status in ("ok", "partial") and d.get("manual"):
            # Window open: a quiet in-window toast instead of a system notification.
            msg = tr("Backup complete: %1 files copied (%2).").replace("%1", str(st.get("copied", 0))).replace(
                "%2", human_size(st.get("copied_bytes", 0)))
            if st.get("offloaded"):
                msg += " " + tr("%1 freed on this PC.").replace("%1", human_size(st.get("offloaded_bytes", 0)))
            self.window.notify(msg)
        if self.tray is not None:
            if status in ("ok", "partial"):
                if d.get("manual") and not window_up:
                    msg = tr("%1 files copied (%2).").replace("%1", str(st.get("copied", 0))).replace(
                        "%2", human_size(st.get("copied_bytes", 0)))
                    if st.get("offloaded"):
                        msg += " " + tr("%1 freed on this PC.").replace("%1", human_size(st.get("offloaded_bytes", 0)))
                    self.tray.notify("done", tr("Backup complete"), msg)
                elif st.get("offloaded"):
                    self.tray.notify("freed", tr("Space freed"),
                                     tr("%1 freed on this PC. Copies are safe on your backup drive.").replace(
                                         "%1", human_size(st.get("offloaded_bytes", 0))), min_interval=3600)
                if st.get("locked", 0) > st.get("locked_copied", 0) and not d.get("manual"):
                    self.tray.notify("locked", tr("Some files were in use"),
                                     tr("%1 open files were skipped. Click Back Up Now to copy them using a "
                                        "snapshot.").replace("%1", str(st["locked"] - st.get("locked_copied", 0))),
                                     min_interval=86400)
            elif status in ("error", "refused"):
                self.tray.notify("error", tr("Backup needs attention"), d.get("error", ""), "error",
                                 min_interval=3600)
        if self._quitting:
            self.app.quit()
            return
        if self._plug_pending:
            QTimer.singleShot(1000, self.tick)

    # ------------------------------------------------------------------ windows

    def show_window(self, tab: int | None = None):
        if not self.cfg.wizard_done:
            self.show_wizard()
            return
        if self.window is None:
            from .mainwindow import MainWindow
            self.window = MainWindow(self)
        if tab is not None:
            self.window.set_tab(tab)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def show_wizard(self):
        from .wizard import SetupWizard
        if getattr(self, "_wizard", None) is not None and self._wizard.isVisible():
            self._wizard.raise_()
            self._wizard.activateWindow()
            return
        self._wizard = SetupWizard(self)
        self._wizard.finishedSetup.connect(self._after_wizard)
        self._wizard.show()
        self._wizard.raise_()
        self._wizard.activateWindow()

    def _after_wizard(self):
        self._wizard = None
        self.refresh_vault()
        self.show_window()
        self.backup_now()

    def quit(self):
        if self.service.job in ("scan", "clean"):   # safe to stop at any point
            self._quitting = True
            self.service.cancel("quit")
            QTimer.singleShot(15_000, self.app.quit)
            return
        if self.service.busy:
            r = QMessageBox.question(None, "VaultMove",
                                     tr("A backup is running. Stop it and quit? Nothing will be lost; it "
                                        "continues next time."))
            if r != QMessageBox.Yes:
                return
            self._quitting = True
            self.service.cancel("quit")
            QTimer.singleShot(15_000, self.app.quit)
            return
        self.app.quit()

    def shutdown(self):
        if self.tray is not None:
            self.tray.hide()
