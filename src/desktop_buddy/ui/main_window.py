"""Minimal Phase 01 welcome window verifying PySide6 GUI initialization."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QMainWindow, QVBoxLayout, QWidget

from desktop_buddy.core.constants import APP_NAME, APP_VERSION, DEFAULT_SETTINGS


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
    """Temporary Phase 01 main window displaying Desktop Buddy welcome state."""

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

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(320, 220)
        self.resize(width, height)

        central_widget = QWidget(self)
        central_widget.setObjectName("welcomeContainer")
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(APP_NAME, central_widget)
        self.title_label.setObjectName("titleLabel")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        self.title_label.setFont(title_font)

        self.version_label = QLabel(f"Version {APP_VERSION}", central_widget)
        self.version_label.setObjectName("versionLabel")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_font = QFont()
        version_font.setPointSize(10)
        self.version_label.setFont(version_font)

        self.welcome_label = QLabel(
            "Welcome to Desktop Buddy!\n"
            "Phase 01 foundation is initialized and ready.",
            central_widget,
        )
        self.welcome_label.setObjectName("welcomeLabel")
        self.welcome_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.welcome_label.setWordWrap(True)

        layout.addWidget(self.title_label)
        layout.addWidget(self.version_label)
        layout.addWidget(self.welcome_label)
