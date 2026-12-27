"""The "Cleanup" page: what can be cleaned, Clean, automatic items, and suggestions for the rest of the PC."""

from __future__ import annotations

import os
import subprocess

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from ..core import reclaim
from .backup_tab import header
from .i18n import N_, tr
from .widgets import (Card, EmptyState, LoadingButton, PageScroll, Switch, fmt_datetime, hbox, human_size, label)

# id -> (name, what it is, ticked at first)
ITEMS = {
    "uv": (N_("uv cache"), N_("Python packages, downloaded again when needed"), True),
    "npm": (N_("npm cache"), N_("Node packages, downloaded again when needed"), True),
    "pip": (N_("pip cache"), N_("Python packages, downloaded again when needed"), True),
    "notion": (N_("Old Notion installers"), N_("The newest one is kept"), True),
    "dumps": (N_("Crash reports"), N_("Made when an app crashed, over 7 days old"), True),
    "temp": (N_("Temporary files"), N_("Left behind by apps, over 7 days old"), False),
}

KINDS = {
    "cache": N_("App cache"), "build": N_("Project packages and build files"),
    "leftover": N_("Installer leftovers"), "download": N_("AI model, can be downloaded again"),
    "old version": N_("Settings of an older version"), "installer": N_("Downloaded installer or archive"),
    "duplicate": N_("Looks like a copy of %1"),
    "personal": N_("Your own files, not opened in a long time"),
}
NOTES = {
    reclaim.NOTE_OPEN_APP: N_("Used in the last 2 days: close the app first"),
    reclaim.NOTE_NO_LIST: N_("No list of packages to reinstall from"),
    reclaim.NOTE_PNPM: N_("May free less: pnpm shares files between projects"),
    reclaim.NOTE_COMPARE: N_("Compare them before deleting"),
    reclaim.NOTE_PROTECTED: N_("In a folder you back up or sync"),
    reclaim.NOTE_ADMIN: N_("Needs administrator rights: delete it in File Explorer"),
    reclaim.NOTE_UNKNOWN: N_("Windows has no record of its last start"),
}
KEPT = {
    reclaim.KEPT_IN_USE: N_("Kept: in use or changed recently"),
    reclaim.KEPT_ADMIN: N_("Kept: needs administrator rights, delete it in File Explorer"),
    reclaim.KEPT_TOO_BIG: N_("Kept: doesn’t fit in the Recycle Bin"),
}
SHOWN = 8      # rows per list before "Show All"


def short_path(path: str) -> str:
    """Enough of a path to recognise it. The tooltip has all of it."""
    parts = path.split("\\")
    low = [p.lower() for p in parts]
    if "appdata" in low:   # the app comes first: ...\\User Data\\Default\\Cache could be any browser
        rest = parts[low.index("appdata") + 2:]
        rest = rest[1:] if rest[:1] == ["Packages"] else rest
        if rest:
            return "\\".join(rest) if len(rest) < 4 else "\\".join([*rest[:2], "…", rest[-1]])
    return path if len(parts) < 5 else "…\\" + "\\".join(parts[-3:])


def _card(s) -> str:
    """Which card a suggestion belongs to: "delete", "check" or "apps"."""
    return "apps" if s.kind == "app" else s.verdict


