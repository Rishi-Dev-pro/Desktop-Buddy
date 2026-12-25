"""Screen-relative height and position preference intelligence (Phase 16B)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QRect

from desktop_buddy.interaction.motion_profiles import CharacterMotionProfile
from desktop_buddy.ui.positioning import ScreenBounds, find_nearest_screen


@dataclass(frozen=True)
class ScreenPositionContext:
    """Normalized window position relative to its current monitor work area."""

    screen_name: str
    x_ratio: float
    y_ratio: float
    bottom_distance_ratio: float
    region: str  # "centre" | "top_left" | "top_right" | "bottom_left" | "bottom_right" | "top" | "bottom" | "left" | "right"
    is_high_altitude: bool
    is_corner: bool
    is_centre: bool
    screen_height_px: int
    dpi_scale: float = 1.0


@dataclass(frozen=True)
class PositionEvaluation:
    """Character-aware evaluation of a window placement or upward altitude shift."""

    height_fear_triggered: bool = False
    height_relieved: bool = False
    preferred_position_matched: bool = False
    uncomfortable_position: bool = False
    reason: str = ""


def analyze_screen_position(
    window_rect: QRect,
    screens: Sequence[ScreenBounds],
    *,
    dpi_scale: float = 1.0,
) -> ScreenPositionContext | None:
    """Compute monitor-normalized coordinates cleanly across multi-monitor and scaled displays."""
    if not screens:
        return None
    screen = find_nearest_screen(window_rect, screens)
    avail = screen.available_geometry
    width = max(1, avail.width())
    height = max(1, avail.height())

    cx = window_rect.center().x()
    cy = window_rect.center().y()
    x_ratio = max(0.0, min(1.0, (cx - avail.x()) / width))
    y_ratio = max(0.0, min(1.0, (cy - avail.y()) / height))
    bottom_dist = max(0.0, min(1.0, 1.0 - y_ratio))

    is_centre = 0.34 <= x_ratio <= 0.66 and 0.32 <= y_ratio <= 0.68
    near_left = x_ratio <= 0.25
    near_right = x_ratio >= 0.75
    near_top = y_ratio <= 0.26
    near_bottom = y_ratio >= 0.72
    is_corner = (near_left or near_right) and (near_top or near_bottom)

    if is_centre:
        region = "centre"
    elif near_top and near_left:
        region = "top_left"
    elif near_top and near_right:
        region = "top_right"
    elif near_bottom and near_left:
        region = "bottom_left"
    elif near_bottom and near_right:
        region = "bottom_right"
    elif near_top:
        region = "top"
    elif near_bottom:
        region = "bottom"
    elif near_left:
        region = "left"
    elif near_right:
        region = "right"
    else:
        region = "centre" if (0.28 <= x_ratio <= 0.72 and 0.28 <= y_ratio <= 0.72) else (
            "left" if x_ratio < 0.5 else "right"
        )

    return ScreenPositionContext(
        screen_name=screen.name,
        x_ratio=round(x_ratio, 3),
        y_ratio=round(y_ratio, 3),
        bottom_distance_ratio=round(bottom_dist, 3),
        region=region,
        is_high_altitude=(y_ratio <= 0.24),
        is_corner=is_corner,
        is_centre=is_centre,
        screen_height_px=height,
        dpi_scale=max(0.5, float(dpi_scale)),
    )


def evaluate_position_comfort(
    profile: CharacterMotionProfile,
    pos_ctx: ScreenPositionContext,
    *,
    upward_travel_px: float = 0.0,
    start_y_ratio: float | None = None,
    was_height_frightened: bool = False,
) -> PositionEvaluation:
    """Evaluate height fear, relief, and explicit screen-position preferences with hysteresis."""
    min_upward_px = max(65.0, pos_ctx.screen_height_px * 0.10) * pos_ctx.dpi_scale
    climbed_significantly = (
        upward_travel_px >= min_upward_px
        or (start_y_ratio is not None and (start_y_ratio - pos_ctx.y_ratio) >= 0.18)
    )

    if profile.supports_fear_of_heights:
        if pos_ctx.is_high_altitude and climbed_significantly:
            return PositionEvaluation(
                height_fear_triggered=True,
                reason="high_altitude_upward_lift",
            )
        if was_height_frightened and pos_ctx.y_ratio >= 0.52:
            return PositionEvaluation(
                height_relieved=True,
                reason="returned_to_comfortable_height",
            )

    pref = profile.preferred_screen_position
    if pref == "no_preference" and not profile.centre_preference and not profile.corner_preference:
        return PositionEvaluation()

    if profile.centre_preference and pref == "centre":
        if pos_ctx.is_centre:
            return PositionEvaluation(preferred_position_matched=True, reason="placed_in_centre")
        if pos_ctx.is_corner and not profile.corner_preference:
            return PositionEvaluation(uncomfortable_position=True, reason="tucked_in_far_corner")
        return PositionEvaluation()

    if pref == "bottom" and pos_ctx.y_ratio >= 0.70:
        return PositionEvaluation(preferred_position_matched=True, reason="settled_near_bottom")

    if profile.corner_preference and pref == "quiet_corner":
        if pos_ctx.is_corner or (pos_ctx.x_ratio <= 0.22 or pos_ctx.x_ratio >= 0.78) and pos_ctx.y_ratio >= 0.45:
            return PositionEvaluation(preferred_position_matched=True, reason="settled_in_quiet_corner")
        if pos_ctx.is_centre:
            return PositionEvaluation(uncomfortable_position=True, reason="exposed_in_centre")

    return PositionEvaluation()
