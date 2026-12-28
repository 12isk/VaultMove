"""Settings > Appearance: every look stays readable, shows at once, and is only kept on Save."""

import itertools
import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QRect, QSize, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from tests.test_ui_smoke import ctrl  # noqa: E402,F401
from vaultmove.app import material, theme  # noqa: E402
from vaultmove.app.widgets import PageScroll  # noqa: E402
from vaultmove.core import config as cfgmod  # noqa: E402

LOOKS = list(itertools.product((False, True), material.MATERIALS))


@pytest.fixture(autouse=True)
def restore_look(qapp, monkeypatch):
    monkeypatch.setattr(material, "allowed", lambda: True)
    yield
    material.forget()
    theme.apply(qapp, False, theme.Look())


@pytest.mark.parametrize("accent", [*theme.ACCENTS, "#ffffff", "#000000", "#ffff00", "#808080", "#0000ff"])
def test_accent_labels_and_text_are_readable(accent):
    for dark in (False, True):
        t = theme.accent_tokens(accent, dark)
        assert theme.contrast(QColor(t["accent"]), QColor(t["on_accent"])) >= 4.45
        for card in (("#232326", "#161618") if dark else ("#ffffff", "#f2f2f7")):
            assert theme.contrast(QColor(t["accent_text"]), QColor(card)) >= 4.45


