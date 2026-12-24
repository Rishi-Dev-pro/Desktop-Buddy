"""Tests for multi-monitor window positioning, clamping, and serialization."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize

from desktop_buddy.core.constants import BUDDY_EDGE_MARGIN
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    calculate_default_position,
    clamp_drag_position,
    parse_saved_position,
    resolve_window_position,
    serialize_position,
)


def _single_screen() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1920, 1080),
            available_geometry=QRect(0, 0, 1920, 1040),
            is_primary=True,
        )
    ]


def _dual_screens_with_negative_left() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="LEFT",
            geometry=QRect(-1920, 0, 1920, 1080),
            available_geometry=QRect(-1920, 0, 1920, 1040),
            is_primary=False,
        ),
        ScreenBounds(
            name="PRIMARY",
            geometry=QRect(0, 0, 2560, 1440),
            available_geometry=QRect(0, 0, 2560, 1392),
            is_primary=True,
        ),
    ]


def test_first_launch_positions_near_bottom_right_respecting_taskbar() -> None:
    """First launch uses primary availableGeometry minus window size and edge margin."""
    screens = _single_screen()
    size = QSize(160, 160)

    x, y, name = calculate_default_position(screens, size)

    assert name == "DISPLAY1"
    assert x == 1920 - 160 - BUDDY_EDGE_MARGIN
    assert y == 1040 - 160 - BUDDY_EDGE_MARGIN


def test_saved_position_is_restored_on_matching_monitor() -> None:
    """Valid saved coordinates on a connected monitor restore exactly."""
    screens = _dual_screens_with_negative_left()
    size = QSize(160, 160)
    saved = serialize_position(420, 250, "PRIMARY")

    x, y, name = resolve_window_position(saved, screens, size)

    assert (x, y, name) == (420, 250, "PRIMARY")


def test_negative_monitor_coordinates_are_preserved_and_clamped() -> None:
    """Secondary monitor with negative coordinates restores accurately."""
    screens = _dual_screens_with_negative_left()
    size = QSize(160, 160)

    x, y, name = resolve_window_position(serialize_position(-800, 300, "LEFT"), screens, size)
    assert (x, y, name) == (-800, 300, "LEFT")

    # Exceeding left edge clamps back onto LEFT monitor rather than jumping off-screen.
    cx, cy, cname = resolve_window_position(serialize_position(-2100, -40, "LEFT"), screens, size)
    assert (cx, cy, cname) == (-1920, 0, "LEFT")


def test_offscreen_position_is_corrected_into_available_geometry() -> None:
    """Coordinates completely outside available screens are clamped inside visible desktop."""
    screens = _single_screen()
    size = QSize(160, 160)

    x, y, name = resolve_window_position({"x": 9999, "y": 9999}, screens, size)

    assert name == "DISPLAY1"
    assert x == 1920 - 160
    assert y == 1040 - 160


def test_disconnected_monitor_recovers_onto_available_screen() -> None:
    """When the previously selected monitor is disconnected, buddy moves onto active screen."""
    active_screens = _single_screen()
    size = QSize(160, 160)
    saved_on_removed = serialize_position(2400, 500, "DETACHED_MONITOR")

    x, y, name = resolve_window_position(saved_on_removed, active_screens, size)

    assert name == "DISPLAY1"
    assert 0 <= x <= 1920 - 160
    assert 0 <= y <= 1040 - 160


def test_corrupt_saved_position_falls_back_to_first_launch_default() -> None:
    """Malformed saved position payloads safely fall back to bottom-right default."""
    screens = _single_screen()
    size = QSize(160, 160)

    assert parse_saved_position("invalid") is None
    assert parse_saved_position({"x": True, "y": 100}) is None
    assert parse_saved_position({"x": "10", "y": 100}) is None

    x, y, name = resolve_window_position({"x": "bad", "y": None}, screens, size)
    assert (x, y, name) == calculate_default_position(screens, size)


def test_drag_clamping_allows_seamless_seam_crossing_and_blocks_offscreen() -> None:
    """Dragging across two adjacent monitors avoids seam jumps while blocking empty space."""
    screens = _dual_screens_with_negative_left()
    size = QSize(160, 160)

    # Straddling x=0 seam between LEFT (-1920..0) and PRIMARY (0..2560) should not jump.
    seam_x, seam_y = clamp_drag_position(-80, 200, size, screens)
    assert (seam_x, seam_y) == (-80, 200)

    # Dragging above top of all monitors clamps y back to 0.
    _top_x, top_y = clamp_drag_position(-80, -50, size, screens)
    assert top_y == 0

    # Dragging past leftmost monitor clamps to -1920.
    left_x, left_y = clamp_drag_position(-2100, 200, size, screens)
    assert (left_x, left_y) == (-1920, 200)


def test_l_shaped_dual_monitors_block_dead_corner_and_small_screen_clamps() -> None:
    """Uneven dual monitor heights avoid dangling into dead space and tiny screens clamp safely."""
    uneven_screens = _dual_screens_with_negative_left()
    size = QSize(160, 160)

    # LEFT ends at y=1040 while PRIMARY goes to y=1392. Straddling x=-80 at y=980 places part of
    # the 160px-tall buddy into dead space below LEFT (y=1040..1140) -> clamped back inside.
    clamped_x, clamped_y = clamp_drag_position(-80, 980, size, uneven_screens)
    assert clamped_y <= 1040 - 160 or clamped_x >= 0

    tiny_screen = [
        ScreenBounds(
            name="TINY",
            geometry=QRect(50, 60, 100, 100),
            available_geometry=QRect(50, 60, 100, 100),
            is_primary=True,
        )
    ]
    tx, ty, tname = calculate_default_position(tiny_screen, size)
    assert (tx, ty, tname) == (50, 60, "TINY")


def test_get_qt_screen_bounds_reads_active_qt_screens() -> None:
    """Qt screen adapter reads at least one valid screen when QApplication is active."""
    from PySide6.QtWidgets import QApplication
    from desktop_buddy.ui.positioning import get_qt_screen_bounds

    if QApplication.instance() is None:
        QApplication([])

    screens = get_qt_screen_bounds()
    assert len(screens) >= 1
    assert all(screen.available_geometry.width() > 0 for screen in screens)
    assert any(screen.is_primary for screen in screens)
