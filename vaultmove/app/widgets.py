"""Small reusable widgets: Card, Switch, SegmentBar, Collapsible, helpers."""

from __future__ import annotations

import datetime as dt
import time

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
                               QLabel, QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import theme
from .i18n import tr


def human_size(n) -> str:
    if n is None:
        return ""
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000 or unit == "TB":
            if unit == "B":
                return f"{int(n)} {unit}"
            return f"{n:.1f} {unit}" if n < 100 else f"{n:.0f} {unit}"
        n /= 1000
    return ""


def human_ago(ts: float | None) -> str:
    if not ts:
        return tr("never")
    d = time.time() - ts
    if d < 0:
        return tr("just now")
    if d < 60:
        return tr("just now")
    if d < 3600:
        m = int(d // 60)
        return tr("1 minute ago") if m == 1 else tr("%1 minutes ago").replace("%1", str(m))
    if d < 86400:
        h = int(d // 3600)
        return tr("1 hour ago") if h == 1 else tr("%1 hours ago").replace("%1", str(h))
    days = int(d // 86400)
    if days == 1:
        return tr("yesterday")
    return tr("%1 days ago").replace("%1", str(days))


def fmt_datetime(ts: float | None) -> str:
    if not ts:
        return ""
    t = dt.datetime.fromtimestamp(ts)
    today = dt.date.today()
    if t.date() == today:
        return tr("Today") + t.strftime(" %H:%M")
    if t.date() == today - dt.timedelta(days=1):
        return tr("Yesterday") + t.strftime(" %H:%M")
    # Same day-month order as the timeline ("29 Nov 13:12"); the year only when it isn't this one.
    return t.strftime("%d %b %H:%M" if t.year == today.year else "%d %b %Y %H:%M").lstrip("0")


class Card(QFrame):
    """White rounded panel with a soft shadow (theme-aware)."""

    def __init__(self, parent=None, shadow: bool = True, margins=(20, 20, 20, 20), spacing=10):
        super().__init__(parent)
        self.setObjectName("Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(*margins)
        self._layout.setSpacing(spacing)
        self._shadow = None
        if shadow:
            # "Subtle" level: the hairline edge comes from the QSS border, this adds the soft drop.
            self._shadow = QGraphicsDropShadowEffect(self)
            self._shadow.setOffset(0, 1)
            self._shadow.setBlurRadius(10)
            self.refresh_theme()
            self.setGraphicsEffect(self._shadow)

    def refresh_theme(self):
        if self._shadow is not None:
            # A drop shadow shows through a see-through card, so only solid cards have one.
            self._shadow.setEnabled(theme.effective_material() == "solid")
            # Dark mode shadows ~2x stronger (they are harder to see on dark backgrounds).
            self._shadow.setColor(QColor(0, 0, 0, 60 if theme.is_dark() else 16))

    def layout(self) -> QVBoxLayout:  # type: ignore[override]
        return self._layout

    def add(self, w, stretch: int = 0):
        if isinstance(w, QWidget):
            self._layout.addWidget(w, stretch)
        else:
            self._layout.addLayout(w, stretch)
        return w


class PageScroll(QScrollArea):
    """A page that scrolls under the floating bar: full width, its cards centred and never wider than MAX_WIDTH."""

    MAX_WIDTH, SIDE = 1180, 20

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = QWidget()
        page.setObjectName("Page")
        self.setWidget(page)
        self._inset = 0
        self._outer = QHBoxLayout(page)
        inner = QWidget(page)
        inner.setObjectName("Page")
        self._outer.addWidget(inner)
        self.column = QVBoxLayout(inner)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(16)
        self._fit()

    def set_inset(self, top: int):
        """Room at the top for the floating bar."""
        self._inset = top
        self._fit()

    def _fit(self):
        gutter = self.width() - self.viewport().width()      # the scroll bar sits inside the right margin
        side = max(self.SIDE, (self.width() - self.MAX_WIDTH) // 2)
        self._outer.setContentsMargins(side, self._inset + 4, max(0, side - gutter), self.SIDE)

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        self._fit()


def label(text: str = "", obj: str | None = None, wrap: bool = False, parent=None) -> QLabel:
    lb = QLabel(text, parent)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


def primary_button(text: str, parent=None) -> QPushButton:
    b = QPushButton(text, parent)
    b.setObjectName("Primary")
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.TabFocus)  # focus ring for keyboard users, not after mouse clicks
    return b


def hbox(*widgets, spacing: int = 8, margins=(0, 0, 0, 0)) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(spacing)
    h.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            h.addStretch(1)
        elif isinstance(w, int):
            h.addSpacing(w)
        elif isinstance(w, QWidget):
            h.addWidget(w)
        else:
            h.addLayout(w)
    return h


def kbd(text: str, parent=None) -> QLabel:
    """A keyboard-shortcut hint chip, e.g. kbd('Ctrl B')."""
    lb = QLabel(text, parent)
    lb.setObjectName("Kbd")
    lb.setAccessibleName(text)
    return lb


def icon_button(name: str, tooltip: str, parent=None, size: int = 16) -> QToolButton:
    """28x28 toolbar icon button with a monoline symbol."""
    from .symbols import symbol
    b = QToolButton(parent)
    b.setIcon(symbol(name, size))
    b.setIconSize(QSize(size, size))
    b.setFixedSize(30, 30)
    b.setToolTip(tooltip)
    b.setAccessibleName(tooltip.split(" (")[0])
    b.setCursor(Qt.PointingHandCursor)
    b._symbol = name
    return b


def refresh_symbols(root: QWidget):
    """Re-tint every icon_button under root after a light/dark switch."""
    from .symbols import symbol
    for b in root.findChildren(QToolButton):
        name = getattr(b, "_symbol", None)
        if name:
            b.setIcon(symbol(name, b.iconSize().width()))
    for s in root.findChildren(SymbolLabel):
        s.refresh_theme()


class SymbolLabel(QLabel):
    """A small muted symbol that follows light/dark."""

    def __init__(self, name: str, size: int = 16, parent=None):
        super().__init__(parent)
        self._symbol, self._size = name, size
        self.refresh_theme()

    def refresh_theme(self):
        from .symbols import render
        self.setPixmap(render(self._symbol, self._size, theme.color("subtext")))


class Toast(QLabel):
    """Small confirmation that slides up, stays ~2.5 s, then slides away (optimistic feedback)."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAccessibleName("Notification")
        self.hide()
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        from PySide6.QtCore import QParallelAnimationGroup, QPoint, QTimer
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._leave)
        self._group = None
        self._QPoint = QPoint
        self._Group = QParallelAnimationGroup

    def show_message(self, text: str, ms: int = 2600):
        self.setText("✓  " + text if not text.startswith(("!", "✓")) else text)
        self.adjustSize()
        host = self.parentWidget()
        x = host.width() - self.width() - 24      # bottom-right, above the floating action bar zone
        end = self._QPoint(x, host.height() - self.height() - 76)
        start = self._QPoint(x, end.y() + 16)
        self._animate(start, end, 0.0, 1.0, theme.NORMAL)
        self.show()
        self.raise_()
        self._timer.start(ms)

    def _animate(self, start, end, o0, o1, ms, then=None):
        if self._group is not None:
            self._group.stop()
        g = self._Group(self)
        a = QPropertyAnimation(self, b"pos", g)
        a.setStartValue(start)
        a.setEndValue(end)
        a.setDuration(ms)
        a.setEasingCurve(QEasingCurve.OutQuad)
        b = QPropertyAnimation(self._fx, b"opacity", g)
        b.setStartValue(o0)
        b.setEndValue(o1)
        b.setDuration(ms)
        g.addAnimation(a)
        g.addAnimation(b)
        if then:
            g.finished.connect(then)
        self._group = g
        g.start()

    def _leave(self):
        p = self.pos()
        self._animate(p, self._QPoint(p.x(), p.y() + 16), 1.0, 0.0, theme.FAST, self.hide)


class EmptyState(QWidget):
    """Centered placeholder: monoline symbol, one title line, one sentence, optional call to action."""

    def __init__(self, symbol_name: str, title: str, text: str = "", action: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        from .symbols import render
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 24, 16, 24)
        v.setSpacing(8)
        v.addStretch(1)
        self.icon = QLabel(self)
        self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setPixmap(render(symbol_name, 40, theme.color("tertext")))
        self._symbol = symbol_name
        self.title = label(title, "EmptyTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.text = label(text, "Subtle", wrap=True)
        self.text.setAlignment(Qt.AlignCenter)
        v.addWidget(self.icon)
        v.addWidget(self.title)
        v.addWidget(self.text)
        self.button = primary_button(action) if action else None
        if self.button:
            self.button.setFocusPolicy(Qt.StrongFocus)
            v.addSpacing(6)
            v.addWidget(self.button, 0, Qt.AlignCenter)
        v.addStretch(1)

    def set_texts(self, title: str, text: str = "", action_visible: bool = True):
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        if self.button:
            self.button.setVisible(action_visible)

    def refresh_theme(self):
        from .symbols import render
        self.icon.setPixmap(render(self._symbol, 40, theme.color("tertext")))


class ActionBar(QFrame):
    """Floating pill of actions, shown only while something is selected (progressive disclosure)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ActionBar")
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(12, 6, 6, 6)
        self._lay.setSpacing(6)
        fx = QGraphicsDropShadowEffect(self)
        fx.setOffset(0, 4)
        fx.setBlurRadius(16)
        fx.setColor(QColor(0, 0, 0, 70 if theme.is_dark() else 26))
        self.setGraphicsEffect(fx)
        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setDuration(theme.NORMAL)
        self._anim.setEasingCurve(QEasingCurve.OutQuad)
        self.setMaximumHeight(0)
        self._shown = False

    def add(self, w):
        if isinstance(w, QWidget):
            self._lay.addWidget(w, 0, Qt.AlignVCenter)
        else:
            self._lay.addLayout(w)
        return w

    def reveal(self, on: bool):
        if on == self._shown:
            return
        self._shown = on
        self._anim.stop()
        self._anim.setStartValue(self.maximumHeight())
        self._anim.setEndValue(self.sizeHint().height() if on else 0)
        self._anim.start()

    @property
    def shown(self) -> bool:
        return self._shown


class LoadingButton(QPushButton):
    """A button that turns into its own progress display: a spinner and what is happening, e.g. "Deleting 42%"."""

    def __init__(self, text: str = "", primary: bool = False, parent=None):
        super().__init__(text, parent)
        if primary:
            self.setObjectName("Primary")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.loading = False
        self._angle = 0
        self._spin = QTimer(self)
        self._spin.setInterval(40)
        self._spin.timeout.connect(self._turn)

    def set_loading(self, text: str):
        self.setText(text)
        if not self.loading:
            self.loading = True
            self.setEnabled(False)
            self._restyle()
            self._spin.start()
            self._draw()
        # Only ever wider while it runs, so a changing number doesn't make it jump.
        self.setMinimumWidth(max(self.minimumWidth(), self.sizeHint().width()))

    def set_ready(self, text: str, enabled: bool = True):
        if self.loading:
            self.loading = False
            self._spin.stop()
            self.setIcon(QIcon())
            self.setMinimumWidth(0)
            self._restyle()
        self.setText(text)
        self.setEnabled(enabled)

    def _restyle(self):
        self.setProperty("loading", self.loading)
        self.style().unpolish(self)
        self.style().polish(self)

    def _turn(self):
        self._angle = (self._angle + 15) % 360
        if self.isVisible():
            self._draw()

    def _draw(self):
        ratio = self.devicePixelRatioF()
        pm = QPixmap(round(16 * ratio), round(16 * ratio))
        pm.setDevicePixelRatio(ratio)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        c = theme.color("on_accent") if self.objectName() == "Primary" else theme.color("text")
        faint = QColor(c)
        faint.setAlpha(60)
        r = QRectF(2, 2, 12, 12)
        for colour, start, span in ((faint, 0, 360), (c, -self._angle, 100)):
            pen = QPen(colour, 2)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(r, start * 16, span * 16)
        p.end()
        icon = QIcon()
        for mode in (QIcon.Normal, QIcon.Disabled):
            icon.addPixmap(pm, mode)
        self.setIcon(icon)


class Switch(QAbstractButton):
    """iOS/macOS-style toggle. Space toggles it; it is a checkable button for accessibility."""

    def __init__(self, parent=None, accessible_name: str = ""):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        if accessible_name:
            self.setAccessibleName(accessible_name)
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:
        return QSize(44, 26)

    def _get_knob(self) -> float:
        return self._pos

    def _set_knob(self, v: float):
        self._pos = v
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def setChecked(self, on: bool):  # noqa: N802  (no animation for programmatic changes)
        blocked = self._anim.state() == QPropertyAnimation.Running
        super().setChecked(on)
        if not blocked:
            self._anim.stop()
            self._pos = 1.0 if on else 0.0
            self.update()

    def _animate(self, on: bool):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        off, on = theme.color("track"), theme.color("accent")
        c = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
            int(off.alpha() + (on.alpha() - off.alpha()) * self._pos),
        )
        if not self.isEnabled():
            c.setAlpha(c.alpha() * 110 // 255)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 4
        x = r.x() + 2 + (r.width() - d - 4) * self._pos
        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(QColor(0, 0, 0, 30), 0.5))
        p.drawEllipse(QRectF(x, r.y() + 2, d, d))
        if self.hasFocus():
            p.setPen(QPen(theme.color("text"), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-0.5, -0.5, 0.5, 0.5), r.height() / 2, r.height() / 2)


class SegmentBar(QWidget):
    """Mac-style segmented control used as the tab switcher."""

    changed = Signal(int)

    def __init__(self, labels: list[str], parent=None):
        super().__init__(parent)
        self.setObjectName("SegmentBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = []
        for i, text in enumerate(labels):
            b = QPushButton(text, self)
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.setAccessibleName(text.replace("&&", "&"))
            self.group.addButton(b, i)
            lay.addWidget(b)
            self.buttons.append(b)
        self.buttons[0].setChecked(True)
        self.group.idClicked.connect(self.changed.emit)

    def set_index(self, i: int):
        self.buttons[i].setChecked(True)


class Collapsible(QWidget):
    """A header button that shows/hides a body widget with a height animation."""

    def __init__(self, title: str, body: QWidget, parent=None, expanded_height: int = 220):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self.title = title
        self.body = body
        self.expanded_height = expanded_height
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.toggle = QToolButton(self)
        self.toggle.setCheckable(True)
        self.toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle.setArrowType(Qt.RightArrow)
        self.toggle.setText(title)
        self.toggle.setAccessibleName(title)
        self.toggle.toggled.connect(self._toggled)
        lay.addWidget(self.toggle, 0, Qt.AlignLeft)
        lay.addWidget(body)
        body.setMaximumHeight(0)
        self._anim = QPropertyAnimation(body, b"maximumHeight", self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)

    def _toggled(self, on: bool):
        self.toggle.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self._anim.stop()
        self._anim.setStartValue(self.body.maximumHeight())
        self._anim.setEndValue(self.expanded_height if on else 0)
        self._anim.start()


class StatusBadge(QWidget):
    """Round status mark next to the status title: a soft disc with one glyph, coloured only by meaning.

    idle: check (success). running: a ring that fills with progress (accent). missing: drive (muted).
    paused: clock (muted). error: exclamation mark (danger). The app logo stays in the top bar and tray.
    """

    _GLYPH = {"idle": ("check", "success"), "missing": ("drive", "subtext"), "paused": ("clock", "subtext"),
              "error": ("alert", "danger")}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "idle"
        self.progress = None
        self.setFixedSize(48, 48)

    def set_state(self, state: str, progress: float | None = None):
        self.state, self.progress = state, progress
        self.update()

    def paintEvent(self, _e):
        from .symbols import render
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(2, 2, self.width() - 4, self.height() - 4)
        if self.state == "running":
            p.setPen(QPen(theme.color("track"), 3))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r.adjusted(2, 2, -2, -2))
            frac = 0.25 if self.progress is None else max(0.02, min(1.0, self.progress))
            p.setPen(QPen(theme.color("accent"), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r.adjusted(2, 2, -2, -2), 90 * 16, int(-360 * frac * 16))
            return
        name, tone = self._GLYPH.get(self.state, self._GLYPH["idle"])
        col = theme.color(tone)
        soft = QColor(col)
        soft.setAlpha(36 if theme.is_dark() else 26)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawEllipse(r)
        g = 22
        p.drawPixmap(int((self.width() - g) / 2), int((self.height() - g) / 2), render(name, g, col))
