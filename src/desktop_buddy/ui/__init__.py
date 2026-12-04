"""User interface package for Desktop Buddy."""

from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.buddy_window import BuddyWindow, build_buddy_window_flags
from desktop_buddy.ui.character_library import BuddyCharacterLibrary
from desktop_buddy.ui.interaction_menu import BuddyInteractionMenu
from desktop_buddy.ui.main_window import MainWindow
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    calculate_default_position,
    clamp_drag_position,
    clamp_position_to_rect,
    get_qt_screen_bounds,
    parse_saved_position,
    resolve_window_position,
    serialize_position,
)
from desktop_buddy.ui.speech_bubble import SpeechBubble
from desktop_buddy.ui.utility_panel import BuddyUtilityPanel

__all__ = [
    "BuddyCharacterLibrary",
    "BuddyInteractionMenu",
    "BuddySurface",
    "BuddyUtilityPanel",
    "BuddyWindow",
    "MainWindow",
    "ScreenBounds",
    "SpeechBubble",
    "build_buddy_window_flags",
    "calculate_default_position",
    "clamp_drag_position",
    "clamp_position_to_rect",
    "get_qt_screen_bounds",
    "parse_saved_position",
    "resolve_window_position",
    "serialize_position",
]
