"""What the window is made of. See-through materials show the desktop picture, blurred, behind the page.

    solid    opaque
    soft     a hint of the desktop picture's colours
    frosted  the picture, strongly blurred
    glass    the picture, lightly blurred; the floating controls are clear with a bright rim

VaultMove draws this itself instead of asking Windows (Mica, Acrylic). Windows replaces those with flat grey
whenever it likes, reporting success, and it did so on the first PC this was tried on. Drawing it here also
means the picture behind the text is known, so its tint can be made strong enough for the text to stay
readable (`_tint`). The price: only the desktop shows through, not other windows.

The picture is read from the local file Windows itself uses, and only while a window needs it.
"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter
from PySide6.QtWidgets import QApplication, QWidget

SOLID, SOFT, FROSTED, GLASS = MATERIALS = ("solid", "soft", "frosted", "glass")

# material -> (size of the blur in pixels, least tint in light mode, least tint in dark mode)
_LOOK = {SOFT: (260, .84, .82), FROSTED: (110, .62, .62), GLASS: (34, .44, .46)}
_TINT = {False: "#f2f2f7", True: "#161618"}
CARD = {False: ("#ffffff", .62), True: ("#ffffff", .08)}     # what cards add on top (theme.SURFACES)
_READABLE = 4.6
_SCALE = 2          # the finished picture is kept at half size: it is blurred anyway


def allowed() -> bool:
    """False when transparency is off, or high contrast on, in Windows' settings."""
    if os.name != "nt":
        return True
    import ctypes
    import winreg
    from ctypes import wintypes

    class HighContrast(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwFlags", wintypes.DWORD), ("name", wintypes.LPWSTR)]
    hc = HighContrast(ctypes.sizeof(HighContrast))
    if ctypes.windll.user32.SystemParametersInfoW(0x42, hc.cbSize, ctypes.byref(hc), 0) and hc.dwFlags & 1:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return bool(winreg.QueryValueEx(k, "EnableTransparency")[0])
    except OSError:
        return True


def windows_accent() -> str | None:
    """The accent colour chosen in Windows' settings, as #rrggbb."""
    if os.name != "nt":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
            v = winreg.QueryValueEx(k, "AccentColor")[0] & 0xFFFFFFFF      # 0xAABBGGRR
    except OSError:
        return None
    return f"#{v & 255:02x}{v >> 8 & 255:02x}{v >> 16 & 255:02x}"


def wallpaper() -> str | None:
    """The desktop picture's file, or None for a plain colour."""
    if os.name != "nt":
        return None
    import ctypes
    buf = ctypes.create_unicode_buffer(520)
    ctypes.windll.user32.SystemParametersInfoW(0x73, len(buf), buf, 0)      # SPI_GETDESKWALLPAPER
    if buf.value and os.path.isfile(buf.value):
        return buf.value
    copy = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Themes\TranscodedWallpaper")
    return copy if buf.value and os.path.isfile(copy) else None


def desktop_colour() -> str:
    if os.name != "nt":
        return "#3a6ea5"
    import ctypes
    v = ctypes.windll.user32.GetSysColor(1)
    return f"#{v & 255:02x}{v >> 8 & 255:02x}{v >> 16 & 255:02x}"


# ---------------------------------------------------------------------- the picture


def _load(size: QSize) -> QImage:
    """The desktop picture filling `size`, cropped like Windows' "Fill"."""
    path = wallpaper()
    if path:
        r = QImageReader(path)
        r.setDecideFormatFromContent(True)       # Windows' own copy has no extension
        full = r.size()
        if full.isValid():                       # decode small: a 4K picture would cost 33 MB for nothing
            r.setScaledSize(full.scaled(size, Qt.KeepAspectRatioByExpanding))
        img = r.read()
        if not img.isNull():
            img = img.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x, y = (img.width() - size.width()) // 2, (img.height() - size.height()) // 2
            return img.copy(x, y, size.width(), size.height()).convertToFormat(QImage.Format_RGB32)
    img = QImage(size, QImage.Format_RGB32)
    img.fill(QColor(desktop_colour()))
    return img


def _vivid(img: QImage) -> QImage:
    """More saturated, as light through coloured glass. Only used on a picture already shrunk to a few pixels."""
    for y in range(img.height()):
        for x in range(img.width()):
            h, s, v, _a = img.pixelColor(x, y).getHsvF()
            img.setPixelColor(x, y, QColor.fromHsvF(max(0.0, h), min(1.0, s * 1.5), v))
    return img


def blurred(img: QImage, radius: int, vivid: bool = False) -> QImage:
    """Shrink, then grow back in steps of two: close to a Gaussian blur, for a fraction of the work."""
    w, h, sizes = img.width(), img.height(), []
    while radius >= 2 and min(w, h) > 2:
        sizes.append((w, h))
        w, h, radius = max(1, w // 2), max(1, h // 2), radius // 2
        img = img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if vivid:
        img = _vivid(img)
    for w, h in reversed(sizes):
        img = img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return img


def _over(top: QColor, a: float, under: QColor) -> QColor:
    return QColor.fromRgbF(*(t * a + u * (1 - a) for t, u in zip(top.getRgbF()[:3], under.getRgbF()[:3])))


def _tint(img: QImage, least: float, dark: bool, text: QColor) -> float:
    """The weakest tint, from `least` up, that keeps `text` readable everywhere, on cards and beside them."""
    from .theme import contrast
    small = img.scaled(24, 14, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    colours = [small.pixelColor(x, y) for x in range(small.width()) for y in range(small.height())]
    # The hardest spot is the brightest one in dark mode and the darkest one in light mode.
    hard = (max if dark else min)(colours, key=lambda c: c.lightnessF())
    base, (card, a) = QColor(_TINT[dark]), CARD[dark]
    t = least
    while t < 1:
        page = _over(base, t, hard)
        if min(contrast(text, page), contrast(text, _over(QColor(card), a, page))) >= _READABLE:
            break
        t += .02
    return min(t, 1)


class _Backdrop:
    """The finished picture for one screen, material and mode."""

    def __init__(self):
        self.key = None
        self.image: QImage | None = None

    def get(self, geo: QRect, kind: str, dark: bool, text: QColor) -> QImage:
        path = wallpaper()
        try:
            stamp = os.stat(path).st_mtime_ns if path else desktop_colour()
        except OSError:
            stamp = None
        key = (geo.size(), kind, dark, path, stamp)
        if key != self.key:
            blur, light, dim = _LOOK[kind]
            img = blurred(_load(geo.size() / _SCALE), blur // _SCALE, vivid=True)
            p = QPainter(img)
            c = QColor(_TINT[dark])
            c.setAlphaF(_tint(img, dim if dark else light, dark, text))
            p.fillRect(img.rect(), c)
            p.end()
            self.key, self.image = key, img
        return self.image


_backdrop = _Backdrop()


def forget():
    """Free the picture (solid look, or no window open)."""
    _backdrop.key = _backdrop.image = None


def paint(p: QPainter, w: QWidget, r: QRect):
    """Fill the part `r` of `w` with whatever is behind the window there."""
    from . import theme
    kind = theme.effective_material()
    if kind == SOLID:
        p.fillRect(r, theme.color("bg_solid"))
        return
    screen = w.screen() or QApplication.primaryScreen()
    geo = screen.geometry()
    img = _backdrop.get(geo, kind, theme.is_dark(), theme.color("subtext"))
    at = w.mapToGlobal(r.topLeft()) - geo.topLeft()
    # A window partly off the screen repeats the edge instead of leaving a hole.
    x = min(max(0, at.x()), max(0, geo.width() - r.width()))
    y = min(max(0, at.y()), max(0, geo.height() - r.height()))
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(r), img, QRectF(x / _SCALE, y / _SCALE, r.width() / _SCALE, r.height() / _SCALE))
    p.restore()


def caption_colour(w: QWidget) -> QColor:
    """One colour for the title bar that continues the top edge of the window."""
    from . import theme
    if theme.effective_material() == SOLID:
        return theme.color("bg_solid")
    line = QImage(64, 1, QImage.Format_RGB32)
    p = QPainter(line)
    p.scale(64 / max(1, w.width()), 1 / 8)
    paint(p, w, QRect(0, 0, w.width(), 8))
    p.end()
    return line.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixelColor(0, 0)


# ---------------------------------------------------------------------- windows


class _Painter(QObject):
    """Paints the material behind everything in one window, and again when the window moves."""

    def __init__(self, w: QWidget):
        super().__init__(w)
        self.w = w
        self._caption = None
        self._moved = QTimer(self, singleShot=True, interval=16, timeout=self.refresh)
        w.installEventFilter(self)

    def eventFilter(self, obj, ev):  # noqa: N802
        t = ev.type()
        if t == QEvent.Paint:
            p = QPainter(self.w)
            paint(p, self.w, ev.rect())
            p.end()
        elif t == QEvent.Move:
            from . import theme
            if theme.effective_material() != SOLID and not self._moved.isActive():
                self._moved.start()
        elif t in (QEvent.Show, QEvent.WindowActivate):
            self.refresh()               # the desktop picture may have changed meanwhile
        return False

    def refresh(self):
        self.w.update()
        for bar in self.w.findChildren(QWidget, "TopBar"):
            bar.refresh()
        self.dress()

    def dress(self):
        """Colour the real title bar (Windows 11), so the window looks like one piece."""
        if os.name != "nt" or sys.getwindowsversion().build < 22000 or QApplication.platformName() != "windows":
            return
        c = caption_colour(self.w)
        if c == self._caption or not self.w.isVisible():
            return
        self._caption = c
        import ctypes
        from ctypes import wintypes
        v = ctypes.c_uint(c.red() | c.green() << 8 | c.blue() << 16)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(self.w.winId())), 35, ctypes.byref(v), 4)


def prepare(w: QWidget):
    """Call in a window's constructor."""
    w.setProperty("backdrop", True)
    w._material = _Painter(w)


def refresh(w: QWidget):
    painter = getattr(w, "_material", None)
    if painter is not None:
        painter.refresh()
