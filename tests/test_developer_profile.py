"""Developer profile details on the About page and their OS link hand-off."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication

from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import APP_NAME, DEFAULT_CHARACTER_ID
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui import settings_window as settings_window_module
from desktop_buddy.ui.positioning import ScreenBounds
from desktop_buddy.ui.settings_window import (
    DEVELOPER_EMAIL,
    DEVELOPER_INSTAGRAM_URL,
    DEVELOPER_LINKEDIN_URL,
    DEVELOPER_NAME,
    DEVELOPER_ROLE,
)


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _make_context(tmp_path: Path):
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Jordan",
            "character_id": DEFAULT_CHARACTER_ID,
            "character_display_name": "Mochi",
        }
    )
    return initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )


def test_about_page_shows_developer_profile_and_routes_contact_clicks(tmp_path: Path, monkeypatch) -> None:
    """About tab lists the exact developer details and each control passes its own target URL."""
    context = _make_context(tmp_path)
    try:
        context.show_buddy()
        sw = context.settings_window
        assert sw is not None

        sw.select_tab("about")
        QApplication.processEvents()

        labels_text = "\n".join(label.text() for label in sw.findChildren(type(sw.developer_name_label)))
        assert APP_NAME in labels_text
        assert sw.developer_name_label.text() == DEVELOPER_NAME
        assert sw.developer_role_label.text() == DEVELOPER_ROLE

        assert sw.developer_links == {
            "Email": f"mailto:{DEVELOPER_EMAIL}",
            "LinkedIn": DEVELOPER_LINKEDIN_URL,
            "Instagram": DEVELOPER_INSTAGRAM_URL,
        }
        assert sw.developer_link_buttons["Email"].text() == DEVELOPER_EMAIL
        assert sw.developer_link_buttons["LinkedIn"].toolTip() == DEVELOPER_LINKEDIN_URL
        assert sw.developer_link_buttons["Instagram"].toolTip() == DEVELOPER_INSTAGRAM_URL

        clicked: list[str] = []
        monkeypatch.setattr(sw, "open_external_link", lambda url: clicked.append(url) or True)

        for label in ("Email", "LinkedIn", "Instagram"):
            button = sw.developer_link_buttons[label]
            assert button.isHidden() is False
            assert button.isEnabled() is True
            # Keyboard users must be able to reach and activate the link.
            assert button.focusPolicy() != Qt.FocusPolicy.NoFocus
            button.click()

        assert clicked == [
            f"mailto:{DEVELOPER_EMAIL}",
            DEVELOPER_LINKEDIN_URL,
            DEVELOPER_INSTAGRAM_URL,
        ]
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()


def test_open_external_link_uses_os_handler_and_reports_failure(tmp_path: Path, monkeypatch) -> None:
    """Links go through QDesktopServices.openUrl, and a refused hand-off shows the error pill."""
    context = _make_context(tmp_path)

    class _RecordingDesktopServices:
        opened: ClassVar[list[str]] = []
        result = True

        @staticmethod
        def openUrl(url) -> bool:
            _RecordingDesktopServices.opened.append(url.toString())
            return _RecordingDesktopServices.result

    try:
        context.show_buddy()
        sw = context.settings_window
        assert sw is not None
        monkeypatch.setattr(settings_window_module, "QDesktopServices", _RecordingDesktopServices)

        assert sw.open_external_link(f"mailto:{DEVELOPER_EMAIL}") is True
        assert sw.open_external_link(DEVELOPER_LINKEDIN_URL) is True
        assert sw.open_external_link(DEVELOPER_INSTAGRAM_URL) is True
        assert _RecordingDesktopServices.opened == [
            f"mailto:{DEVELOPER_EMAIL}",
            DEVELOPER_LINKEDIN_URL,
            DEVELOPER_INSTAGRAM_URL,
        ]

        _RecordingDesktopServices.result = False
        assert sw.open_external_link(DEVELOPER_LINKEDIN_URL) is False
        assert sw.status_pill.objectName() == "statusWarningPill"
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()
