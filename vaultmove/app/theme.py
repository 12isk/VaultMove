"""Design tokens, one QSS template, and the look the user picked in Settings > Appearance.

Three independent choices make a look: the mode (light, dark or as Windows), the material
(app/material.py) and the accent colour. Structure follows the apple-design skill: content sits in plain
cards, controls float above it in capsules, one accent marks what can be clicked, and depth comes from
background levels rather than borders. Light and dark are designed separately.

Every accent, including a custom one, is checked for contrast before use (accent_tokens), so no choice
can make text unreadable. Widgets never hard-code colours: they use objectNames styled here, or color().
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from string import Template

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow

from . import material

MODES = ("auto", "light", "dark")
# Accent name -> (light, dark). Any "#rrggbb" and "windows" are accepted too.
ACCENTS = {
    "blue": ("#0088ff", "#0091ff"), "indigo": ("#6155f5", "#6d7cff"), "purple": ("#cb30e0", "#db34f2"),
    "pink": ("#ff2d55", "#ff375f"), "orange": ("#ff8d28", "#ff9230"), "green": ("#34c759", "#30d158"),
    "teal": ("#00c3d0", "#00d2e0"), "graphite": ("#6e6e73", "#8e8e93"),
}

LIGHT = {
    # opaque levels: window, menus and popups, inputs
    "bg_solid": "#f2f2f7", "surface": "#ffffff", "tertiary": "#e5e5ea", "field": "#ffffff",
    "text": "#1d1d1f", "subtext": "#5f5f64", "tertext": "#aeaeb2",
    "edge": "rgba(60,60,67,0.12)", "edge_strong": "rgba(60,60,67,0.20)",
    "hover": "rgba(120,120,128,0.10)", "pressed": "rgba(120,120,128,0.20)",
    "button": "rgba(120,120,128,0.14)", "button_hover": "rgba(120,120,128,0.22)",
    "button_pressed": "rgba(120,120,128,0.32)",
    "segment_on": "#ffffff", "track": "rgba(120,120,128,0.20)",
    "slider_edge": "rgba(0,0,0,0.28)", "scroll": "rgba(0,0,0,0.24)", "disabled": "#a0a0a5", "meter": "#8e8e93",
    "danger": "#d70f26", "success": "#248a3d", "warning": "#a84700",
    "badge_local_bg": "rgba(52,199,89,0.14)", "badge_local_fg": "#1d7a37",
    "badge_old_bg": "rgba(0,0,0,0.06)", "badge_old_fg": "#5f5f64",
    "toast_bg": "rgba(40,40,42,0.94)", "toast_fg": "#ffffff", "kbd_bg": "rgba(120,120,128,0.12)",
}

DARK = {
    "bg_solid": "#161618", "surface": "#2c2c2e", "tertiary": "#3a3a3c", "field": "rgba(0,0,0,0.24)",
    "text": "#f5f5f7", "subtext": "#a8a8ae", "tertext": "#6c6c70",
    "edge": "rgba(255,255,255,0.08)", "edge_strong": "rgba(255,255,255,0.14)",
    "hover": "rgba(255,255,255,0.07)", "pressed": "rgba(255,255,255,0.13)",
    "button": "rgba(255,255,255,0.11)", "button_hover": "rgba(255,255,255,0.17)",
    "button_pressed": "rgba(255,255,255,0.24)",
    "segment_on": "rgba(255,255,255,0.18)", "track": "rgba(255,255,255,0.16)",
    "slider_edge": "rgba(0,0,0,0.40)", "scroll": "rgba(255,255,255,0.28)", "disabled": "#6c6c70", "meter": "#a1a1a6",
    "danger": "#ff6961", "success": "#30d158", "warning": "#ffb340",
    "badge_local_bg": "rgba(48,209,88,0.18)", "badge_local_fg": "#5fe07c",
    "badge_old_bg": "rgba(255,255,255,0.08)", "badge_old_fg": "#a8a8ae",
    "toast_bg": "rgba(72,72,74,0.97)", "toast_fg": "#f5f5f7", "kbd_bg": "rgba(255,255,255,0.09)",
}

# Per material: cards, sidebar, the floating bar's fill, its rim, and how much it blurs what scrolls beneath
# it (0 = opaque). The window itself is painted by app/material.py.
SURFACES = {
    (material.SOLID, False): ("#ffffff", "#e9e9ef", "#ffffff", "rgba(60,60,67,0.14)", 0),
    (material.SOLID, True): ("#232326", "#1d1d20", "#2f2f32", "rgba(255,255,255,0.10)", 0),
    (material.SOFT, False): ("rgba(255,255,255,0.72)", "rgba(255,255,255,0.35)", "rgba(255,255,255,0.86)",
                             "rgba(60,60,67,0.14)", 24),
    (material.SOFT, True): ("rgba(255,255,255,0.065)", "rgba(255,255,255,0.04)", "rgba(58,58,62,0.86)",
                            "rgba(255,255,255,0.12)", 24),
    (material.FROSTED, False): ("rgba(255,255,255,0.66)", "rgba(255,255,255,0.36)", "rgba(255,255,255,0.70)",
                                "rgba(255,255,255,0.85)", 24),
    (material.FROSTED, True): ("rgba(255,255,255,0.075)", "rgba(255,255,255,0.05)", "rgba(80,80,86,0.62)",
                               "rgba(255,255,255,0.16)", 24),
    (material.GLASS, False): ("rgba(255,255,255,0.62)", "rgba(255,255,255,0.32)", "rgba(255,255,255,0.46)",
                              "rgba(255,255,255,0.95)", 18),
    (material.GLASS, True): ("rgba(255,255,255,0.08)", "rgba(255,255,255,0.05)", "rgba(110,110,118,0.36)",
                             "rgba(255,255,255,0.42)", 18),
}


# Frosted and Glass can have anything behind them, from black to white. Stronger text allows a weaker tint. The second value is
# the worst background a card can end up with, for text in the accent and status colours.
GLASS_TEXT = {False: ("#2a2a2c", "#d6d6d8"), True: ("#dedee2", "#626264")}


@dataclass(frozen=True)
class Look:
    mode: str = "auto"
    material: str = material.SOLID
    accent: str = "blue"
    blur: int = 50

    @classmethod
    def from_config(cls, cfg) -> "Look":
        """A settings file edited by hand, or from a newer version, falls back to the defaults."""
        return cls(cfg.theme_mode if cfg.theme_mode in MODES else "auto",
                   cfg.theme_material if cfg.theme_material in material.MATERIALS else material.SOLID,
                   cfg.theme_accent if valid_accent(cfg.theme_accent) else "blue",
                   cfg.theme_blur if type(cfg.theme_blur) is int and 0 <= cfg.theme_blur <= 100 else 50)

    @property
    def dark(self) -> bool | None:
        return {"light": False, "dark": True}.get(self.mode)


def valid_accent(a) -> bool:
    return isinstance(a, str) and (a in ACCENTS or a == "windows" or
                                   len(a) == 7 and a[0] == "#" and QColor(a).isValid())


# ---------------------------------------------------------------------- contrast


def _linear(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(r: float, g: float, b: float) -> float:
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def _luminance(c: QColor) -> float:
    return luminance(c.redF(), c.greenF(), c.blueF())


def contrast(a: QColor, b: QColor) -> float:
    x, y = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def _mix(c: QColor, to: QColor, t: float) -> QColor:
    return QColor.fromRgbF(*(p + (q - p) * t for p, q in zip(c.getRgbF()[:3], to.getRgbF()[:3])))


def _until(c: QColor, to: QColor, against: QColor, ratio: float) -> QColor:
    """Move a colour towards black or white in small steps until it reads against another colour."""
    for i in range(41):
        m = _mix(c, to, i / 40)
        if contrast(m, against) >= ratio:
            return m
    return to


def accent_base(accent: str, dark: bool) -> QColor:
    if accent == "windows":
        return QColor(material.windows_accent() or ACCENTS["blue"][dark])
    return QColor(ACCENTS[accent][dark] if accent in ACCENTS else accent)


def accent_tokens(accent: str, dark: bool, behind: str | None = None) -> dict:
    """Fill, label on the fill, and text in the accent colour, each at 4.5:1 or better."""
    white, ink, black = QColor("#ffffff"), QColor("#1d1d1f"), QColor("#000000")
    base = accent_base(accent, dark)
    if contrast(base, white) >= 2.6:
        fill, on = _until(base, black, white, 4.5), white
    else:                               # orange, green, teal: a dark label keeps the colour bright
        fill, on = _until(base, white, ink, 4.5), ink
    if on == ink:                       # a very pale custom colour must still show on a white card
        fill = _until(fill, black, white, 1.35)
    if dark:                            # a very dark custom colour must still show on a dark window
        fill = _until(fill, white, QColor("#232326"), 1.8)
        on = white if contrast(fill, white) >= contrast(fill, ink) else ink
    text = _until(base, white if dark else black, QColor(behind or ("#3a3a3c" if dark else "#f2f2f7")), 4.5)
    away = black if on == white else white     # hover and pressed never lower the label's contrast
    r, g, b = fill.red(), fill.green(), fill.blue()
    return {
        "accent": fill.name(), "on_accent": on.name(), "accent_text": text.name(),
        "accent_hover": _mix(fill, away, 0.10).name(), "accent_pressed": _mix(fill, away, 0.22).name(),
        "accent_disabled": f"rgba({r},{g},{b},0.45)", "accent_soft": f"rgba({r},{g},{b},0.14)",
        "selection": f"rgba({r},{g},{b},{0.34 if dark else 0.18})",
        "badge_vault_bg": f"rgba({r},{g},{b},{0.24 if dark else 0.12})", "badge_vault_fg": text.name(),
    }


def build_tokens(look: Look, dark: bool) -> dict:
    t = dict(DARK if dark else LIGHT)
    names = ("card", "bar", "glass", "rim", "blur")
    t.update(zip(names, SURFACES[look.material, dark]))
    t["blur"] = str(t["blur"])
    behind = None
    if look.material in (material.FROSTED, material.GLASS):
        t["subtext"], behind = GLASS_TEXT[dark]
        for role in ("danger", "success", "warning"):
            t[role] = _until(QColor(t[role]), QColor("#ffffff" if dark else "#000000"), QColor(behind), 4.5).name()
    t.update(accent_tokens(look.accent, dark, behind))
    return t


# Type scale (px): Title 24 semibold, Title 3 15 semibold, Body 13, Callout 12, Caption 11.
QSS = Template("""
QWidget { color: $text; font-family: "$font"; font-size: 13px; }
QMainWindow, QDialog { background: $bg_solid; }
QMainWindow[backdrop="true"], QDialog[backdrop="true"] { background: transparent; }
QScrollArea, QScrollArea > QWidget, QWidget#Page, QWidget#Transparent, QStackedWidget { background: transparent; }
QFrame#Card { background: $card; border: 1px solid $edge; border-radius: 18px; }
QFrame#ActionBar { background: $surface; border: 1px solid $edge_strong; border-radius: 24px; }
QFrame#Banner { background: $surface; border: 1px solid $edge_strong; border-radius: 22px; }
QFrame#DropTarget { background: $accent_soft; border: 2px dashed $accent; border-radius: 18px; }
QLabel { background: transparent; }
QLabel#Title { font-size: 26px; font-weight: 700; }
QLabel#Title1 { font-size: 22px; font-weight: 400; }
QLabel#PageTitle { font-size: 22px; font-weight: 700; }
QWidget#Sidebar { background: $bar; border-right: 1px solid $edge; }
QWidget#Footer { background: transparent; border-top: 1px solid $edge; }
QFrame#Separator { background: $edge; border: none; }
QPushButton#NavItem { background: transparent; border: 1px solid transparent; border-radius: 10px; text-align: left;
                      padding: 0 8px; min-height: 32px; max-height: 32px; color: $text; }
