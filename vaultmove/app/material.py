"""What the window is made of. All but solid let something behind the page show through.

    solid    opaque
    soft     a hint of the desktop picture's colours
    frosted  the windows behind, strongly blurred
    glass    the windows behind, lightly blurred; the floating controls are clear with a bright rim

Windows' own materials (Mica, Acrylic) are not used: Windows replaces them with flat grey whenever it likes,
reporting success, and it did so on the first PC this was tried on. app/blur.py builds the blur itself. What is
behind can't be known, so the tint (`_CLEAR`) and theme.GLASS_TEXT are readable over pure black and pure white.

Where that blur doesn't work, frosted and glass fall back to what soft always uses: the desktop picture, blurred
and tinted here. Its colours are known, so the tint is only as strong as the text needs (`_tint`).

The picture is read from the local file Windows itself uses, and only while a window needs it.
"""

from __future__ import annotations

import os
import sys
import weakref

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter
from PySide6.QtWidgets import QApplication, QWidget

SOLID, SOFT, FROSTED, GLASS = MATERIALS = ("solid", "soft", "frosted", "glass")

# material -> (size of the blur in pixels, least tint in light mode, least tint in dark mode)
_LOOK = {SOFT: (260, .70, .82), FROSTED: (110, .34, .62), GLASS: (34, .06, .46)}
_TINT = {False: "#f2f2f7", True: "#161618"}
# see-through windows: material -> (radius of the blur, tint in light mode, tint in dark mode)
_CLEAR = {FROSTED: (38, .72, .82), GLASS: (11, .62, .74)}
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
    return _windows_copy() if buf.value else None


def _windows_copy() -> str | None:
    """The JPEG that Windows itself made of the desktop picture."""
    copy = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Themes\TranscodedWallpaper")
    return copy if os.path.isfile(copy) else None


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
    for file in (path, path and _windows_copy()):      # the original may be of a kind Qt can't read (HEIC, WebP)
        if not file:
            continue
        r = QImageReader(file)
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


def _bright(img: QImage, text: QColor) -> QImage:
    """For light mode: every spot just light enough for `text`, in its own colour.

    A tint strong enough for the darkest spot would turn the whole picture grey. Also only for tiny pictures.
    """
    from .theme import luminance
    ink = luminance(*text.getRgbF()[:3]) + .05
    for y in range(img.height()):
        for x in range(img.width()):
            h, s, v, _a = img.pixelColor(x, y).getHsvF()
            s *= .6 * min(1.0, v / .12)       # softer when bright, and near black has no real hue
            c = QColor.fromHsvF(max(0.0, h), s, max(v, .9))
            need = min(1.0, (_READABLE + .15 + v) * ink - .05)                   # light spots stay the lighter ones
            r, g, b, _a = c.getRgbF()
            lo, hi = 0.0, 1.0                                                    # how much white to add
            if luminance(r, g, b) >= need:
                hi = 0.0
            else:
                for _ in range(6):
                    t = (lo + hi) / 2
                    if luminance(r + (1 - r) * t, g + (1 - g) * t, b + (1 - b) * t) < need:
                        lo = t
                    else:
                        hi = t
            c = QColor.fromRgbF(r + (1 - r) * hi, g + (1 - g) * hi, b + (1 - b) * hi)
            img.setPixelColor(x, y, c)
    return img


