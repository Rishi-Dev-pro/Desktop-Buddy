"""Lightweight bounded vector environmental effects engine (snowfall & sparkles)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

MAX_SEASONAL_PARTICLES: int = 28
VALID_EFFECT_PRESETS: frozenset[str] = frozenset(
    {"none", "gentle_snow", "floating_snowflakes", "festive_sparkle", "festive_glimmer"}
)


@dataclass(frozen=True)
class EnvironmentalEffectConfig:
    """Configurable parameters governing lightweight environmental particle rendering."""

    enabled: bool = False
    preset: str = "none"
    max_particles: int = 14
    speed_scale: float = 1.0
    opacity: float = 0.80
    min_size: float = 2.0
    max_size: float = 5.4
    drift_x: float = 8.0
    intensity: float = 1.0
    accent_hex: str = "#FFFFFF"
    secondary_hex: str = "#BAE6FD"
    reduced_effects: bool = False

    def is_renderable(self) -> bool:
        """Return True iff particles should actively tick and render."""
        return (
            self.enabled
            and not self.reduced_effects
            and self.preset in VALID_EFFECT_PRESETS
            and self.preset != "none"
            and self.max_particles > 0
            and self.opacity > 0.01
        )


@dataclass
class SeasonalParticle:
    """Single bounded screen-space particle with depth and drift phase."""

    x: float
    y: float
    size: float
    speed_y: float
    drift_amp: float
    phase: float
    depth: float  # 0.45..1.0 parallax impression
    kind: str  # "snow" | "sparkle" | "glimmer"


def preset_defaults(preset: str, *, intensity: float = 1.0, accents: tuple[str, str] = ("#FFFFFF", "#BAE6FD")) -> EnvironmentalEffectConfig:
    """Construct safe default ``EnvironmentalEffectConfig`` for a named preset."""
    norm = str(preset or "none").strip().lower()
    if norm not in VALID_EFFECT_PRESETS or norm == "none":
        return EnvironmentalEffectConfig(enabled=False, preset="none", max_particles=0)

    clamped_intensity = max(0.2, min(1.5, float(intensity)))
    if norm == "gentle_snow":
        count = max(6, min(MAX_SEASONAL_PARTICLES, round(14 * clamped_intensity)))
        return EnvironmentalEffectConfig(
            enabled=True,
            preset=norm,
            max_particles=count,
            speed_scale=1.0,
            opacity=0.82,
            min_size=1.8,
            max_size=5.0,
            drift_x=9.0,
            intensity=clamped_intensity,
            accent_hex="#FFFFFF",
            secondary_hex="#E0F2FE",
        )
    if norm == "floating_snowflakes":
        count = max(4, min(MAX_SEASONAL_PARTICLES, round(10 * clamped_intensity)))
        return EnvironmentalEffectConfig(
            enabled=True,
            preset=norm,
            max_particles=count,
            speed_scale=0.65,
            opacity=0.72,
            min_size=2.0,
            max_size=4.6,
            drift_x=11.0,
            intensity=clamped_intensity,
            accent_hex="#FFFFFF",
            secondary_hex=accents[1],
        )
    if norm == "festive_sparkle":
        count = max(5, min(MAX_SEASONAL_PARTICLES, round(12 * clamped_intensity)))
        return EnvironmentalEffectConfig(
            enabled=True,
            preset=norm,
            max_particles=count,
            speed_scale=0.85,
            opacity=0.78,
            min_size=2.5,
            max_size=5.5,
            drift_x=7.0,
            intensity=clamped_intensity,
            accent_hex=accents[0],
            secondary_hex="#FDE68A",
        )
    # festive_glimmer
    count = max(4, min(MAX_SEASONAL_PARTICLES, round(8 * clamped_intensity)))
    return EnvironmentalEffectConfig(
        enabled=True,
        preset="festive_glimmer",
        max_particles=count,
        speed_scale=0.55,
        opacity=0.66,
        min_size=2.0,
        max_size=4.2,
        drift_x=6.0,
        intensity=clamped_intensity,
        accent_hex=accents[1],
        secondary_hex="#F8FAFC",
    )


class SeasonalEffectsEngine:
    """Bounded CPU-only seasonal particle simulation and QPainter overlay."""

    def __init__(self, *, width: int = 160, height: int = 160, seed: int = 2026) -> None:
        self._width = max(1, int(width))
        self._height = max(1, int(height))
        self._rng = random.Random(seed)
        self._config = EnvironmentalEffectConfig(enabled=False, preset="none", max_particles=0)
        self._particles: list[SeasonalParticle] = []
        self._elapsed_s: float = 0.0

    @property
    def config(self) -> EnvironmentalEffectConfig:
        """Return currently configured effect parameters."""
        return self._config

    @property
    def particle_count(self) -> int:
        """Return current active particle count (strictly bounded)."""
        return len(self._particles)

    @property
    def particles(self) -> tuple[SeasonalParticle, ...]:
        """Expose immutable particle tuple snapshot for inspection & tests."""
        return tuple(self._particles)

    def is_active(self) -> bool:
        """Return True when particle simulation/rendering should tick."""
        return self._config.is_renderable()

    def configure(self, config: EnvironmentalEffectConfig) -> None:
        """Apply new effect configuration safely without unbounded reallocation."""
        target_max = max(0, min(MAX_SEASONAL_PARTICLES, int(config.max_particles)))
        clamped = EnvironmentalEffectConfig(
            enabled=bool(config.enabled),
            preset=config.preset if config.preset in VALID_EFFECT_PRESETS else "none",
            max_particles=target_max,
            speed_scale=max(0.25, min(2.5, float(config.speed_scale))),
            opacity=max(0.0, min(1.0, float(config.opacity))),
            min_size=max(1.0, min(10.0, float(config.min_size))),
            max_size=max(1.2, min(12.0, float(config.max_size))),
            drift_x=max(0.0, min(30.0, float(config.drift_x))),
            intensity=max(0.1, min(1.5, float(config.intensity))),
            accent_hex=config.accent_hex,
            secondary_hex=config.secondary_hex,
            reduced_effects=bool(config.reduced_effects),
        )
        if not clamped.is_renderable():
            self._config = clamped
            self._particles.clear()
            return

        preset_changed = clamped.preset != self._config.preset
        self._config = clamped
        if preset_changed:
            self._particles.clear()

        if len(self._particles) > target_max:
            del self._particles[target_max:]
        while len(self._particles) < target_max:
            self._particles.append(self._spawn_particle(random_y=True))

    def clear(self) -> None:
        """Disable and discard all particles cleanly."""
        self._config = EnvironmentalEffectConfig(enabled=False, preset="none", max_particles=0)
        self._particles.clear()

    def resize(self, width: int, height: int) -> None:
        """Reflow bounded particles cleanly when widget dimensions change."""
        new_w = max(1, int(width))
        new_h = max(1, int(height))
        if new_w == self._width and new_h == self._height:
            return
        scale_x = new_w / float(self._width)
        scale_y = new_h / float(self._height)
        self._width = new_w
        self._height = new_h
        for p in self._particles:
            p.x = max(2.0, min(new_w - 2.0, p.x * scale_x))
            p.y = max(2.0, min(new_h - 2.0, p.y * scale_y))

    def step(self, dt_ms: float) -> None:
        """Advance particle positions deterministically within surface bounds."""
        if not self.is_active() or not self._particles:
            return
        dt = max(0.0, min(0.25, float(dt_ms) / 1000.0))
        self._elapsed_s += dt
        w = float(self._width)
        h = float(self._height)
        margin = 4.0

        for idx, p in enumerate(self._particles):
            dy = p.speed_y * self._config.speed_scale * p.depth * dt
            drift = math.sin(self._elapsed_s * 1.4 + p.phase) * self._config.drift_x * p.depth * dt
            p.y += dy
            p.x += drift

            # Wrap softly around visible viewport edges so particles never drift out of bounds
            if p.x < margin:
                p.x = w - margin
            elif p.x > w - margin:
                p.x = margin

            if p.speed_y >= 0.0 and p.y > h - margin:
                self._particles[idx] = self._spawn_particle(random_y=False, spawn_y=margin)
            elif p.speed_y < 0.0 and p.y < margin:
                self._particles[idx] = self._spawn_particle(random_y=False, spawn_y=h - margin)

    def _spawn_particle(self, *, random_y: bool, spawn_y: float | None = None) -> SeasonalParticle:
        w = max(12.0, float(self._width))
        h = max(12.0, float(self._height))
        depth = self._rng.uniform(0.45, 1.0)
        sz_min = min(self._config.min_size, self._config.max_size)
        sz_max = max(self._config.min_size, self._config.max_size)
        size = (sz_min + (sz_max - sz_min) * ((depth - 0.45) / 0.55)) * self._rng.uniform(0.85, 1.15)
        size = max(1.2, min(sz_max * 1.1, size))

        preset = self._config.preset
        if preset == "gentle_snow":
            speed_y = self._rng.uniform(16.0, 32.0)
            kind = "snow"
        elif preset == "floating_snowflakes":
            speed_y = self._rng.uniform(9.0, 18.0)
            kind = "snow"
        elif preset == "festive_sparkle":
            speed_y = self._rng.uniform(-16.0, -7.0)
            kind = "sparkle"
        else:
            speed_y = self._rng.uniform(6.0, 14.0)
            kind = "glimmer"

        return SeasonalParticle(
            x=self._rng.uniform(4.0, max(5.0, w - 4.0)),
            y=self._rng.uniform(4.0, max(5.0, h - 4.0)) if random_y else (spawn_y if spawn_y is not None else 4.0),
            size=size,
            speed_y=speed_y,
            drift_amp=self._rng.uniform(0.6, 1.2),
            phase=self._rng.uniform(0.0, math.tau),
            depth=depth,
            kind=kind,
        )

    def paint(self, painter: QPainter, *, alpha_multiplier: float = 1.0) -> int:
        """Render bounded environmental particles cleanly using QPainter vector primitives."""
        if not self.is_active() or not self._particles or alpha_multiplier <= 0.01:
            return 0

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        base_color = QColor(self._config.accent_hex)
        if not base_color.isValid():
            base_color = QColor("#FFFFFF")
        alt_color = QColor(self._config.secondary_hex)
        if not alt_color.isValid():
            alt_color = QColor("#BAE6FD")

        drawn = 0
        for idx, p in enumerate(self._particles):
            twinkle = 0.72 + 0.28 * math.sin(self._elapsed_s * 2.4 + p.phase)
            alpha_f = self._config.opacity * p.depth * twinkle * max(0.0, min(1.0, alpha_multiplier))
            alpha = max(12, min(230, round(alpha_f * 255)))
            col = QColor(base_color if idx % 2 == 0 else alt_color)
            col.setAlpha(alpha)

            if p.kind == "snow":
                halo = QColor(100, 116, 139, max(10, alpha // 3))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(halo)
                painter.drawEllipse(QPointF(p.x, p.y), p.size * 0.5 + 1.0, p.size * 0.5 + 1.0)
                painter.setBrush(col)
                painter.drawEllipse(QPointF(p.x, p.y), p.size * 0.5, p.size * 0.5)
                if p.size >= 3.8 and p.depth > 0.78:
                    glint = QColor(255, 255, 255, max(16, alpha - 30))
                    painter.setPen(QPen(glint, 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    r = p.size * 0.55
                    painter.drawLine(QPointF(p.x - r, p.y), QPointF(p.x + r, p.y))
                    painter.drawLine(QPointF(p.x, p.y - r), QPointF(p.x, p.y + r))
            else:
                r = p.size * 0.72
                inner = r * 0.34
                path = QPainterPath()
                path.moveTo(p.x, p.y - r)
                path.lineTo(p.x + inner, p.y - inner)
                path.lineTo(p.x + r, p.y)
                path.lineTo(p.x + inner, p.y + inner)
                path.lineTo(p.x, p.y + r)
                path.lineTo(p.x - inner, p.y + inner)
                path.lineTo(p.x - r, p.y)
                path.lineTo(p.x - inner, p.y - inner)
                path.closeSubpath()
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(col)
                painter.drawPath(path)
            drawn += 1

        painter.restore()
        return drawn