QPushButton#NavItem:hover { background: $hover; }
QPushButton#NavItem:checked { background: $pressed; font-weight: 600; }
QPushButton#NavItem:focus { border: 1px solid $accent_text; }
QLabel#H2 { font-size: 15px; font-weight: 600; }
QLabel#AppName { font-size: 15px; font-weight: 600; }
QLabel#Subtle { color: $subtext; font-size: 12px; }
QLabel#Caption { color: $subtext; font-size: 11px; }
QLabel#Danger { color: $danger; font-size: 12px; }
QLabel#Warning { color: $warning; font-size: 12px; }
QLabel#Stat { font-size: 17px; font-weight: 600; }
QLabel#EmptyTitle { font-size: 17px; font-weight: 600; }
QLabel#Kbd { color: $subtext; background: $kbd_bg; border: 1px solid $edge; border-radius: 6px;
             padding: 1px 6px; font-size: 11px; }
QLabel#Toast { color: $toast_fg; background: $toast_bg; border-radius: 14px; padding: 10px 16px;
               font-size: 13px; font-weight: 500; }

QPushButton { background: $button; border: 1px solid transparent; border-radius: 14px; padding: 4px 14px;
              min-height: 18px; }
QPushButton:hover { background: $button_hover; }
QPushButton:pressed { background: $button_pressed; }
QPushButton:focus { border: 1px solid $accent_text; }
QPushButton:disabled { color: $disabled; }
QPushButton#Primary { background: $accent; color: $on_accent; border: 1px solid transparent; font-weight: 600;
                      padding: 7px 20px; border-radius: 17px; }
