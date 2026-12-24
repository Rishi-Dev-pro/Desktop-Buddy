"""Compact floating two-way companion Chat panel with dynamic mood & Busy mode controls."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, Qt, QTimer, Signal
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

_CHARACTER_ACCENTS: dict[str, tuple[str, str, str]] = {
    # character_id -> (buddy_bubble_bg, buddy_bubble_border, mood_pill_bg)
    "default_buddy": ("#FFF4EA", "#F3D3B8", "#FEF3C7"),
    "byte": ("#EEF2FF", "#C7D2FE", "#E0E7FF"),
    "bubbles": ("#ECFEFF", "#A5F3FC", "#CFFAFE"),
    "boo": ("#F5F3FF", "#DDD6FE", "#EDE9FE"),
    "cutie_gadhi": ("#FDF2F8", "#FBCFE8", "#FCE7F3"),
    "snowman": ("#EFF6FF", "#BFDBFE", "#DBEAFE"),
    "minecraft_steve": ("#ECFEFF", "#67E8F9", "#CFFAFE"),
    "shinobu": ("#F5F3FF", "#C4B5FD", "#EDE9FE"),
    "mitsuri": ("#FDF2F8", "#F9A8D4", "#FCE7F3"),
    "obanai": ("#F4F4F5", "#D4D4D8", "#E4E4E7"),
    "giyu": ("#EFF6FF", "#93C5FD", "#DBEAFE"),
    "tanjiro": ("#ECFDF5", "#6EE7B7", "#D1FAE5"),
    "nezuko": ("#FFF1F2", "#FDA4AF", "#FFE4E6"),
    "yuki": ("#F0F9FF", "#BAE6FD", "#E0F2FE"),
    "ginger": ("#FEF3C7", "#FCD34D", "#FDE68A"),
    "peppermint": ("#FFF1F2", "#FDA4AF", "#FFE4E6"),
    "lumi": ("#F0F9FF", "#BAE6FD", "#E0F2FE"),
    "holly": ("#FEF2F2", "#FCA5A5", "#FEE2E2"),
}

_MOOD_LABELS: dict[str, tuple[str, str]] = {
    CompanionMood.HAPPY.value: ("Happy", "#166534"),
    CompanionMood.EXCITED.value: ("Excited", "#9A3412"),
    CompanionMood.CURIOUS.value: ("Curious", "#3730A3"),
    CompanionMood.CALM.value: ("Calm", "#0F766E"),
    CompanionMood.SHY.value: ("Shy", "#9D174D"),
    CompanionMood.SLEEPY.value: ("Sleepy", "#4338CA"),
    CompanionMood.BORED.value: ("Bored", "#6B7280"),
    CompanionMood.SAD.value: ("A little sad", "#1D4ED8"),
    CompanionMood.PLAYFUL.value: ("Playful", "#0369A1"),
    CompanionMood.FRUSTRATED.value: ("Waiting quietly", "#92400E"),
}

_CHAT_QSS = """
QFrame#chatWindowCard {
    background-color: #FFFDF9;
    border: 1.5px solid #E5D6C3;
    border-radius: 18px;
}
QLabel#chatNameLabel {
    color: #1E1B2E;
    font-family: "Segoe UI", sans-serif;
    font-size: 14px;
    font-weight: 700;
    background: transparent;
}
QLabel#chatMoodBadge {
    font-family: "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 700;
    border-radius: 9px;
    padding: 2px 8px;
}
QFrame#busyBanner {
    background-color: #FEF3C7;
    border: 1px solid #FDE68A;
    border-radius: 10px;
}
QLabel#busyBannerLabel {
    color: #92400E;
    font-family: "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
    background: transparent;
}
QPushButton[role="chatHeaderBtn"] {
    background-color: #FFF5EA;
    color: #4A3728;
    border: 1px solid #E5D6C3;
    border-radius: 9px;
    padding: 4px 8px;
    font-family: "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="chatHeaderBtn"]:hover {
    background-color: #FDE8D0;
    border-color: #D9A066;
}
QPushButton#chatCloseBtn {
    background: transparent;
    color: #6B6478;
    border: none;
    border-radius: 11px;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#chatCloseBtn:hover {
    color: #1E1B2E;
    background-color: #F3E8D8;
}
QScrollArea#chatMessagesScroll, QWidget#chatMessagesContainer {
    background: transparent;
    border: none;
}
QFrame#busyDrawer {
    background-color: #FFF8F0;
    border: 1px solid #EFE0CE;
    border-radius: 12px;
}
QPushButton[role="busyChip"] {
    background-color: #FFFFFF;
    color: #3F3A4D;
    border: 1px solid #E5D6C3;
    border-radius: 8px;
    padding: 4px 8px;
    font-family: "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="busyChip"]:hover {
    background-color: #EEF2FF;
    border-color: #A5B4FC;
    color: #312E81;
}
QPushButton[role="quickChip"] {
    background-color: #FFF7ED;
    color: #5C4433;
    border: 1px solid #F3D3B8;
    border-radius: 9px;
    padding: 3px 8px;
    font-family: "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="quickChip"]:hover {
    background-color: #FFEDD5;
    border-color: #D97706;
}
QLineEdit#chatInputEdit {
    background-color: #FFFFFF;
    color: #1E1B2E;
    border: 1.5px solid #E5D6C3;
    border-radius: 12px;
    padding: 7px 11px;
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
}
QLineEdit#chatInputEdit:focus {
    border-color: #6366F1;
}
QPushButton#chatSendBtn {
    background-color: #4F46E5;
    color: #FFFFFF;
    border: none;
    border-radius: 11px;
    padding: 7px 14px;
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#chatSendBtn:hover {
    background-color: #4338CA;
}
QPushButton#chatSendBtn:disabled {
    background-color: #C7D2FE;
    color: #EEF2FF;
}
"""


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
        self._busy_buttons: dict[int | None, QPushButton] = {}
        self._fade_anim: QPropertyAnimation | None = None
        self._pending_reply_text: str | None = None
        self._pending_reply_character_id: str | None = None
        self._auto_scroll_pending: bool = False

        self.setObjectName("buddyChatWindow")
        self.setWindowFlags(build_chat_window_flags(always_on_top=self._always_on_top))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setMinimumSize(320, 410)
        self.resize(352, 462)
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

        self.card = QFrame(self)
        self.card.setObjectName("chatWindowCard")
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(12, 10, 12, 12)
        card_layout.setSpacing(8)

        # 1. Header: Avatar + Name + Mood indicator + Busy button + Clear + Close
        header_row = QHBoxLayout()
        header_row.setSpacing(8)

        self.avatar_label = QLabel(self.card)
        self.avatar_label.setObjectName("chatAvatarLabel")
        self.avatar_label.setFixedSize(40, 40)
        self.avatar_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_label.setStyleSheet(
            "background-color: #FFF4EA; border: 1px solid #E5D6C3; border-radius: 20px;"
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
        drawer_title.setStyleSheet("color: #4A3728; font-size: 11px; font-weight: 600; background: transparent;")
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
            "color: #7B7489; background-color: #FFF8F0; border: 1px dashed #E5D6C3; "
            "border-radius: 12px; padding: 14px; font-size: 12px;"
        )
        self.messages_layout.addWidget(self.empty_state_label)
        self.messages_layout.addStretch(1)

        self.scroll_area.setWidget(self.messages_container)
        self.scroll_area.verticalScrollBar().rangeChanged.connect(self._on_scroll_range_changed)
        card_layout.addWidget(self.scroll_area, 1)

        # Subtle typing indicator while companion composes reply
        self.typing_indicator_label = QLabel("", self.card)
        self.typing_indicator_label.setObjectName("chatTypingIndicator")
        self.typing_indicator_label.setStyleSheet(
            "color: #7C6F64; font-size: 11px; font-style: italic; background: transparent; padding-left: 4px;"
        )
        self.typing_indicator_label.setVisible(False)
        card_layout.addWidget(self.typing_indicator_label)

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
        label, fg_hex = _MOOD_LABELS.get(val, (val.capitalize(), "#3730A3"))
        _, border_hex, pill_bg = _CHARACTER_ACCENTS.get(
            self._character_id, _CHARACTER_ACCENTS["default_buddy"]
        )
        self.mood_badge.setText(f"Mood: {label}")
        self.mood_badge.setStyleSheet(
            f"background-color: {pill_bg}; color: {fg_hex}; border: 1px solid {border_hex}; "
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
                "QFrame#userChatBubble { background-color: #4F46E5; border-radius: 14px; }"
            )
            lbl.setStyleSheet("color: #FFFFFF; font-size: 12px; background: transparent;")
            row_layout.addStretch(1)
            row_layout.addWidget(bubble)
        else:
            bg_hex, border_hex, _ = _CHARACTER_ACCENTS.get(
                self._character_id, _CHARACTER_ACCENTS["default_buddy"]
            )
            bubble.setObjectName("buddyChatBubble")
            bubble.setStyleSheet(
                f"QFrame#buddyChatBubble {{ background-color: {bg_hex}; border: 1px solid {border_hex}; border-radius: 14px; }}"
            )
            lbl.setStyleSheet("color: #1E1B2E; font-size: 12px; background: transparent;")
            row_layout.addWidget(bubble)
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