def blurred(img: QImage, radius: int, vivid: bool = False, text: QColor | None = None) -> QImage:
    """Shrink, then grow back in steps of two: close to a Gaussian blur, for a fraction of the work."""
    w, h, sizes = img.width(), img.height(), []
    while radius >= 2 and min(w, h) > 2:
        sizes.append((w, h))
        w, h, radius = max(1, w // 2), max(1, h // 2), radius // 2
        img = img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if vivid:
        img = _vivid(img)
    if text is not None:
        img = _bright(img, text)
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
        strength = 1 if kind == SOFT else round(_strength(), 1)
        key = (geo.size(), kind, dark, path, stamp, strength)
        if key != self.key:
            blur, light, dim = _LOOK[kind]
            img = blurred(_load(geo.size() / _SCALE), max(1, int(blur * strength) // _SCALE), vivid=True, text=None if dark else text)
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


def _strength() -> float:
    """What the blur slider multiplies the usual blur by: 0 at the left end, 1 in the middle, 3 at the right end."""
    from . import theme
    return (theme.look().blur / 50) ** 1.585


def is_clear(w: QWidget) -> bool:
    """Is this widget in a window that really lets the windows behind it show?"""
    from . import theme
    painter = getattr(w.window(), "_material", None)
    return theme.effective_material() in _CLEAR and painter is not None and painter.clear


def paint(p: QPainter, w: QWidget, r: QRect):
    """Fill the part `r` of `w` with whatever is behind the window there."""
    from . import theme
    kind = theme.effective_material()
    if is_clear(w):
        c = QColor(_TINT[theme.is_dark()])
        c.setAlphaF(_CLEAR[kind][2 if theme.is_dark() else 1])
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(r, c)
        p.restore()
        return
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
    if r.width() > geo.width() or r.height() > geo.height():      # stretched over two screens
        p.fillRect(r, theme.color("bg_solid"))
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(r), img, QRectF(x / _SCALE, y / _SCALE, r.width() / _SCALE, r.height() / _SCALE))
    p.restore()


def caption_colour(w: QWidget) -> QColor:
    """One colour for the title bar that continues the top edge of the window."""
    from . import theme
    if theme.effective_material() == SOLID:
        return theme.color("bg_solid")
    if is_clear(w):
        return QColor(_TINT[theme.is_dark()])
    line = QImage(64, 1, QImage.Format_RGB32)
    p = QPainter(line)
    p.scale(64 / max(1, w.width()), 1 / 8)
    paint(p, w, QRect(0, 0, w.width(), 8))
    p.end()
    return line.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixelColor(0, 0)


# ---------------------------------------------------------------------- windows


_painters = weakref.WeakSet()


class _Painter(QObject):
    """Paints the material behind everything in one window, and again when the window moves."""

    def __init__(self, w: QWidget):
        super().__init__(w)
        self.w = w
        self.clear = False           # is the window see-through now?
        self._blur = self._blur_for = None
        if os.name == "nt":
            w.setAttribute(Qt.WA_TranslucentBackground)       # only possible before the window exists
        self._caption = None
        self._moved = QTimer(self, singleShot=True, interval=16, timeout=self.refresh)
        w.installEventFilter(self)
        w.destroyed.connect(self._stop)
        _painters.add(self)

    def eventFilter(self, obj, ev):  # noqa: N802
        t = ev.type()
        if t == QEvent.Paint:
            p = QPainter(self.w)
            paint(p, self.w, ev.rect())
            p.end()
        elif t in (QEvent.Hide, QEvent.Resize, QEvent.WindowStateChange):
            self._follow()
        elif t == QEvent.Move:
            self._follow()
            from . import theme
            if theme.effective_material() != SOLID and not self._moved.isActive():
                self._moved.start()
        elif t in (QEvent.Show, QEvent.WindowActivate):
            self.refresh()               # the desktop picture may have changed meanwhile
            _follow_all()                # activating a dialog also raises the window it belongs to
        return False

    def _follow(self):
        if self._blur is not None:
            try:
                self._blur.follow(self.w.isVisible() and not self.w.isMinimized())
            except RuntimeError:         # the window is being destroyed
                self._stop()

    def _stop(self, *_):
        if self._blur is not None:
            self._blur.close()
        self._blur = self._blur_for = None

    def _see_through(self):
        """Start, change or stop the blur behind the window, to match the look."""
        from . import blur, theme
        kind = theme.effective_material()
        if os.name != "nt" or not self.w.isVisible() and self._blur is None:
            return
        if QApplication.platformName() != "windows":           # tests: see-through, with nothing to blur
            self.clear = kind in _CLEAR
            return
        want = int(self.w.winId()) if kind in _CLEAR else None
        radius = _CLEAR[kind][0] * self.w.devicePixelRatioF() * _strength() if want else 0
        if want == self._blur_for:
            if self._blur is not None:
                self._blur.set_radius(radius)
            return
        self._stop()
        if want is not None and _let_through(self.w):
            self._blur = blur.behind(want, radius)
            blur.on_desktop_switch(_follow_all)
            self._follow()
        self._blur_for, self.clear = want, self._blur is not None

    def refresh(self):
        self._see_through()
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


def blur_changed():
    """The blur slider moved."""
    for painter in list(_painters):
        try:
            painter._see_through()
            if not painter.clear:        # the blurred desktop picture has to be painted again
                painter.refresh()
        except RuntimeError:             # the window is being destroyed
            pass


def _follow_all():
    for painter in list(_painters):
        painter._follow()


def _let_through(w: QWidget) -> bool:
    """Make Windows respect the transparency of a window with a normal title bar (it draws black otherwise)."""
    if QApplication.platformName() != "windows":
        return True
    import ctypes
    from ctypes import wintypes

    class BlurBehind(ctypes.Structure):      # despite the name, Windows 8 and later only mix, without blur
        _fields_ = [("dwFlags", wintypes.DWORD), ("fEnable", wintypes.BOOL), ("hRgnBlur", wintypes.HANDLE),
                    ("fTransitionOnMaximized", wintypes.BOOL)]
    gdi = ctypes.WinDLL("gdi32")
    gdi.CreateRectRgn.restype = wintypes.HANDLE
    gdi.DeleteObject.argtypes = [wintypes.HANDLE]
    nothing = gdi.CreateRectRgn(0, 0, -1, -1)
    try:
        return ctypes.windll.dwmapi.DwmEnableBlurBehindWindow(
            wintypes.HWND(int(w.winId())), ctypes.byref(BlurBehind(3, True, nothing, False))) == 0
    finally:
        gdi.DeleteObject(nothing)


def prepare(w: QWidget):
    """Call in a window's constructor."""
    w.setProperty("backdrop", True)
    w._material = _Painter(w)


def refresh(w: QWidget):
    painter = getattr(w, "_material", None)
    if painter is not None:
        painter.refresh()
