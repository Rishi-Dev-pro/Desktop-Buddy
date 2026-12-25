"""Compact floating two-way companion Chat panel with dynamic mood & Busy mode controls."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QCloseEvent, QHideEvent, QKeyEvent, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.core.constants import DEFAULT_BUDDY_DISPLAY_NAME
from desktop_buddy.interaction.history import InteractionRecord
from desktop_buddy.interaction.mood import CompanionMood
from desktop_buddy.interaction.tracker import (
    SUPPORTED_BUSY_DURATIONS_MINUTES,
    BusyStatus,
)
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    calculate_anchored_popup_position,
    get_qt_screen_bounds,
)
from desktop_buddy.ui.theme import (
    FONT_STACK,
    WINTER_CHARACTER_ACCENTS,
    FrostHairlineDivider,
    WinterFrame,
    WinterPalette,
    draw_winter_icon,
    winter_scrollbar_qss,
)

_CHARACTER_ACCENTS = WINTER_CHARACTER_ACCENTS

_MOOD_LABELS: dict[str, tuple[str, str]] = {
    CompanionMood.HAPPY.value: ("Happy", WinterPalette.PINE_LIGHT),
    CompanionMood.EXCITED.value: ("Excited", WinterPalette.WARM_GOLD),
    CompanionMood.CURIOUS.value: ("Curious", WinterPalette.ICY_CYAN),
    CompanionMood.CALM.value: ("Calm", WinterPalette.FROSTED_BLUE),
    CompanionMood.SHY.value: ("Shy", WinterPalette.CRIMSON_LIGHT),
    CompanionMood.SLEEPY.value: ("Sleepy", WinterPalette.SOFT_LAVENDER),
    CompanionMood.BORED.value: ("Bored", WinterPalette.MUTED_STARLIGHT),
    CompanionMood.SAD.value: ("A little sad", WinterPalette.FROSTED_BLUE),
    CompanionMood.PLAYFUL.value: ("Playful", WinterPalette.ICY_CYAN),
    CompanionMood.FRUSTRATED.value: ("Waiting quietly", WinterPalette.WARM_GOLD),
}

_P = WinterPalette
_CHAT_QSS = f"""
QFrame#chatWindowCard {{
    background-color: {_P.DEEP_WINTER_BLUE};
    border: 1.5px solid {_P.BORDER_BRIGHT};
    border-radius: 18px;
}}
QLabel#chatNameLabel {{
    color: {_P.SNOW_WHITE};
    font-family: {FONT_STACK};
    font-size: 14px;
    font-weight: 700;
    background: transparent;
}}
QLabel#chatMoodBadge {{
    font-family: {FONT_STACK};
    font-size: 11px;
    font-weight: 700;
    border-radius: 9px;
    padding: 2px 8px;
}}
QFrame#busyBanner {{
    background-color: {_P.WARN_BG};
    border: 1px solid {_P.WARN_BORDER};
    border-radius: 10px;
}}
QLabel#busyBannerLabel {{
    color: {_P.WARM_GOLD};
    font-family: {FONT_STACK};
    font-size: 11px;
    font-weight: 600;
    background: transparent;
}}
QPushButton[role="chatHeaderBtn"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.FROSTED_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 9px;
    padding: 4px 9px;
    font-family: {FONT_STACK};
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="chatHeaderBtn"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.ICY_CYAN};
    color: {_P.SNOW_WHITE};
}}
QPushButton[role="bubbleSpeakBtn"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.FROSTED_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 10px;
    padding: 3px;
}}
QPushButton[role="bubbleSpeakBtn"]:hover {{
    background-color: {_P.FROST_SELECTED};
    border-color: {_P.ICY_CYAN};
}}
QPushButton[role="bubbleSpeakBtn"]:disabled {{
    background-color: {_P.MIDNIGHT_NAVY};
    border-color: {_P.BORDER_FROST};
    color: {_P.MUTED_STARLIGHT};
}}
QPushButton#chatCloseBtn {{
    background: transparent;
    color: {_P.FROSTED_BLUE};
    border: none;
    border-radius: 11px;
    font-size: 15px;
    font-weight: 700;
}}
QPushButton#chatCloseBtn:hover {{
    color: {_P.SNOW_WHITE};
    background-color: {_P.FROST_HOVER};
}}
QScrollArea#chatMessagesScroll, QWidget#chatMessagesContainer {{
    background: transparent;
    border: none;
}}
QFrame#busyDrawer {{
    background-color: {_P.FROST_ELEVATED};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 12px;
}}
QPushButton[role="busyChip"] {{
    background-color: {_P.MIDNIGHT_NAVY};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 8px;
    padding: 4px 8px;
    font-family: {FONT_STACK};
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="busyChip"]:hover {{
    background-color: {_P.FROST_SELECTED};
    border-color: {_P.ICY_CYAN};
    color: {_P.ICY_CYAN};
}}
QPushButton[role="quickChip"] {{
    background-color: {_P.FROST_CHIP};
    color: {_P.FROSTED_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 9px;
    padding: 3px 9px;
    font-family: {FONT_STACK};
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="quickChip"]:hover {{
    background-color: {_P.FROST_SELECTED};
    border-color: {_P.WARM_GOLD};
    color: {_P.WARM_GOLD};
}}
QLineEdit#chatInputEdit {{
    background-color: {_P.FROST_INPUT};
    color: {_P.SNOW_WHITE};
    border: 1.5px solid {_P.BORDER_FROST};
    border-radius: 12px;
    padding: 7px 11px;
    font-family: {FONT_STACK};
    font-size: 12px;
}}
QLineEdit#chatInputEdit:focus {{
    border-color: {_P.ICY_CYAN};
}}
QPushButton#chatSendBtn {{
    background-color: {_P.PRIMARY_BG};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.PRIMARY_BORDER};
    border-radius: 11px;
    padding: 7px 14px;
    font-family: {FONT_STACK};
    font-size: 12px;
    font-weight: 700;
}}
QPushButton#chatSendBtn:hover {{
    background-color: {_P.PRIMARY_HOVER};
}}
QPushButton#chatSendBtn:disabled {{
    background-color: {_P.PRIMARY_DISABLED_BG};
    border-color: {_P.BORDER_FROST};
    color: {_P.PRIMARY_DISABLED_FG};
}}
""" + winter_scrollbar_qss()


def build_chat_window_flags(*, always_on_top: bool = True) -> Qt.WindowType:
    """Floating translucent window allowing direct text input cleanly without taskbar clutter."""
    flags = (
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Tool
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


class BuddyChatWindow(QWidget):
    """Attractive compact two-way conversation window anchored cleanly near BuddyWindow."""

    message_submitted = Signal(str)
    busy_duration_selected = Signal(object)  # int | None (None = until turned off)
    busy_cancelled = Signal()
    history_clear_requested = Signal()
    user_typing_in_chat = Signal()
    user_typing_in_chat_stopped = Signal()
    chat_visibility_changed = Signal(bool)
    speak_requested = Signal(str)
    stop_speech_requested = Signal()
    speech_mode_changed = Signal(str)

    def __init__(
        self,
        *,
        character_id: str = "default_buddy",
        buddy_display_name: str = DEFAULT_BUDDY_DISPLAY_NAME,
        mood: CompanionMood | str = CompanionMood.HAPPY,
        always_on_top: bool = True,
        enable_animations: bool = True,
        reply_delay_ms: int = 160,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._character_id = character_id
        self._buddy_display_name = buddy_display_name.strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self._mood_value = str(getattr(mood, "value", mood) or CompanionMood.HAPPY.value)
        self._always_on_top = bool(always_on_top)
        self._enable_animations = bool(enable_animations)
        self._reply_delay_ms = max(0, int(reply_delay_ms))
        self._screens_provider = screens_provider or get_qt_screen_bounds
        self._anchor_rect = QRect(0, 0, 160, 160)
        self._bubble_widgets: list[QWidget] = []
        self._speak_buttons: list[QPushButton] = []
        self._voice_available: bool = True
        self._voice_enabled: bool = True
        self._voice_is_speaking: bool = False
        self._voice_queued_count: int = 0
        self._voice_speech_mode: str = "off"
        self._busy_buttons: dict[int | None, QPushButton] = {}
        self._fade_anim: QPropertyAnimation | None = None
        self._pending_reply_text: str | None = None
        self._pending_reply_character_id: str | None = None
        self._auto_scroll_pending: bool = False

        self.setObjectName("buddyChatWindow")
        self.setWindowFlags(build_chat_window_flags(always_on_top=self._always_on_top))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setMinimumSize(340, 410)
        self.resize(378, 468)
        self.setStyleSheet(_CHAT_QSS)

        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity_effect)

        self._reply_timer = QTimer(self)
        self._reply_timer.setSingleShot(True)
        self._reply_timer.timeout.connect(self._flush_pending_reply)
        self._scroll_finish_timer = QTimer(self)
        self._scroll_finish_timer.setSingleShot(True)
        self._scroll_finish_timer.timeout.connect(self._finish_auto_scroll)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = WinterFrame(self, show_motif=False)
        self.card.setObjectName("chatWindowCard")
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(12, 10, 12, 12)
        card_layout.setSpacing(7)

        # 1. Header: Avatar + Name + Mood indicator + Busy button + Clear + Close
        header_row = QHBoxLayout()
        header_row.setSpacing(8)

        self.avatar_label = QLabel(self.card)
        self.avatar_label.setObjectName("chatAvatarLabel")
        self.avatar_label.setFixedSize(40, 40)
        self.avatar_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_label.setStyleSheet(
            f"background-color: {WinterPalette.MIDNIGHT_NAVY}; border: 1.5px solid {WinterPalette.BORDER_BRIGHT}; border-radius: 20px;"
        )
        header_row.addWidget(self.avatar_label)

        identity_col = QVBoxLayout()
        identity_col.setContentsMargins(0, 0, 0, 0)
        identity_col.setSpacing(2)

        self.name_label = QLabel(self._buddy_display_name, self.card)
        self.name_label.setObjectName("chatNameLabel")
        identity_col.addWidget(self.name_label)

        self.mood_badge = QLabel("Happy", self.card)
        self.mood_badge.setObjectName("chatMoodBadge")
        self.mood_badge.setSizePolicy(self.mood_badge.sizePolicy().horizontalPolicy(), self.mood_badge.sizePolicy().verticalPolicy())
        identity_col.addWidget(self.mood_badge, 0, Qt.AlignmentFlag.AlignLeft)
        header_row.addLayout(identity_col, 1)

        self.busy_toggle_btn = QPushButton("I'm busy", self.card)
        self.busy_toggle_btn.setObjectName("chatBusyBtn")
        self.busy_toggle_btn.setProperty("role", "chatHeaderBtn")
        self.busy_toggle_btn.setAccessibleName("I am busy right now")
        self.busy_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.busy_toggle_btn.clicked.connect(self.toggle_busy_drawer)
        header_row.addWidget(self.busy_toggle_btn)

        self.clear_btn = QPushButton("Clear", self.card)
        self.clear_btn.setObjectName("chatClearBtn")
        self.clear_btn.setProperty("role", "chatHeaderBtn")
        self.clear_btn.setAccessibleName("Clear conversation history")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.history_clear_requested.emit)
        header_row.addWidget(self.clear_btn)

        self.close_btn = QPushButton("×", self.card)
        self.close_btn.setObjectName("chatCloseBtn")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setAccessibleName("Close chat panel")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.dismiss)
        header_row.addWidget(self.close_btn)
        card_layout.addLayout(header_row)
        card_layout.addWidget(FrostHairlineDivider(self.card))

        # 2. Active Busy Banner (non-intrusive status + manual cancel)
        self.busy_banner = QFrame(self.card)
        self.busy_banner.setObjectName("busyBanner")
        banner_layout = QHBoxLayout(self.busy_banner)
        banner_layout.setContentsMargins(10, 5, 8, 5)
        banner_layout.setSpacing(6)
        self.busy_banner_label = QLabel("Quietly waiting...", self.busy_banner)
        self.busy_banner_label.setObjectName("busyBannerLabel")
        self.cancel_busy_btn = QPushButton("I'm back", self.busy_banner)
        self.cancel_busy_btn.setObjectName("chatCancelBusyBtn")
        self.cancel_busy_btn.setProperty("role", "busyChip")
        self.cancel_busy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_busy_btn.clicked.connect(self.busy_cancelled.emit)
        banner_layout.addWidget(self.busy_banner_label, 1)
        banner_layout.addWidget(self.cancel_busy_btn)
        self.busy_banner.setVisible(False)
        card_layout.addWidget(self.busy_banner)

        # 3. Expandable "I'm busy right now" duration choices drawer
        self.busy_drawer = QFrame(self.card)
        self.busy_drawer.setObjectName("busyDrawer")
        drawer_layout = QVBoxLayout(self.busy_drawer)
        drawer_layout.setContentsMargins(10, 8, 10, 8)
        drawer_layout.setSpacing(6)
        drawer_title = QLabel("Take your time! Pause interruptions for:", self.busy_drawer)
        drawer_title.setStyleSheet(f"color: {WinterPalette.FROSTED_BLUE}; font-size: 11px; font-weight: 600; background: transparent;")
        drawer_layout.addWidget(drawer_title)

        row1 = QHBoxLayout()
        row1.setSpacing(5)
        row2 = QHBoxLayout()
        row2.setSpacing(5)
        for idx, mins in enumerate(SUPPORTED_BUSY_DURATIONS_MINUTES):
            label = "Until I turn it off" if mins is None else f"{mins} min"
            btn = QPushButton(label, self.busy_drawer)
            btn.setObjectName("busyDuration_until_off" if mins is None else f"busyDuration_{mins}m")
            btn.setProperty("role", "busyChip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, m=mins: self._choose_busy_duration(m))
            self._busy_buttons[mins] = btn
            (row1 if idx < 3 else row2).addWidget(btn)
        drawer_layout.addLayout(row1)
        drawer_layout.addLayout(row2)
        self.busy_drawer.setVisible(False)
        card_layout.addWidget(self.busy_drawer)

        # 4. Scrollable messages area with thoughtful empty state & typing indicator
        self.scroll_area = QScrollArea(self.card)
        self.scroll_area.setObjectName("chatMessagesScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        self.messages_container = QWidget(self.scroll_area)
        self.messages_container.setObjectName("chatMessagesContainer")
        self.messages_layout = QVBoxLayout(self.messages_container)
        self.messages_layout.setContentsMargins(2, 4, 4, 4)
        self.messages_layout.setSpacing(8)

        self.empty_state_label = QLabel("", self.messages_container)
        self.empty_state_label.setObjectName("chatEmptyState")
        self.empty_state_label.setWordWrap(True)
        self.empty_state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state_label.setStyleSheet(
            f"color: {WinterPalette.FROSTED_BLUE}; background-color: {WinterPalette.FROST_ELEVATED}; "
            f"border: 1px dashed {WinterPalette.BORDER_BRIGHT}; "
            "border-radius: 13px; padding: 16px; font-size: 12px;"
        )
        self.messages_layout.addWidget(self.empty_state_label)
        self.messages_layout.addStretch(1)

        self.scroll_area.setWidget(self.messages_container)
        self.scroll_area.verticalScrollBar().rangeChanged.connect(self._on_scroll_range_changed)
        card_layout.addWidget(self.scroll_area, 1)

        # Subtle typing indicator & compact companion voice bar
        voice_status_row = QHBoxLayout()
        voice_status_row.setSpacing(6)
        self.voice_mode_btn = QPushButton("Voice: Off", self.card)
        self.voice_mode_btn.setObjectName("chatVoiceModeBtn")
        self.voice_mode_btn.setProperty("role", "quickChip")
        self.voice_mode_btn.setIcon(draw_winter_icon("speak", size=12))
        self.voice_mode_btn.setIconSize(QSize(12, 12))
        self.voice_mode_btn.setAccessibleName("Cycle automatic companion speech mode")
        self.voice_mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_mode_btn.clicked.connect(self._cycle_speech_mode)
        voice_status_row.addWidget(self.voice_mode_btn)

        self.typing_indicator_label = QLabel("", self.card)
        self.typing_indicator_label.setObjectName("chatTypingIndicator")
        self.typing_indicator_label.setStyleSheet(
            f"color: {WinterPalette.ICY_CYAN}; font-size: 11px; font-style: italic; background: transparent; padding-left: 4px;"
        )
        self.typing_indicator_label.setVisible(False)
        voice_status_row.addWidget(self.typing_indicator_label)
        voice_status_row.addStretch(1)

        self.stop_speech_btn = QPushButton("Stop", self.card)
        self.stop_speech_btn.setObjectName("chatStopSpeechBtn")
        self.stop_speech_btn.setProperty("role", "chatHeaderBtn")
        self.stop_speech_btn.setIcon(draw_winter_icon("stop_speak", size=12))
        self.stop_speech_btn.setIconSize(QSize(12, 12))
        self.stop_speech_btn.setAccessibleName("Stop companion voice playback")
        self.stop_speech_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_speech_btn.clicked.connect(self.stop_speech_requested.emit)
        self.stop_speech_btn.setVisible(False)
        voice_status_row.addWidget(self.stop_speech_btn)
        card_layout.addLayout(voice_status_row)

        # 5. Quick starter chips for zero-friction conversation
        chips_row = QHBoxLayout()
        chips_row.setSpacing(5)
        self._quick_chips: list[QPushButton] = []
        for idx, (label, prompt) in enumerate(
            (
                ("How are you?", "How are you feeling right now?"),
                ("Had a win!", "Yay! I had a great win today!"),
                ("Tired...", "Feeling a bit tired today..."),
            )
        ):
            chip = QPushButton(label, self.card)
            chip.setObjectName(f"chatQuickChip_{idx}")
            chip.setProperty("role", "quickChip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, text=prompt: self._submit_text(text))
            self._quick_chips.append(chip)
            chips_row.addWidget(chip)
        chips_row.addStretch(1)
        card_layout.addLayout(chips_row)

        # 6. Keyboard-friendly input box & Send button
        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.input_edit = QLineEdit(self.card)
        self.input_edit.setObjectName("chatInputEdit")
        self.input_edit.setPlaceholderText(f"Message {self._buddy_display_name}...")
        self.input_edit.setAccessibleName("Message companion")
        self.input_edit.setMaxLength(280)
        self.input_edit.textChanged.connect(self._on_input_changed)
        self.input_edit.textEdited.connect(self._on_user_text_edited)
        self.input_edit.returnPressed.connect(self.send_current_input)

        self.send_btn = QPushButton("Send", self.card)
        self.send_btn.setObjectName("chatSendBtn")
        self.send_btn.setEnabled(False)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self.send_current_input)

        input_row.addWidget(self.input_edit, 1)
        input_row.addWidget(self.send_btn)
        card_layout.addLayout(input_row)

        self._refresh_empty_state_text()
        self.set_mood(self._mood_value)

    @property
    def always_on_top(self) -> bool:
        return self._always_on_top

    @property
    def busy_buttons(self) -> dict[int | None, QPushButton]:
        return dict(self._busy_buttons)

    @property
    def message_count(self) -> int:
        return len(self._bubble_widgets)

    def set_reply_delay_ms(self, delay_ms: int) -> None:
        self._reply_delay_ms = max(0, int(delay_ms))

    def set_animations_enabled(self, enabled: bool) -> None:
        self._enable_animations = bool(enabled)

    def set_always_on_top(self, enabled: bool) -> None:
        desired = bool(enabled)
        if desired == self._always_on_top:
            return
        self._always_on_top = desired
        was_vis = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, desired)
        if was_vis:
            self.show()

    def cancel_pending_reply(self) -> None:
        """Stop any pending reply typing timer or waiting indicator before switching buddies."""
        self._reply_timer.stop()
        self._pending_reply_text = None
        self._pending_reply_character_id = None
        self.typing_indicator_label.setVisible(False)

    def set_character(
        self,
        *,
        character_id: str,
        display_name: str,
        avatar_pixmap: QPixmap | None = None,
    ) -> None:
        """Update character avatar, exact display name, and accent tint cleanly."""
        target_id = character_id or "default_buddy"
        if target_id != self._character_id:
            self.cancel_pending_reply()
        self._character_id = target_id
        self._buddy_display_name = str(display_name).strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self.name_label.setText(self._buddy_display_name)
        self.input_edit.setPlaceholderText(f"Message {self._buddy_display_name}...")
        self._refresh_empty_state_text()
        if avatar_pixmap is not None and not avatar_pixmap.isNull():
            scaled = avatar_pixmap.scaled(
                32,
                32,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.avatar_label.setPixmap(scaled)
        else:
            self.avatar_label.setPixmap(QPixmap())
        self.set_mood(self._mood_value)

    def set_mood(self, mood: CompanionMood | str) -> None:
        """Update visible mood badge cleanly matching current companion mood."""
        val = str(getattr(mood, "value", mood) or CompanionMood.CALM.value).strip().lower()
        self._mood_value = val
        label, fallback_fg = _MOOD_LABELS.get(val, (val.capitalize(), WinterPalette.ICY_CYAN))
        _, border_hex, pill_bg, fg_hex = _CHARACTER_ACCENTS.get(
            self._character_id, _CHARACTER_ACCENTS["default_buddy"]
        )
        self.mood_badge.setText(f"Mood: {label}")
        self.mood_badge.setStyleSheet(
            f"background-color: {pill_bg}; color: {fg_hex or fallback_fg}; border: 1px solid {border_hex}; "
            "border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
        )

    def update_busy_status(self, status: BusyStatus) -> None:
        """Update non-intrusive Busy status banner cleanly."""
        if not status.active:
            self.busy_banner.setVisible(False)
            self.busy_toggle_btn.setText("I'm busy")
            return
        rem_s = status.remaining_seconds()
        if rem_s is None:
            self.busy_banner_label.setText("Quietly waiting • Until you turn it off")
        else:
            mins = max(1, int((rem_s + 59) // 60))
            self.busy_banner_label.setText(f"Quietly waiting • ~{mins} min left")
        self.busy_banner.setVisible(True)
        self.busy_toggle_btn.setText("Busy...")

    def toggle_busy_drawer(self) -> None:
        self.busy_drawer.setVisible(not self.busy_drawer.isVisible())

    def _choose_busy_duration(self, minutes: int | None) -> None:
        self.busy_drawer.setVisible(False)
        self.busy_duration_selected.emit(minutes)

    def load_history_records(self, records: Sequence[InteractionRecord]) -> None:
        """Populate existing history bubbles cleanly without duplicating items."""
        self.clear_bubbles_ui()
        for rec in records[-20:]:
            speaker = "user" if rec.speaker == "user" else "buddy"
            self.append_bubble(speaker=speaker, text=rec.message)
        self._scroll_to_bottom()

    def clear_bubbles_ui(self) -> None:
        """Remove rendered message bubbles and restore empty prompt safely."""
        self.cancel_pending_reply()
        for widget in self._bubble_widgets:
            self.messages_layout.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        self._bubble_widgets.clear()
        self._speak_buttons.clear()
        self.empty_state_label.setVisible(True)

    def append_bubble(self, *, speaker: str, text: str) -> None:
        """Append one rounded user or companion bubble cleanly and scroll down."""
        clean_text = str(text or "").strip()
        if not clean_text:
            return
        self.empty_state_label.setVisible(False)

        row_widget = QWidget(self.messages_container)
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)

        bubble = QFrame(row_widget)
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(10, 7, 10, 7)
        bubble_layout.setSpacing(2)

        lbl = QLabel(clean_text, bubble)
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lbl.setMaximumWidth(232)

        if speaker == "user":
            bubble.setObjectName("userChatBubble")
            bubble.setStyleSheet(
                f"QFrame#userChatBubble {{ background-color: {WinterPalette.PRIMARY_BG}; "
                f"border: 1px solid {WinterPalette.PRIMARY_BORDER}; border-radius: 14px; }}"
            )
            lbl.setStyleSheet(
                f"color: {WinterPalette.SNOW_WHITE}; font-family: {FONT_STACK}; font-size: 12px; background: transparent;"
            )
            row_layout.addStretch(1)
            row_layout.addWidget(bubble)
        else:
            bg_hex, border_hex, _, _ = _CHARACTER_ACCENTS.get(
                self._character_id, _CHARACTER_ACCENTS["default_buddy"]
            )
            bubble.setObjectName("buddyChatBubble")
            bubble.setStyleSheet(
                f"QFrame#buddyChatBubble {{ background-color: {bg_hex}; border: 1px solid {border_hex}; border-radius: 14px; }}"
            )
            lbl.setStyleSheet(
                f"color: {WinterPalette.SNOW_WHITE}; font-family: {FONT_STACK}; font-size: 12px; background: transparent;"
            )
            speak_btn = QPushButton(row_widget)
            speak_btn.setObjectName("bubbleSpeakBtn")
            speak_btn.setProperty("role", "bubbleSpeakBtn")
            speak_btn.setIcon(draw_winter_icon("speak", size=13))
            speak_btn.setIconSize(QSize(13, 13))
            speak_btn.setFixedSize(24, 24)
            speak_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            speak_btn.setAccessibleName("Speak companion message")
            speak_btn.clicked.connect(lambda _c=False, msg=clean_text: self.speak_requested.emit(msg))
            self._apply_speak_button_state(speak_btn)
            self._speak_buttons.append(speak_btn)
            row_layout.addWidget(bubble)
            row_layout.addSpacing(5)
            row_layout.addWidget(speak_btn, 0, Qt.AlignmentFlag.AlignBottom)
            row_layout.addStretch(1)

        bubble_layout.addWidget(lbl)
        insert_idx = max(0, self.messages_layout.count() - 1)
        self.messages_layout.insertWidget(insert_idx, row_widget)
        self._bubble_widgets.append(row_widget)
        self._scroll_to_bottom()

    def set_waiting_for_reply(self, waiting: bool, note: str = "") -> None:
        """Show subtle non-blocking thinking indicator while waiting for an online reply."""
        if waiting:
            self.typing_indicator_label.setText(note or f"{self._buddy_display_name} is replying...")
            self.typing_indicator_label.setVisible(True)
        else:
            if not self._pending_reply_text:
                self.typing_indicator_label.setVisible(False)

    def show_fallback_notice(self, fallback_reason: str) -> None:
        """Inform user briefly when an online reply fell back to local offline mode."""
        clean = str(fallback_reason or "").strip().replace("_", " ")
        if not clean:
            return
        self.typing_indicator_label.setText(f"Offline fallback active ({clean})")
        self.typing_indicator_label.setVisible(True)

    def display_companion_reply(self, text: str) -> None:
        """Show subtle typing indicator briefly before landing companion bubble (or immediate)."""
        clean_text = str(text or "").strip()
        if not clean_text:
            return
        if self._reply_delay_ms <= 0:
            self.typing_indicator_label.setVisible(False)
            self.append_bubble(speaker="buddy", text=clean_text)
            return
        self._pending_reply_text = clean_text
        self._pending_reply_character_id = self._character_id
        self.typing_indicator_label.setText(f"{self._buddy_display_name} is replying...")
        self.typing_indicator_label.setVisible(True)
        self._reply_timer.start(self._reply_delay_ms)

    def _flush_pending_reply(self) -> None:
        self.typing_indicator_label.setVisible(False)
        target_cid = self._pending_reply_character_id
        text = self._pending_reply_text
        self._pending_reply_text = None
        self._pending_reply_character_id = None
        if text and (target_cid is None or target_cid == self._character_id):
            self.append_bubble(speaker="buddy", text=text)

    def send_current_input(self) -> None:
        text = self.input_edit.text().strip()
        if not text:
            return
        self.input_edit.clear()
        self._submit_text(text)

    def _submit_text(self, text: str) -> None:
        clean = str(text or "").strip()
        if not clean:
            return
        self.user_typing_in_chat_stopped.emit()
        self.append_bubble(speaker="user", text=clean)
        self.message_submitted.emit(clean)

    def _on_input_changed(self, text: str) -> None:
        self.send_btn.setEnabled(bool(text.strip()))

    def _on_user_text_edited(self, text: str) -> None:
        if text.strip():
            self.user_typing_in_chat.emit()
        else:
            self.user_typing_in_chat_stopped.emit()

    def _apply_speak_button_state(self, btn: QPushButton) -> None:
        can_speak = self._voice_available and self._voice_enabled
        btn.setEnabled(can_speak)
        if not self._voice_available:
            btn.setToolTip("Offline TTS voices unavailable on this device")
        elif not self._voice_enabled:
            btn.setToolTip("Companion speech is disabled in Settings")
        else:
            btn.setToolTip("Speak this message aloud")

    def _cycle_speech_mode(self) -> None:
        order = ("off", "replies_only", "all")
        try:
            idx = order.index(self._voice_speech_mode)
        except ValueError:
            idx = 0
        next_mode = order[(idx + 1) % len(order)]
        self.set_voice_state(speech_mode=next_mode)
        self.speech_mode_changed.emit(next_mode)

    def _refresh_voice_mode_button(self) -> None:
        labels = {
            "off": "Voice: Off",
            "replies_only": "Voice: Replies",
            "all": "Voice: All",
        }
        tips = {
            "off": "Automatic speech is OFF (click to speak replies automatically)",
            "replies_only": "Automatic speech speaks replies to your messages (click to also speak pokes & greetings)",
            "all": "Automatic speech speaks replies, pokes & greetings unless Quiet/Busy/DND (click to turn Off)",
        }
        self.voice_mode_btn.setText(labels.get(self._voice_speech_mode, "Voice: Off"))
        can_use = self._voice_available and self._voice_enabled
        self.voice_mode_btn.setEnabled(can_use)
        if not self._voice_available:
            self.voice_mode_btn.setToolTip("Offline Windows TTS voices unavailable on this device")
        elif not self._voice_enabled:
            self.voice_mode_btn.setToolTip("Companion speech is disabled in Settings")
        else:
            self.voice_mode_btn.setToolTip(tips.get(self._voice_speech_mode, tips["off"]))

    def set_voice_state(
        self,
        *,
        voice_available: bool | None = None,
        voice_enabled: bool | None = None,
        is_speaking: bool | None = None,
        queued_count: int | None = None,
        speech_mode: str | None = None,
    ) -> None:
        """Synchronize manual speak buttons, speech mode chip, and Stop playback button cleanly."""
        if voice_available is not None:
            self._voice_available = bool(voice_available)
        if voice_enabled is not None:
            self._voice_enabled = bool(voice_enabled)
        if is_speaking is not None:
            self._voice_is_speaking = bool(is_speaking)
        if queued_count is not None:
            self._voice_queued_count = max(0, int(queued_count))
        if speech_mode is not None:
            norm = str(speech_mode).strip().lower()
            if norm in {"off", "replies_only", "all"}:
                self._voice_speech_mode = norm

        for btn in self._speak_buttons:
            self._apply_speak_button_state(btn)
        self._refresh_voice_mode_button()

        active = self._voice_is_speaking or self._voice_queued_count > 0
        self.stop_speech_btn.setVisible(active)
        self.stop_speech_btn.setText(
            f"Stop ({self._voice_queued_count})" if self._voice_queued_count > 0 else "Stop"
        )

    def _refresh_empty_state_text(self) -> None:
        self.empty_state_label.setText(
            f"Say hi to {self._buddy_display_name}!\n"
            "Chat about your day, celebrate small wins, or tap \"I'm busy\" when you need quiet focus."
        )

    def _on_scroll_range_changed(self, _minimum: int, maximum: int) -> None:
        if self._auto_scroll_pending:
            self.scroll_area.verticalScrollBar().setValue(maximum)

    def _finish_auto_scroll(self) -> None:
        if self._auto_scroll_pending:
            sb = self.scroll_area.verticalScrollBar()
            sb.setValue(sb.maximum())
            self._auto_scroll_pending = False

    def _scroll_to_bottom(self) -> None:
        self._auto_scroll_pending = True
        sb = self.scroll_area.verticalScrollBar()
        sb.setValue(sb.maximum())
        self._scroll_finish_timer.start(50)

    def open_for_anchor(self, anchor_rect: QRect) -> None:
        """Position cleanly near ``anchor_rect``, focus input box, and scroll to newest."""
        self._anchor_rect = QRect(anchor_rect)
        self.reposition_near_anchor(self._anchor_rect)
        if self._enable_animations:
            self._opacity_effect.setOpacity(0.0)
            self.show()
            self.raise_()
            self.activateWindow()
            anim = QPropertyAnimation(self._opacity_effect, b"opacity", self)
            anim.setDuration(150)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._fade_anim = anim
            anim.start()
        else:
            self._opacity_effect.setOpacity(1.0)
            self.show()
            self.raise_()
            self.activateWindow()
        self.input_edit.setFocus()
        self._scroll_to_bottom()
        self.chat_visibility_changed.emit(True)

    def reposition_near_anchor(self, anchor_rect: QRect) -> None:
        self._anchor_rect = QRect(anchor_rect)
        screens = list(self._screens_provider())
        x, y, _ = calculate_anchored_popup_position(
            self._anchor_rect,
            self.size(),
            screens,
            prefer_above=True,
            gap=10,
            margin=10,
        )
        self.move(x, y)

    def dismiss(self) -> None:
        self.user_typing_in_chat_stopped.emit()
        self._reply_timer.stop()
        if self._pending_reply_text:
            self._flush_pending_reply()
        self.busy_drawer.setVisible(False)
        self.hide()

    def cleanup(self) -> None:
        self._reply_timer.stop()
        self._scroll_finish_timer.stop()
        if self._fade_anim is not None:
            self._fade_anim.stop()
            self._fade_anim = None

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.chat_visibility_changed.emit(False)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.cleanup()
        super().closeEvent(event)