@pytest.mark.parametrize("dark,kind", [x for x in LOOKS if x[1] != "solid"])
@pytest.mark.parametrize("desktop", ["#ffffff", "#000000", "#ff0000", "#00ff00", "split"])
def test_text_is_readable_over_any_desktop_picture(qapp, monkeypatch, dark, kind, desktop):
    def picture(size):
        img = QImage(size, QImage.Format_RGB32)
        img.fill(QColor("#ffffff" if desktop == "split" else desktop))
        if desktop == "split":
            for y in range(img.height()):
                for x in range(img.width() // 2):
                    img.setPixel(x, y, 0xff000000)
        return img
    monkeypatch.setattr(material, "_load", picture)
    material.forget()
    theme.apply(qapp, dark, theme.Look("auto", kind, "blue"))
    screen = qapp.primaryScreen().geometry()
    img = material._backdrop.get(screen, kind, dark, theme.color("subtext"))
    a = theme.color("card")
    for x, y in itertools.product(range(0, img.width(), img.width() // 12), range(0, img.height(), img.height() // 6)):
        page = img.pixelColor(x, y)
        card = material._over(QColor(a.red(), a.green(), a.blue()), a.alphaF(), page)
        for behind in (page, card):
            assert theme.contrast(theme.color("subtext"), behind) >= 4.4, (x, y, behind.name())


def _colourfulness(img):
    """Average distance between the strongest and the weakest colour channel (0 = grey)."""
    small = [img.pixelColor(x, y).getRgb()[:3] for x in range(0, img.width(), 40) for y in range(0, img.height(), 40)]
    return sum(max(c) - min(c) for c in small) / len(small)


def test_a_dark_picture_still_shows_its_colours_in_light_mode(qapp, monkeypatch):
    def picture(size):
        img = QImage(size, QImage.Format_RGB32)
        img.fill(QColor("#063a4a"))
        for y in range(img.height()):
            for x in range(img.width() // 2):
                img.setPixel(x, y, 0xff3a2008)
        return img
    monkeypatch.setattr(material, "_load", picture)
    theme.apply(qapp, False, theme.Look("auto", "glass", "blue"))
    screen = qapp.primaryScreen().geometry()
    seen = {}
    for kind in ("soft", "frosted", "glass"):
        material.forget()
        seen[kind] = _colourfulness(material._backdrop.get(screen, kind, False, theme.color("subtext")))
    assert seen["glass"] > 30 and seen["glass"] > seen["frosted"] * 1.2 and seen["frosted"] > seen["soft"] * 1.2, seen


def test_windows_own_copy_is_used_when_the_picture_cannot_be_read(qapp, monkeypatch, tmp_path):
    bad, copy = tmp_path / "wall.heic", tmp_path / "TranscodedWallpaper"
    bad.write_bytes(b"not a picture this app can read")
    img = QImage(64, 36, QImage.Format_RGB32)
    img.fill(QColor("#cc2200"))
    assert img.save(str(copy), "JPG")
    monkeypatch.setattr(material, "wallpaper", lambda: str(bad))
    monkeypatch.setattr(material, "_windows_copy", lambda: str(copy), raising=False)
    assert material._load(QSize(32, 18)).pixelColor(9, 9).red() > 180


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("scroll", [0, 80])
@pytest.mark.parametrize("kind", ["frosted", "glass"])
def test_the_windows_behind_show_and_text_stays_readable(qtbot, qapp, ctrl, dark, scroll, kind):  # noqa: F811
    theme.apply(qapp, dark, theme.Look("auto", kind, "blue"))
    ctrl.show_window()
    w = ctrl.window
    w.resize(760, 520)
    qtbot.waitExposed(w)
    w.backup_tab.verticalScrollBar().setValue(scroll)
    qtbot.wait(60)
    img = QImage(w.size(), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    w.render(img)
    edge = img.pixelColor(4, 300)
    assert .5 < edge.alphaF() < .85, "the page itself is see-through"
    between = img.pixelColor(w.top.width() // 2 + 30, 8)
    assert abs(between.alphaF() - edge.alphaF()) < .06, "and so is the strip between the floating controls"
    card = theme.color("card")
    for behind in ("#000000", "#ffffff"):
        page = material._over(QColor(edge.red(), edge.green(), edge.blue()), edge.alphaF(), QColor(behind))
        on_card = material._over(QColor(card.red(), card.green(), card.blue()), card.alphaF(), page)
        for bg in (page, on_card):
            for role in ("text", "subtext"):
                assert theme.contrast(theme.color(role), bg) >= 4.4, (role, behind, bg.name())
        for role in ("accent_text", "danger", "success", "warning"):
            assert theme.contrast(theme.color(role), on_card) >= 4.4, (role, behind, on_card.name())


@pytest.mark.parametrize("kind", ["solid", "soft"])
def test_solid_and_soft_are_opaque(qtbot, qapp, ctrl, kind):  # noqa: F811
    theme.apply(qapp, False, theme.Look("auto", kind, "blue"))
    ctrl.show_window()
    img = QImage(ctrl.window.size(), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    ctrl.window.render(img)
    assert img.pixelColor(4, 300).alpha() == 255


def test_without_blur_the_desktop_picture_is_used(qtbot, qapp, monkeypatch, ctrl):  # noqa: F811
    from vaultmove.app import blur
    monkeypatch.setattr(blur, "Blur", lambda *_: (_ for _ in ()).throw(OSError("not here")))
    monkeypatch.setattr(material, "_let_through", lambda _w: True)
    monkeypatch.setattr(QApplication, "platformName", lambda: "windows")
    theme.apply(qapp, False, theme.Look("auto", "glass", "blue"))
    ctrl.show_window()
    img = QImage(ctrl.window.size(), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    ctrl.window.render(img)
    assert not ctrl.window._material.clear and img.pixelColor(4, 300).alpha() == 255


def test_a_window_wider_than_its_screen_has_no_hole(qtbot, qapp):
    theme.apply(qapp, False, theme.Look("auto", "glass", "blue"))
    w = QWidget()
    qtbot.addWidget(w)
    size = qapp.primaryScreen().geometry().size() + QSize(200, 100)
    img = QImage(size, QImage.Format_RGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    material.paint(p, w, img.rect())
    p.end()
    assert img.pixelColor(size.width() - 5, size.height() - 5).lightnessF() > .5


def test_the_tint_is_worked_out_with_the_cards_the_theme_draws():
    for dark in (False, True):
        for kind in ("frosted", "glass"):
            c = theme.build_tokens(theme.Look("auto", kind, "blue"), dark)["card"]
            assert c.startswith("rgba(255,255,255")


def test_unknown_values_in_the_settings_file_fall_back():
    cfg = cfgmod.Config()
    cfg.theme_mode, cfg.theme_material, cfg.theme_accent = "sepia", "marble", "#zzzzzz"
    for wrong in (-1, 101, "50", None, True):
        cfg.theme_blur = wrong
        assert theme.Look.from_config(cfg) == theme.Look()


def test_transparency_off_in_windows_means_solid(qapp, monkeypatch):
    monkeypatch.setattr(material, "allowed", lambda: False)
    theme.apply(qapp, False, theme.Look("auto", "glass", "blue"))
    assert theme.effective_material() == "solid"


def test_choices_show_at_once_cancel_undoes_and_save_keeps(qtbot, qapp, ctrl, env):  # noqa: F811
    from vaultmove.app.dialogs import SettingsDialog
    ctrl.theme_mgr = theme.ThemeManager(qapp, False)
    ctrl.show_window()
    before = theme.look()
    s = SettingsDialog(ctrl, ctrl.window)
    qtbot.addWidget(s)
    s.appearance.tiles["glass"].click()
    s.appearance.swatches["pink"].click()
    s.appearance.blur.setValue(80)
    assert theme.look().blur == 80
    assert (theme.look().material, theme.look().accent) == ("glass", "pink")
    s.reject()
    assert theme.look() == before
    assert ctrl.cfg.theme_material == "solid"

    s = SettingsDialog(ctrl, ctrl.window)
    qtbot.addWidget(s)
    s.appearance.tiles["frosted"].click()
    s.appearance.swatches["green"].click()
    s.appearance.blur.setValue(20)
    s._save()
    kept = cfgmod.load(env.cfg_dir)
    assert (kept.theme_material, kept.theme_accent, kept.theme_blur) == ("frosted", "green", 20)
    assert theme.Look.from_config(kept).blur == 20


def test_the_blur_slider_changes_only_the_blur(qtbot, qapp, monkeypatch, ctrl):  # noqa: F811
    from vaultmove.app import blur
    seen = []

    class Fake:
        def __init__(self, _hwnd, radius):
            seen.append(radius)

        def set_radius(self, radius):
            seen.append(radius)

        def follow(self, _visible):
            pass

        def close(self):
            pass
    monkeypatch.setattr(blur, "Blur", Fake)
    monkeypatch.setattr(blur, "on_desktop_switch", lambda _call: None)
    monkeypatch.setattr(material, "_let_through", lambda _w: True)
    monkeypatch.setattr(QApplication, "platformName", lambda: "windows")
    tm = theme.ThemeManager(qapp, False, theme.Look("auto", "glass", "blue"))
    ctrl.show_window()
    usual = seen[-1]
    monkeypatch.setattr(tm, "_apply", lambda *_: pytest.fail("styled every widget again"))
    for n in (0, 25, 100):
        tm.set_look(theme.Look("auto", "glass", "blue", n))
    assert seen[-3] == 0 < seen[-2] < usual < seen[-1]


def test_the_blur_slider_is_only_for_frosted_and_glass(qtbot, qapp):
    from vaultmove.app.appearance import AppearancePanel
    panel = AppearancePanel(theme.Look())
    qtbot.addWidget(panel)
    for kind, on in (("glass", True), ("soft", False), ("frosted", True), ("solid", False)):
        panel.tiles[kind].click()
        assert panel.blur.isEnabled() is on


def test_the_blur_slider_also_works_with_the_desktop_picture(qapp, monkeypatch):
    def stripes(size):
        img = QImage(size, QImage.Format_RGB32)
        img.fill(QColor("#4060a0"))
        p = QPainter(img)
        for x in range(0, img.width(), 80):
            p.fillRect(x, 0, 40, img.height(), QColor("#e0a040"))
        p.end()
        return img
    monkeypatch.setattr(material, "_load", stripes)

    def sharpness(n):       # the steepest step, as a part of the whole range: the tint changes with the blur
        theme.apply(qapp, False, theme.Look("auto", "glass", "blue", n))
        img = material._backdrop.get(QRect(0, 0, 640, 360), "glass", False, theme.color("subtext"))
        row = [img.pixelColor(x, 90).lightnessF() for x in range(60, 260)]
        return max(abs(a - b) for a, b in zip(row, row[1:])) / (max(row) - min(row))
    assert sharpness(0) > .9 > sharpness(50) > sharpness(100)


@pytest.mark.parametrize("dark,kind", LOOKS)
def test_every_look_draws_the_window_and_the_bar_while_scrolled(qtbot, qapp, ctrl, dark, kind):  # noqa: F811
    theme.apply(qapp, dark, theme.Look("auto", kind, "teal"))
    ctrl.show_window()
    w = ctrl.window
    w.resize(760, 520)
    qtbot.waitExposed(w)
    page = w.backup_tab.findChild(PageScroll) or w.backup_tab
    page.verticalScrollBar().setValue(80)
    assert page.verticalScrollBar().value() > 0
    qtbot.wait(60)
    img = w.grab().toImage()
    corner = img.pixelColor(4, img.height() - 4)
    assert (corner.lightnessF() < .5) == dark
    out = os.environ.get("VAULTMOVE_SCREENSHOTS")
    if out:
        os.makedirs(out, exist_ok=True)
        img.save(os.path.join(out, f"look_{kind}_{'dark' if dark else 'light'}.png"))
