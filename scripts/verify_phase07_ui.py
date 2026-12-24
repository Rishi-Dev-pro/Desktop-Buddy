"""Capture real PySide6 UI screenshots for Phase 07 visual inspection."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def main() -> None:
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    else:
        # Native Windows QPA renders crisp system fonts for visual inspection.
        os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    out_dir = REPO_ROOT / "screenshots" / "phase07_ui"
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="db_p7_shots_") as tmp_str:
        tmp = Path(tmp_str)
        app_onboarded = tmp / "onboarded"
        SettingsManager(app_data_dir=app_onboarded).update(
            {
                "onboarding_completed": True,
                "user_name": "Rishi",
                "character_id": "shinobu",
                "character_display_name": "Shinobu",
            }
        )
        ctx = initialize_application(
            argv=["desktop-buddy"],
            app_data_dir=app_onboarded,
            screens_provider=_primary_screens,
        )
        try:
            ctx.open_character_library()
            lib = ctx.character_library
            assert lib is not None
            lib.set_favourites(["shinobu", "lumi", "default_buddy"])
            lib.preview_character("shinobu")
            lib.set_preview_state("waving")
            QApplication.processEvents()
            lib.grab().save(str(out_dir / "character_library_all18.png"), "PNG")

            lib.set_category_filter("demon_slayer")
            lib.seasonal_checkbox.setChecked(True)
            lib.preview_character("obanai")
            lib.set_preview_state("happy")
            QApplication.processEvents()
            lib.grab().save(str(out_dir / "character_library_demon_slayer_xmas.png"), "PNG")
            lib.dismiss()
        finally:
            ctx.close_buddy()
            ctx.main_window.close()
            shutdown_logging()

        # Onboarding screenshots
        app_new = tmp / "new_user"
        ctx2 = initialize_application(
            argv=["desktop-buddy"],
            app_data_dir=app_new,
            screens_provider=_primary_screens,
        )
        ob = ctx2.create_onboarding_window(enable_transitions=False)
        try:
            ob.show()
            ob.handle_next()
            ob.user_name_screen.name_input.setText("Rishi")
            ob.handle_next()
            ob.choose_buddy_screen._option_buttons["shinobu"].click()
            QApplication.processEvents()
            ob.grab().save(str(out_dir / "onboarding_starter_screen.png"), "PNG")

            ob.handle_next()
            ob.handle_next()
            QApplication.processEvents()
            ob.grab().save(str(out_dir / "onboarding_preferences_seasonal.png"), "PNG")
        finally:
            if ob.isVisible():
                ob.close()
            ctx2.close_buddy()
            ctx2.main_window.close()
            shutdown_logging()

    print("Saved Phase 07 screenshots cleanly ->", out_dir)


if __name__ == "__main__":
    main()
