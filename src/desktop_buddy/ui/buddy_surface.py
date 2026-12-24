"""Aspect-ratio-preserving transparent character frame renderer for BuddyWindow."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRect, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from desktop_buddy.animation.rig_models import RigFramePose
from desktop_buddy.animation.rig_renderer import RigAssetBundle, RigRenderer
from desktop_buddy.core.constants import BUDDY_DEFAULT_HEIGHT, BUDDY_DEFAULT_WIDTH
from desktop_buddy.seasonal.effects import (
    EnvironmentalEffectConfig,
    SeasonalEffectsEngine,
)


def compute_centered_aspect_rect(container_size: QSize, content_size: QSize) -> QRect:
    """Compute a centered target QRect preserving aspect ratio within ``container_size``."""
    if (
        container_size.width() <= 0
        or container_size.height() <= 0
        or content_size.width() <= 0
        or content_size.height() <= 0
    ):
        return QRect(0, 0, 0, 0)

    scaled_size = content_size.scaled(container_size, Qt.AspectRatioMode.KeepAspectRatio)
    x = (container_size.width() - scaled_size.width()) // 2
    y = (container_size.height() - scaled_size.height()) // 2
    return QRect(x, y, scaled_size.width(), scaled_size.height())


class BuddySurface(QWidget):
    """Renders animated character QPixmap frames cleanly with transparent margins.

    Falls back to a lightweight static vector silhouette only when no valid frame
    is loaded, keeping rendering isolated from window dragging and positioning.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("buddySurface")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        self.setMinimumSize(64, 64)
        self.resize(BUDDY_DEFAULT_WIDTH, BUDDY_DEFAULT_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._current_pixmap: QPixmap | None = None
        self._scaled_cache_key: tuple[int, int, int, float] | None = None
        self._scaled_pixmap: QPixmap | None = None
        self._rig_bundle: RigAssetBundle | None = None
        self._rig_pose: RigFramePose | None = None
        self._repaint_count: int = 0

        # Lightweight single-timer interaction motion & accent overlay (idle = stopped)
        self._effects_enabled: bool = True
        self._fx_kind: str = ""
        self._fx_started_at: float = 0.0
        self._fx_duration_s: float = 0.0
        self._fx_timer = QTimer(self)
        self._fx_timer.setInterval(33)
        self._fx_timer.timeout.connect(self._on_fx_tick)

        # Coordinated Phase 05 environmental effects (snowfall/sparkle; idle = stopped)
        self._seasonal_effects = SeasonalEffectsEngine(
            width=BUDDY_DEFAULT_WIDTH,
            height=BUDDY_DEFAULT_HEIGHT,
        )
        self._seasonal_effects_paused: bool = False
        self._env_fx_timer = QTimer(self)
        self._env_fx_timer.setInterval(33)
        self._env_fx_timer.timeout.connect(self._on_env_fx_tick)

    def sizeHint(self) -> QSize:
        """Return default surface dimensions."""
        return QSize(BUDDY_DEFAULT_WIDTH, BUDDY_DEFAULT_HEIGHT)

    @property
    def current_pixmap(self) -> QPixmap | None:
        """Return the unscaled frame QPixmap currently held by the surface."""
        return self._current_pixmap

    @property
    def repaint_count(self) -> int:
        """Return how many paintEvent passes have executed (useful for tests/profiling)."""
        return self._repaint_count

    def has_character_frame(self) -> bool:
        """Return True if a valid non-null character frame is active."""
        return self._current_pixmap is not None and not self._current_pixmap.isNull()

    def has_layered_rig(self) -> bool:
        """Return True when an active 2.5D layered rig bundle and pose are bound."""
        return self._rig_bundle is not None and self._rig_pose is not None

    def set_rig_bundle(self, bundle: RigAssetBundle | None) -> None:
        """Bind or clear a 2.5D layered character rig bundle cleanly."""
        if self._rig_bundle is bundle:
            return
        self._rig_bundle = bundle
        if bundle is None:
            self._rig_pose = None
        self.update()

    def set_rig_pose(self, pose: RigFramePose | None) -> None:
        """Update the evaluated 2.5D rig pose and request repaint only when changed."""
        if self._rig_pose is pose:
            return
        self._rig_pose = pose
        self.update()

    def set_frame(self, pixmap: QPixmap | None) -> None:
        """Update the displayed character frame and schedule a repaint only when changed."""
        if pixmap is None or pixmap.isNull():
            if self._current_pixmap is None:
                return
            self._current_pixmap = None
            self._scaled_cache_key = None
            self._scaled_pixmap = None
            self.update()
            return

        if self._current_pixmap is not None and self._current_pixmap.cacheKey() == pixmap.cacheKey():
            return

        self._current_pixmap = pixmap
        self._scaled_cache_key = None
        self._scaled_pixmap = None
        self.update()

    def render_rect(self) -> QRect:
        """Return the centered destination rectangle for the active rig, frame, or fallback."""
        if self.has_layered_rig() and self._rig_bundle is not None:
            logical = QSize(self._rig_bundle.rig.logical_width, self._rig_bundle.rig.logical_height)
            return compute_centered_aspect_rect(self.size(), logical)
        if self.has_character_frame() and self._current_pixmap is not None:
            return compute_centered_aspect_rect(self.size(), self._current_pixmap.size())
        return self.placeholder_rect()

    def placeholder_rect(self) -> QRect:
        """Return the centered bounding rectangle used when rendering the static fallback."""
        side = max(0, min(self.width(), self.height()) - 36)
        x = (self.width() - side) // 2
        y = (self.height() - side) // 2
        return QRect(x, y, side, side)

    def _get_scaled_pixmap(self, target_size: QSize) -> QPixmap | None:
        """Return a DPR-aware smoothly scaled QPixmap cached for the current widget size."""
        if self._current_pixmap is None or self._current_pixmap.isNull():
            return None
        if target_size.width() <= 0 or target_size.height() <= 0:
            return None

        dpr = self.devicePixelRatioF()
        cache_key = (
            self._current_pixmap.cacheKey(),
            target_size.width(),
            target_size.height(),
            dpr,
        )
        if self._scaled_cache_key == cache_key and self._scaled_pixmap is not None:
            return self._scaled_pixmap

        physical_w = max(1, round(target_size.width() * dpr))
        physical_h = max(1, round(target_size.height() * dpr))
        scaled = self._current_pixmap.scaled(
            physical_w,
            physical_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self._scaled_cache_key = cache_key
        self._scaled_pixmap = scaled
        return scaled

    def _paint_fallback(self, painter: QPainter) -> None:
        """Render a clean static companion badge if character frames are unavailable."""
        body_rect = self.placeholder_rect()
        if body_rect.width() <= 0 or body_rect.height() <= 0:
            return

        painter.setPen(QPen(QColor(248, 250, 252, 230), 3.0))
        painter.setBrush(QColor(37, 99, 235, 235))
        painter.drawEllipse(body_rect)

        cx = body_rect.center().x()
        cy = body_rect.center().y()
        eye_y = cy - max(4, body_rect.height() // 14)
        eye_dx = max(8, body_rect.width() // 7)
        eye_r = max(3, body_rect.width() // 20)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 245))
        painter.drawEllipse(cx - eye_dx - eye_r, eye_y - eye_r, eye_r * 2, eye_r * 2)
        painter.drawEllipse(cx + eye_dx - eye_r, eye_y - eye_r, eye_r * 2, eye_r * 2)

        smile_pen = QPen(QColor(255, 255, 255, 235), 3.0)
        smile_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(smile_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        smile_w = max(14, body_rect.width() // 4)
        smile_h = max(10, body_rect.height() // 6)
        painter.drawArc(QRect(cx - smile_w // 2, cy + 2, smile_w, smile_h), 200 * 16, 140 * 16)

    @property
    def active_feedback(self) -> str:
        """Return currently running visual reaction key, or empty string."""
        return self._fx_kind

    def set_effects_enabled(self, enabled: bool) -> None:
        """Toggle subtle interaction bounce & floating hearts/sparkles overlays."""
        self._effects_enabled = bool(enabled)
        if not self._effects_enabled:
            self.clear_feedback()

    def play_feedback(self, kind: str, *, duration_ms: int = 1650) -> None:
        """Trigger a short, self-stopping visual micro-reaction (wave/pet/hop/hug/typing)."""
        cleaned = str(kind or "").strip().lower()
        if not self._effects_enabled or not cleaned:
            self.clear_feedback()
            return
        if cleaned not in {
            "warm_wave",
            "blush_pet",
            "playful_hop",
            "warm_hug",
            "happy_blush",
            "celebrate",
            "typing_tap",
        }:
            return
        self._fx_kind = cleaned
        self._fx_started_at = time.monotonic()
        self._fx_duration_s = max(0.3, min(4.0, duration_ms / 1000.0))
        if not self._fx_timer.isActive():
            self._fx_timer.start()
        self.update()

    def clear_feedback(self) -> None:
        """Stop active interaction overlay immediately cleanly."""
        self._fx_timer.stop()
        if self._fx_kind:
            self._fx_kind = ""
            self.update()

    def _on_fx_tick(self) -> None:
        if not self._fx_kind:
            self._fx_timer.stop()
            return
        if (time.monotonic() - self._fx_started_at) >= self._fx_duration_s:
            self.clear_feedback()
            return
        self.update()

    def _current_fx_progress(self) -> float | None:
        if not self._fx_kind or self._fx_duration_s <= 0.0:
            return None
        p = (time.monotonic() - self._fx_started_at) / self._fx_duration_s
        if p < 0.0 or p >= 1.0:
            return None
        return p

    def _compute_fx_offset(self, progress: float) -> tuple[int, int]:
        fade = math.sin(math.pi * progress)
        if self._fx_kind == "playful_hop":
            hop = abs(math.sin(progress * math.pi * 3.0))
            return int(round(math.sin(progress * math.pi * 3.0) * 5 * fade)), -int(round(hop * 12))
        if self._fx_kind == "warm_wave":
            return int(round(math.sin(progress * math.pi * 4.0) * 4 * fade)), -int(round(abs(math.sin(progress * math.pi * 2.0)) * 4))
        if self._fx_kind == "blush_pet":
            return int(round(math.sin(progress * math.pi * 2.0) * 2 * fade)), int(round(math.sin(progress * math.pi * 2.0) * 2))
        if self._fx_kind in {"warm_hug", "happy_blush"}:
            return 0, -int(round(math.sin(progress * math.pi) * 4))
        if self._fx_kind == "typing_tap":
            tap = abs(math.sin(progress * math.pi * 4.0))
            return int(round(math.sin(progress * math.pi * 4.0) * 1.5)), int(round(tap * 2.0))
        if self._fx_kind == "celebrate":
            return 0, -int(round(abs(math.sin(progress * math.pi * 3.0)) * 8))
        return 0, 0

    @staticmethod
    def _draw_tiny_heart(painter: QPainter, cx: float, cy: float, size: float, fill: QColor) -> None:
        path = QPainterPath()
        path.moveTo(cx, cy + size * 0.72)
        path.cubicTo(cx - size * 1.15, cy + size * 0.12, cx - size * 1.05, cy - size * 0.75, cx, cy - size * 0.22)
        path.cubicTo(cx + size * 1.05, cy - size * 0.75, cx + size * 1.15, cy + size * 0.12, cx, cy + size * 0.72)
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(path)
        painter.restore()

    @staticmethod
    def _draw_tiny_star(painter: QPainter, cx: float, cy: float, r: float, fill: QColor) -> None:
        path = QPainterPath()
        inner = r * 0.36
        pts = [
            QPointF(cx, cy - r), QPointF(cx + inner, cy - inner),
            QPointF(cx + r, cy), QPointF(cx + inner, cy + inner),
            QPointF(cx, cy + r), QPointF(cx - inner, cy + inner),
            QPointF(cx - r, cy), QPointF(cx - inner, cy - inner),
        ]
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(path)
        painter.restore()

    def _paint_fx_particles(self, painter: QPainter, target: QRect, progress: float) -> None:
        alpha = int(round(235 * math.sin(math.pi * progress)))
        if alpha <= 8:
            return
        rise = progress * 14.0
        if self._fx_kind == "warm_hug":
            aura = QColor(244, 114, 182, max(16, alpha // 5))
            painter.save()
            painter.setPen(QPen(QColor(251, 182, 206, max(20, alpha // 2)), 2.0))
            painter.setBrush(aura)
            painter.drawEllipse(target.adjusted(10, 14, -10, -6))
            painter.restore()
            c1 = QColor(244, 114, 182, alpha)
            c2 = QColor(251, 182, 206, alpha)
            self._draw_tiny_heart(painter, target.center().x() - target.width() * 0.24, target.top() + 18 - rise, 6.4, c1)
            self._draw_tiny_heart(painter, target.center().x() + target.width() * 0.25, target.top() + 24 - rise * 0.75, 5.2, c2)
        elif self._fx_kind in {"blush_pet", "happy_blush"}:
            c1 = QColor(244, 114, 182, alpha)
            c2 = QColor(251, 182, 206, alpha)
            self._draw_tiny_heart(painter, target.center().x() - target.width() * 0.24, target.top() + 18 - rise, 6.0, c1)
            if self._fx_kind == "blush_pet":
                self._draw_tiny_heart(painter, target.center().x() + target.width() * 0.25, target.top() + 24 - rise * 0.75, 4.8, c2)
            else:
                self._draw_tiny_star(painter, target.center().x() + target.width() * 0.25, target.top() + 22 - rise * 0.65, 4.5, QColor(250, 204, 21, alpha))
        elif self._fx_kind in {"playful_hop", "celebrate", "warm_wave"}:
            c1 = QColor(250, 204, 21, alpha)
            c2 = QColor(96, 165, 250, alpha)
            self._draw_tiny_star(painter, target.left() + 20, target.top() + 20 - rise * 0.6, 5.5, c1)
            self._draw_tiny_star(painter, target.right() - 20, target.top() + 26 - rise * 0.8, 4.8, c2)
        elif self._fx_kind == "typing_tap":
            pulse = 0.45 + 0.55 * abs(math.sin(progress * math.pi * 4.0))
            tap_alpha = int(round(190 * pulse))
            c1 = QColor(99, 102, 241, tap_alpha)
            c2 = QColor(56, 189, 248, tap_alpha)
            self._draw_tiny_star(painter, target.center().x() - target.width() * 0.28, target.bottom() - 24, 3.8, c1)
            self._draw_tiny_star(painter, target.center().x() + target.width() * 0.28, target.bottom() - 22, 3.8, c2)

    @property
    def seasonal_effects_engine(self) -> SeasonalEffectsEngine:
        """Expose environmental effects engine cleanly for diagnostics and tests."""
        return self._seasonal_effects

    @property
    def seasonal_effect_timer_active(self) -> bool:
        """Return True iff the coordinated seasonal effect timer is running."""
        return self._env_fx_timer.isActive()

    def set_seasonal_effect_config(self, config: EnvironmentalEffectConfig) -> None:
        """Apply environmental effect configuration cleanly and manage its coordinated timer."""
        self._seasonal_effects.resize(self.width(), self.height())
        self._seasonal_effects.configure(config)
        self._sync_env_fx_timer()
        self.update()

    def set_seasonal_effects_paused(self, paused: bool) -> None:
        """Pause or resume seasonal particles cleanly when window hides/pauses."""
        self._seasonal_effects_paused = bool(paused)
        self._sync_env_fx_timer()

    def clear_seasonal_effects(self) -> None:
        """Stop environmental effects and discard temporary particles immediately."""
        self._env_fx_timer.stop()
        self._seasonal_effects.clear()
        self.update()

    def _sync_env_fx_timer(self) -> None:
        should_run = (
            self._seasonal_effects.is_active()
            and not self._seasonal_effects_paused
            and self.isVisible()
        )
        if should_run:
            if not self._env_fx_timer.isActive():
                self._env_fx_timer.start()
        else:
            self._env_fx_timer.stop()

    def _on_env_fx_tick(self) -> None:
        if not self._seasonal_effects.is_active() or self._seasonal_effects_paused:
            self._env_fx_timer.stop()
            return
        self._seasonal_effects.step(33.0)
        self.update()

    def hideEvent(self, event: QHideEvent) -> None:
        """Stop reaction & environmental effect timers whenever surface is hidden."""
        self.clear_feedback()
        self._env_fx_timer.stop()
        super().hideEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        """Resume active seasonal effects if enabled when surface becomes visible."""
        super().showEvent(event)
        self._sync_env_fx_timer()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep bounded seasonal particle positions scaled proportionally on resize."""
        super().resizeEvent(event)
        self._seasonal_effects.resize(self.width(), self.height())

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw the active scaled character frame centered on a transparent canvas."""
        del event
        self._repaint_count += 1
        if self.width() <= 0 or self.height() <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        progress = self._current_fx_progress()
        dx, dy = self._compute_fx_offset(progress) if progress is not None else (0, 0)

        if self.has_layered_rig() and self._rig_bundle is not None and self._rig_pose is not None:
            target = self.render_rect()
            RigRenderer.render(
                painter,
                target_rect=target,
                bundle=self._rig_bundle,
                pose=self._rig_pose,
                offset_xy=(dx, dy),
            )
            if progress is not None:
                self._paint_fx_particles(painter, target, progress)
            if self._seasonal_effects.is_active():
                self._seasonal_effects.paint(painter)
            return

        if self.has_character_frame():
            target = self.render_rect()
            scaled = self._get_scaled_pixmap(target.size())
            if scaled is not None:
                painter.drawPixmap(target.translated(dx, dy).topLeft(), scaled)
                if progress is not None:
                    self._paint_fx_particles(painter, target, progress)
                if self._seasonal_effects.is_active():
                    self._seasonal_effects.paint(painter)
                return

        self._paint_fallback(painter)
        if self._seasonal_effects.is_active():
            self._seasonal_effects.paint(painter)
