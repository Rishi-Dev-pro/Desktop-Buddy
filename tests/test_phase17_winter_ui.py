"""Phase 17 tests for the unified Anime Winter Wonderland UI/UX transformation."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.core.application import (
    _get_or_create_qt_application,
    initialize_application,
)
from desktop_buddy.core.constants import DEFAULT_SETTINGS, ONLINE_INTELLIGENCE_ENABLED
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.onboarding.controller import OnboardingController
from desktop_buddy.onboarding.window import OnboardingWindow
from desktop_buddy.ui.theme import (
    WINTER_CHARACTER_ACCENTS,
    SnowfallOverlay,
    WinterFrame,
    WinterPalette,
)


def _relative_luminance(hex_color: str) -> float:
    raw = hex_color.lstrip("#")
    r, g, b = (int(raw[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = _relative_luminance(fg_hex)
    l2 = _relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def test_winter_palette_wcag_aa_contrast_and_character_accents() -> None:
    """Primary and secondary winter text colors must meet WCAG AA (>= 4.5:1)."""
    pairs = [
        (WinterPalette.SNOW_WHITE, WinterPalette.MIDNIGHT_NAVY),
        (WinterPalette.SNOW_WHITE, WinterPalette.DEEP_WINTER_BLUE),
        (WinterPalette.SNOW_WHITE, WinterPalette.FROST_ELEVATED),
        (WinterPalette.SNOW_WHITE, WinterPalette.PRIMARY_BG),
        (WinterPalette.FROSTED_BLUE, WinterPalette.DEEP_WINTER_BLUE),
        (WinterPalette.MUTED_STARLIGHT, WinterPalette.DEEP_WINTER_BLUE),
        (WinterPalette.ICY_CYAN, WinterPalette.DEEP_WINTER_BLUE),
        (WinterPalette.WARM_GOLD, WinterPalette.DEEP_WINTER_BLUE),
        (WinterPalette.OK_FG, WinterPalette.OK_BG),
        (WinterPalette.ERR_FG, WinterPalette.ERR_BG),
    ]
    for fg, bg in pairs:
        ratio = _contrast_ratio(fg, bg)
        assert ratio >= 4.5, f"Contrast below WCAG AA for {fg} on {bg}: {ratio:.2f}"

    assert len(WINTER_CHARACTER_ACCENTS) == 18
    for cid, (bubble_bg, bubble_border, badge_bg, badge_fg) in WINTER_CHARACTER_ACCENTS.items():
        assert _contrast_ratio(WinterPalette.SNOW_WHITE, bubble_bg) >= 4.5, cid
        assert _contrast_ratio(badge_fg, badge_bg) >= 4.5, cid
        assert bubble_border.startswith("#")


def test_snowfall_overlay_stops_timer_when_hidden_or_reduced() -> None:
    """SnowfallOverlay must hold 0 Hz when hidden or animations_enabled=False."""
    qt_app: QApplication = _get_or_create_qt_application([])
    frame = WinterFrame()
    frame.resize(300, 200)
    overlay = SnowfallOverlay(frame, animations_enabled=True)
    overlay.setGeometry(0, 0, 300, 200)

    assert not overlay._timer.isActive()
    frame.show()
    qt_app.processEvents()
    assert overlay._timer.isActive()

    overlay.set_animations_enabled(False)
    assert not overlay._timer.isActive()

    overlay.set_animations_enabled(True)
    assert overlay._timer.isActive()

    frame.hide()
    qt_app.processEvents()
    assert not overlay._timer.isActive()
    frame.close()


def test_winter_ui_screens_render_and_preserve_safety_defaults(
    tmp_path: Path,
) -> None:
    """All themed screens render cleanly while keeping seasonal Christmas outfits OFF and offline-only."""
    assert DEFAULT_SETTINGS["seasonal_appearance_enabled"] is False
    assert ONLINE_INTELLIGENCE_ENABLED is False

    ctx = initialize_application(
        argv=[],
        app_data_dir=tmp_path / "appdata",
        character_id="shinobu",
    )
    try:
        assert ctx.character_library is not None
        assert not ctx.character_library.seasonal_checkbox.isChecked()

        ctx.main_window.show()
        ctx.buddy_window.show()
        ctx.chat_window.set_animations_enabled(False)
        ctx.chat_window.open_for_anchor(ctx.buddy_window.geometry())
        ctx.character_library.open_for_anchor(ctx.buddy_window.geometry())
        ctx.interaction_menu.open_for_anchor(ctx.buddy_window.geometry())
        ctx.utility_panel.open_for_anchor(ctx.buddy_window.geometry(), tab_key="focus")
        assert ctx.settings_window is not None
        ctx.settings_window.show()
        ctx.speech_bubble.set_animations_enabled(False)
        ctx.speech_bubble.show_message("Frosty check", ctx.buddy_window.geometry(), duration_ms=5000)

        ob_ctrl = OnboardingController(
            settings_manager=ctx.settings_manager,
            character_registry=ctx.character_registry,
        )
        ob_win = OnboardingWindow(
            ob_ctrl,
            animation_controller=ctx.animation_controller,
            enable_transitions=False,
        )
        ob_win.show()
        assert not ob_win.preferences_screen.seasonal_appearance_cb.isChecked()

        ctx.qt_app.processEvents()

        for widget in (
            ctx.main_window,
            ctx.buddy_window,
            ctx.chat_window,
            ctx.character_library,
            ctx.interaction_menu,
            ctx.utility_panel,
            ctx.settings_window,
            ctx.speech_bubble,
            ob_win,
        ):
            pm = widget.grab()
            assert not pm.isNull()
            assert pm.width() > 20 and pm.height() > 20

        ob_win._finished_cleanly = True
        ob_win.close()
        ctx.settings_window.close()
        ctx.speech_bubble.hide()
        ctx.utility_panel.hide()
        ctx.interaction_menu.hide()
        ctx.character_library.hide()
        ctx.chat_window.hide()
        ctx.buddy_window.hide()
        ctx.main_window.hide()
    finally:
        ctx._shutdown_runtime_components()
        shutdown_logging()
