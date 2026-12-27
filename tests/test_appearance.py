"""Settings > Appearance: every look stays readable, shows at once, and is only kept on Save."""

import itertools
import os

import pytest

pytest.importorskip("PySide6")

from PySide6.QtGui import QColor, QImage  # noqa: E402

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


def test_the_tint_is_worked_out_with_the_cards_the_theme_draws():
    for dark in (False, True):
        for kind in ("frosted", "glass"):
            c = theme.build_tokens(theme.Look("auto", kind, "blue"), dark)["card"]
            assert c.startswith("rgba(255,255,255")


def test_unknown_values_in_the_settings_file_fall_back():
    cfg = cfgmod.Config()
    cfg.theme_mode, cfg.theme_material, cfg.theme_accent = "sepia", "marble", "#zzzzzz"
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
    assert (theme.look().material, theme.look().accent) == ("glass", "pink")
    s.reject()
    assert theme.look() == before
    assert ctrl.cfg.theme_material == "solid"

    s = SettingsDialog(ctrl, ctrl.window)
    qtbot.addWidget(s)
    s.appearance.tiles["frosted"].click()
    s.appearance.swatches["green"].click()
    s._save()
    kept = cfgmod.load(env.cfg_dir)
    assert (kept.theme_material, kept.theme_accent) == ("frosted", "green")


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
