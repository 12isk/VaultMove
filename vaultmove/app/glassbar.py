"""The floating control layer: capsules over the page, which scrolls beneath them.

The strip of the page under the bar is drawn into a half-size picture, blurred, and painted back inside
each capsule. That happens when something moved, never
inside paintEvent, and it costs a couple of milliseconds. Between the capsules the page fades out towards
the top instead of meeting a hard edge.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QWidget

from . import material, theme


class FloatingBar(QWidget):
    """Lies over `page()`. Subclasses put controls in it and name the ones that get a capsule."""

    def __init__(self, parent, page):
        super().__init__(parent)
        self._page = page              # callable -> the scroll area under the bar, or None
        self._watched = None
        self._under: QImage | None = None      # the page under the bar, blurred
        self._veil: QPixmap | None = None
        self._timer = QTimer(self, singleShot=True, interval=0, timeout=self._look_under)

    # What to put on glass: widgets, each drawn as one capsule.
    def capsules(self) -> list[QWidget]:
        return []

    # ------------------------------------------------------------------ what is under the bar

    def watch(self):
        """Follow the page now showing (call after switching pages)."""
        if self._watched is not None:
            try:
                self._watched.valueChanged.disconnect(self.refresh)
            except RuntimeError:       # that page is gone
                pass
            self._watched = None
        page = self._page()
        if page is not None:
            self._watched = page.verticalScrollBar()
            self._watched.valueChanged.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        if not self._timer.isActive():
            self._timer.start()

    def _scrolled(self) -> bool:
        page = self._page()
        return page is not None and page.verticalScrollBar().value() > 0

    def _look_under(self):
        self._under = self._blurred_page(int(theme.tokens()["blur"])) if self._scrolled() else None
        self._veil = self._make_veil() if self._scrolled() else None
        self.update()

    def _blurred_page(self, blur: int) -> QImage | None:
        """The strip of the page under the bar, blurred, on top of what is behind the window."""
        if not blur:
            return None
        body, w, h = self._page().widget(), self.width(), self.height()
        small = QImage(max(1, w // 2), max(1, h // 2), QImage.Format_ARGB32_Premultiplied)
        small.fill(Qt.transparent)
        p = QPainter(small)
        p.scale(small.width() / w, small.height() / h)
        material.paint(p, self, self.rect())
        at = body.mapFrom(self.parentWidget(), self.pos())
        strip = QRect(at, self.size()).intersected(body.rect())
        body.render(p, strip.topLeft() - at, QRegion(strip), QWidget.DrawChildren)
        p.end()
        return material.blurred(small, blur // 2)

    def _make_veil(self) -> QPixmap:
        """The window's own background, fading out downwards: it covers the page near the top."""
        r = self.devicePixelRatioF()
        pm = QPixmap(round(self.width() * r), round(self.height() * r))
        pm.setDevicePixelRatio(r)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        material.paint(p, self, self.rect())
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.fillRect(self.rect(), self._fade())
        p.end()
        return pm

    def _fade(self) -> QLinearGradient:
        g = QLinearGradient(0, 0, 0, self.height())
        for at, a in ((0, 255), (.55, 245), (.8, 150), (1, 0)):
            g.setColorAt(at, QColor(0, 0, 0, a))
        return g

    # ------------------------------------------------------------------ painting

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if self._veil is not None and material.is_clear(self):
            # See-through paint can't cover the page, so take the page away first, then put the glass there.
            p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
            p.fillRect(self.rect(), self._fade())
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            p.drawPixmap(0, 0, self._veil)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        elif self._veil is not None:
            p.drawPixmap(0, 0, self._veil)
        for w in self.capsules():
            if w.isVisible():
                self._capsule(p, QRectF(QRect(w.mapTo(self, QPoint(0, 0)), w.size())))

    def _capsule(self, p: QPainter, r: QRectF):
        radius = r.height() / 2
        shape = QPainterPath()
        shape.addRoundedRect(r, radius, radius)
        glass = theme.effective_material() == material.GLASS
        # A soft lift, drawn as a few widening outlines: graphics effects would shine through the glass.
        p.setBrush(Qt.NoBrush)
        for i, a in enumerate((26, 16, 9, 4) if theme.is_dark() else (9, 6, 4, 2)):
            p.setPen(QPen(QColor(0, 0, 0, a), 1 + 2 * i))
            p.drawPath(shape.translated(0, 1))
        p.setPen(Qt.NoPen)
        if self._under is not None:
            p.setClipPath(shape)
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.drawImage(QRectF(self.rect()), self._under)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setClipping(False)
        p.setBrush(theme.color("glass"))
        p.drawPath(shape)
        # The rim. On Glass it catches light at the top and a little at the bottom.
        rim = theme.color("rim")
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        for at, share in ((0, 1), (.5, .3), (1, .65)) if glass else ((0, 1), (1, 1)):
            c = QColor(rim)
            c.setAlphaF(rim.alphaF() * share)
            g.setColorAt(at, c)
        p.setPen(QPen(g, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), radius - .5, radius - .5)

    # ------------------------------------------------------------------ input

    def wheelEvent(self, e):  # noqa: N802
        """Scrolling with the pointer over the bar scrolls the page, as it would without the bar."""
        page = self._page()
        if page is not None:
            bar = page.verticalScrollBar()
            bar.setValue(bar.value() - e.angleDelta().y())
        e.accept()

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.refresh()