QPushButton#Primary:hover { background: $accent_hover; }
QPushButton#Primary:pressed { background: $accent_pressed; }
QPushButton#Primary:focus { border: 2px solid $text; }
QPushButton#Primary:disabled { background: $accent_disabled; color: $on_accent; }
QPushButton#Large { padding: 7px 18px; border-radius: 17px; }
QPushButton[loading="true"]:disabled { color: $text; }
QPushButton#Primary[loading="true"]:disabled { background: $accent; color: $on_accent; }
QPushButton#Link { background: transparent; border: none; color: $accent_text; padding: 2px 4px; }
QPushButton#Link:hover { text-decoration: underline; }
QWidget#SegmentBar { background: $button; border-radius: 17px; }
QWidget#SegmentBar[floating="true"] { background: transparent; }
QPushButton#Segment { background: transparent; border: 1px solid transparent; border-radius: 14px;
                      padding: 4px 16px; color: $text; min-height: 18px; }
QPushButton#Segment:hover { background: $hover; }
QPushButton#Segment:checked { background: $segment_on; font-weight: 600; }
QWidget#SegmentBar[floating="true"] QPushButton#Segment:checked { background: $pressed; }
QPushButton#Segment:focus { border: 1px solid $accent_text; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 4px; }
QToolButton:hover { background: $hover; }
QToolButton:pressed { background: $pressed; }
QToolButton:focus { border: 1px solid $accent_text; }
QToolButton:disabled { color: $disabled; }
QToolButton#Round { border-radius: 19px; }

QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QDateTimeEdit {
    background: $field; border: 1px solid $edge_strong; border-radius: 9px; padding: 4px 8px;
    selection-background-color: $accent; selection-color: $on_accent; min-height: 18px; }
QLineEdit#Search { background: transparent; border: 1px solid transparent; border-radius: 19px; padding: 9px 10px; }
QLineEdit#Search:focus { border: 1px solid $accent_text; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus { border: 1px solid $accent_text; }
QComboBox QAbstractItemView { background: $surface; border: 1px solid $edge_strong; selection-background-color: $accent;
                              selection-color: $on_accent; outline: 0; }
QPlainTextEdit#Log { font-family: "Cascadia Mono", "Consolas", monospace; font-size: 12px; color: $subtext;
                     border: 1px solid $edge; }

QListWidget, QTreeView, QTableView { background: transparent; border: none; outline: 0; }
QListWidget::item { padding: 6px 4px; border: none; min-height: 22px; border-radius: 8px; }
QTreeView::item { padding: 0 4px; border: none; height: 34px; }
QListWidget::item:selected, QTreeView::item:selected { background: $selection; color: $text; }
QListWidget::item:hover, QTreeView::item:hover { background: $hover; }
QHeaderView { background: transparent; }
QHeaderView::section { background: transparent; color: $subtext; border: none; border-bottom: 1px solid $edge;
                       padding: 6px 4px; font-weight: 400; font-size: 12px; }

