"""Compact floating tabbed control panel for Phase 07 companion utilities."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, time as dt_time

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.core.constants import DEFAULT_BUDDY_DISPLAY_NAME
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    calculate_anchored_popup_position,
    get_qt_screen_bounds,
)
from desktop_buddy.utilities.break_reminder import BreakReminderManager
from desktop_buddy.utilities.focus_session import FocusSessionManager
from desktop_buddy.utilities.models import (
    DEFAULT_FOCUS_PRESETS,
    TIMER_PRESET_MINUTES,
    AlarmEntry,
    FocusPhase,
    TaskItem,
    TaskPriority,
    TimerState,
    UtilitySettings,
    normalize_hhmm,
    normalize_task_priority,
)
from desktop_buddy.utilities.task_manager import TaskManager, TaskValidationError
from desktop_buddy.utilities.timer import (
    AlarmScheduler,
    CountdownTimer,
    TimerValidationError,
    format_duration,
)

TAB_KEYS: tuple[tuple[str, str], ...] = (
    ("timer", "Timer"),
    ("focus", "Focus"),
    ("tasks", "Tasks"),
    ("breaks", "Breaks"),
)

_PANEL_QSS = """
QFrame#utilityPanelCard {
    background-color: #FFF9F2;
    border: 1.5px solid #E5D6C3;
    border-radius: 14px;
}
QLabel {
    color: #4A3728;
    font-family: 'Segoe UI', sans-serif;
}
QCheckBox {
    color: #4A3728;
    font-family: 'Segoe UI', sans-serif;
    font-size: 11px;
    spacing: 5px;
}
QCheckBox:disabled {
    color: #9A8777;
}
QCheckBox::indicator:unchecked {
    width: 13px;
    height: 13px;
    border: 1.5px solid #B8A38E;
    border-radius: 4px;
    background-color: #FFFDF9;
}
QCheckBox::indicator:unchecked:hover {
    border-color: #D97706;
}
QLabel#panelTitle {
    font-size: 12px;
    font-weight: 700;
    color: #4A3728;
}
QLabel#mutedCaption, QLabel#errorLabel {
    font-size: 11px;
}
QLabel#mutedCaption {
    color: #7A6352;
}
QLabel#errorLabel {
    color: #B91C1C;
    font-weight: 600;
}
QLabel#readoutLabel {
    font-size: 24px;
    font-weight: 700;
    color: #2D2118;
    font-family: 'Consolas', 'Segoe UI', monospace;
}
QLabel#statusBadge {
    background-color: #F3E8D8;
    color: #5C4433;
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}
QPushButton#panelCloseBtn {
    background-color: transparent;
    color: #7A6352;
    border: none;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    padding: 2px 6px;
}
QPushButton#panelCloseBtn:hover {
    background-color: #F3E8D8;
    color: #4A3728;
}
QPushButton[role="utilityTab"] {
    background-color: #F6ECE0;
    color: #6B5342;
    border: 1px solid #E5D6C3;
    border-radius: 8px;
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="utilityTab"]:checked {
    background-color: #FFFFFF;
    color: #3D2B1F;
    border-color: #D9A066;
}
QPushButton[role="panelBtn"], QPushButton[role="presetBtn"] {
    background-color: #FFFFFF;
    color: #4A3728;
    border: 1px solid #E5D6C3;
    border-radius: 8px;
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="panelBtn"]:hover, QPushButton[role="presetBtn"]:hover {
    background-color: #FFF4E6;
    border-color: #D9A066;
}
QPushButton[role="panelBtn"]:disabled {
    color: #B6A394;
    background-color: #F8F3ED;
}
QPushButton[role="primaryBtn"] {
    background-color: #D97706;
    color: #FFFFFF;
    border: 1px solid #B45309;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton[role="primaryBtn"]:hover {
    background-color: #B45309;
}
QPushButton[role="primaryBtn"]:disabled {
    background-color: #E7C39A;
    border-color: #DEC19E;
}
QLineEdit, QSpinBox, QComboBox {
    background-color: #FFFFFF;
    color: #3D2B1F;
    border: 1px solid #DFCEBA;
    border-radius: 7px;
    padding: 3px 6px;
    font-size: 11px;
}
QSpinBox:disabled {
    background-color: #F8F3ED;
    color: #9A8777;
}
QSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 15px;
    border-left: 1px solid #DFCEBA;
    border-top-right-radius: 6px;
    background-color: #F6ECE0;
}
QSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 15px;
    border-left: 1px solid #DFCEBA;
    border-top: 1px solid #DFCEBA;
    border-bottom-right-radius: 6px;
    background-color: #F6ECE0;
}
QSpinBox::up-arrow {
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 4px solid #6B5342;
}
QSpinBox::down-arrow {
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 4px solid #6B5342;
}
QComboBox::drop-down {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #DFCEBA;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
    background-color: #F6ECE0;
}
QComboBox::down-arrow {
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid #6B5342;
}
QFrame#subCard {
    background-color: #FFFFFF;
    border: 1px solid #ECE0D1;
    border-radius: 10px;
}
QFrame#alertBanner {
    background-color: #FEF3C7;
    border: 1px solid #F59E0B;
    border-radius: 10px;
}
QScrollArea, QWidget#taskListContainer {
    border: none;
    background-color: transparent;
}
"""


def build_utility_panel_flags(*, always_on_top: bool = True) -> Qt.WindowType:
    """Build frameless compact floating panel flags matching Desktop Buddy popups."""
    flags = (
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Tool
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


class BuddyUtilityPanel(QWidget):
    """Compact tabbed utility hub anchored cleanly beside BuddyWindow."""

    utility_settings_updated = Signal(object)  # dict[str, object] partial settings patch
    panel_closed = Signal()

    def __init__(
        self,
        *,
        timer: CountdownTimer,
        alarm_scheduler: AlarmScheduler,
        focus_manager: FocusSessionManager,
        break_manager: BreakReminderManager,
        task_manager: TaskManager,
        utility_settings: UtilitySettings | None = None,
        buddy_display_name: str = DEFAULT_BUDDY_DISPLAY_NAME,
        always_on_top: bool = True,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._timer = timer
        self._alarms = alarm_scheduler
        self._focus = focus_manager
        self._breaks = break_manager
        self._tasks = task_manager
        self._settings = utility_settings or UtilitySettings()
        self._buddy_display_name = str(buddy_display_name).strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self._always_on_top = bool(always_on_top)
        self._screens_provider = screens_provider or get_qt_screen_bounds

        self._anchor_rect = QRect(0, 0, 128, 128)
        self._active_tab_key = "timer"
        self._editing_task_id: str | None = None
        self._syncing_controls = False
        self._drag_offset = None
        self._manual_moved = False

        self.setObjectName("utilityPanelWindow")
        self.setWindowFlags(build_utility_panel_flags(always_on_top=self._always_on_top))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(360, 418)

        self._tab_buttons: dict[str, QPushButton] = {}
        self._tab_indices: dict[str, int] = {}

        self._build_ui()
        self._connect_managers()
        self.sync_settings(self._settings)
        self._refresh_all()

        # Lightweight 1-second UI refresh timer active ONLY while panel is visible.
        self._ui_refresh_timer = QTimer(self)
        self._ui_refresh_timer.setInterval(1000)
        self._ui_refresh_timer.timeout.connect(self._refresh_live_readouts)

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self._card = QFrame(self)
        self._card.setObjectName("utilityPanelCard")
        self._card.setStyleSheet(_PANEL_QSS)
        root_layout.addWidget(self._card)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(10, 9, 10, 10)
        card_layout.setSpacing(8)

        # Header bar (draggable to reposition panel temporarily)
        self._header_bar = QWidget(self._card)
        header_layout = QHBoxLayout(self._header_bar)
        header_layout.setContentsMargins(2, 0, 0, 0)
        header_layout.setSpacing(6)

        self._title_label = QLabel(f"{self._buddy_display_name} • Utilities", self._header_bar)
        self._title_label.setObjectName("panelTitle")
        header_layout.addWidget(self._title_label, 1)

        self._close_btn = QPushButton("×", self._header_bar)
        self._close_btn.setObjectName("panelCloseBtn")
        self._close_btn.setAccessibleName("Close utilities panel")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.dismiss)
        header_layout.addWidget(self._close_btn)
        card_layout.addWidget(self._header_bar)

        # Compact tab strip
        tab_bar = QWidget(self._card)
        tab_layout = QHBoxLayout(tab_bar)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.setSpacing(5)
        for idx, (key, title) in enumerate(TAB_KEYS):
            btn = QPushButton(title, tab_bar)
            btn.setObjectName(f"utilityTab_{key}")
            btn.setProperty("role", "utilityTab")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, k=key: self.select_tab(k))
            self._tab_buttons[key] = btn
            self._tab_indices[key] = idx
            tab_layout.addWidget(btn)
        card_layout.addWidget(tab_bar)

        self._stack = QStackedWidget(self._card)
        card_layout.addWidget(self._stack, 1)

        self._stack.addWidget(self._build_timer_tab())
        self._stack.addWidget(self._build_focus_tab())
        self._stack.addWidget(self._build_tasks_tab())
        self._stack.addWidget(self._build_breaks_tab())

        self.select_tab("timer")

    def _build_timer_tab(self) -> QWidget:
        page = QWidget(self._stack)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Countdown readout card
        readout_card = QFrame(page)
        readout_card.setObjectName("subCard")
        rc_layout = QVBoxLayout(readout_card)
        rc_layout.setContentsMargins(10, 7, 10, 7)
        rc_layout.setSpacing(3)

        top_row = QHBoxLayout()
        self._timer_label_view = QLabel("Timer", readout_card)
        self._timer_label_view.setObjectName("mutedCaption")
        self._timer_state_badge = QLabel("IDLE", readout_card)
        self._timer_state_badge.setObjectName("statusBadge")
        top_row.addWidget(self._timer_label_view, 1)
        top_row.addWidget(self._timer_state_badge)
        rc_layout.addLayout(top_row)

        self._timer_readout = QLabel("00:00", readout_card)
        self._timer_readout.setObjectName("readoutLabel")
        self._timer_readout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rc_layout.addWidget(self._timer_readout)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(5)
        self._timer_pause_btn = QPushButton("Pause", readout_card)
        self._timer_pause_btn.setProperty("role", "panelBtn")
        self._timer_pause_btn.clicked.connect(self._on_timer_pause_resume)

        self._timer_restart_btn = QPushButton("Restart", readout_card)
        self._timer_restart_btn.setProperty("role", "panelBtn")
        self._timer_restart_btn.clicked.connect(self._timer.restart)

        self._timer_cancel_btn = QPushButton("Cancel", readout_card)
        self._timer_cancel_btn.setProperty("role", "panelBtn")
        self._timer_cancel_btn.clicked.connect(self._timer.cancel)

        self._timer_dismiss_btn = QPushButton("Dismiss", readout_card)
        self._timer_dismiss_btn.setProperty("role", "primaryBtn")
        self._timer_dismiss_btn.clicked.connect(self._timer.dismiss_notification)

        for btn in (
            self._timer_pause_btn,
            self._timer_restart_btn,
            self._timer_cancel_btn,
            self._timer_dismiss_btn,
        ):
            ctrl_row.addWidget(btn)
        rc_layout.addLayout(ctrl_row)
        layout.addWidget(readout_card)

        # 8 preset pills in 4x2 grid
        preset_grid = QGridLayout()
        preset_grid.setSpacing(4)
        self._timer_preset_buttons: dict[int, QPushButton] = {}
        for idx, mins in enumerate(TIMER_PRESET_MINUTES):
            btn = QPushButton(f"{mins}m", page)
            btn.setObjectName(f"timerPreset_{mins}")
            btn.setProperty("role", "presetBtn")
            btn.clicked.connect(lambda _c=False, m=mins: self._start_preset_timer(m))
            self._timer_preset_buttons[mins] = btn
            preset_grid.addWidget(btn, idx // 4, idx % 4)
        layout.addLayout(preset_grid)

        # Custom duration row
        custom_row = QHBoxLayout()
        custom_row.setSpacing(4)
        self._timer_custom_label = QLineEdit(page)
        self._timer_custom_label.setPlaceholderText("Label")
        self._timer_custom_label.setMaxLength(40)
        self._timer_custom_min = QSpinBox(page)
        self._timer_custom_min.setRange(0, 1440)
        self._timer_custom_min.setValue(5)
        self._timer_custom_min.setSuffix("m")
        self._timer_custom_sec = QSpinBox(page)
        self._timer_custom_sec.setRange(0, 59)
        self._timer_custom_sec.setValue(0)
        self._timer_custom_sec.setSuffix("s")
        self._timer_start_custom_btn = QPushButton("Start", page)
        self._timer_start_custom_btn.setProperty("role", "primaryBtn")
        self._timer_start_custom_btn.clicked.connect(self._on_start_custom_timer)
        custom_row.addWidget(self._timer_custom_label, 1)
        custom_row.addWidget(self._timer_custom_min)
        custom_row.addWidget(self._timer_custom_sec)
        custom_row.addWidget(self._timer_start_custom_btn)
        layout.addLayout(custom_row)

        # Inline lifecycle hint + error line
        self._timer_error_label = QLabel("", page)
        self._timer_error_label.setObjectName("errorLabel")
        self._timer_error_label.setVisible(False)
        layout.addWidget(self._timer_error_label)

        hint = QLabel("Timers keep running if buddy is hidden, and stop when app exits.", page)
        hint.setObjectName("mutedCaption")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # Compact Alarms section
        self._alarm_card = QFrame(page)
        alarm_card = self._alarm_card
        alarm_card.setObjectName("subCard")
        al_layout = QVBoxLayout(alarm_card)
        al_layout.setContentsMargins(8, 6, 8, 6)
        al_layout.setSpacing(4)

        al_row = QHBoxLayout()
        al_row.setSpacing(4)
        self._alarm_label_input = QLineEdit(alarm_card)
        self._alarm_label_input.setPlaceholderText("Alarm label")
        self._alarm_label_input.setMaxLength(40)
        self._alarm_mode_combo = QComboBox(alarm_card)
        self._alarm_mode_combo.addItem("In min", "duration")
        self._alarm_mode_combo.addItem("At HH:MM", "clock")
        self._alarm_mode_combo.currentIndexChanged.connect(self._on_alarm_mode_changed)

        self._alarm_minutes_spin = QSpinBox(alarm_card)
        self._alarm_minutes_spin.setRange(1, 1440)
        self._alarm_minutes_spin.setValue(10)
        self._alarm_minutes_spin.setSuffix("m")

        self._alarm_clock_edit = QLineEdit(alarm_card)
        self._alarm_clock_edit.setPlaceholderText("HH:MM")
        self._alarm_clock_edit.setMaxLength(5)
        self._alarm_clock_edit.setFixedWidth(60)
        self._alarm_clock_edit.setVisible(False)

        self._alarm_add_btn = QPushButton("Set", alarm_card)
        self._alarm_add_btn.setProperty("role", "panelBtn")
        self._alarm_add_btn.clicked.connect(self._on_add_alarm)

        al_row.addWidget(self._alarm_label_input, 1)
        al_row.addWidget(self._alarm_mode_combo)
        al_row.addWidget(self._alarm_minutes_spin)
        al_row.addWidget(self._alarm_clock_edit)
        al_row.addWidget(self._alarm_add_btn)
        al_layout.addLayout(al_row)

        self._alarm_list_layout = QVBoxLayout()
        self._alarm_list_layout.setSpacing(3)
        al_layout.addLayout(self._alarm_list_layout)
        layout.addWidget(alarm_card, 1)
        return page

    def _build_focus_tab(self) -> QWidget:
        page = QWidget(self._stack)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        status_card = QFrame(page)
        status_card.setObjectName("subCard")
        sc_layout = QVBoxLayout(status_card)
        sc_layout.setContentsMargins(10, 8, 10, 8)
        sc_layout.setSpacing(4)

        top_row = QHBoxLayout()
        self._focus_phase_badge = QLabel("IDLE", status_card)
        self._focus_phase_badge.setObjectName("statusBadge")
        self._focus_count_label = QLabel("Completed: 0", status_card)
        self._focus_count_label.setObjectName("mutedCaption")
        top_row.addWidget(self._focus_phase_badge)
        top_row.addStretch(1)
        top_row.addWidget(self._focus_count_label)
        sc_layout.addLayout(top_row)

        self._focus_readout = QLabel("25:00", status_card)
        self._focus_readout.setObjectName("readoutLabel")
        self._focus_readout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sc_layout.addWidget(self._focus_readout)

        self._focus_preset_caption = QLabel("Classic (25 / 5)", status_card)
        self._focus_preset_caption.setObjectName("mutedCaption")
        self._focus_preset_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sc_layout.addWidget(self._focus_preset_caption)
        layout.addWidget(status_card)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(5)
        self._focus_preset_combo = QComboBox(page)
        for pid in ("classic", "long_focus", "short_focus", "custom"):
            preset = DEFAULT_FOCUS_PRESETS[pid]
            self._focus_preset_combo.addItem(preset.display_name, pid)
        self._focus_preset_combo.currentIndexChanged.connect(self._on_focus_preset_changed)

        self._focus_custom_min = QSpinBox(page)
        self._focus_custom_min.setRange(1, 240)
        self._focus_custom_min.setSuffix("m focus")
        self._focus_custom_min.valueChanged.connect(self._on_focus_custom_changed)

        self._focus_custom_break = QSpinBox(page)
        self._focus_custom_break.setRange(1, 120)
        self._focus_custom_break.setSuffix("m brk")
        self._focus_custom_break.valueChanged.connect(self._on_focus_custom_changed)

        preset_row.addWidget(self._focus_preset_combo, 1)
        layout.addLayout(preset_row)

        custom_row = QHBoxLayout()
        custom_row.setSpacing(5)
        custom_row.addWidget(self._focus_custom_min, 1)
        custom_row.addWidget(self._focus_custom_break, 1)
        self._focus_auto_check = QCheckBox("Auto next cycle", page)
        custom_row.addWidget(self._focus_auto_check)
        layout.addLayout(custom_row)

        btn_grid = QGridLayout()
        btn_grid.setSpacing(5)
        self._focus_start_btn = QPushButton("Start Focus", page)
        self._focus_start_btn.setProperty("role", "primaryBtn")
        self._focus_start_btn.clicked.connect(self._on_start_focus)

        self._focus_pause_btn = QPushButton("Pause", page)
        self._focus_pause_btn.setProperty("role", "panelBtn")
        self._focus_pause_btn.clicked.connect(self._on_focus_pause_resume)

        self._focus_skip_break_btn = QPushButton("Skip Break", page)
        self._focus_skip_break_btn.setProperty("role", "panelBtn")
        self._focus_skip_break_btn.clicked.connect(
            lambda _c=False: self._focus.skip_break(start_next_focus=True)
        )

        self._focus_next_btn = QPushButton("Next Focus", page)
        self._focus_next_btn.setProperty("role", "panelBtn")
        self._focus_next_btn.clicked.connect(self._focus.start_next_focus)

        self._focus_restart_btn = QPushButton("Restart", page)
        self._focus_restart_btn.setProperty("role", "panelBtn")
        self._focus_restart_btn.clicked.connect(self._focus.restart_session)

        self._focus_end_btn = QPushButton("End Early", page)
        self._focus_end_btn.setProperty("role", "panelBtn")
        self._focus_end_btn.clicked.connect(self._focus.end_early)

        btn_grid.addWidget(self._focus_start_btn, 0, 0)
        btn_grid.addWidget(self._focus_pause_btn, 0, 1)
        btn_grid.addWidget(self._focus_skip_break_btn, 1, 0)
        btn_grid.addWidget(self._focus_next_btn, 1, 1)
        btn_grid.addWidget(self._focus_restart_btn, 2, 0)
        btn_grid.addWidget(self._focus_end_btn, 2, 1)
        layout.addLayout(btn_grid)
        layout.addStretch(1)
        return page

    def _build_tasks_tab(self) -> QWidget:
        page = QWidget(self._stack)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header_row = QHBoxLayout()
        self._tasks_summary_label = QLabel("Done today: 0 • Pending: 0", page)
        self._tasks_summary_label.setObjectName("mutedCaption")
        self._tasks_archive_btn = QPushButton("Archive Past", page)
        self._tasks_archive_btn.setProperty("role", "panelBtn")
        self._tasks_archive_btn.clicked.connect(self._tasks.archive_past_completed)
        header_row.addWidget(self._tasks_summary_label, 1)
        header_row.addWidget(self._tasks_archive_btn)
        layout.addLayout(header_row)

        composer_row = QHBoxLayout()
        composer_row.setSpacing(4)
        self._task_title_edit = QLineEdit(page)
        self._task_title_edit.setPlaceholderText("Add a quick task...")
        self._task_title_edit.setMaxLength(160)
        self._task_title_edit.returnPressed.connect(self._on_submit_task)

        self._task_priority_combo = QComboBox(page)
        self._task_priority_combo.addItem("Norm", TaskPriority.NORMAL.value)
        self._task_priority_combo.addItem("High", TaskPriority.HIGH.value)
        self._task_priority_combo.addItem("Low", TaskPriority.LOW.value)

        self._task_due_edit = QLineEdit(page)
        self._task_due_edit.setPlaceholderText("HH:MM")
        self._task_due_edit.setMaxLength(5)
        self._task_due_edit.setFixedWidth(60)

        self._task_submit_btn = QPushButton("Add", page)
        self._task_submit_btn.setProperty("role", "primaryBtn")
        self._task_submit_btn.clicked.connect(self._on_submit_task)

        self._task_cancel_edit_btn = QPushButton("Cancel", page)
        self._task_cancel_edit_btn.setProperty("role", "panelBtn")
        self._task_cancel_edit_btn.setVisible(False)
        self._task_cancel_edit_btn.clicked.connect(self._cancel_task_edit)

        composer_row.addWidget(self._task_title_edit, 1)
        composer_row.addWidget(self._task_priority_combo)
        composer_row.addWidget(self._task_due_edit)
        composer_row.addWidget(self._task_submit_btn)
        composer_row.addWidget(self._task_cancel_edit_btn)
        layout.addLayout(composer_row)

        self._task_error_label = QLabel("", page)
        self._task_error_label.setObjectName("errorLabel")
        self._task_error_label.setVisible(False)
        layout.addWidget(self._task_error_label)

        self._task_scroll = QScrollArea(page)
        self._task_scroll.setWidgetResizable(True)
        self._task_scroll.viewport().setStyleSheet("background-color: transparent;")
        self._task_list_container = QWidget(self._task_scroll)
        self._task_list_container.setObjectName("taskListContainer")
        self._task_list_container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._task_list_layout = QVBoxLayout(self._task_list_container)
        self._task_list_layout.setContentsMargins(0, 0, 2, 0)
        self._task_list_layout.setSpacing(4)
        self._task_list_layout.addStretch(1)
        self._task_scroll.setWidget(self._task_list_container)
        layout.addWidget(self._task_scroll, 1)
        return page

    def _build_breaks_tab(self) -> QWidget:
        page = QWidget(self._stack)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._break_pending_banner = QFrame(page)
        self._break_pending_banner.setObjectName("alertBanner")
        bp_layout = QVBoxLayout(self._break_pending_banner)
        bp_layout.setContentsMargins(8, 6, 8, 6)
        bp_layout.setSpacing(4)
        self._break_banner_text = QLabel("Time for a quick stretch!", self._break_pending_banner)
        bp_btns = QHBoxLayout()
        self._break_dismiss_btn = QPushButton("Take Break", self._break_pending_banner)
        self._break_dismiss_btn.setProperty("role", "primaryBtn")
        self._break_dismiss_btn.clicked.connect(self._breaks.dismiss)
        self._break_snooze_btn = QPushButton("Snooze", self._break_pending_banner)
        self._break_snooze_btn.setProperty("role", "panelBtn")
        self._break_snooze_btn.clicked.connect(lambda _c=False: self._breaks.snooze())
        bp_btns.addWidget(self._break_dismiss_btn)
        bp_btns.addWidget(self._break_snooze_btn)
        bp_layout.addWidget(self._break_banner_text)
        bp_layout.addLayout(bp_btns)
        self._break_pending_banner.setVisible(False)
        layout.addWidget(self._break_pending_banner)

        streak_card = QFrame(page)
        streak_card.setObjectName("subCard")
        st_layout = QHBoxLayout(streak_card)
        st_layout.setContentsMargins(10, 6, 10, 6)
        self._break_streak_label = QLabel("Active work: 00:00", streak_card)
        self._break_status_badge = QLabel("ON", streak_card)
        self._break_status_badge.setObjectName("statusBadge")
        st_layout.addWidget(self._break_streak_label, 1)
        st_layout.addWidget(self._break_status_badge)
        layout.addWidget(streak_card)

        prefs_card = QFrame(page)
        prefs_card.setObjectName("subCard")
        pr_layout = QGridLayout(prefs_card)
        pr_layout.setContentsMargins(8, 7, 8, 7)
        pr_layout.setSpacing(5)

        self._break_enabled_cb = QCheckBox("Break reminders", prefs_card)
        self._break_during_focus_cb = QCheckBox("Remind in Focus", prefs_card)
        self._dnd_cb = QCheckBox("Do Not Disturb (DND)", prefs_card)
        self._quiet_hours_cb = QCheckBox("Quiet hours", prefs_card)
        self._timer_notif_cb = QCheckBox("Timer buddy bubbles", prefs_card)
        self._focus_notif_cb = QCheckBox("Focus buddy bubbles", prefs_card)
        self._sound_cb = QCheckBox("Gentle completion chime", prefs_card)

        self._break_work_spin = QSpinBox(prefs_card)
        self._break_work_spin.setRange(5, 240)
        self._break_work_spin.setSuffix("m work")
        self._break_len_spin = QSpinBox(prefs_card)
        self._break_len_spin.setRange(1, 60)
        self._break_len_spin.setSuffix("m rest")
        self._break_snooze_spin = QSpinBox(prefs_card)
        self._break_snooze_spin.setRange(1, 60)
        self._break_snooze_spin.setSuffix("m snooze")

        self._quiet_start_edit = QLineEdit(prefs_card)
        self._quiet_start_edit.setPlaceholderText("22:00")
        self._quiet_start_edit.setMaxLength(5)
        self._quiet_start_edit.setFixedWidth(54)

        self._quiet_end_edit = QLineEdit(prefs_card)
        self._quiet_end_edit.setPlaceholderText("07:00")
        self._quiet_end_edit.setMaxLength(5)
        self._quiet_end_edit.setFixedWidth(54)

        pr_layout.addWidget(self._break_enabled_cb, 0, 0)
        pr_layout.addWidget(self._break_during_focus_cb, 0, 1)
        pr_layout.addWidget(self._break_work_spin, 1, 0)
        pr_layout.addWidget(self._break_len_spin, 1, 1)
        pr_layout.addWidget(self._break_snooze_spin, 2, 0)
        pr_layout.addWidget(self._dnd_cb, 2, 1)
        pr_layout.addWidget(self._quiet_hours_cb, 3, 0)

        qh_times = QHBoxLayout()
        qh_times.setSpacing(4)
        qh_times.addWidget(self._quiet_start_edit)
        qh_times.addWidget(QLabel("–", prefs_card))
        qh_times.addWidget(self._quiet_end_edit)
        qh_times.addStretch(1)
        pr_layout.addLayout(qh_times, 3, 1)

        pr_layout.addWidget(self._timer_notif_cb, 4, 0)
        pr_layout.addWidget(self._focus_notif_cb, 4, 1)
        pr_layout.addWidget(self._sound_cb, 5, 0, 1, 2)
        layout.addWidget(prefs_card)

        self._breaks_error_label = QLabel("", page)
        self._breaks_error_label.setObjectName("errorLabel")
        self._breaks_error_label.setVisible(False)
        layout.addWidget(self._breaks_error_label)

        for cb in (
            self._break_enabled_cb,
            self._break_during_focus_cb,
            self._dnd_cb,
            self._quiet_hours_cb,
            self._timer_notif_cb,
            self._focus_notif_cb,
            self._sound_cb,
        ):
            cb.toggled.connect(self._emit_breaks_settings_patch)
        for sp in (self._break_work_spin, self._break_len_spin, self._break_snooze_spin):
            sp.valueChanged.connect(self._emit_breaks_settings_patch)
        self._quiet_start_edit.editingFinished.connect(self._emit_breaks_settings_patch)
        self._quiet_end_edit.editingFinished.connect(self._emit_breaks_settings_patch)

        layout.addStretch(1)
        return page

    def _connect_managers(self) -> None:
        self._timer.state_changed.connect(lambda _s: self._refresh_timer_tab())
        self._timer.tick.connect(lambda _rem: self._refresh_timer_readout())
        self._timer.completed.connect(lambda _lbl: self._refresh_timer_tab())
        self._timer.notification_dismissed.connect(self._refresh_timer_tab)
        self._alarms.alarms_changed.connect(self._refresh_alarms_list)
        self._alarms.alarm_triggered.connect(lambda _entry: self._refresh_alarms_list())

        self._focus.phase_changed.connect(lambda _p: self._refresh_focus_tab())
        self._focus.tick.connect(lambda _rem: self._refresh_focus_tab())
        self._focus.focus_completed.connect(lambda _cnt: self._refresh_focus_tab())
        self._focus.session_ended.connect(self._refresh_focus_tab)

        self._tasks.tasks_changed.connect(self._refresh_tasks_tab)
        self._breaks.status_changed.connect(self._refresh_breaks_tab)
        self._breaks.reminder_triggered.connect(lambda _p: self._refresh_breaks_tab())
        self._breaks.reminder_cleared.connect(self._refresh_breaks_tab)

    # --- Lifecycle & Positioning ---

    def set_buddy_display_name(self, name: str) -> None:
        """Update header label cleanly when user personalizes their buddy's name."""
        cleaned = str(name).strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self._buddy_display_name = cleaned
        self._title_label.setText(f"{cleaned} • Utilities")

    def set_always_on_top(self, enabled: bool) -> None:
        """Synchronize floating utility panel z-order with BuddyWindow."""
        desired = bool(enabled)
        if desired == self._always_on_top:
            return
        was_visible = self.isVisible()
        self._always_on_top = desired
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, desired)
        if was_visible:
            self.show()

    def select_tab(self, tab_key: str) -> None:
        """Switch to the requested utility tab (`timer`, `focus`, `tasks`, `breaks`)."""
        key = tab_key if tab_key in self._tab_indices else "timer"
        self._active_tab_key = key
        for k, btn in self._tab_buttons.items():
            btn.setChecked(k == key)
        self._stack.setCurrentIndex(self._tab_indices[key])
        self._refresh_live_readouts()

    def active_tab(self) -> str:
        """Return currently selected tab key."""
        return self._active_tab_key

    def open_for_anchor(self, anchor_rect: QRect, *, tab_key: str | None = None) -> None:
        """Open panel cleanly anchored near ``anchor_rect`` on the selected tab."""
        self._anchor_rect = QRect(anchor_rect)
        self._manual_moved = False
        if tab_key:
            self.select_tab(tab_key)
        self._refresh_all()
        self._position_near_anchor()
        self.show()
        self.raise_()
        self.activateWindow()
        self._ui_refresh_timer.start()

    def reanchor_to(self, anchor_rect: QRect) -> None:
        """Reposition beside BuddyWindow when visible unless manually dragged away."""
        self._anchor_rect = QRect(anchor_rect)
        if self.isVisible() and not self._manual_moved:
            self._position_near_anchor()

    def dismiss(self) -> None:
        """Hide panel and stop the UI-only readout refresh timer cleanly."""
        self._ui_refresh_timer.stop()
        self.hide()
        self.panel_closed.emit()

    def _position_near_anchor(self) -> None:
        screens = list(self._screens_provider())
        x, y, _ = calculate_anchored_popup_position(
            self._anchor_rect,
            self.size(),
            screens,
            prefer_above=True,
            gap=8,
            margin=8,
        )
        self.move(x, y)

    def sync_settings(self, settings: UtilitySettings) -> None:
        """Sync UI controls cleanly from validated ``UtilitySettings`` without firing saves."""
        self._settings = settings
        self._syncing_controls = True
        try:
            preset_idx = self._focus_preset_combo.findData(settings.default_focus_preset)
            if preset_idx >= 0:
                self._focus_preset_combo.setCurrentIndex(preset_idx)
            self._focus_custom_min.setValue(settings.custom_focus_minutes)
            self._focus_custom_break.setValue(settings.custom_break_minutes)
            self._sync_custom_focus_controls()

            self._break_enabled_cb.setChecked(settings.break_reminder_enabled)
            self._break_during_focus_cb.setChecked(settings.break_allow_during_focus)
            self._break_work_spin.setValue(settings.break_work_interval_minutes)
            self._break_len_spin.setValue(settings.break_duration_minutes)
            self._break_snooze_spin.setValue(settings.break_snooze_minutes)
            self._dnd_cb.setChecked(settings.dnd_enabled)
            self._quiet_hours_cb.setChecked(settings.quiet_hours_enabled)
            self._quiet_start_edit.setText(settings.quiet_hours_start)
            self._quiet_end_edit.setText(settings.quiet_hours_end)
            self._timer_notif_cb.setChecked(settings.timer_notifications_enabled)
            self._focus_notif_cb.setChecked(settings.focus_notifications_enabled)
            self._sound_cb.setChecked(settings.sound_enabled)
        finally:
            self._syncing_controls = False

    def _refresh_all(self) -> None:
        self._refresh_timer_tab()
        self._refresh_alarms_list()
        self._refresh_focus_tab()
        self._refresh_tasks_tab()
        self._refresh_breaks_tab()

    def _refresh_live_readouts(self) -> None:
        if self._active_tab_key == "timer":
            self._refresh_timer_readout()
        elif self._active_tab_key == "focus":
            self._refresh_focus_tab()
        elif self._active_tab_key == "breaks":
            self._refresh_breaks_tab()

    # --- Timer & Alarm Handlers ---

    def _start_preset_timer(self, minutes: int) -> None:
        self._timer_error_label.setVisible(False)
        label = self._timer_custom_label.text().strip() or f"{minutes}m Timer"
        self._timer.start(minutes * 60, label=label)

    def _on_start_custom_timer(self) -> None:
        total_seconds = (self._timer_custom_min.value() * 60) + self._timer_custom_sec.value()
        if total_seconds <= 0:
            self._show_timer_error("Enter a duration greater than 0 seconds.")
            return
        label = self._timer_custom_label.text().strip() or "Custom Timer"
        try:
            self._timer.start(total_seconds, label=label)
        except TimerValidationError as exc:
            self._show_timer_error(str(exc))
            return
        self._timer_error_label.setVisible(False)

    def _on_timer_pause_resume(self) -> None:
        if self._timer.state == TimerState.RUNNING:
            self._timer.pause()
        elif self._timer.state == TimerState.PAUSED:
            self._timer.resume()

    def _show_timer_error(self, msg: str) -> None:
        self._timer_error_label.setText(msg)
        self._timer_error_label.setVisible(True)

    def _on_alarm_mode_changed(self) -> None:
        is_clock = self._alarm_mode_combo.currentData() == "clock"
        self._alarm_minutes_spin.setVisible(not is_clock)
        self._alarm_clock_edit.setVisible(is_clock)

    def _on_add_alarm(self) -> None:
        label = self._alarm_label_input.text().strip() or "Alarm"
        mode = self._alarm_mode_combo.currentData()
        try:
            if mode == "clock":
                hhmm = normalize_hhmm(self._alarm_clock_edit.text(), default=None)
                if hhmm is None:
                    self._show_timer_error("Enter alarm time as 24-hour HH:MM.")
                    return
                hh, mm = (int(x) for x in hhmm.split(":"))
                self._alarms.schedule_clock_alarm(dt_time(hh, mm), label=label)
                self._alarm_clock_edit.clear()
            else:
                mins = self._alarm_minutes_spin.value()
                self._alarms.schedule_duration_alarm(mins * 60, label=label)
        except TimerValidationError as exc:
            self._show_timer_error(str(exc))
            return
        self._timer_error_label.setVisible(False)
        self._alarm_label_input.clear()

    def _refresh_timer_readout(self) -> None:
        self._timer_readout.setText(format_duration(self._timer.remaining_seconds()))

    def _refresh_timer_tab(self) -> None:
        state = self._timer.state
        self._timer_label_view.setText(self._timer.label)
        self._timer_state_badge.setText(state.value.upper())
        self._refresh_timer_readout()

        running = state == TimerState.RUNNING
        paused = state == TimerState.PAUSED
        self._timer_pause_btn.setText("Resume" if paused else "Pause")
        self._timer_pause_btn.setEnabled(running or paused)
        self._timer_restart_btn.setEnabled(self._timer.total_duration_seconds > 0)
        self._timer_cancel_btn.setEnabled(running or paused)
        self._timer_dismiss_btn.setVisible(self._timer.notification_pending)
        self._timer_dismiss_btn.setEnabled(self._timer.notification_pending)

    def _refresh_alarms_list(self) -> None:
        _clear_layout_widgets(self._alarm_list_layout)
        entries: list[AlarmEntry] = [
            *self._alarms.pending_alarms(),
            *self._alarms.active_alarms(),
        ]
        if not entries:
            empty = QLabel("No active alarms.", self._alarm_card)
            empty.setObjectName("mutedCaption")
            self._alarm_list_layout.addWidget(empty)
            return
        for entry in entries[:3]:
            row_w = QWidget(self._alarm_card)
            row = QHBoxLayout(row_w)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(4)
            target_str = datetime.fromtimestamp(entry.trigger_wall_epoch).strftime("%H:%M")
            status = "RINGING!" if entry.fired else f"@{target_str}"
            lbl = QLabel(f"{entry.label} ({status})", row_w)
            btn = QPushButton("Dismiss" if entry.fired else "Cancel", row_w)
            btn.setProperty("role", "primaryBtn" if entry.fired else "panelBtn")
            if entry.fired:
                btn.clicked.connect(lambda _c=False, aid=entry.alarm_id: self._alarms.dismiss_alarm(aid))
            else:
                btn.clicked.connect(lambda _c=False, aid=entry.alarm_id: self._alarms.cancel_alarm(aid))
            row.addWidget(lbl, 1)
            row.addWidget(btn)
            self._alarm_list_layout.addWidget(row_w)

    # --- Focus Session Handlers ---

    def _sync_custom_focus_controls(self) -> None:
        is_custom = self._focus_preset_combo.currentData() == "custom"
        self._focus_custom_min.setEnabled(is_custom)
        self._focus_custom_break.setEnabled(is_custom)

    def _on_focus_preset_changed(self) -> None:
        self._sync_custom_focus_controls()
        if self._syncing_controls:
            return
        preset_id = str(self._focus_preset_combo.currentData() or "classic")
        self.utility_settings_updated.emit({"utility_default_focus_preset": preset_id})

    def _on_focus_custom_changed(self) -> None:
        if self._syncing_controls:
            return
        self.utility_settings_updated.emit(
            {
                "utility_custom_focus_minutes": self._focus_custom_min.value(),
                "utility_custom_break_minutes": self._focus_custom_break.value(),
            }
        )

    def _on_start_focus(self) -> None:
        preset_id = str(self._focus_preset_combo.currentData() or "classic")
        self._focus.start_session(
            preset_id,
            custom_focus_minutes=self._focus_custom_min.value(),
            custom_break_minutes=self._focus_custom_break.value(),
            auto_continue_cycles=self._focus_auto_check.isChecked(),
        )

    def _on_focus_pause_resume(self) -> None:
        if self._focus.phase in {FocusPhase.FOCUS, FocusPhase.BREAK}:
            self._focus.pause()
        elif self._focus.phase == FocusPhase.PAUSED:
            self._focus.resume()

    def _refresh_focus_tab(self) -> None:
        phase = self._focus.phase
        self._focus_phase_badge.setText(phase.value.upper())
        self._focus_count_label.setText(f"Completed: {self._focus.completed_sessions}")
        self._focus_readout.setText(format_duration(self._focus.remaining_seconds()))

        preset = self._focus.active_preset
        if preset is not None:
            self._focus_preset_caption.setText(
                f"{preset.display_name} • {preset.focus_minutes}m / {preset.break_minutes}m"
            )
        else:
            self._focus_preset_caption.setText("Pick a preset and start focusing.")

        in_run = phase in {FocusPhase.FOCUS, FocusPhase.BREAK}
        paused = phase == FocusPhase.PAUSED
        self._focus_pause_btn.setText("Resume" if paused else "Pause")
        self._focus_pause_btn.setEnabled(in_run or paused)
        self._focus_skip_break_btn.setEnabled(phase == FocusPhase.BREAK)
        self._focus_next_btn.setEnabled(phase == FocusPhase.COMPLETED)
        self._focus_restart_btn.setEnabled(preset is not None)
        self._focus_end_btn.setEnabled(phase != FocusPhase.IDLE)

    # --- Tasks Handlers ---

    def _on_submit_task(self) -> None:
        title = self._task_title_edit.text().strip()
        raw_due = self._task_due_edit.text().strip()
        due_time = None
        if raw_due:
            due_time = normalize_hhmm(raw_due, default=None)
            if due_time is None:
                self._show_task_error("Due time must be 24-hour HH:MM (or leave blank).")
                return
        priority = normalize_task_priority(self._task_priority_combo.currentData())

        try:
            if self._editing_task_id:
                self._tasks.edit_task(
                    self._editing_task_id,
                    title=title,
                    priority=priority,
                    due_time=due_time,
                )
            else:
                self._tasks.add_task(title, priority=priority, due_time=due_time)
        except TaskValidationError as exc:
            self._show_task_error(str(exc))
            return

        self._cancel_task_edit()

    def _begin_task_edit(self, task: TaskItem) -> None:
        self._editing_task_id = task.task_id
        self._task_title_edit.setText(task.title)
        prio_idx = self._task_priority_combo.findData(task.priority.value)
        if prio_idx >= 0:
            self._task_priority_combo.setCurrentIndex(prio_idx)
        self._task_due_edit.setText(task.due_time or "")
        self._task_submit_btn.setText("Save")
        self._task_cancel_edit_btn.setVisible(True)
        self._task_error_label.setVisible(False)
        self._task_title_edit.setFocus()

    def _cancel_task_edit(self) -> None:
        self._editing_task_id = None
        self._task_title_edit.clear()
        self._task_due_edit.clear()
        self._task_priority_combo.setCurrentIndex(0)
        self._task_submit_btn.setText("Add")
        self._task_cancel_edit_btn.setVisible(False)
        self._task_error_label.setVisible(False)

    def _show_task_error(self, msg: str) -> None:
        self._task_error_label.setText(msg)
        self._task_error_label.setVisible(True)

    def _refresh_tasks_tab(self) -> None:
        pending = self._tasks.pending_tasks()
        completed_today = self._tasks.completed_tasks()
        done_count = self._tasks.daily_completed_count()
        self._tasks_summary_label.setText(
            f"Done today: {done_count} • Pending: {len(pending)}"
        )

        _clear_layout_widgets(self._task_list_layout, keep_trailing_stretch=True)
        visible_tasks = [*pending, *completed_today]
        if not visible_tasks:
            empty = QLabel("No tasks yet. Add one above!", self._task_list_container)
            empty.setObjectName("mutedCaption")
            self._task_list_layout.insertWidget(0, empty)
            return

        for idx, item in enumerate(visible_tasks):
            row_frame = QFrame(self._task_list_container)
            row_frame.setObjectName("subCard")
            row_layout = QHBoxLayout(row_frame)
            row_layout.setContentsMargins(7, 4, 7, 4)
            row_layout.setSpacing(5)

            cb = QCheckBox(row_frame)
            cb.setChecked(item.completed)
            cb.toggled.connect(lambda _ch, tid=item.task_id: self._tasks.toggle_task(tid))

            meta_parts: list[str] = []
            if item.priority != TaskPriority.NORMAL:
                meta_parts.append(item.priority.value.upper())
            if item.due_time:
                meta_parts.append(item.due_time)
            meta = f" [{' · '.join(meta_parts)}]" if meta_parts else ""
            title_lbl = QLabel(f"{item.title}{meta}", row_frame)
            title_lbl.setWordWrap(True)
            if item.completed:
                title_lbl.setStyleSheet("color: #9A8777; text-decoration: line-through;")

            edit_btn = QPushButton("Edit", row_frame)
            edit_btn.setProperty("role", "panelBtn")
            edit_btn.clicked.connect(lambda _c=False, t=item: self._begin_task_edit(t))

            del_btn = QPushButton("×", row_frame)
            del_btn.setProperty("role", "panelBtn")
            del_btn.clicked.connect(lambda _c=False, tid=item.task_id: self._tasks.delete_task(tid))

            row_layout.addWidget(cb)
            row_layout.addWidget(title_lbl, 1)
            row_layout.addWidget(edit_btn)
            row_layout.addWidget(del_btn)
            self._task_list_layout.insertWidget(idx, row_frame)

    # --- Breaks & Quiet Preferences Handlers ---

    def _emit_breaks_settings_patch(self) -> None:
        if self._syncing_controls:
            return
        start_val = normalize_hhmm(self._quiet_start_edit.text(), default=None)
        end_val = normalize_hhmm(self._quiet_end_edit.text(), default=None)
        if self._quiet_hours_cb.isChecked() and (start_val is None or end_val is None):
            self._breaks_error_label.setText("Quiet hours need valid HH:MM times.")
            self._breaks_error_label.setVisible(True)
            return
        self._breaks_error_label.setVisible(False)
        patch: dict[str, object] = {
            "break_reminder_enabled": self._break_enabled_cb.isChecked(),
            "break_reminder_allow_during_focus": self._break_during_focus_cb.isChecked(),
            "break_reminder_interval_minutes": self._break_work_spin.value(),
            "break_reminder_duration_minutes": self._break_len_spin.value(),
            "break_reminder_snooze_minutes": self._break_snooze_spin.value(),
            "utility_dnd_enabled": self._dnd_cb.isChecked(),
            "utility_quiet_hours_enabled": self._quiet_hours_cb.isChecked(),
            "utility_timer_notifications_enabled": self._timer_notif_cb.isChecked(),
            "utility_focus_notifications_enabled": self._focus_notif_cb.isChecked(),
            "utility_sound_enabled": self._sound_cb.isChecked(),
        }
        if start_val is not None:
            patch["utility_quiet_hours_start"] = start_val
        if end_val is not None:
            patch["utility_quiet_hours_end"] = end_val
        self.utility_settings_updated.emit(patch)

    def _refresh_breaks_tab(self) -> None:
        self._break_streak_label.setText(
            f"Active work: {format_duration(self._breaks.active_work_seconds)}"
        )
        if self._settings.dnd_enabled:
            self._break_status_badge.setText("DND")
        elif self._settings.break_reminder_enabled:
            self._break_status_badge.setText("ON")
        else:
            self._break_status_badge.setText("OFF")

        has_pending = bool(self._breaks.pending_reminder)
        self._break_pending_banner.setVisible(has_pending)
        if has_pending:
            cfg = self._breaks.settings
            self._break_banner_text.setText(
                f"You worked {cfg.break_work_interval_minutes}m — take a {cfg.break_duration_minutes}m break!"
            )
            self._break_snooze_btn.setText(f"Snooze ({cfg.break_snooze_minutes}m)")

    # --- Events & Shutdown ---

    def shutdown(self) -> None:
        """Stop panel refresh timer cleanly during app exit."""
        self._ui_refresh_timer.stop()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if self._header_bar.geometry().contains(pos):
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self._manual_moved = True
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._ui_refresh_timer.stop()
        super().closeEvent(event)


def _clear_layout_widgets(layout: QVBoxLayout, *, keep_trailing_stretch: bool = False) -> None:
    """Safely remove dynamically built child row widgets from a VBoxLayout."""
    stop_count = 1 if keep_trailing_stretch else 0
    while layout.count() > stop_count:
        item = layout.takeAt(0)
        if item is not None:
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