class CleanupTab(PageScroll):
    def __init__(self, ctrl, parent=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self._unticked = {i for i, (_n, _d, on) in ITEMS.items() if not on}
        self._checks: dict[str, QCheckBox] = {}
        self._switches: dict[str, Switch] = {}
        self._folder_buttons: list[QPushButton] = []
        self._ticked_paths: set[str] = set()
        self._more_checks: dict[str, QCheckBox] = {}     # "More you can delete"
        self._check_checks: dict[str, QCheckBox] = {}    # "Your call"
        self._sizes: dict[str, QLabel] = {}              # item id or path -> its size, or its state during a clean
        self._kept: dict[str, str] = {}                  # path -> KEPT_* from the last delete
        self._footers: dict[str, tuple] = {}             # service.source -> (details, stop, button)
        self._expanded: set[str] = set()
        v = self.column

        top = Card(margins=(24, 20, 24, 20))
        self.lb_title = label("", "Title")
        self.lb_title.setAccessibleName(tr("Cleanup status"))
        self.lb_sub = label("", "Subtle", wrap=True)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)
        self.progress.setAccessibleName(tr("Cleanup progress"))
        col = QVBoxLayout()
        col.setSpacing(4)
        for w in (self.lb_title, self.lb_sub):
            col.addWidget(w)
        self.progress_gap = QWidget()
        self.progress_gap.setFixedHeight(4)
        col.addWidget(self.progress_gap)
        col.addWidget(self.progress)
        self.btn_scan = LoadingButton(tr("Scan Now"))
        self.btn_stop = QPushButton(tr("Stop"))
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addLayout(col, 1)
        row.addWidget(self.btn_scan, 0, Qt.AlignTop)
        row.addWidget(self.btn_stop, 0, Qt.AlignTop)
        top.add(row)
        v.addWidget(top)

        self.items_card = Card()
        self.items_card.add(header("bin", tr("Safe to clean")))
        self.items_card.add(label(tr("Apps make these again when they need them. They are deleted permanently, "
                                     "not moved to the Recycle Bin. Auto cleans an item after each weekly scan."),
                                  "Subtle", wrap=True))
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(16)
        self.grid.setVerticalSpacing(12)
        self.grid.setColumnStretch(0, 1)
        self.items_card.add(self.grid)
        self.empty = EmptyState("check", tr("Nothing to clean"), tr("VaultMove looks again every week."))
        self.items_card.add(self.empty)
        self.btn_clean = LoadingButton(tr("Clean…"), primary=True)
        self.items_card.add(self._footer("items", None, self.btn_clean))
        v.addWidget(self.items_card)

        self.more_card, self.more_grid, self.btn_more = self._list_card(
            "delete", "wrench", tr("More you can delete"),
            tr("Best first, by size, how long ago it was used and how often. Apps make caches again. Projects need "
               "their packages installed again before you can run them. Your code stays."))
        self.cb_all = QCheckBox(tr("Select all"))
        self.cb_all.clicked.connect(self._tick_all)
        self.btn_delete = LoadingButton(tr("Delete…"), primary=True)
        self.btn_delete.clicked.connect(lambda: self.delete())
        self.more_card.add(self._footer("delete", self.cb_all, self.btn_delete))
        v.addWidget(self.more_card)

        self.check_card, self.check_grid, self.btn_check = self._list_card(
            "check", "search", tr("Your call"),
            tr("Big things you may not need any more. Your own files go to the Recycle Bin. Caches, project packages "
               "and AI models are deleted permanently."))
        self.btn_delete_check = LoadingButton(tr("Delete…"))
        self.btn_delete_check.clicked.connect(lambda: self.delete("check"))
        self.check_card.add(self._footer("check", None, self.btn_delete_check))
        v.addWidget(self.check_card)

        self.apps_card, self.apps_grid, self.btn_apps = self._list_card(
            "apps", "clock", tr("Apps you rarely use"),
            tr("Uninstall opens the app’s own uninstaller."))
        self.sw_usage = Switch(accessible_name=tr("Count app starts"))
        self.sw_usage.setChecked(ctrl.cfg.usage_tracking)
        self.sw_usage.toggled.connect(ctrl.set_usage_tracking)
        usage_text = QVBoxLayout()
        usage_text.setSpacing(2)
        usage_text.addWidget(label(tr("Count app starts")))
        usage_text.addWidget(label(tr("Makes this list more accurate over time. The counts stay on this PC and are "
                                      "deleted when you switch this off."), "Subtle", wrap=True))
        usage_row = QHBoxLayout()
        usage_row.setSpacing(16)
        usage_row.addLayout(usage_text, 1)
        usage_row.addWidget(self.sw_usage, 0, Qt.AlignVCenter)
        self.apps_card.add(usage_row)
        v.addWidget(self.apps_card)

        self.big_card = Card()
        self.big_card.add(header("folder", tr("Other big folders")))
        self.big_card.add(label(tr("App data VaultMove won’t remove. Some of it may be settings or work you need."),
                                "Subtle", wrap=True))
        self.big_grid = QGridLayout()
        self.big_grid.setHorizontalSpacing(16)
        self.big_grid.setVerticalSpacing(8)
        self.big_grid.setColumnStretch(0, 1)
        self.big_card.add(self.big_grid)
        v.addWidget(self.big_card)
        v.addStretch(1)

        self.btn_scan.clicked.connect(lambda: ctrl.service.start_cleanup_scan())
        self.btn_stop.clicked.connect(self._stop)
        self.btn_clean.clicked.connect(self.clean)
        ctrl.stateChanged.connect(self.refresh)
        # The controller handles these first (it was connected first), so its scan is already up to date.
        ctrl.service.cleanupScanned.connect(lambda _r, _w: (self._kept.clear(), self._rebuild()))
        ctrl.service.busyChanged.connect(lambda _b: self.refresh())
        ctrl.service.cleanupDone.connect(self._cleaned)
        self._rebuild()

    def _list_card(self, verdict: str, symbol: str, title: str, text: str):
        card, grid = Card(), QGridLayout()
        card.add(header(symbol, title))
        card.add(label(text, "Subtle", wrap=True))
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setContentsMargins(0, 4, 0, 4)
        card.add(grid)
        btn = QPushButton()
        btn.clicked.connect(lambda: (self._expanded.add(verdict), self._rebuild()))
        card.add(hbox(btn, None))
        return card, grid, btn

    def _footer(self, source: str, left, button: LoadingButton) -> QHBoxLayout:
        """The action of a card, with how far it is and Stop next to it while it runs."""
        details = label("", "Subtle")
        stop = QPushButton(tr("Stop"))
        stop.clicked.connect(self._stop)
        self._footers[source] = (details, stop, button)
        return hbox(*([left] if left else []), None, details, stop, button, spacing=12)

    def _stop(self):
        self.ctrl.service.cancel("user")
        self.refresh()

    def activated(self):
        """First visit since VaultMove started: scan (it only reads)."""
        if self.ctrl.cleanup_scan is None:
            self.ctrl.service.start_cleanup_scan()
        self.refresh()

    # ------------------------------------------------------------------ content

    @staticmethod
    def _clear(grid: QGridLayout):
        while grid.count():
            w = grid.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()

    def _rebuild(self):
        scan = self.ctrl.cleanup_scan
        self._clear(self.grid)
        self._clear(self.big_grid)
        self._clear(self.more_grid)
        self._clear(self.check_grid)
        self._clear(self.apps_grid)
        self._more_checks, self._check_checks, self._sizes = {}, {}, {}
        more = scan.more if scan else []
        self._ticked_paths &= {s.path for s in more if s.can_delete}
        self._fill("delete", more, self.more_grid, self.btn_more)
        self._fill("check", more, self.check_grid, self.btn_check)
        self._fill("apps", more, self.apps_grid, self.btn_apps)
        # One width for the row buttons, so the sizes line up from card to card.
        buttons = [g.itemAtPosition(r, 2).widget() for g in (self.more_grid, self.check_grid, self.apps_grid)
                   for r in range(g.rowCount()) if g.itemAtPosition(r, 2)]
        width = max((b.sizeHint().width() for b in buttons), default=0)
        for b in buttons:
            b.setMinimumWidth(width)
        self._checks, self._switches, self._folder_buttons = {}, {}, []
        rows = [i for i in (scan.items if scan else []) if i.bytes or i.id in self.ctrl.cfg.cleanup_auto]
        if rows:
            self.grid.addWidget(label(tr("Auto"), "Caption"), 0, 2, Qt.AlignHCenter)
        for r, it in enumerate(sorted(rows, key=lambda i: -i.bytes), start=1):
            name, note, _on = ITEMS[it.id]
            cb = QCheckBox(tr(name))
            cb.setChecked(bool(it.bytes) and it.id not in self._unticked)
            cb.setEnabled(bool(it.bytes))
            cb.toggled.connect(lambda on, i=it.id: self._ticked(i, on))
            text = tr(note)
            if it.kept:
                text += " · " + tr("%1 recent or in use, kept").replace("%1", str(it.kept))
            lb = label(text, "Subtle", wrap=True)
            lb.setContentsMargins(26, 0, 0, 0)
            cell = QWidget()
            cell.setObjectName("Transparent")
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(2)
            cv.addWidget(cb)
            cv.addWidget(lb)
            sw = Switch(accessible_name=tr("Clean %1 automatically").replace("%1", tr(name)))
            sw.setChecked(it.id in self.ctrl.cfg.cleanup_auto)
            sw.toggled.connect(lambda on, i=it.id: self._auto_toggled(i, on))
            self.grid.addWidget(cell, r, 0)
            self._sizes[it.id] = label(human_size(it.bytes))
            self.grid.addWidget(self._sizes[it.id], r, 1, Qt.AlignRight | Qt.AlignVCenter)
            self.grid.addWidget(sw, r, 2, Qt.AlignHCenter | Qt.AlignVCenter)
            self._checks[it.id], self._switches[it.id] = cb, sw
        for r, b in enumerate(scan.big if scan else []):
            lb = label("\\".join(b.path.split("\\")[-3:]))
            lb.setToolTip(b.path)
            lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            btn = QPushButton(tr("Open Folder"))
            btn.setAccessibleName(tr("Open %1").replace("%1", b.path))
            btn.clicked.connect(lambda _c=False, p=b.path: QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
            self.big_grid.addWidget(lb, r, 0)
            self.big_grid.addWidget(label(human_size(b.bytes)), r, 1, Qt.AlignRight | Qt.AlignVCenter)
            self.big_grid.addWidget(btn, r, 2)
            self._folder_buttons.append(btn)
        self.refresh()

    def _fill(self, verdict: str, more: list, grid: QGridLayout, btn: QPushButton):
        rows = [s for s in more if _card(s) == verdict]
        shown = rows if verdict in self._expanded else rows[:SHOWN]
        btn.setVisible(len(shown) < len(rows))
        btn.setText(tr("Show All %1").replace("%1", str(len(rows))))
        for r, s in enumerate(shown):
            name = s.name if s.kind == "app" else short_path(s.path)
            cell = QWidget()
            cell.setObjectName("Transparent")
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(2)
            if verdict != "apps":
                top = QCheckBox(name.replace("&", "&&"))
                top.setChecked(s.path in self._ticked_paths)
                top.setEnabled(s.can_delete)
                top.toggled.connect(lambda on, p=s.path: self._more_ticked(p, on))
                (self._more_checks if verdict == "delete" else self._check_checks)[s.path] = top
            else:
                top = label(name)
            top.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            top.setToolTip(s.path)
            sub = label(self._describe(s), "Subtle", wrap=True)
            sub.setContentsMargins(26 if verdict != "apps" else 0, 0, 0, 0)
            cv.addWidget(top)
            cv.addWidget(sub)
            uninstall = s.kind == "app" and reclaim.uninstaller(s.uninstall)
            b = QPushButton(tr("Uninstall…") if uninstall else tr("Open Apps") if s.kind == "app" else tr("Open Folder"))
            b.setAccessibleName((tr("Uninstall %1") if uninstall else tr("Open %1")).replace("%1", name))
            b.clicked.connect(lambda _c=False, x=s: self._open(x))
            grid.addWidget(cell, r, 0)
            self._sizes[s.path] = label(human_size(s.bytes))
            grid.addWidget(self._sizes[s.path], r, 1, Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(b, r, 2, Qt.AlignVCenter)

    def _describe(self, s) -> str:
        if s.path in self._kept:
            return tr(KEPT[self._kept[s.path]])
        parts = [tr(KINDS[s.kind]).replace("%1", short_path(s.name))] if s.kind in KINDS else []
        if reclaim.NOTE_UNKNOWN not in s.notes:
            days = int(s.days)
            parts.append(tr("used today") if days < 1 else tr("used yesterday") if days == 1 else
                         tr("not used for a year or more") if s.kind == "personal" and days == 365 else
                         tr("last used %1 days ago").replace("%1", str(days)))
        if s.uses:
            parts.append(tr("used once") if s.uses == 1 else tr("used about %1 times").replace("%1", str(s.uses)))
        text = " · ".join(parts + [tr(NOTES[n]) for n in s.notes if n in NOTES])
        return text[:1].upper() + text[1:]

    def _open(self, s):
        command = reclaim.uninstaller(s.uninstall) if s.kind == "app" else None
        if command:
            # Some uninstallers start removing without asking, so ask here.
            r = QMessageBox.question(self, "VaultMove", tr("Uninstall %1?").replace("%1", s.name),
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
            try:
                os.startfile(command[0], "open", command[1], os.path.dirname(command[0]))
            except OSError:   # also when the user declines the Windows prompt
                return
            self._toast(tr("Scan again when the uninstaller has finished."))
        elif s.kind == "app":
            QDesktopServices.openUrl(QUrl("ms-settings:appsfeatures"))
        elif reclaim.NOTE_ADMIN in s.notes or self._kept.get(s.path) == reclaim.KEPT_ADMIN:
            subprocess.Popen(f'explorer.exe /select,"{s.path}"')   # selected, ready to delete there
        else:
            folder = s.path if os.path.isdir(s.path) else os.path.dirname(s.path)
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def refresh(self):
        svc, scan = self.ctrl.service, self.ctrl.cleanup_scan
        working = svc.job in ("scan", "clean")
        if working:
            _state, title, sub = self.ctrl.status()
        elif scan is None:
            title, sub = tr("Not scanned yet"), tr("A scan only looks. Nothing is removed until you choose.")
        else:
            title = tr("%1 can be cleaned").replace("%1", human_size(scan.bytes)) if scan.bytes else \
                tr("Nothing to clean")
            sub = tr("Last scan: %1").replace("%1", fmt_datetime(scan.finished_at))
        if svc.job == "backup":
            sub = tr("Available again when the backup finishes.")
        self.lb_title.setText(title)
        self.lb_sub.setText(sub)
        self.lb_sub.setVisible(bool(sub))
        self.progress.setVisible(working)
        self.progress_gap.setVisible(working)
        cleaning = svc.job == "clean"
        self.progress.setRange(0, 1000 if cleaning else 0)
        if cleaning:
            self.progress.setValue(int(1000 * self.ctrl.clean_progress.get("fraction", 0)))
        stopping = working and bool(svc.cancel_reason)
        self.btn_stop.setVisible(working)
        self.btn_stop.setEnabled(not stopping)
        self.btn_scan.setVisible(not cleaning)
        if svc.job == "scan":
            self.btn_scan.set_loading(tr("Scanning…"))
        else:
            self.btn_scan.set_ready(tr("Scan Now"), not svc.busy)
        for source, (details, stop, _b) in self._footers.items():
            on = cleaning and svc.source == source
            details.setVisible(on)
            stop.setVisible(on)
            stop.setEnabled(not stopping)
            details.setText(self.ctrl.clean_details() if on else "")
        if cleaning:
            self._refresh_rows()
        self.items_card.setVisible(scan is not None)
        self.empty.setVisible(not self._checks)
        self.big_card.setVisible(bool(self._folder_buttons))
        self.more_card.setVisible(bool(self._more_checks))
        self.check_card.setVisible(bool(self._check_checks))
        self.apps_card.setVisible(scan is not None and not self._folder_buttons)
        self._refresh_clean()

    def selected(self) -> list[str]:
        return [i for i, cb in self._checks.items() if cb.isChecked() and cb.isEnabled()]

    def _refresh_rows(self):
        """Show the state of each thing in its own row while a clean runs."""
        p = self.ctrl.clean_progress
        for key, ok in p.get("results", {}).items():
            if key in self._sizes:
                self._sizes[key].setText(tr("Deleted") if ok else tr("Kept"))
        current = p.get("current")
        if current in self._sizes and current not in p["results"]:
            self._sizes[current].setText(tr("Deleting…"))

    def _refresh_clean(self):
        ids = self.selected()
        scan = self.ctrl.cleanup_scan
        total = sum(i.bytes for i in scan.items if i.id in ids) if scan else 0
        self.btn_clean.setVisible(bool(self._checks))
        self._action("items", tr("Clean %1…") if ids else tr("Clean…"), total, bool(ids))
        for source in ("delete", "check"):
            total = sum(s.bytes for s in self._picked(source))
            self._action(source, tr("Delete %1…") if total else tr("Delete…"), total, bool(total))
        every = [s for s in scan.more if s.verdict == "delete"] if scan else []
        self.cb_all.setChecked(bool(every) and len(self._picked("delete")) == len(every))

    def _action(self, source: str, text: str, total: int, enabled: bool):
        svc, button = self.ctrl.service, self._footers[source][2]
        if svc.job == "clean" and svc.source == source:
            if svc.cancel_reason:
                button.set_loading(tr("Stopping…"))
            else:
                running = tr("Cleaning %1") if source == "items" else tr("Deleting %1")
                button.set_loading(running.replace("%1", self.ctrl.clean_percent()))
        else:
            button.set_ready(text.replace("%1", human_size(total)), enabled and not svc.busy)

    def _picked(self, source: str) -> list:
        scan = self.ctrl.cleanup_scan
        return [s for s in scan.more if s.path in self._ticked_paths and _card(s) == source] if scan else []

    # ------------------------------------------------------------------ actions

    def _ticked(self, id_: str, on: bool):
        (self._unticked.discard if on else self._unticked.add)(id_)
        self._refresh_clean()

    def _more_ticked(self, path: str, on: bool):
        (self._ticked_paths.add if on else self._ticked_paths.discard)(path)
        self._refresh_clean()

    def _tick_all(self, on: bool):
        """Also shows every row, so nothing is ticked out of sight."""
        self._expanded.add("delete")
        every = {s.path for s in self.ctrl.cleanup_scan.more if s.verdict == "delete"}
        self._ticked_paths = self._ticked_paths | every if on else self._ticked_paths - every
        self._rebuild()

    def delete(self, source: str = "delete"):
        rows = self._picked(source)
        if not rows or self.ctrl.service.busy:
            return
        gone, binned = [s for s in rows if not s.to_bin], [s for s in rows if s.to_bin]
        parts = [tr("Delete %1?").replace("%1", human_size(sum(s.bytes for s in rows)))]
        for title, group in ((tr("Deleted permanently:"), gone), (tr("Moved to the Recycle Bin:"), binned)):
            if group:
                names = ["•  " + short_path(s.path) for s in group[:10]]
                if len(group) > 10:
                    names.append(tr("and %1 more").replace("%1", str(len(group) - 10)))
                parts.append("\n".join([title, *names]))
        parts.append(tr("Anything in use is kept."))
        r = QMessageBox.question(self, "VaultMove", "\n\n".join(parts), QMessageBox.Yes | QMessageBox.No,
                                 QMessageBox.No)
        if r == QMessageBox.Yes:
            self._kept.clear()
            paths = [s.path for s in rows]
            self.ctrl.service.start_clean([], **({"paths": paths} if source == "delete" else {"picked": paths}))

    def _toast(self, text: str):
        w = self.window()
        if hasattr(w, "notify"):
            w.notify(text)

    def _auto_toggled(self, id_: str, on: bool):
        auto = [i for i in self.ctrl.cfg.cleanup_auto if i != id_]
        self.ctrl.cfg.cleanup_auto = auto + [id_] if on else auto
        self.ctrl.save()

    def clean(self):
        ids = self.selected()
        if not ids or self.ctrl.service.busy:
            return
        names = "\n".join("•  " + tr(ITEMS[i][0]) for i in ids)
        r = QMessageBox.question(self, "VaultMove",
                                 tr("Permanently delete these?\n\n%1\n\nThey don’t go to the Recycle Bin. Anything "
                                    "in use is kept.").replace("%1", names),
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r == QMessageBox.Yes:
            self.ctrl.service.start_clean(ids)

    def _cleaned(self, res, auto: bool):
        if res is not None:
            for i in res.items:
                self._kept.update(i.skipped)
                self._ticked_paths -= set(i.skipped)
        self._rebuild()
        if auto or not hasattr(self.window(), "notify"):
            return
        if res is None:
            QMessageBox.warning(self, "VaultMove", tr("The cleanup could not be completed. See the log files."))
            return
        msg = []
        binned = sum(i.binned for i in res.items)
        if res.freed or not binned:
            msg.append(tr("%1 freed on this PC.").replace("%1", human_size(res.freed)))
        if binned:
            msg.append(tr("%1 moved to the Recycle Bin. Empty it to free the space.").replace("%1", human_size(binned)))
        kept = sum(i.kept for i in res.items)
        if kept:
            msg.append(tr("%1 recent or in use, kept").replace("%1", str(kept)))
        self._toast(" ".join(msg))
