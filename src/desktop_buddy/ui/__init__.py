"""User interface package for Desktop Buddy."""

from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.buddy_window import BuddyWindow, build_buddy_window_flags
from desktop_buddy.ui.main_window import MainWindow

__all__ = [
    "BuddySurface",
    "BuddyWindow",
    "MainWindow",
    "build_buddy_window_flags",
]
