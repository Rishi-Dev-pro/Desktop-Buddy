"""Compact floating contextual interaction menu anchored cleanly near BuddyWindow."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QCloseEvent,
    QHideEvent,
    QIcon,
    QKeyEvent,
)
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.core.constants import DEFAULT_BUDDY_DISPLAY_NAME
from desktop_buddy.interaction.events import InteractionCategory
from desktop_buddy.personality.models import ConversationChoice
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    calculate_anchored_popup_position,
    get_qt_screen_bounds,
)
from desktop_buddy.ui.theme import (
    FONT_STACK,
    FrostHairlineDivider,
    WinterFrame,
    WinterPalette,
    draw_winter_icon,
)

_P = WinterPalette
_MENU_STYLESHEET = f"""
QFrame#interactionMenuCard {{
    background-color: {_P.DEEP_WINTER_BLUE};
    border: 1.5px solid {_P.BORDER_BRIGHT};
    border-radius: 16px;
}}
QLabel#menuHeaderLabel {{
    color: {_P.WARM_GOLD};
    font-family: {FONT_STACK};
    font-size: 11px;
    font-weight: 700;
    background: transparent;
    letter-spacing: 0.4px;
}}
QPushButton[role="menuAction"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 10px;
    padding: 6px 10px;
    font-family: {FONT_STACK};
    font-size: 12px;
    font-weight: 600;
    text-align: left;
}}
QPushButton[role="menuAction"]:hover {{
    background-color: {_P.FROST_SELECTED};
    border-color: {_P.BORDER_ICE};
    color: {_P.ICY_CYAN};
}}
QPushButton[role="menuAction"]:pressed {{
    background-color: {_P.PRIMARY_PRESSED};
}}
QPushButton[role="menuBack"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.FROSTED_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 7px;
    padding: 3px 9px;
    font-family: {FONT_STACK};
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="menuBack"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.BORDER_ICE};
    color: {_P.SNOW_WHITE};
}}
"""


def _draw_menu_icon(kind: str) -> QIcon:
    """Paint crisp 16x16 Winter Wonderland vector icons."""
    return draw_winter_icon(kind, size=16)


def build_interaction_menu_flags(*, always_on_top: bool = True) -> Qt.WindowType:
    """Use Qt.Popup so clicking outside auto-dismisses without app focus pollution."""
    flags = (
        Qt.WindowType.Popup
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


class BuddyInteractionMenu(QWidget):
    """Compact contextual popup strip when user clicks the floating buddy."""

    interaction_requested = Signal(str, str)
    utility_requested = Signal(str)
    library_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()
    conversation_opened = Signal()
    chat_requested = Signal()
    repositioned = Signal()
    menu_closed = Signal(bool)  # True if closed by action, False if dismissed/Esc

    def __init__(
        self,
        *,
        buddy_display_name: str = DEFAULT_BUDDY_DISPLAY_NAME,
        conversation_choices: Sequence[ConversationChoice] = (),
        always_on_top: bool = True,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._always_on_top = bool(always_on_top)
        self._screens_provider = screens_provider or get_qt_screen_bounds
        self._buddy_display_name = buddy_display_name.strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self._anchor_rect = QRect(0, 0, 160, 160)
        self._action_taken = False
        self._action_buttons: dict[str, QPushButton] = {}
        self._choice_buttons: dict[str, QPushButton] = {}
        self._choice_actions: dict[str, tuple[str, str]] = {}

        self.setObjectName("buddyInteractionMenu")
        self.setWindowFlags(build_interaction_menu_flags(always_on_top=self._always_on_top))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setStyleSheet(_MENU_STYLESHEET)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = WinterFrame(self, show_motif=False)
        self.card.setObjectName("interactionMenuCard")
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(10, 8, 10, 10)
        card_layout.setSpacing(6)

        self.stack = QStackedWidget(self.card)
        card_layout.addWidget(self.stack)

        # Page 0: Quick companion actions
        actions_page = QWidget(self.stack)
        actions_layout = QVBoxLayout(actions_page)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(6)

        self.header_label = QLabel(self._buddy_display_name, actions_page)
        self.header_label.setObjectName("menuHeaderLabel")
        self.header_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        actions_layout.addWidget(self.header_label)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)

        specs = [
            ("pet", "Pet", InteractionCategory.PET.value, 0, 0),
            ("hug", "Hug", InteractionCategory.HUG.value, 0, 1),
            ("hello", "Hello", InteractionCategory.GREETING.value, 1, 0),
            ("play", "Play", InteractionCategory.PLAY.value, 1, 1),
        ]
        for icon_kind, label, category, row, col in specs:
            btn = QPushButton(label, actions_page)
            btn.setObjectName(f"menuAction_{icon_kind}")
            btn.setProperty("role", "menuAction")
            btn.setIcon(_draw_menu_icon(icon_kind))
            btn.setIconSize(QSize(16, 16))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setAccessibleName(f"{label} {self._buddy_display_name}")
            btn.clicked.connect(lambda _checked=False, cat=category: self._trigger_action(cat))
            self._action_buttons[icon_kind] = btn
            grid.addWidget(btn, row, col)

        actions_layout.addLayout(grid)

        chat_btn = QPushButton(f"Chat with {self._buddy_display_name}", actions_page)
        chat_btn.setObjectName("menuAction_chat")
        chat_btn.setProperty("role", "menuAction")
        chat_btn.setIcon(_draw_menu_icon("talk"))
        chat_btn.setIconSize(QSize(16, 16))
        chat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        chat_btn.clicked.connect(self._trigger_chat)
        self._action_buttons["chat"] = chat_btn
        actions_layout.addWidget(chat_btn)

        talk_btn = QPushButton("Quick topics...", actions_page)
        talk_btn.setObjectName("menuAction_talk")
        talk_btn.setProperty("role", "menuAction")
        talk_btn.setIcon(_draw_menu_icon("pet"))
        talk_btn.setIconSize(QSize(16, 16))
        talk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        talk_btn.clicked.connect(self._open_talk_page)
        self._action_buttons["talk"] = talk_btn
        actions_layout.addWidget(talk_btn)

        divider = FrostHairlineDivider(actions_page)
        divider.setObjectName("utilityDivider")
        actions_layout.addWidget(divider)

        utility_strip = QWidget(actions_page)
        utility_strip.setObjectName("utilityStrip")
        utility_strip.setStyleSheet(
            f"""
            QWidget#utilityStrip QPushButton {{
                background-color: {_P.MIDNIGHT_NAVY};
                color: {_P.FROSTED_BLUE};
                border: 1px solid {_P.BORDER_FROST};
                border-radius: 9px;
                padding: 4px 8px;
                font-family: {FONT_STACK};
                font-size: 11px;
                font-weight: 600;
                text-align: left;
            }}
            QWidget#utilityStrip QPushButton:hover {{
                background-color: {_P.FROST_HOVER};
                border-color: {_P.BORDER_ICE};
                color: {_P.SNOW_WHITE};
            }}
            QWidget#utilityStrip QPushButton:pressed {{
                background-color: {_P.PRIMARY_PRESSED};
            }}
            """
        )
        utility_grid = QGridLayout(utility_strip)
        utility_grid.setContentsMargins(0, 2, 0, 0)
        utility_grid.setSpacing(5)

        self._utility_buttons: dict[str, QPushButton] = {}
        utility_specs = (
            ("timer", "Timer", "Open Timer and Alarm", 0, 0),
            ("focus", "Focus", "Open Focus Session", 0, 1),
            ("tasks", "Tasks", "Open Daily Tasks", 1, 0),
            ("breaks", "Breaks", "Open Break Reminders and DND", 1, 1),
        )
        for key, label, accessible, row, col in utility_specs:
            btn = QPushButton(label, utility_strip)
            btn.setObjectName(f"menuUtility_{key}")
            btn.setProperty("role", "utilityAction")
            btn.setAccessibleName(accessible)
            btn.setIcon(_draw_menu_icon(key))
            btn.setIconSize(QSize(16, 16))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, k=key: self._trigger_utility(k))
            self._utility_buttons[key] = btn
            utility_grid.addWidget(btn, row, col)

        chars_btn = QPushButton("Buddies...", utility_strip)
        chars_btn.setObjectName("menuUtility_characters")
        chars_btn.setProperty("role", "utilityAction")
        chars_btn.setAccessibleName("Open companion character library")
        chars_btn.setIcon(_draw_menu_icon("characters"))
        chars_btn.setIconSize(QSize(16, 16))
        chars_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        chars_btn.clicked.connect(self._trigger_library)
        self._utility_buttons["characters"] = chars_btn
        utility_grid.addWidget(chars_btn, 2, 0)

        settings_btn = QPushButton("Settings...", utility_strip)
        settings_btn.setObjectName("menuUtility_settings")
        settings_btn.setProperty("role", "utilityAction")
        settings_btn.setAccessibleName("Open Settings, Privacy & Data window")
        settings_btn.setIcon(_draw_menu_icon("settings"))
        settings_btn.setIconSize(QSize(16, 16))
        settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_btn.clicked.connect(self._trigger_settings)
        self._utility_buttons["settings"] = settings_btn
        utility_grid.addWidget(settings_btn, 2, 1)

        actions_layout.addWidget(utility_strip)

        quit_divider = FrostHairlineDivider(actions_page)
        quit_divider.setObjectName("quitDivider")
        actions_layout.addWidget(quit_divider)

        quit_btn = QPushButton("Quit Desktop Buddy", actions_page)
        quit_btn.setObjectName("menuQuitDesktopBuddy")
        quit_btn.setProperty("role", "menuAction")
        quit_btn.setIcon(_draw_menu_icon("quit"))
        quit_btn.setIconSize(QSize(16, 16))
        quit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_btn.setAccessibleName("Quit Desktop Buddy")
        quit_btn.clicked.connect(self._trigger_quit)
        self._action_buttons["quit"] = quit_btn
        self.quit_button = quit_btn
        actions_layout.addWidget(quit_btn)

        # Page 1: Compact companion conversation strip
        talk_page = QWidget(self.stack)
        talk_outer = QVBoxLayout(talk_page)
        talk_outer.setContentsMargins(0, 0, 0, 0)
        talk_outer.setSpacing(6)

        talk_header = QHBoxLayout()
        self.talk_title = QLabel("Quick Chat", talk_page)
        self.talk_title.setObjectName("menuHeaderLabel")
        self.back_to_actions_btn = QPushButton("Back", talk_page)
        self.back_to_actions_btn.setObjectName("menuBackButton")
        self.back_to_actions_btn.setProperty("role", "menuBack")
        self.back_to_actions_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_to_actions_btn.clicked.connect(self._show_main_actions)
        talk_header.addWidget(self.back_to_actions_btn)
        talk_header.addStretch(1)
        talk_header.addWidget(self.talk_title)
        talk_header.addStretch(1)
        talk_outer.addLayout(talk_header)
        talk_outer.addWidget(FrostHairlineDivider(talk_page))

        self._talk_layout = QVBoxLayout()
        self._talk_layout.setContentsMargins(0, 2, 0, 0)
        self._talk_layout.setSpacing(6)
        talk_outer.addLayout(self._talk_layout)
        talk_outer.addStretch(1)

        self._talk_page = talk_page
        self.set_conversation_choices(conversation_choices)

        self.stack.addWidget(actions_page)
        self.stack.addWidget(talk_page)

    @property
    def always_on_top(self) -> bool:
        """Return whether WindowStaysOnTopHint is set on this popup menu."""
        return self._always_on_top

    @property
    def action_buttons(self) -> dict[str, QPushButton]:
        """Expose action buttons neatly for tests and accessibility inspection."""
        return dict(self._action_buttons)

    @property
    def choice_buttons(self) -> dict[str, QPushButton]:
        """Expose quick-chat choice buttons neatly for tests."""
        return dict(self._choice_buttons)

    def set_buddy_display_name(self, name: str) -> None:
        """Update header text and button labels when personalized display name changes."""
        cleaned = str(name).strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self._buddy_display_name = cleaned
        self.header_label.setText(cleaned)
        if "chat" in self._action_buttons:
            self._action_buttons["chat"].setText(f"Chat with {cleaned}")
        for kind, btn in self._action_buttons.items():
            btn.setAccessibleName(f"{kind.capitalize()} {cleaned}")

    def _trigger_choice(self, choice_id: str) -> None:
        category, prompt_tag = self._choice_actions.get(choice_id, ("conversation_reply", ""))
        self._trigger_action(category, prompt_tag)

    def set_conversation_choices(self, choices: Sequence[ConversationChoice]) -> None:
        """Refresh quick-chat topic buttons smoothly when switching character personalities."""
        incoming_ids = [c.choice_id for c in choices]
        if list(self._choice_buttons.keys()) == incoming_ids:
            for choice in choices:
                btn = self._choice_buttons[choice.choice_id]
                if btn.text() != choice.label:
                    btn.setText(choice.label)
                self._choice_actions[choice.choice_id] = (
                    choice.interaction_category,
                    choice.prompt_tag,
                )
            return

        for old_btn in self._choice_buttons.values():
            try:
                old_btn.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            self._talk_layout.removeWidget(old_btn)
            old_btn.hide()
            old_btn.setParent(None)
            old_btn.deleteLater()
        self._choice_buttons.clear()
        self._choice_actions.clear()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        for choice in choices:
            btn = QPushButton(choice.label, self._talk_page)
            btn.setObjectName(f"talkChoice_{choice.choice_id}")
            btn.setProperty("role", "menuAction")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._choice_actions[choice.choice_id] = (
                choice.interaction_category,
                choice.prompt_tag,
            )
            btn.clicked.connect(
                lambda _checked=False, cid=choice.choice_id: self._trigger_choice(cid)
            )
            self._choice_buttons[choice.choice_id] = btn
            self._talk_layout.addWidget(btn)

    def set_always_on_top(self, enabled: bool) -> None:
        """Synchronize floating popup z-order with BuddyWindow."""
        desired = bool(enabled)
        if desired == self._always_on_top:
            return
        self._always_on_top = desired
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, desired)

    def open_for_anchor(self, anchor_rect: QRect) -> None:
        """Show the contextual menu cleanly near ``anchor_rect`` within screen bounds."""
        self._anchor_rect = QRect(anchor_rect)
        self._action_taken = False
        self.stack.setCurrentIndex(0)
        self._position_near_anchor()
        self.show()
        self.raise_()

    def dismiss(self) -> None:
        """Dismiss the menu explicitly cleanly."""
        self.hide()

    def _open_talk_page(self) -> None:
        self.stack.setCurrentIndex(1)
        self._position_near_anchor()
        self.conversation_opened.emit()

    def _show_main_actions(self) -> None:
        self.stack.setCurrentIndex(0)
        self._position_near_anchor()

    def _trigger_action(self, category: str, topic_tag: str = "") -> None:
        self._action_taken = True
        self.hide()
        self.interaction_requested.emit(category, topic_tag)

    def _trigger_utility(self, tab_key: str) -> None:
        self._action_taken = True
        self.hide()
        self.utility_requested.emit(tab_key)

    def _trigger_library(self) -> None:
        self._action_taken = True
        self.hide()
        self.library_requested.emit()

    def _trigger_settings(self) -> None:
        self._action_taken = True
        self.hide()
        self.settings_requested.emit()

    def _trigger_chat(self) -> None:
        self._action_taken = True
        self.hide()
        self.chat_requested.emit()

    def _trigger_quit(self) -> None:
        self._action_taken = True
        self.hide()
        self.quit_requested.emit()

    def reposition_for_anchor(self, anchor_rect: QRect) -> None:
        """Recalculate popup placement cleanly while menu remains visible."""
        self._anchor_rect = QRect(anchor_rect)
        if not self.isVisible():
            return
        self._position_near_anchor()

    def _position_near_anchor(self) -> None:
        self.adjustSize()
        size = self.sizeHint()
        popup_size = QSize(max(196, size.width()), max(120, size.height()))
        screens = list(self._screens_provider())
        x, y, _ = calculate_anchored_popup_position(
            self._anchor_rect,
            popup_size,
            screens,
            prefer_above=True,
            gap=8,
            margin=8,
        )
        self.resize(popup_size)
        self.move(x, y)
        self.repositioned.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Dismiss cleanly on Escape key."""
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        """Notify listeners whether menu closed via an action or dismissal."""
        super().hideEvent(event)
        taken = self._action_taken
        self._action_taken = False
        self.menu_closed.emit(taken)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Ensure popup closes cleanly without altering app quit state."""
        super().closeEvent(event)
