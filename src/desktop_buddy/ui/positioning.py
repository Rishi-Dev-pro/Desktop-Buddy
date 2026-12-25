"""Multi-monitor window positioning, clamping, and serialization helpers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QGuiApplication

from desktop_buddy.core.constants import BUDDY_EDGE_MARGIN


@dataclass(frozen=True)
class ScreenBounds:
    """Snapshot of a monitor's full and work-area geometry."""

    name: str
    geometry: QRect
    available_geometry: QRect
    is_primary: bool = False


def get_qt_screen_bounds() -> list[ScreenBounds]:
    """Read current monitor bounds from Qt without hardcoding display dimensions."""
    app = QGuiApplication.instance()
    if app is None:
        return []

    primary_screen = QGuiApplication.primaryScreen()
    bounds: list[ScreenBounds] = []
    for index, screen in enumerate(QGuiApplication.screens()):
        name = screen.name() or f"screen-{index}"
        bounds.append(
            ScreenBounds(
                name=name,
                geometry=screen.geometry(),
                available_geometry=screen.availableGeometry(),
                is_primary=(screen is primary_screen),
            )
        )
    return bounds


def clamp_position_to_rect(x: int, y: int, window_size: QSize, bounds: QRect) -> tuple[int, int]:
    """Clamp top-left window coordinates so the window stays within ``bounds``."""
    width = max(1, window_size.width())
    height = max(1, window_size.height())

    if bounds.width() <= width:
        clamped_x = bounds.x()
    else:
        max_x = bounds.x() + bounds.width() - width
        clamped_x = max(bounds.x(), min(x, max_x))

    if bounds.height() <= height:
        clamped_y = bounds.y()
    else:
        max_y = bounds.y() + bounds.height() - height
        clamped_y = max(bounds.y(), min(y, max_y))

    return clamped_x, clamped_y


def _primary_screen(screens: Sequence[ScreenBounds]) -> ScreenBounds:
    """Return the primary screen or fall back to the first available screen."""
    for screen in screens:
        if screen.is_primary:
            return screen
    return screens[0]


def calculate_default_position(
    screens: Sequence[ScreenBounds],
    window_size: QSize,
    *,
    margin: int = BUDDY_EDGE_MARGIN,
) -> tuple[int, int, str]:
    """Place the buddy near the bottom-right work area of the primary monitor."""
    if not screens:
        return 0, 0, ""

    target = _primary_screen(screens)
    avail = target.available_geometry
    desired_x = avail.x() + avail.width() - window_size.width() - margin
    desired_y = avail.y() + avail.height() - window_size.height() - margin
    clamped_x, clamped_y = clamp_position_to_rect(desired_x, desired_y, window_size, avail)
    return clamped_x, clamped_y, target.name


def _distance_squared_to_rect(point: QPoint, rect: QRect) -> int:
    """Compute squared Euclidean distance from a point to an axis-aligned rectangle."""
    if rect.width() <= 0 or rect.height() <= 0:
        dx = point.x() - rect.x()
        dy = point.y() - rect.y()
        return dx * dx + dy * dy

    min_x = rect.x()
    max_x = rect.x() + rect.width() - 1
    min_y = rect.y()
    max_y = rect.y() + rect.height() - 1

    dx = 0 if min_x <= point.x() <= max_x else (min_x - point.x() if point.x() < min_x else point.x() - max_x)
    dy = 0 if min_y <= point.y() <= max_y else (min_y - point.y() if point.y() < min_y else point.y() - max_y)
    return dx * dx + dy * dy


def find_screen_for_rect(rect: QRect, screens: Sequence[ScreenBounds]) -> ScreenBounds | None:
    """Find the screen containing the rect center, or the screen with greatest overlap."""
    if not screens:
        return None

    center = rect.center()
    for screen in screens:
        if screen.available_geometry.contains(center):
            return screen

    best_screen: ScreenBounds | None = None
    best_area = 0
    for screen in screens:
        overlap = rect.intersected(screen.available_geometry)
        area = max(0, overlap.width()) * max(0, overlap.height())
        if area > best_area:
            best_area = area
            best_screen = screen
    return best_screen


def find_nearest_screen(rect: QRect, screens: Sequence[ScreenBounds]) -> ScreenBounds:
    """Return the screen whose work area contains or lies closest to ``rect``."""
    matched = find_screen_for_rect(rect, screens)
    if matched is not None:
        return matched

    center = rect.center()
    return min(
        screens,
        key=lambda screen: (
            _distance_squared_to_rect(center, screen.available_geometry),
            0 if screen.is_primary else 1,
        ),
    )