QProgressBar { background: $track; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: $accent; border-radius: 3px; }
QProgressBar#Thin { max-height: 4px; min-height: 4px; border-radius: 2px; }
QProgressBar#Thin::chunk { background: $meter; border-radius: 2px; }

QSlider { background: transparent; min-height: 26px; }
QSlider::groove:horizontal { background: $track; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: $accent; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal:disabled { background: $track; }
QSlider::handle:horizontal { background: #ffffff; border: 1px solid $slider_edge; width: 18px; margin: -8px 0;
    border-radius: 10px; }
QSlider::handle:horizontal:focus { border: 2px solid $accent_text; width: 16px; }
QSlider::handle:horizontal:disabled { background: $tertiary; border-color: $edge; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 3px; min-height: 30px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 3px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { width: 0; height: 0;
    background: transparent; }

QMenu { background: $surface; border: 1px solid $edge_strong; border-radius: 12px; padding: 4px; }
QMenu::item { padding: 5px 20px; border-radius: 7px; }
QMenu::item:selected { background: $accent; color: $on_accent; }
QMenu::item:disabled { color: $disabled; }
QMenu::separator { height: 1px; background: $edge; margin: 4px 8px; }
QToolTip { background: $surface; color: $text; border: 1px solid $edge_strong; padding: 3px 6px; border-radius: 7px; }
QCheckBox { spacing: 8px; background: transparent; }
QCheckBox::indicator, QListView::indicator, QTreeView::indicator {
    width: 16px; height: 16px; border: 1px solid $edge_strong; border-radius: 5px; background: $field; }
QCheckBox::indicator:hover, QListView::indicator:hover { border-color: $accent; }
QCheckBox::indicator:focus { border: 1px solid $accent_text; }
QCheckBox::indicator:checked, QListView::indicator:checked, QTreeView::indicator:checked {
    background: $accent; border-color: $accent; image: url($img_check); }
QCheckBox::indicator:disabled { background: $track; }
QComboBox { padding-right: 26px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 24px; border: none; }
QComboBox::down-arrow { image: url($img_down); width: 12px; height: 12px; }
QSpinBox { padding-right: 22px; min-width: 64px; }
QSpinBox#Days { min-width: 92px; }
QSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 20px; border: none;
                      background: transparent; margin-top: 2px; }
QSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 20px; border: none;
                        background: transparent; margin-bottom: 2px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background: $hover; border-radius: 6px; }
QSpinBox::up-arrow { image: url($img_up); width: 10px; height: 10px; }
QSpinBox::down-arrow { image: url($img_down); width: 10px; height: 10px; }
""")

# Animation timings from the skill (ease-out ~ OutQuad; fast 150 ms, normal 250 ms, slow 400 ms).
FAST, NORMAL, SLOW = 150, 250, 400

_look = Look()
_current = build_tokens(_look, False)
_dark = False
_asset_dir = None


def _assets(dark: bool, on_accent: str) -> dict:
    """Tiny painted images (check mark, chevrons) referenced by the QSS."""
    global _asset_dir
    import os
    import tempfile
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen
    if _asset_dir is None:
        _asset_dir = tempfile.mkdtemp(prefix="vaultmove-ui-")
    tag = "d" if dark else "l"
    sub = DARK["subtext"] if dark else LIGHT["subtext"]
    out = {}

    def draw(name, pts, colour, width):
        path = os.path.join(_asset_dir, f"{name}_{tag}_{colour[1:]}.png")
        if not os.path.exists(path):
            img = QImage(48, 48, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            pp = QPainterPath(QPointF(*pts[0]))
            for pt in pts[1:]:
                pp.lineTo(QPointF(*pt))
            p.drawPath(pp)
            p.end()
            img.save(path)
        out["img_" + name] = path.replace("\\", "/")

    draw("check", [(12, 25), (20, 33), (36, 15)], on_accent, 5.5)
    draw("down", [(12, 18), (24, 30), (36, 18)], sub, 5)
    draw("up", [(12, 30), (24, 18), (36, 30)], sub, 5)
    return out


def tokens() -> dict:
    return _current


def is_dark() -> bool:
    return _dark


def color(name: str) -> QColor:
    """QColor for a token; accepts both #rrggbb and rgba(r,g,b,a) values."""
    v = _current[name]
    if v.startswith("rgba("):
        r, g, b, a = (x.strip() for x in v[5:-1].split(","))
        return QColor(int(r), int(g), int(b), int(float(a) * 255))
    return QColor(v)


