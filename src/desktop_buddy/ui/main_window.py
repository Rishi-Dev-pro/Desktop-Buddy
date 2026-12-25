"""Anime Winter Wonderland main application window cleanly preserving PySide6 lifecycle."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QResizeEvent
from PySide6.QtWidgets import QLabel, QMainWindow, QVBoxLayout, QWidget

from desktop_buddy.core.constants import APP_NAME, APP_VERSION, DEFAULT_SETTINGS
from desktop_buddy.ui.theme import (
    FONT_STACK,
    FrostHairlineDivider,
    SnowfallOverlay,
    WinterFrame,
    WinterPalette,
    draw_winter_icon,
)


def _coerce_dimension(value: Any, fallback: int, minimum: int = 240) -> int:
    """Safely convert a configured window dimension to a positive integer."""
    if isinstance(value, bool):
        return fallback
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return fallback
    return parsed if parsed >= minimum else fallback


class MainWindow(QMainWindow):
    """Art-directed Winter Wonderland desktop sanctuary window hosting companion metadata."""

    def __init__(
        self,
        settings: Mapping[str, Any] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        config = settings or DEFAULT_SETTINGS

        width = _coerce_dimension(
            config.get("window_width"),
            int(DEFAULT_SETTINGS["window_width"]),
            minimum=320,
        )
        height = _coerce_dimension(
            config.get("window_height"),
            int(DEFAULT_SETTINGS["window_height"]),
            minimum=220,
        )
        reduced_fx = bool(config.get("reduced_visual_effects", False))

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(320, 220)
        self.resize(width, height)

        P = WinterPalette
        self.setStyleSheet(
            f"""
            QMainWindow {{
                background-color: {P.MIDNIGHT_NAVY};
            }}
            QFrame#welcomeContainer {{
                background-color: {P.DEEP_WINTER_BLUE};
                border: 1px solid {P.BORDER_FROST};
                border-radius: 16px;
            }}
            QLabel#titleLabel {{
                color: {P.SNOW_WHITE};
                font-family: {FONT_STACK};
                background: transparent;
            }}
            QLabel#versionLabel {{
                color: {P.WARM_GOLD};
                font-family: {FONT_STACK};
                font-weight: 700;
                background: transparent;
            }}
            QLabel#welcomeLabel {{
                color: {P.FROSTED_BLUE};
                font-family: {FONT_STACK};
                font-size: 13px;
                background: transparent;
            }}
            """
        )

        outer = QWidget(self)
        outer_layout = QVBoxLayout(outer)
        outer_layout.setContentsMargins(12, 12, 12, 12)
        self.setCentralWidget(outer)

        central_widget = WinterFrame(outer, show_motif=True)
        central_widget.setObjectName("welcomeContainer")
        outer_layout.addWidget(central_widget)

        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(28, 26, 28, 26)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        emblem = QLabel(central_widget)
        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emblem.setPixmap(draw_winter_icon("snowflake", size=34).pixmap(34, 34))
        layout.addWidget(emblem)

        self.title_label = QLabel(APP_NAME, central_widget)
        self.title_label.setObjectName("titleLabel")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        self.title_label.setFont(title_font)

        self.version_label = QLabel(f"Version {APP_VERSION}  •  Winter Companion", central_widget)
        self.version_label.setObjectName("versionLabel")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_font = QFont()
        version_font.setPointSize(10)
        self.version_label.setFont(version_font)

        self.welcome_label = QLabel(
            "Welcome to Desktop Buddy — your anime winter companion is active on the desktop.\n"
            "Click your companion to chat, switch characters, or customize settings.",
            central_widget,
        )
        self.welcome_label.setObjectName("welcomeLabel")
        self.welcome_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.welcome_label.setWordWrap(True)

        layout.addWidget(self.title_label)
        layout.addWidget(self.version_label)
        layout.addWidget(FrostHairlineDivider(central_widget))
        layout.addWidget(self.welcome_label)

        self._snowfall = SnowfallOverlay(central_widget, animations_enabled=not reduced_fx)
        self._snowfall.setGeometry(central_widget.rect())
        self._central_card = central_widget

    def set_animations_enabled(self, enabled: bool) -> None:
        self._snowfall.set_animations_enabled(enabled)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_central_card") and hasattr(self, "_snowfall"):
            self._snowfall.setGeometry(self._central_card.rect())