def _rect_covered_by_union(rect: QRect, rects: Sequence[QRect]) -> bool:
    """Return True if every point of ``rect`` lies inside the union of ``rects``."""
    if rect.width() <= 0 or rect.height() <= 0:
        return False

    x0 = rect.x()
    x1 = rect.x() + rect.width()
    y0 = rect.y()
    y1 = rect.y() + rect.height()

    x_splits = {x0, x1}
    for area in rects:
        ax0 = area.x()
        ax1 = area.x() + area.width()
        if x0 < ax0 < x1:
            x_splits.add(ax0)
        if x0 < ax1 < x1:
            x_splits.add(ax1)

    sorted_xs = sorted(x_splits)
    for idx in range(len(sorted_xs) - 1):
        sx0 = sorted_xs[idx]
        sx1 = sorted_xs[idx + 1]
        if sx0 >= sx1:
            continue

        y_intervals: list[tuple[int, int]] = []
        for area in rects:
            if area.x() <= sx0 and area.x() + area.width() >= sx1:
                ay0 = max(y0, area.y())
                ay1 = min(y1, area.y() + area.height())
                if ay0 < ay1:
                    y_intervals.append((ay0, ay1))

        if not y_intervals:
            return False

        y_intervals.sort()
        covered_until = y0
        for iy0, iy1 in y_intervals:
            if iy0 > covered_until:
                return False
            if iy1 > covered_until:
                covered_until = iy1
        if covered_until < y1:
            return False

    return True


def clamp_drag_position(
    target_x: int,
    target_y: int,
    window_size: QSize,
    screens: Sequence[ScreenBounds],
) -> tuple[int, int]:
    """Keep dragged window coordinates within available desktop screens without seam jumps."""
    if not screens:
        return target_x, target_y

    candidate = QRect(target_x, target_y, max(1, window_size.width()), max(1, window_size.height()))
    available_rects = [screen.available_geometry for screen in screens]
    if _rect_covered_by_union(candidate, available_rects):
        return target_x, target_y

    nearest = find_nearest_screen(candidate, screens)
    return clamp_position_to_rect(target_x, target_y, window_size, nearest.available_geometry)


def parse_saved_position(raw_value: Any) -> tuple[int, int, str | None] | None:
    """Parse persisted position data, returning None if missing or malformed."""
    if not isinstance(raw_value, Mapping):
        return None

    x = raw_value.get("x")
    y = raw_value.get("y")
    if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
        return None

    raw_screen = raw_value.get("screen_name")
    screen_name = raw_screen if isinstance(raw_screen, str) and raw_screen else None
    return x, y, screen_name


def serialize_position(x: int, y: int, screen_name: str | None) -> dict[str, Any]:
    """Serialize window position and monitor identifier for SettingsManager storage."""
    return {
        "x": int(x),
        "y": int(y),
        "screen_name": screen_name or "",
    }


def resolve_window_position(
    saved_position: Any,
    screens: Sequence[ScreenBounds],
    window_size: QSize,
    *,
    margin: int = BUDDY_EDGE_MARGIN,
) -> tuple[int, int, str]:
    """Resolve startup window position across saved coordinates and active screens."""
    if not screens:
        return 0, 0, ""

    parsed = parse_saved_position(saved_position)
    if parsed is None:
        return calculate_default_position(screens, window_size, margin=margin)

    x, y, saved_screen_name = parsed

    if saved_screen_name is not None:
        matched_screen = next((s for s in screens if s.name == saved_screen_name), None)
        if matched_screen is not None:
            clamped_x, clamped_y = clamp_position_to_rect(
                x, y, window_size, matched_screen.available_geometry
            )
            return clamped_x, clamped_y, matched_screen.name

        # Saved monitor is disconnected: recover safely onto an available screen.
        fallback_screen = _primary_screen(screens)
        clamped_x, clamped_y = clamp_position_to_rect(
            x, y, window_size, fallback_screen.available_geometry
        )
        return clamped_x, clamped_y, fallback_screen.name

    candidate = QRect(x, y, max(1, window_size.width()), max(1, window_size.height()))
    target_screen = find_nearest_screen(candidate, screens)
    clamped_x, clamped_y = clamp_position_to_rect(
        x, y, window_size, target_screen.available_geometry
    )
    return clamped_x, clamped_y, target_screen.name