def system_is_dark(app: QApplication) -> bool:
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:  # Qt < 6.5
        return app.palette().color(QPalette.Window).lightness() < 128


def ui_font_family() -> str:
    fams = set(QFontDatabase.families())
    for f in ("Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI"):
        if f in fams:
            return f
    return QApplication.font().family()


def look() -> Look:
    return _look


def effective_material() -> str:
    """What is really shown: solid when transparency is off in Windows, whatever the user picked here."""
    return _material


_material = material.SOLID


def apply(app: QApplication, dark: bool | None = None, new_look: Look | None = None):
    global _current, _dark, _look, _material
    if new_look is not None:
        _look = new_look
    if dark is None:
        dark = system_is_dark(app)
    _dark = dark
    _material = _look.material if _look.material == material.SOLID or material.allowed() else material.SOLID
    if _material == material.SOLID:
        material.forget()
    _current = build_tokens(Look(_look.mode, _material, _look.accent), dark)
    app.setStyle("Fusion")
    fam = ui_font_family()
    f = QFont(fam)
    f.setPixelSize(13)
    app.setFont(f)
    pal = QPalette()
    for role, tok in ((QPalette.Window, "bg_solid"), (QPalette.WindowText, "text"), (QPalette.Base, "surface"),
                      (QPalette.AlternateBase, "tertiary"), (QPalette.Text, "text"), (QPalette.Button, "surface"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                      (QPalette.HighlightedText, "on_accent"),
                      (QPalette.ToolTipBase, "surface"), (QPalette.ToolTipText, "text"),
                      (QPalette.PlaceholderText, "subtext"), (QPalette.Link, "accent_text")):
        pal.setColor(role, color(tok))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, color("disabled"))
    app.setPalette(pal)
    app.setStyleSheet(QSS.substitute(font=fam, **_current, **_assets(dark, _current["on_accent"])))
    for w in app.topLevelWidgets():
        if isinstance(w, (QMainWindow, QDialog)) and w.isVisible():
            material.refresh(w)


class ThemeManager(QObject):
    """Owns the current look and re-applies it when Windows switches light/dark."""

    changed = Signal(bool)

    def __init__(self, app: QApplication, forced: bool | None = None, start: Look | None = None):
        super().__init__(app)
        self.app = app
        self.forced = forced        # --theme on the command line wins over Settings
        self._applying = False
        try:
            app.styleHints().colorSchemeChanged.connect(self._on_change)
        except AttributeError:
            pass
        self._apply(start or Look())

    def _dark_choice(self) -> bool | None:
        return self.forced if self.forced is not None else _look.dark

    def _apply(self, new_look: Look | None = None):
        global _look
        if new_look is not None:
            _look = new_look
        self._applying = True
        try:
            want = self._dark_choice()
            # Also gives the title bar, file dialogs and message boxes the chosen mode.
            self.app.styleHints().setColorScheme(
                Qt.ColorScheme.Unknown if want is None else Qt.ColorScheme.Dark if want else Qt.ColorScheme.Light)
            apply(self.app, want)
        finally:
            self._applying = False

    def _on_change(self, *_):
        if self._applying or self._dark_choice() is not None:
            return
        apply(self.app, None)
        self.changed.emit(_dark)

    def reapply(self):
        """Same theme again: re-polishes every widget (used after a display/scale change)."""
        apply(self.app, _dark)

    def set_look(self, new_look: Look):
        global _look
        if new_look == _look:
            return
        if replace(new_look, blur=_look.blur) == _look:      # the slider: no need to style every widget again
            _look = new_look
            material.blur_changed()
        else:
            self._apply(new_look)
            self.changed.emit(_dark)
