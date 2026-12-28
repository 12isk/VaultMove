"""Real blur of whatever is behind a window: other windows, video, the desktop.

Windows' ready-made materials (Mica, Acrylic) can turn into flat grey while reporting success, and do so on some
PCs. This builds the blur from the parts beneath them instead, with Windows.UI.Composition:

    what is behind the window  ->  Gaussian blur  ->  a visual that fills the window

Windows draws it on the graphics card and keeps it live; there is nothing to repaint here. The visual always lies
over the picture Qt draws, so it can't be in the same window: it would blur our own text. It gets a bare window of
its own, kept directly behind the real one (`Blur.follow`), which lets its background through
(material._let_through) and paints the tint.

Everything is called through COM with ctypes, since VaultMove adds no libraries. A call is `_call(object, slot, ...)`,
where the slot is the method's position in the interface: 0-2 are IUnknown's, 3-5 IInspectable's.
"""

from __future__ import annotations

import ctypes
import logging
import os
import uuid
from ctypes import POINTER, byref, c_float, c_int, c_long, c_uint, c_void_p, c_wchar_p

log = logging.getLogger(__name__)

_COMPOSITOR = "Windows.UI.Composition.Compositor"
_PARAMETER = "Windows.UI.Composition.CompositionEffectSourceParameter"
_VALUE = "Windows.Foundation.PropertyValue"
_E_INVALIDARG, _E_BOUNDS, _E_NOINTERFACE = -2147024809, -2147483637, -2147467262