def find_non_overlapping_popup_position(
    anchor_rect: QRect,
    popup_size: QSize,
    screens: Sequence[ScreenBounds],
    *,
    avoid_rects: Sequence[QRect] = (),
    prefer_above: bool = True,
    preferred_sides: tuple[str, ...] | None = None,
    gap: int = 8,
    margin: int = 8,
) -> tuple[int, int, str, bool]:
    """Place a popup near ``anchor_rect`` without overlapping ``anchor_rect`` or ``avoid_rects``.

    Returns ``(x, y, placement_side, fits_without_overlap)``. When no non-overlapping
    position fits within the active monitor work area, ``fits_without_overlap`` is ``False``
    and a screen-clamped fallback position is returned so callers may hide temporarily.
    """
    popup_w = max(1, popup_size.width())
    popup_h = max(1, popup_size.height())
    if not screens:
        return anchor_rect.x(), anchor_rect.y() - popup_h - gap, "above", True

    screen = find_nearest_screen(anchor_rect, screens)
    avail = screen.available_geometry
    inset = avail.adjusted(margin, margin, -margin, -margin)
    bounds = inset if (inset.width() >= popup_w and inset.height() >= popup_h) else avail

    obstacles = [QRect(r) for r in avoid_rects if isinstance(r, QRect) and r.isValid() and not r.isEmpty()]
    buffered_obstacles = [
        r.adjusted(-max(0, gap), -max(0, gap), max(0, gap), max(0, gap))
        for r in obstacles
    ]

    centered_x = anchor_rect.center().x() - popup_w // 2
    clamped_cx, _ = clamp_position_to_rect(centered_x, bounds.y(), popup_size, bounds)
    centered_y = anchor_rect.center().y() - popup_h // 2
    _, clamped_cy = clamp_position_to_rect(bounds.x(), centered_y, popup_size, bounds)

    above_y = anchor_rect.top() - gap - popup_h
    below_y = anchor_rect.bottom() + 1 + gap
    left_x = anchor_rect.left() - gap - popup_w
    right_x = anchor_rect.right() + 1 + gap

    x_candidates: list[int] = [clamped_cx]
    y_candidates: list[int] = [clamped_cy]
    for obs in obstacles:
        x_candidates.extend(
            [
                obs.left() - gap - popup_w,
                obs.right() + 1 + gap,
            ]
        )
        y_candidates.extend(
            [
                obs.top() - gap - popup_h,
                obs.bottom() + 1 + gap,
            ]
        )
    x_candidates.extend([anchor_rect.left(), anchor_rect.right() + 1 - popup_w])
    y_candidates.extend([anchor_rect.top(), anchor_rect.bottom() + 1 - popup_h])

    # Deduplicate candidate coordinates while preserving preference order.
    uniq_xs: list[int] = []
    for cx in x_candidates:
        ccx, _ = clamp_position_to_rect(cx, bounds.y(), popup_size, bounds)
        if ccx not in uniq_xs:
            uniq_xs.append(ccx)
    uniq_ys: list[int] = []
    for cy in y_candidates:
        _, ccy = clamp_position_to_rect(bounds.x(), cy, popup_size, bounds)
        if ccy not in uniq_ys:
            uniq_ys.append(ccy)

    if preferred_sides is not None:
        sides = preferred_sides
    elif prefer_above:
        sides = ("above", "below", "left", "right")
    else:
        sides = ("below", "above", "left", "right")

    def _candidates_for_side(side: str) -> list[tuple[int, int]]:
        if side == "above":
            return [(cx, above_y) for cx in uniq_xs]
        if side == "below":
            return [(cx, below_y) for cx in uniq_xs]
        if side == "left":
            return [(left_x, cy) for cy in uniq_ys]
        if side == "right":
            return [(right_x, cy) for cy in uniq_ys]
        return []

    def _is_clear(rect: QRect, block_list: Sequence[QRect]) -> bool:
        if not bounds.contains(rect):
            return False
        if rect.intersects(anchor_rect):
            return False
        return not any(rect.intersects(obs) for obs in block_list)

    # Pass 1: clean gap clearance from every obstacle; Pass 2: exact >=1px separation if tight.
    pass_lists: tuple[Sequence[QRect], ...] = (
        (buffered_obstacles, obstacles) if obstacles else ((),)
    )
    for block_list in pass_lists:
        for side in sides:
            for cand_x, cand_y in _candidates_for_side(side):
                cand_rect = QRect(cand_x, cand_y, popup_w, popup_h)
                if _is_clear(cand_rect, block_list):
                    return cand_x, cand_y, side, True

    # No non-overlapping placement inside bounds; return standard clamped fallback + False flag.
    for side in sides:
        for cand_x, cand_y in _candidates_for_side(side):
            cand_rect = QRect(cand_x, cand_y, popup_w, popup_h)
            if bounds.contains(cand_rect) and not cand_rect.intersects(anchor_rect):
                return cand_x, cand_y, side, False

    fallback_side = sides[0] if sides else ("above" if prefer_above else "below")
    fx, fy = clamp_position_to_rect(
        clamped_cx,
        above_y if fallback_side == "above" else below_y,
        popup_size,
        bounds,
    )
    return fx, fy, fallback_side, not obstacles


def calculate_anchored_popup_position(
    anchor_rect: QRect,
    popup_size: QSize,
    screens: Sequence[ScreenBounds],
    *,
    prefer_above: bool = True,
    avoid_rects: Sequence[QRect] = (),
    preferred_sides: tuple[str, ...] | None = None,
    gap: int = 8,
    margin: int = 8,
) -> tuple[int, int, str]:
    """Place a popup near ``anchor_rect`` inside screen bounds without covering the anchor."""
    x, y, placement, _ = find_non_overlapping_popup_position(
        anchor_rect,
        popup_size,
        screens,
        avoid_rects=avoid_rects,
        prefer_above=prefer_above,
        preferred_sides=preferred_sides,
        gap=gap,
        margin=margin,
    )
    return x, y, placement
