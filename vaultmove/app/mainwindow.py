"""Main window: pages that scroll under a floating bar (page switcher, search, settings), toasts.

No sidebar (only three destinations). The bar has no name or logo: the title bar right above it shows both.
The real Windows title bar is kept (the project spec forbids faked chrome).
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import __version__
from .screens import fit_to_screen
from . import icon as icons
from . import material, theme
from .backup_tab import BackupTab
from .glassbar import FloatingBar
from .i18n import N_, tr
from .symbols import symbol
from .widgets import (Card, EmptyState, PageScroll, SegmentBar, Toast, icon_button, kbd, label, primary_button,
                      refresh_symbols)

SHORTCUTS = [
    (N_("General"), [("Ctrl+B", N_("Back Up Now")), ("Ctrl+.", N_("Stop the running backup")),
                      ("Ctrl+1", N_("Back Up page")), ("Ctrl+2", N_("Browse && Restore page")),
                      ("Ctrl+3", N_("Cleanup page")),
                      ("Ctrl+F", N_("Search all versions")), ("Ctrl+,", N_("Settings")),
                      ("Ctrl+/", N_("Keyboard shortcuts")), ("Ctrl+W", N_("Close the window (keeps running)"))]),
    (N_("Back Up"), [("Ctrl+N", N_("Add a folder")), ("Delete", N_("Remove the selected folder")),
                     ("Ctrl+P", N_("Preview"))]),
    (N_("Browse && Restore"), [("Enter", N_("Open folder")), ("Backspace", N_("Up one folder")),
                               ("Ctrl+R", N_("Restore")), ("Ctrl+Shift+R", N_("Restore To…")),
                               ("Ctrl+I", N_("Where Is It?")), ("Up / Down", N_("Move along the timeline")),
                               ("Esc", N_("Clear the search"))]),
]


class ShortcutSheet(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        material.prepare(self)
        self.setWindowTitle(tr("Keyboard shortcuts"))
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(12)
        v.addWidget(label(tr("Keyboard shortcuts"), "Title"))
        for group, items in SHORTCUTS:
            card = Card(shadow=False, margins=(16, 12, 16, 12), spacing=6)
            card.add(label(tr(group).replace("&&", "&"), "H2"))
            grid = QGridLayout()
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(6)
            for i, (keys, what) in enumerate(items):
                grid.addWidget(label(tr(what).replace("&&", "&")), i, 0)
                grid.addWidget(kbd(keys), i, 1, Qt.AlignRight)
            card.add(grid)
            v.addWidget(card)


class TopBar(FloatingBar):
    """Floats over the pages: the page switcher, search and Settings, each in its own capsule."""

    ROW = 62

    def __init__(self, win):
        super().__init__(win, lambda: self._scroller())
        self.win = win
        self.setObjectName("TopBar")
        self.rows = QVBoxLayout(self)
        self.rows.setContentsMargins(20, 0, 20, 0)
        self.rows.setSpacing(0)
        bar = QWidget(self)
        bar.setObjectName("Transparent")
        bar.setFixedHeight(self.ROW)
        self.rows.addWidget(bar)
        h = QHBoxLayout(bar)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.tabs = SegmentBar([tr("Back Up"), tr("Browse && Restore"), tr("Cleanup")], self)
        self.tabs.setProperty("floating", True)
        self.tabs.layout().setContentsMargins(4, 4, 4, 4)
        self.tabs.setFixedHeight(38)
        self.search = QLineEdit(self)
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(tr("Search all versions"))
        self.search.setToolTip(tr("Search all versions") + " (Ctrl+F)")
        self.search.setAccessibleName(tr("Search all versions"))
        self.search.setClearButtonEnabled(True)
        self.search.setFixedSize(260, 38)
        self._search_icon = self.search.addAction(symbol("search", 14, "subtext"), QLineEdit.LeadingPosition)
        self.btn_settings = icon_button("gear", tr("Settings (Ctrl+,)"), self)
        self.btn_settings.setObjectName("Round")
        self.btn_settings.setFixedSize(38, 38)
        h.addWidget(self.tabs, 0, Qt.AlignVCenter)
        h.addStretch(1)
        h.addWidget(self.search)
        h.addWidget(self.btn_settings)

    def capsules(self):
        return [self.tabs, self.search, self.btn_settings]

    def _scroller(self):
        w = self.win.stack.currentWidget() if hasattr(self.win, "stack") else None
        return w if isinstance(w, PageScroll) else None

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        # In a narrow window the search box gives way, so the page names are never cut off.
        self.search.setFixedWidth(260 if self.width() >= 940 else 150)

    def refresh_theme(self):
        self._search_icon.setIcon(symbol("search", 14, "subtext"))
        self.refresh()


class _Central(QWidget):
    """The pages, with the floating bar laid over their top edge."""

    def __init__(self, parent, place):
        super().__init__(parent)
        self._place = place

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        self._place()


class UpdateBanner(QFrame):
    """A slim strip under the top bar when the automatic check found a newer version."""

    visibilityChanged = Signal()

    def __init__(self, ctrl, parent=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self.setObjectName("Banner")
        self.setAccessibleName(tr("Update available"))
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 8, 8, 8)
        h.setSpacing(8)
        self.text = label("", wrap=True)
        self.btn_update = primary_button(tr("Update"))
        self.btn_later = QPushButton(tr("Not Now"))
        h.addWidget(self.text, 1)
        h.addWidget(self.btn_later)
        h.addWidget(self.btn_update)
        self.btn_update.clicked.connect(self._update)
        self.btn_later.clicked.connect(self.hide)
        self.hide()

    def show_release(self, rel):
        self.text.setText(tr("VaultMove %1 is available. You have %2.").replace("%1", rel.version).replace(
            "%2", __version__))
        self.show()

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        self.visibilityChanged.emit()

    def hideEvent(self, e):  # noqa: N802
        super().hideEvent(e)
        self.visibilityChanged.emit()

    def _update(self):
        self.hide()
        self.ctrl.show_update_dialog()


class MainWindow(QMainWindow):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        material.prepare(self)
        self.setWindowTitle("VaultMove")
        self.setWindowIcon(icons.make_icon())
        self.setMinimumSize(720, 480)
        fit_to_screen(self, 1060, 740)
        self._told_tray = False

        central = _Central(self, self._place_bar)
        central.setObjectName("Page")
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.top = TopBar(self)
        self.tabs = self.top.tabs
        self.search = self.top.search
        self.top.setParent(central)
        self.banner = UpdateBanner(ctrl, self.top)
        self.top.rows.addWidget(self.banner)
        self.banner.visibilityChanged.connect(self._place_bar)
        ctrl.updateAvailable.connect(self.banner.show_release)
        if ctrl.update_available is not None:
            self.banner.show_release(ctrl.update_available)
        self.stack = QStackedWidget(central)
        self.backup_tab = BackupTab(ctrl, self)
        self.stack.addWidget(self.backup_tab)
        self.restore_tab = None  # created on first use (keeps startup light)
        self._restore_holder = QWidget(self)
        self.stack.addWidget(self._restore_holder)
        self.cleanup_tab = None  # created on first use too
        self._cleanup_holder = QWidget(self)
        self.stack.addWidget(self._cleanup_holder)
        v.addWidget(self.stack)
        self._central = central
        self.setCentralWidget(central)
        self.toast = Toast(central)
        # Start with focus on the page itself, so no focus ring is drawn until the user presses Tab.
        central.setFocusPolicy(Qt.ClickFocus)
        ctrl.stateChanged.connect(self.top.refresh)
        ctrl.progressChanged.connect(self.top.refresh)
        self._place_bar()

        self.tabs.changed.connect(self.set_tab)
        self.top.btn_settings.clicked.connect(self.open_settings)
        self.search.textChanged.connect(self._search_changed)
        QShortcut(QKeySequence("Ctrl+1"), self, activated=lambda: self.set_tab(0))
        QShortcut(QKeySequence("Ctrl+2"), self, activated=lambda: self.set_tab(1))
        QShortcut(QKeySequence("Ctrl+3"), self, activated=lambda: self.set_tab(2))
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self.open_settings)
        QShortcut(QKeySequence("Ctrl+B"), self, activated=ctrl.backup_now)
        QShortcut(QKeySequence("Ctrl+."), self, activated=lambda: ctrl.service.cancel("user"))
        QShortcut(QKeySequence("Ctrl+W"), self, activated=self.close)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.focus_search)
        QShortcut(QKeySequence("Ctrl+/"), self, activated=self.show_shortcuts)
        QShortcut(QKeySequence(Qt.Key_Escape), self.search, activated=self.search.clear)
        if ctrl.theme_mgr is not None:
            ctrl.theme_mgr.changed.connect(self._theme_changed)

    def _place_bar(self):
        """The bar keeps its full width and natural height; the pages leave room for it at the top."""
        if not hasattr(self, "_central"):
            return
        h = self.top.ROW
        if self.banner.isVisibleTo(self.top):
            # Its text wraps, so its natural height depends on the width.
            tall = self.banner.layout().heightForWidth(max(200, self._central.width() - 40))
            self.banner.setFixedHeight(tall)
            h += tall + 16
        self.top.setGeometry(0, 0, self._central.width(), h)
        self.top.raise_()
        for i in range(self.stack.count()):
            page = self.stack.widget(i)
            if hasattr(page, "set_inset"):
                page.set_inset(h)

    # ------------------------------------------------------------------ navigation

    def set_tab(self, i: int):
        if i == 1 and self.restore_tab is None:
            from .restore_tab import RestoreTab
            self.restore_tab = RestoreTab(self.ctrl, self)
            self.stack.removeWidget(self._restore_holder)
            self._restore_holder.deleteLater()
            self.stack.insertWidget(1, self.restore_tab)
        if i == 2 and self.cleanup_tab is None:
            from .cleanup_tab import CleanupTab
            self.cleanup_tab = CleanupTab(self.ctrl, self)
            self.stack.removeWidget(self._cleanup_holder)
            self._cleanup_holder.deleteLater()
            self.stack.insertWidget(2, self.cleanup_tab)
        self._place_bar()
        was = self.stack.currentIndex()
        self.tabs.set_index(i)
        self.stack.setCurrentIndex(i)
        self.top.watch()
        if was != i:
            self._slide_in(self.stack.currentWidget(), 1 if i > was else -1)
        if i == 1:
            self.restore_tab.activated()
        elif i == 2:
            self.cleanup_tab.activated()

    def _slide_in(self, w: QWidget, direction: int):
        """Every state change gets a transition: the new page glides in 24 px."""
        end = w.pos()
        a = QPropertyAnimation(w, b"pos", w)
        a.setStartValue(QPoint(end.x() + 24 * direction, end.y()))
        a.setEndValue(end)
        a.setDuration(theme.NORMAL)
        a.setEasingCurve(QEasingCurve.OutQuad)
        a.start(QPropertyAnimation.DeleteWhenStopped)

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def _search_changed(self, text: str):
        if text.strip() and self.stack.currentIndex() != 1:
            self.set_tab(1)
        if self.restore_tab is not None:
            self.restore_tab.set_query(text)

    def show_shortcuts(self):
        ShortcutSheet(self).exec()

    def notify(self, text: str):
        """In-window toast (the tray balloon is used when the window is hidden)."""
        if self.isVisible():
            self.toast.show_message(text)

    def open_settings(self):
        from .dialogs import SettingsDialog
        if SettingsDialog(self.ctrl, self).exec():
            self.notify(tr("Settings saved"))
        self.backup_tab.refresh()

    def _theme_changed(self, _dark):
        for c in self.findChildren(Card):
            c.refresh_theme()
        for e in self.findChildren(EmptyState):
            e.refresh_theme()
        self.top.refresh_theme()
        refresh_symbols(self)
        if self.restore_tab is not None:
            self.restore_tab.model.refresh_icons()
            self.restore_tab.activated()
        self.backup_tab.refresh()
        if self.cleanup_tab is not None:
            self.cleanup_tab.refresh()
        self.update()

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        self._central.setFocus(Qt.OtherFocusReason)

    def closeEvent(self, e):  # noqa: N802
        # Closing hides to the tray; backups keep running.
        if self.ctrl.tray is not None and not self.ctrl._quitting:
            e.ignore()
            self.hide()
            if not self._told_tray:
                self._told_tray = True
                self.ctrl.tray.notify("tray", tr("VaultMove is still running"),
                                      tr("Backups continue in the background. Find VaultMove in the "
                                         "notification area."), min_interval=7 * 86400)
        else:
            e.accept()