class _Guid(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_ubyte * 16)]

    def __init__(self, text: str):
        super().__init__((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


class _Vector2(ctypes.Structure):
    _fields_ = [("x", c_float), ("y", c_float)]


class _QueueOptions(ctypes.Structure):
    _fields_ = [("size", c_uint), ("thread", c_int), ("apartment", c_int)]


_IID = {name: _Guid(text) for name, text in {
    "unknown": "00000000-0000-0000-c000-000000000046",
    "inspectable": "af86e2e0-b12d-4c6a-9c5a-d7aa65101e90",
    "compositor": "b403ca50-7f8c-4e83-985f-cc45060036d8",
    "compositor2": "735081dc-5e24-45da-a38f-e32cc349a9a0",
    "desktop_interop": "29e691fa-4567-4dca-b319-d0f207eb6807",
    "target": "a1bea8ba-d726-4663-8129-6b5e7927ffa6",
    "visual": "117e202d-a859-4c89-873b-c2aa566788e3",
    "visual2": "3052b611-56c3-4c3e-8bf3-f6e1ad473f06",
    "brush": "ab0d7608-30c0-40e9-b568-b60a6bd1fb46",
    "parameter_factory": "b3d9f276-aba3-4724-acf3-d0397464db1c",
    "value_statics": "629bdbc8-d932-4ff4-96b9-8d96c5c1e858",
    "effect": "cb51c0ce-8fe6-4636-b202-861faa07d8f3",
    "effect_source": "2d8f9ddc-4339-4eb9-9216-f9deb75658a2",
    "effect_interop": "2fc57384-a068-44d7-a331-30982fcf7177",
}.items()}
_GAUSSIAN_BLUR = _Guid("1feb6d69-2fe6-4ac9-8c58-1d7f93e7a6a5")


def _call(obj, slot: int, *args, types=()):
    """Call a COM method; a failure raises OSError."""
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *types)(table[slot])(obj, *args)


def _get(obj, slot: int, *args, types=()) -> c_void_p:
    """Call a COM method whose last argument receives an object."""
    out = c_void_p()
    _call(obj, slot, *args, byref(out), types=(*types, c_void_p))
    return out


def _as(obj, name: str) -> c_void_p:
    return _get(obj, 0, byref(_IID[name]), types=(c_void_p,))


def _release(*objects):
    for o in objects:
        if o:
            table = ctypes.cast(o, POINTER(POINTER(c_void_p))).contents
            ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(table[2])(o)


class _Text:
    """An HSTRING, freed with the object."""

    def __init__(self, text: str):
        self.h = c_void_p()
        _combase().WindowsCreateString(c_wchar_p(text), len(text), byref(self.h))

    def __del__(self):
        _combase().WindowsDeleteString(self.h)


def _combase():
    dll = ctypes.WinDLL("combase")
    for f in (dll.WindowsCreateString, dll.RoActivateInstance, dll.RoGetActivationFactory):
        f.restype = ctypes.HRESULT
    dll.WindowsCreateString.argtypes = [c_wchar_p, c_uint, c_void_p]
    dll.WindowsDeleteString.argtypes = [c_void_p]
    dll.RoActivateInstance.argtypes = [c_void_p, c_void_p]
    dll.RoGetActivationFactory.argtypes = [c_void_p, c_void_p, c_void_p]
    return dll


def _factory(cls: str, iid: str) -> c_void_p:
    out, name = c_void_p(), _Text(cls)
    _combase().RoGetActivationFactory(name.h, byref(_IID[iid]), byref(out))
    return out


# ---------------------------------------------------------------------- the blur's description


class _BlurEffect:
    """Describes a Gaussian blur to the compositor, which asks for its kind, its values and its source.

    One COM object with two interfaces, each a pointer to a table of functions. It lives as long as this Python
    object: the compositor only reads it while the effect factory is made.
    """

    def __init__(self, radius: float, source: c_void_p):
        self.name = _Text("Blur")
        self.source = source
        values = _factory(_VALUE, "value_statics")
        try:                                 # in the order of D2D1_GAUSSIANBLUR_PROP
            self.values = [_get(values, 14, c_float(radius), types=(c_float,)),     # standard deviation
                           _get(values, 11, 1, types=(c_uint,)),                    # balanced speed and quality
                           _get(values, 11, 1, types=(c_uint,))]                    # hard border: edges stay opaque
        finally:
            _release(values)
        p, fn = c_void_p, ctypes.WINFUNCTYPE
        self.refs = 0                        # held by Windows; back to 0 once it is done reading
        unknown = [fn(c_long, p, p, POINTER(p))(self._query), fn(ctypes.c_ulong, p)(lambda _: self._count_refs(1)),
                   fn(ctypes.c_ulong, p)(lambda _: self._count_refs(-1))]
        inspectable = unknown + [fn(c_long, p, p, p)(lambda *_: _E_NOINTERFACE),
                                 fn(c_long, p, p)(lambda *_: _E_NOINTERFACE),
                                 fn(c_long, p, POINTER(c_int))(self._trust)]
        effect = inspectable + [fn(c_long, p, POINTER(p))(self._name), fn(c_long, p, p)(lambda *_: 0)]
        interop = unknown + [fn(c_long, p, p)(self._id),
                             fn(c_long, p, c_wchar_p, POINTER(c_uint), POINTER(c_int))(self._mapping),
                             fn(c_long, p, POINTER(c_uint))(lambda _, n: self._count(n, len(self.values))),
                             fn(c_long, p, c_uint, POINTER(p))(self._value),
                             fn(c_long, p, c_uint, POINTER(p))(self._source),
                             fn(c_long, p, POINTER(c_uint))(lambda _, n: self._count(n, 1))]
        self._keep = (effect, interop)
        self._tables = [(p * len(t))(*(ctypes.cast(f, p) for f in t)) for t in self._keep]
        self._objects = [p(ctypes.addressof(t)) for t in self._tables]
        self.effect, self.interop = (p(ctypes.addressof(o)) for o in self._objects)

    def close(self):
        _release(*self.values)
        self.values = []

    def _count_refs(self, change: int) -> int:
        self.refs += change
        return max(self.refs, 0)

    def _query(self, _this, iid, out):
        want = ctypes.string_at(iid, 16)
        if want == bytes(_IID["effect_interop"].raw):
            out[0] = self.interop.value
        elif want in [bytes(_IID[n].raw) for n in ("unknown", "inspectable", "effect", "effect_source")]:
            out[0] = self.effect.value
        else:
            out[0] = None
            return _E_NOINTERFACE
        self.refs += 1
        return 0

    @staticmethod
    def _trust(_this, level):
        level[0] = 0
        return 0

    def _name(self, _this, out):
        copy = c_void_p()
        _combase().WindowsDuplicateString(self.name.h, byref(copy))
        out[0] = copy.value
        return 0

    @staticmethod
    def _id(_this, out):
        ctypes.memmove(out, byref(_GAUSSIAN_BLUR), 16)
        return 0

    @staticmethod
    def _mapping(_this, name, index, mapping):
        known = ("BlurAmount", "Optimization", "BorderMode")
        if name not in known:
            return _E_INVALIDARG
        index[0], mapping[0] = known.index(name), 1        # passed on unchanged
        return 0

    @staticmethod
    def _count(out, n):
        out[0] = n
        return 0

    @staticmethod
    def _give(obj, out):
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(table[1])(obj)      # AddRef: the caller releases it
        out[0] = obj.value
        return 0

    def _value(self, _this, i, out):
        return self._give(self.values[i], out) if i < len(self.values) else _E_BOUNDS

    def _source(self, _this, i, out):
        return self._give(self.source, out) if i == 0 else _E_BOUNDS


# ---------------------------------------------------------------------- windows


_queue = None            # the compositor needs a message queue on this thread; kept for the life of the program
_compositor = None


def _get_compositor() -> c_void_p:
    global _queue, _compositor
    if _compositor is None:
        if _queue is None:
            make = ctypes.WinDLL("CoreMessaging").CreateDispatcherQueueController
            make.restype, make.argtypes = ctypes.HRESULT, [_QueueOptions, c_void_p]
            queue = c_void_p()
            make(_QueueOptions(ctypes.sizeof(_QueueOptions), 2, 0), byref(queue))      # this thread, as it is
            _queue = queue
        made, name = c_void_p(), _Text(_COMPOSITOR)
        _combase().RoActivateInstance(name.h, byref(made))
        _compositor = _as(made, "compositor")
        _release(made)
    return _compositor


def _brush(comp: c_void_p, radius: float) -> c_void_p:
    """What is behind the window, blurred."""
    temp = []

    def keep(o):
        temp.append(o)
        return o
    label, effect = _Text("behind"), None
    try:
        parameter = keep(_get(keep(_factory(_PARAMETER, "parameter_factory")), 6, label.h, types=(c_void_p,)))
        effect = _BlurEffect(radius, keep(_as(parameter, "effect_source")))
        factory = keep(_get(comp, 11, effect.effect, types=(c_void_p,)))               # CreateEffectFactory
        brush = keep(_get(factory, 6))                                                 # CreateBrush
        behind = keep(_get(keep(_as(comp, "compositor2")), 8))                         # CreateBackdropBrush
        _call(brush, 7, label.h, keep(_as(behind, "brush")), types=(c_void_p, c_void_p))    # SetSourceParameter
        return _as(brush, "brush")
    finally:
        _release(*reversed(temp))
        if effect is not None:
            effect.close()


def _user32():
    dll = ctypes.WinDLL("user32", use_last_error=True)
    dll.CreateWindowExW.restype = c_void_p
    dll.CreateWindowExW.argtypes = [c_uint, c_wchar_p, c_wchar_p, c_uint, c_int, c_int, c_int, c_int, c_void_p,
                                    c_void_p, c_void_p, c_void_p]
    dll.SetWindowPos.argtypes = [c_void_p, c_void_p, c_int, c_int, c_int, c_int, c_uint]
    dll.ShowWindow.argtypes = [c_void_p, c_int]
    dll.DestroyWindow.argtypes = [c_void_p]
    return dll


class Blur:
    """The blur behind one window. Raises OSError when this Windows can't do it."""

    def __init__(self, hwnd: int, radius: float):
        self._target = self._sprite = self._radius = None
        self.front = hwnd
        # A pop-up, disabled, that is never activated, takes no clicks, has no taskbar button and no picture.
        self.hwnd = _user32().CreateWindowExW(0x08000000 | 0x00000080 | 0x00000020 | 0x00200000, "Static", "",
                                              0x80000000 | 0x08000000, 0, 0, 1, 1, None, None, None, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self._fill(self.hwnd, radius)
            dwm = ctypes.WinDLL("dwmapi")
            for what, value in ((34, 0xFFFFFFFE), (3, 1)):      # no border, no animation
                dwm.DwmSetWindowAttribute(c_void_p(self.hwnd), what, byref(c_uint(value)), 4)
        except OSError:
            self.close()
            raise

    def follow(self, visible: bool):
        """Go directly behind the real window, at its size, or hide."""
        if not visible:
            _user32().ShowWindow(self.hwnd, 0)
            return
        dwm, user, cloaked = ctypes.WinDLL("dwmapi"), _user32(), c_int()
        dwm.DwmGetWindowAttribute(c_void_p(self.front), 14, byref(cloaked), 4)
        if cloaked.value:                      # on another virtual desktop
            user.ShowWindow(self.hwnd, 0)
            return
        square = user.IsZoomed(c_void_p(self.front)) or user.IsWindowArranged(c_void_p(self.front))
        dwm.DwmSetWindowAttribute(c_void_p(self.hwnd), 33, byref(c_uint(1 if square else 2)), 4)
        r = (c_int * 4)()                      # what is seen of the window, without its invisible borders
        dwm.DwmGetWindowAttribute(c_void_p(self.front), 9, byref(r), 16)
        user.SetWindowPos(self.hwnd, self.front, r[0], r[1], r[2] - r[0], r[3] - r[1],
                               0x0010 | 0x0040 | 0x0200)       # no activation, show, leave the owner alone

    def _fill(self, hwnd: int, radius: float):
        comp = _get_compositor()
        interop = _as(comp, "desktop_interop")
        try:
            target = _get(interop, 3, c_void_p(hwnd), 0, types=(c_void_p, c_int))      # CreateDesktopWindowTarget
        finally:
            _release(interop)
        self._target = _as(target, "target")
        _release(target)
        self._sprite = _get(comp, 22)                                                  # CreateSpriteVisual
        visual, visual2 = _as(self._sprite, "visual"), _as(self._sprite, "visual2")
        try:
            _call(visual2, 11, _Vector2(1, 1), types=(_Vector2,))                      # as large as the window
            self.set_radius(radius)
            _call(self._target, 7, visual, types=(c_void_p,))                          # put_Root
        finally:
            _release(visual, visual2)

    def set_radius(self, radius: float):
        if radius == self._radius:
            return
        self._radius = radius
        brush = _brush(_get_compositor(), radius)
        _call(self._sprite, 7, brush, types=(c_void_p,))
        _release(brush)

    def close(self):
        if self._target:
            _call(self._target, 7, None, types=(c_void_p,))
        _release(self._sprite, self._target)
        if self.hwnd:
            _user32().DestroyWindow(self.hwnd)
        self._target = self._sprite = self.hwnd = None


_hook = None


def on_desktop_switch(call):
    """Call this when a window of ours goes to, or comes from, a virtual desktop that isn't shown.

    Windows leaves windows without a taskbar button, such as the blur, on every desktop.
    """
    global _hook
    if _hook is not None:
        return
    kind = ctypes.WINFUNCTYPE(None, c_void_p, c_uint, c_void_p, c_long, c_long, c_uint, c_uint)
    fn = kind(lambda *_: call())
    set_hook = ctypes.WinDLL("user32").SetWinEventHook
    set_hook.restype = c_void_p
    set_hook.argtypes = [c_uint, c_uint, c_void_p, kind, c_uint, c_uint, c_uint]
    _hook = (fn, set_hook(0x8017, 0x8018, None, fn, os.getpid(), 0, 0))       # EVENT_OBJECT_CLOAKED, UNCLOAKED


def behind(hwnd: int, radius: float) -> Blur | None:
    """Blur what is behind this window, or None where that doesn't work."""
    if os.name != "nt":
        return None
    try:
        return Blur(hwnd, radius)
    except (OSError, AttributeError):
        log.warning("no blur behind windows here", exc_info=True)
        return None
