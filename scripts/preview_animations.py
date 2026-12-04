"""Development-only animation preview harness for Desktop Buddy Phase 03."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.core.application import ApplicationContext, initialize_application
from desktop_buddy.logging.logger import log_shutdown, shutdown_logging


class AnimationPreviewWindow(QWidget):
    """Temporary developer control window to test all Phase 03 animation states."""

    def __init__(self, context: ApplicationContext) -> None:
        super().__init__()
        self._context = context
        self.setWindowTitle("Desktop Buddy — Dev Animation Preview")
        self.setMinimumWidth(340)

        layout = QVBoxLayout(self)

        self.status_label = QLabel(f"State: {context.current_animation_state()}", self)
        layout.addWidget(self.status_label)

        for state in context.available_animations():
            button = QPushButton(f"Trigger: {state}", self)
            button.clicked.connect(lambda _checked=False, s=state: self._trigger(s))
            layout.addWidget(button)

        controls_row = QHBoxLayout()
        pause_btn = QPushButton("Pause", self)
        pause_btn.clicked.connect(context.animation_controller.pause)
        resume_btn = QPushButton("Resume", self)
        resume_btn.clicked.connect(context.animation_controller.resume)
        toggle_vis_btn = QPushButton("Show / Hide", self)
        toggle_vis_btn.clicked.connect(context.toggle_buddy_visibility)
        controls_row.addWidget(pause_btn)
        controls_row.addWidget(resume_btn)
        controls_row.addWidget(toggle_vis_btn)
        layout.addLayout(controls_row)

        speed_row = QHBoxLayout()
        speed_row.addWidget(QLabel("Speed:", self))
        speed_box = QComboBox(self)
        for label, value in [("0.5x", 0.5), ("1.0x", 1.0), ("1.5x", 1.5), ("2.0x", 2.0)]:
            speed_box.addItem(label, value)
        speed_box.setCurrentIndex(1)
        speed_box.currentIndexChanged.connect(
            lambda idx: context.animation_controller.set_speed(float(speed_box.itemData(idx)))
        )
        speed_row.addWidget(speed_box)
        layout.addLayout(speed_row)

        context.animation_controller.state_changed.connect(
            lambda s: self.status_label.setText(f"State: {s}")
        )

    def _trigger(self, state: str) -> None:
        self._context.set_animation_state(state, force=True)

    def closeEvent(self, event) -> None:
        self._context.close_buddy()
        super().closeEvent(event)


def main(argv: Sequence[str] | None = None) -> int:
    """Launch Mochi with either an interactive dev preview panel or automatic state cycle."""
    parser = argparse.ArgumentParser(description="Dev preview for Desktop Buddy animations")
    parser.add_argument("--cycle", action="store_true", help="Automatically cycle through all states")
    args = parser.parse_args(list(argv) if argv is not None else None)

    context = initialize_application(argv=sys.argv)
    exit_code = 0
    try:
        context.show_buddy()
        preview = AnimationPreviewWindow(context)
        preview.show()

        if args.cycle:
            states = list(context.available_animations())
            idx = 0

            def _next() -> None:
                nonlocal idx
                if idx < len(states):
                    context.set_animation_state(states[idx], force=True)
                    idx += 1
                else:
                    preview.close()

            timer = QTimer(preview)
            timer.setInterval(1200)
            timer.timeout.connect(_next)
            timer.start()

        exit_code = int(context.qt_app.exec())
        return exit_code
    finally:
        context.animation_controller.shutdown()
        log_shutdown(exit_code=exit_code, app_logger=context.logger)
        shutdown_logging()


if __name__ == "__main__":
    raise SystemExit(main())
