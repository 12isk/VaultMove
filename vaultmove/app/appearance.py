"""Settings > Appearance: light or dark, the window material and the accent colour.

Every choice shows at once in the open windows. Nothing is stored until Save; Cancel puts the old look back.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QColorDialog, QHBoxLayout, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

from . import material, theme
from .i18n import N_, tr
from .symbols import render
from .widgets import Card, SegmentBar, label

MATERIALS = {
    material.SOLID: (N_("Solid"), N_("Opaque and the easiest to read. Uses the least power.")),
    material.SOFT: (N_("Soft"), N_("A hint of your desktop picture’s colors.")),
    material.FROSTED: (N_("Frosted"), N_("The windows behind VaultMove, strongly blurred.")),
    material.GLASS: (N_("Glass"), N_("The windows behind VaultMove, lightly blurred. The clearest.")),
}
ACCENTS = {"blue": N_("Blue"), "indigo": N_("Indigo"), "purple": N_("Purple"), "pink": N_("Pink"),
           "orange": N_("Orange"), "green": N_("Green"), "teal": N_("Teal"), "graphite": N_("Graphite")}


class _Choice(QAbstractButton):
    def __init__(self, value: str, name: str, parent=None):
        super().__init__(parent)
        self.value = value
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.name = name


class MaterialTile(_Choice):
    """A small painted window over a colourful desktop, in this material, with its name below."""

    def __init__(self, value, name, parent=None):
        super().__init__(value, name, parent)
        self.setToolTip("")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(104, 104)

    def minimumSizeHint(self) -> QSize:
        return QSize(80, 104)

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.4)
        box = QRectF(3, 3, self.width() - 6, 72)
        shape = QPainterPath()
        shape.addRoundedRect(box, 12, 12)
        p.save()
        p.setClipPath(shape)
        dark = theme.is_dark()
        g = QLinearGradient(box.topLeft(), box.bottomRight())
        for at, c in ((0, "#2b3a8c"), (.45, "#c2487f"), (1, "#f4a259")) if dark else (
                (0, "#5b8def"), (.45, "#ef8fb4"), (1, "#ffd08a")):
            g.setColorAt(at, QColor(c))
        p.fillRect(box, g)
        self._window(p, QRectF(box.left() + 12, box.top() + 12, box.width() + 8, 80), dark)
        p.restore()
        on = self.isChecked()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.color("accent_text"), 2.5) if on else QPen(theme.color("edge_strong"), 1))
        p.drawRoundedRect(box, 12, 12)
        if self.hasFocus():
            p.setPen(QPen(theme.color("text"), 1.5))
            p.drawRoundedRect(box.adjusted(-2, -2, 2, 2), 14, 14)
        f = self.font()
        f.setBold(on)
        p.setFont(f)
        p.setPen(theme.color("text"))
        p.drawText(QRectF(0, 80, self.width(), 22), Qt.AlignCenter,
                   QFontMetrics(f).elidedText(self.name, Qt.ElideRight, self.width()))

    def _window(self, p: QPainter, r: QRectF, dark: bool):
        base = QColor("#1c1c1e" if dark else "#f5f5f7")
        base.setAlpha({"solid": 255, "soft": 232, "frosted": 178, "glass": 96}[self.value])
        p.setPen(QPen(QColor(255, 255, 255, 70 if dark else 170), 1))
        p.setBrush(base)
        p.drawRoundedRect(r, 8, 8)
        ink = QColor(255, 255, 255) if dark else QColor(0, 0, 0)
        p.setPen(Qt.NoPen)
        ink.setAlpha(36 if dark else 22)
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(r.left() + 8, r.top() + 26, r.width() - 24, 60), 6, 6)
        # The floating bar: a plain capsule, or on Glass a clear one with a bright rim.
        cap = QRectF(r.left() + 8, r.top() + 8, 40, 12)
        glass = self.value == material.GLASS
        p.setBrush(QColor(255, 255, 255, (60 if dark else 130) if glass else (40 if dark else 235)))
        p.setPen(QPen(QColor(255, 255, 255, 190 if glass else 0), 1))
        p.drawRoundedRect(cap, 6, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color("accent"))
        p.drawRoundedRect(QRectF(r.left() + 14, r.top() + 34, 28, 9), 4.5, 4.5)


class Swatch(_Choice):
    """One accent colour. "windows" has a window symbol; "custom" shows a colour wheel until one is chosen."""

    def __init__(self, value, name, parent=None):
        super().__init__(value, name, parent)
        self.setFixedSize(34, 34)

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(17, 17)
        p.setPen(QPen(theme.color("edge_strong"), 1))
        if self.value == "custom":
            from PySide6.QtGui import QConicalGradient
            g = QConicalGradient(c, 90)
            for i in range(7):
                g.setColorAt(i / 6, QColor.fromHsvF((i % 6) / 6, .75, .95))
            p.setBrush(g)
            tick = QColor("#ffffff")
        else:
            t = theme.accent_tokens(self.value, theme.is_dark())
            p.setBrush(QColor(t["accent"]))
            tick = QColor(t["on_accent"])
        p.drawEllipse(c, 12, 12)
        if self.isChecked():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(theme.color("text"), 2))
            p.drawEllipse(c, 15.5, 15.5)
            p.drawPixmap(10, 10, render("check", 14, tick))
        elif self.value == "windows":
            p.setPen(Qt.NoPen)
            p.setBrush(tick)
            for x in (12, 17.5):
                for y in (12, 17.5):
                    p.drawRect(QRectF(x, y, 4.5, 4.5))
        elif self.value == "custom":
            p.drawPixmap(11, 11, render("plus", 12, tick))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(theme.color("accent_text"), 1.5, Qt.DotLine))
            p.drawEllipse(c, 16, 16)


class _Slider(QSlider):
    def wheelEvent(self, e):  # noqa: N802
        e.ignore()               # scrolling the page must not change the setting


class AppearancePanel(QWidget):
    """The cards of the page. `look` is the choice so far; `lookChanged` asks for it to be shown."""

    lookChanged = Signal(object)

    def __init__(self, look: theme.Look, parent=None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self.look = look
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)

        self.mode = SegmentBar([tr("Same as Windows"), tr("Light"), tr("Dark")])
        self.mode.set_index(theme.MODES.index(look.mode))
        self.mode.changed.connect(lambda i: self._pick(mode=theme.MODES[i]))
        row = QHBoxLayout()
        row.addWidget(label(tr("Mode")))
        row.addStretch(1)
        row.addWidget(self.mode)
        card = Card(shadow=False, margins=(20, 14, 20, 14))
        card.add(row)
        v.addWidget(card)

        card = Card(shadow=False, margins=(20, 16, 20, 16), spacing=12)
        card.add(label(tr("Window material")))
        self.tiles: dict[str, MaterialTile] = {}
        self._tile_group = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(10)
        for value, (name, _text) in MATERIALS.items():
            t = MaterialTile(value, tr(name))
            t.setAccessibleDescription(tr(MATERIALS[value][1]))
            t.clicked.connect(lambda _c=False, m=value: self._pick(material=m))
            self._tile_group.addButton(t)
            self.tiles[value] = t
            row.addWidget(t)
        self.tiles[look.material].setChecked(True)
        card.add(row)
        self.about = label("", "Subtle", wrap=True)
        card.add(self.about)
        self.blur = _Slider(Qt.Horizontal)
        self.blur.setRange(0, 100)
        self.blur.setPageStep(10)
        self.blur.setValue(look.blur)
        self.blur.setAccessibleName(tr("Blur"))
        self.blur.valueChanged.connect(lambda n: self._pick(blur=n))
        self.blur_name = label(tr("Blur"))
        self.blur_value = label("", "Subtle")
        self.blur_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.blur_value.setMinimumWidth(44)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(self.blur_name)
        row.addWidget(self.blur, 1)
        row.addWidget(self.blur_value)
        card.add(row)
        v.addWidget(card)

        card = Card(shadow=False, margins=(20, 16, 20, 16), spacing=10)
        card.add(label(tr("Accent color")))
        self.swatches: dict[str, Swatch] = {}
        self._swatch_group = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(4)
        for value, name in [("windows", N_("Same as Windows")), *ACCENTS.items(), ("custom", N_("Custom…"))]:
            s = Swatch(value, tr(name))
            s.clicked.connect(lambda _c=False, x=value: self._accent(x))
            self._swatch_group.addButton(s)
            self.swatches[value] = s
            row.addWidget(s)
        row.addStretch(1)
        self._tick_accent()
        card.add(row)
        self.accent_name = label("", "Subtle", wrap=True)
        card.add(self.accent_name)
        v.addWidget(card)
        self._describe()

    def _tick_accent(self):
        a = self.look.accent
        self.swatches[a if a in self.swatches else "custom"].setChecked(True)

    def _accent(self, value: str):
        if value == "custom":
            c = QColorDialog.getColor(theme.accent_base(self.look.accent, theme.is_dark()), self.window(),
                                      tr("Accent color"))
            if not c.isValid():
                self._tick_accent()
                return
            value = c.name()
        self._pick(accent=value)

    def _pick(self, **change):
        self.look = replace(self.look, **change)
        self._describe()
        self.lookChanged.emit(self.look)

    def _describe(self):
        m = self.look.material
        text = tr(MATERIALS[m][1])
        if m != material.SOLID and not material.allowed():
            text = tr("Transparency is off in Windows (Settings → Personalization → Colors), so Solid is shown.")
        self.about.setText(text)
        self.blur_value.setText(f"{self.look.blur} %")
        for w in (self.blur_name, self.blur, self.blur_value):
            w.setEnabled(m in (material.FROSTED, material.GLASS) and material.allowed())
        a = self.look.accent
        name = tr(ACCENTS[a]) if a in ACCENTS else tr("Same as Windows") if a == "windows" else a.upper()
        self.accent_name.setText(tr("%1. Darkened or lightened where needed, so text stays readable.").replace(
            "%1", name))

    def refresh_theme(self):
        for w in (*self.tiles.values(), *self.swatches.values()):
            w.update()
