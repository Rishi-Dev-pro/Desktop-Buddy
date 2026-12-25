"""Reusable 2.5D rig animation primitives, easing curves, expressions, and profile builder."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from desktop_buddy.animation.rig_models import (
    CharacterRigDefinition,
    RigPartTransform,
    add_transforms,
)

# Facial expression variant fallback chains so packs without every sub-variant stay graceful.
EXPRESSION_PRESETS: dict[str, dict[str, tuple[str, ...]]] = {
    "calm": {
        "eyes": ("neutral", "calm"),
        "eyebrows": ("neutral", "calm"),
        "mouth": ("neutral", "smile"),
        "cheeks": ("soft",),
    },
    "neutral": {
        "eyes": ("neutral",),
        "eyebrows": ("neutral",),
        "mouth": ("neutral",),
        "cheeks": ("soft",),
    },
    "happy": {
        "eyes": ("happy", "neutral"),
        "eyebrows": ("happy", "neutral"),
        "mouth": ("smile", "open", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "excited": {
        "eyes": ("excited", "happy", "neutral"),
        "eyebrows": ("happy", "neutral"),
        "mouth": ("open", "smile", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "sad": {
        "eyes": ("sad", "sleepy", "neutral"),
        "eyebrows": ("sad", "neutral"),
        "mouth": ("pout", "sad", "neutral"),
        "cheeks": ("soft",),
    },
    "frustrated": {
        "eyes": ("frustrated", "sad", "neutral"),
        "eyebrows": ("stern", "sad", "neutral"),
        "mouth": ("pout", "neutral"),
        "cheeks": ("soft",),
    },
    "angry": {
        "eyes": ("frustrated", "sad", "neutral"),
        "eyebrows": ("stern", "sad", "neutral"),
        "mouth": ("pout", "neutral"),
        "cheeks": ("soft",),
    },
    "curious": {
        "eyes": ("curious", "neutral"),
        "eyebrows": ("tilted", "happy", "neutral"),
        "mouth": ("neutral", "smile"),
        "cheeks": ("soft",),
    },
    "surprised": {
        "eyes": ("surprised", "curious", "neutral"),
        "eyebrows": ("happy", "tilted", "neutral"),
        "mouth": ("surprised", "open", "neutral"),
        "cheeks": ("soft",),
    },
    "sleepy": {
        "eyes": ("sleepy", "blink", "neutral"),
        "eyebrows": ("sad", "neutral"),
        "mouth": ("neutral", "open"),
        "cheeks": ("soft",),
    },
    "embarrassed": {
        "eyes": ("shy", "happy", "neutral"),
        "eyebrows": ("sad", "tilted", "neutral"),
        "mouth": ("pout", "smile", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "shy": {
        "eyes": ("shy", "happy", "neutral"),
        "eyebrows": ("sad", "neutral"),
        "mouth": ("smile", "pout", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "comforting": {
        "eyes": ("happy", "shy", "neutral"),
        "eyebrows": ("happy", "sad", "neutral"),
        "mouth": ("smile", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "playful": {
        "eyes": ("playful", "happy", "curious", "neutral"),
        "eyebrows": ("tilted", "happy", "neutral"),
        "mouth": ("smile", "open", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "laughing": {
        "eyes": ("laughing", "excited", "happy", "neutral"),
        "eyebrows": ("happy", "neutral"),
        "mouth": ("open", "smile", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "petting": {
        "eyes": ("petting", "happy", "shy", "neutral"),
        "eyebrows": ("happy", "sad", "neutral"),
        "mouth": ("smile", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "playing": {
        "eyes": ("playful", "laughing", "happy", "curious", "neutral"),
        "eyebrows": ("tilted", "happy", "neutral"),
        "mouth": ("open", "smile", "neutral"),
        "cheeks": ("blush", "soft"),
    },
    "thinking": {
        "eyes": ("curious", "neutral"),
        "eyebrows": ("tilted", "neutral"),
        "mouth": ("neutral",),
        "cheeks": ("soft",),
    },
    "listening": {
        "eyes": ("curious", "neutral"),
        "eyebrows": ("happy", "neutral"),
        "mouth": ("neutral", "smile"),
        "cheeks": ("soft",),
    },
    "typing": {
        "eyes": ("typing", "curious", "neutral"),
        "eyebrows": ("tilted", "neutral"),
        "mouth": ("neutral",),
        "cheeks": ("soft",),
    },
}


def apply_easing(easing: str, t: float) -> float:
    """Apply named easing function to normalized time ``t`` clamped in [0, 1]."""
    u = max(0.0, min(1.0, float(t)))
    if easing == "linear":
        return u
    if easing == "ease_in_out":
        return 0.5 - 0.5 * math.cos(math.pi * u)
    if easing == "ease_out_cubic":
        inv = 1.0 - u
        return 1.0 - inv * inv * inv
    if easing == "ease_out_back":
        c1 = 1.4
        c3 = c1 + 1.0
        return 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)
    return 0.5 - 0.5 * math.cos(math.pi * u)


def sample_track_values(values: Sequence[float], phase: float, *, easing: str = "ease_in_out") -> float:
    """Sample a uniform keyframe list cleanly across ``phase`` in [0, 1]."""
    if not values:
        return 0.0
    if len(values) == 1:
        return float(values[0])
    t = max(0.0, min(1.0, float(phase)))
    span = len(values) - 1
    scaled = t * span
    idx = min(span - 1, math.floor(scaled))
    local_t = apply_easing(easing, scaled - idx)
    v0 = float(values[idx])
    v1 = float(values[idx + 1])
    return v0 + (v1 - v0) * local_t


@dataclass(frozen=True)
class RigClipDefinition:
    """Reusable keyframed animation curve targeting semantic rig slots or part IDs."""

    name: str
    duration_ms: int = 1200
    loop: bool = False
    priority: int = 10
    interruptible: bool = True
    next_state: str | None = "idle"
    easing: str = "ease_in_out"
    expression: str = "calm"
    tracks: Mapping[str, Mapping[str, tuple[float, ...]]] = field(default_factory=dict)
    continuous: bool = True

    def evaluate(
        self,
        phase: float,
        rig: CharacterRigDefinition,
    ) -> dict[str, RigPartTransform]:
        """Evaluate every tracked channel onto concrete ``rig`` part IDs for ``phase``."""
        t = max(0.0, min(1.0, float(phase)))
        resolved: dict[str, RigPartTransform] = {}
        for target_key, channels in self.tracks.items():
            target_ids = _resolve_target_part_ids(target_key, rig)
            if not target_ids:
                continue
            tf = RigPartTransform(
                tx=sample_track_values(channels.get("tx", (0.0,)), t, easing=self.easing),
                ty=sample_track_values(channels.get("ty", (0.0,)), t, easing=self.easing),
                rot=sample_track_values(channels.get("rot", (0.0,)), t, easing=self.easing),
                sx=sample_track_values(channels.get("sx", (1.0,)), t, easing=self.easing),
                sy=sample_track_values(channels.get("sy", (1.0,)), t, easing=self.easing),
                opacity=max(
                    0.0,
                    min(1.0, sample_track_values(channels.get("opacity", (1.0,)), t, easing=self.easing)),
                ),
            )
            for pid in target_ids:
                existing = resolved.get(pid)
                resolved[pid] = add_transforms(existing, tf) if existing is not None else tf
        return resolved


def _resolve_target_part_ids(target_key: str, rig: CharacterRigDefinition) -> tuple[str, ...]:
    if target_key == "root":
        return ("root",)
    if target_key in rig.parts:
        return (target_key,)
    norm = target_key.strip().lower()
    matched = tuple(pid for pid, spec in rig.parts.items() if spec.slot == norm or pid.lower() == norm)
    return matched


@dataclass(frozen=True)
class RigAnimationProfile:
    """Character-configurable animation parameters, blink intervals, and clip dictionary."""

    preset: str = "default_gentle"
    blink_interval_ms: tuple[int, int] = (2800, 5200)
    blink_duration_ms: int = 140
    breath_period_ms: int = 2400
    idle_amplitude: float = 1.0
    bounce_scale: float = 1.0
    blend_duration_ms: int = 160
    idle_continuous: bool = False
    idle_pulse_interval_ms: int = 4200
    clips: dict[str, RigClipDefinition] = field(default_factory=dict)

    def get_clip(self, state_name: str) -> RigClipDefinition | None:
        """Resolve clip by exact name or semantic fallback."""
        norm = state_name.strip().lower()
        if norm in self.clips:
            return self.clips[norm]
        fallbacks = {
            "watching": "curious",
            "typing": "thinking",
            "listening": "nodding",
            "hugging": "happy",
            "laughing": "excited",
            "petting": "happy",
            "playing": "hopping",
            "angry": "frustrated",
            "embarrassed": "shy",
            "comforting": "calm",
            "playful": "head_tilt",
            "talking": "nodding",
            "hopping": "happy",
            "settling": "idle",
            "motion_pickup_graceful": "curious",
            "motion_pickup_bouncy": "excited",
            "motion_pickup_flustered": "shy",
            "motion_pickup_shy": "shy",
            "motion_pickup_curious": "head_tilt",
            "motion_fast_dizzy": "surprised",
            "motion_fast_composed": "surprised",
            "motion_height_nervous": "sad",
            "motion_height_relief": "happy",
            "motion_sudden_stop": "surprised",
            "motion_position_happy": "happy",
            "motion_position_huff": "frustrated",
            "motion_attention_wave": "waving",
            "motion_recovery": "calm",
        }
        cursor = fallbacks.get(norm)
        while cursor:
            if cursor in self.clips:
                return self.clips[cursor]
            cursor = fallbacks.get(cursor)
        return self.clips.get("idle")


def _scale_tuple(values: Sequence[float], factor: float) -> tuple[float, ...]:
    return tuple(round(float(v) * factor, 4) for v in values)


def _scale_tracks(
    raw_tracks: Mapping[str, Mapping[str, tuple[float, ...]]],
    *,
    amp: float,
    bounce: float,
) -> dict[str, dict[str, tuple[float, ...]]]:
    out: dict[str, dict[str, tuple[float, ...]]] = {}
    for target, channels in raw_tracks.items():
        scaled_ch: dict[str, tuple[float, ...]] = {}
        for ch_name, seq in channels.items():
            if ch_name in {"tx", "ty"}:
                scaled_ch[ch_name] = _scale_tuple(seq, bounce if target in {"root", "body"} else amp)
            elif ch_name == "rot":
                scaled_ch[ch_name] = _scale_tuple(seq, amp)
            else:
                scaled_ch[ch_name] = tuple(float(v) for v in seq)
        out[target] = scaled_ch
    return out


def build_default_clips(
    *,
    preset: str = "default_gentle",
    idle_amplitude: float = 1.0,
    bounce_scale: float = 1.0,
    breath_period_ms: int = 2400,
    idle_continuous: bool = False,
) -> dict[str, RigClipDefinition]:
    """Construct the reusable standard clip suite parameterized by character profile."""
    if preset == "bouncy_chibi":
        amp = 1.2 * idle_amplitude
        bounce = 1.25 * bounce_scale
    elif preset == "composed_grace":
        amp = 0.65 * idle_amplitude
        bounce = 0.60 * bounce_scale
    else:
        amp = idle_amplitude
        bounce = bounce_scale

    clips: dict[str, RigClipDefinition] = {
        "idle": RigClipDefinition(
            name="idle",
            duration_ms=max(1200, breath_period_ms),
            loop=True,
            priority=0,
            interruptible=True,
            next_state=None,
            easing="ease_in_out",
            expression="calm",
            continuous=idle_continuous,
            tracks=_scale_tracks(
                {
                    "body": {
                        "ty": (0.0, -2.5, 0.0, -1.5, 0.0),
                        "sy": (1.0, 1.022, 1.0, 1.014, 1.0),
                        "sx": (1.0, 0.99, 1.0, 0.994, 1.0),
                    },
                    "head": {"rot": (0.0, 2.0, 0.0, -1.8, 0.0), "ty": (0.0, -0.8, 0.0, -0.5, 0.0)},
                    "arm_left": {"rot": (0.0, 4.0, 0.0, -2.5, 0.0)},
                    "arm_right": {"rot": (0.0, -4.0, 0.0, 2.5, 0.0)},
                    "back_accessories": {"rot": (0.0, 2.8, 0.0, -2.8, 0.0)},
                    "hair_front": {"rot": (0.0, -1.5, 0.0, 1.5, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "happy": RigClipDefinition(
            name="happy",
            duration_ms=1100,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            easing="ease_out_back",
            expression="happy",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -10.0, 0.0, -6.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.88, 1.0, 0.92, 1.0)},
                    "body": {"sy": (1.0, 0.94, 1.05, 0.98, 1.0), "rot": (0.0, -3.5, 3.5, 0.0)},
                    "head": {"rot": (0.0, 5.5, -5.5, 2.5, 0.0)},
                    "arm_left": {"rot": (0.0, 24.0, 12.0, 20.0, 0.0)},
                    "arm_right": {"rot": (0.0, -24.0, -12.0, -20.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "excited": RigClipDefinition(
            name="excited",
            duration_ms=1200,
            loop=False,
            priority=30,
            interruptible=False,
            next_state="idle",
            easing="ease_out_back",
            expression="excited",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -15.0, 0.0, -11.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.82, 1.0, 0.86, 1.0)},
                    "body": {"rot": (0.0, -5.0, 5.0, -4.0, 0.0), "sy": (1.0, 1.06, 0.94, 1.04, 1.0)},
                    "head": {"rot": (0.0, -6.0, 6.0, -4.0, 0.0)},
                    "arm_left": {"rot": (0.0, 38.0, 15.0, 38.0, 0.0)},
                    "arm_right": {"rot": (0.0, -38.0, -15.0, -38.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "waving": RigClipDefinition(
            name="waving",
            duration_ms=1250,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            expression="happy",
            tracks=_scale_tracks(
                {
                    "body": {"rot": (0.0, -2.5, -2.0, -2.5, 0.0)},
                    "head": {"rot": (0.0, 6.0, 4.5, 6.0, 0.0)},
                    "arm_right": {"rot": (0.0, -34.0, -14.0, -32.0, 0.0)},
                    "arm_left": {"rot": (0.0, 6.0, 6.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "nodding": RigClipDefinition(
            name="nodding",
            duration_ms=900,
            loop=False,
            priority=18,
            interruptible=True,
            next_state="idle",
            expression="happy",
            tracks=_scale_tracks(
                {
                    "head": {"ty": (0.0, 4.0, -1.0, 3.5, 0.0), "rot": (0.0, 3.0, 0.0, 2.5, 0.0)},
                    "body": {"ty": (0.0, 1.5, 0.0, 1.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "head_tilt": RigClipDefinition(
            name="head_tilt",
            duration_ms=1300,
            loop=False,
            priority=16,
            interruptible=True,
            next_state="idle",
            expression="curious",
            tracks=_scale_tracks(
                {
                    "head": {"rot": (0.0, 12.0, 12.0, 0.0), "tx": (0.0, 2.0, 2.0, 0.0)},
                    "body": {"rot": (0.0, 2.5, 2.5, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "curious": RigClipDefinition(
            name="curious",
            duration_ms=1400,
            loop=False,
            priority=16,
            interruptible=True,
            next_state="idle",
            expression="curious",
            tracks=_scale_tracks(
                {
                    "head": {"rot": (0.0, -10.5, -10.5, 0.0), "ty": (0.0, -2.0, -2.0, 0.0)},
                    "arm_left": {"rot": (0.0, 10.0, 10.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "surprised": RigClipDefinition(
            name="surprised",
            duration_ms=1050,
            loop=False,
            priority=26,
            interruptible=True,
            next_state="idle",
            easing="ease_out_back",
            expression="surprised",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -9.0, -2.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.88, 0.96, 1.0)},
                    "head": {"sy": (1.0, 1.05, 1.0), "ty": (0.0, -3.5, 0.0)},
                    "arm_left": {"rot": (0.0, 26.0, 14.0, 0.0)},
                    "arm_right": {"rot": (0.0, -26.0, -14.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "shy": RigClipDefinition(
            name="shy",
            duration_ms=1500,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            expression="shy",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, 2.0, 2.0, 0.0), "rot": (0.0, -3.0, -3.0, 0.0)},
                    "head": {"rot": (0.0, 8.0, 8.0, 0.0), "ty": (0.0, 2.0, 2.0, 0.0)},
                    "arm_left": {"rot": (0.0, -10.0, -10.0, 0.0)},
                    "arm_right": {"rot": (0.0, 10.0, 10.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "thinking": RigClipDefinition(
            name="thinking",
            duration_ms=1800,
            loop=True,
            priority=15,
            interruptible=True,
            next_state=None,
            expression="curious",
            tracks=_scale_tracks(
                {
                    "head": {"rot": (0.0, -7.5, -5.0, 0.0), "ty": (0.0, -1.5, -1.5, 0.0)},
                    "arm_right": {"rot": (0.0, -22.0, -18.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "talking": RigClipDefinition(
            name="talking",
            duration_ms=900,
            loop=True,
            priority=24,
            interruptible=True,
            next_state=None,
            expression="happy",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, -2.5, 0.0, -2.0, 0.0)},
                    "head": {"rot": (0.0, 3.5, -2.0, 3.0, 0.0)},
                    "arm_left": {"rot": (0.0, 8.0, 0.0, 6.0, 0.0)},
                    "arm_right": {"rot": (0.0, -8.0, 0.0, -6.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "listening": RigClipDefinition(
            name="listening",
            duration_ms=1600,
            loop=True,
            priority=15,
            interruptible=True,
            next_state=None,
            expression="calm",
            tracks=_scale_tracks(
                {
                    "head": {"rot": (0.0, 4.5, 3.5, 0.0)},
                    "body": {"ty": (0.0, -1.2, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "watching": RigClipDefinition(
            name="watching",
            duration_ms=1800,
            loop=True,
            priority=12,
            interruptible=True,
            next_state=None,
            expression="curious",
            tracks=_scale_tracks(
                {
                    "head": {"rot": (0.0, -4.5, 4.5, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "typing": RigClipDefinition(
            name="typing",
            duration_ms=700,
            loop=True,
            priority=14,
            interruptible=True,
            next_state=None,
            expression="curious",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, 1.5, 0.0, 1.5, 0.0)},
                    "head": {"rot": (0.0, 2.0, -2.0, 2.0, 0.0)},
                    "arm_left": {"rot": (0.0, 14.0, -6.0, 14.0, 0.0)},
                    "arm_right": {"rot": (0.0, -14.0, 6.0, -14.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "walking": RigClipDefinition(
            name="walking",
            duration_ms=950,
            loop=True,
            priority=14,
            interruptible=True,
            next_state=None,
            expression="happy",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -6.0, 0.0, -6.0, 0.0)},
                    "body": {"rot": (-3.0, 3.0, -3.0)},
                    "leg_left": {"rot": (-12.0, 12.0, -12.0)},
                    "leg_right": {"rot": (12.0, -12.0, 12.0)},
                    "arm_left": {"rot": (14.0, -14.0, 14.0)},
                    "arm_right": {"rot": (-14.0, 14.0, -14.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "hopping": RigClipDefinition(
            name="hopping",
            duration_ms=1000,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            easing="ease_out_back",
            expression="playful",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -14.0, 0.0, -8.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.84, 1.0, 0.90, 1.0)},
                    "body": {"sy": (1.0, 1.06, 0.94, 1.02, 1.0)},
                    "head": {"rot": (0.0, -5.0, 5.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "hugging": RigClipDefinition(
            name="hugging",
            duration_ms=1400,
            loop=False,
            priority=25,
            interruptible=True,
            next_state="idle",
            expression="happy",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, -3.0, 0.0), "sx": (1.0, 1.04, 1.0)},
                    "head": {"rot": (0.0, -6.0, 0.0), "ty": (0.0, 1.5, 0.0)},
                    "arm_left": {"rot": (0.0, -24.0, 0.0)},
                    "arm_right": {"rot": (0.0, 24.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "sad": RigClipDefinition(
            name="sad",
            duration_ms=1800,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            expression="sad",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, 3.5, 3.5, 0.0), "sy": (1.0, 0.97, 0.97, 1.0)},
                    "head": {"ty": (0.0, 4.0, 4.0, 0.0), "rot": (0.0, -5.0, -4.0, 0.0)},
                    "arm_left": {"rot": (0.0, -8.0, -8.0, 0.0)},
                    "arm_right": {"rot": (0.0, 8.0, 8.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "frustrated": RigClipDefinition(
            name="frustrated",
            duration_ms=1400,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            expression="frustrated",
            tracks=_scale_tracks(
                {
                    "head": {"rot": (0.0, -7.0, 5.0, -4.0, 0.0)},
                    "body": {"ty": (0.0, 2.0, 0.0, 2.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "comforting": RigClipDefinition(
            name="comforting",
            duration_ms=1700,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            expression="comforting",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, -1.5, -1.5, 0.0)},
                    "head": {"rot": (0.0, 6.5, 6.5, 0.0)},
                    "arm_right": {"rot": (0.0, -16.0, -12.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "calm": RigClipDefinition(
            name="calm",
            duration_ms=1600,
            loop=False,
            priority=12,
            interruptible=True,
            next_state="idle",
            expression="calm",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, -1.8, 0.0), "sy": (1.0, 1.015, 1.0)},
                    "head": {"rot": (0.0, 2.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "laughing": RigClipDefinition(
            name="laughing",
            duration_ms=1250,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            expression="laughing",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -8.5, -1.5, -7.5, 0.0), "sx": (1.0, 0.98, 1.02, 0.98, 1.0), "sy": (1.0, 1.03, 0.98, 1.025, 1.0)},
                    "body": {"rot": (0.0, -2.8, 2.4, -2.2, 0.0)},
                    "head": {"rot": (0.0, -5.5, 4.5, -4.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "petting": RigClipDefinition(
            name="petting",
            duration_ms=1450,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            expression="petting",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -2.5, 0.0, -2.0, 0.0), "sx": (1.0, 1.025, 1.0, 1.02, 1.0), "sy": (1.0, 0.98, 1.0, 0.985, 1.0)},
                    "body": {"rot": (0.0, 2.2, -1.8, 2.0, 0.0)},
                    "head": {"rot": (0.0, 6.5, -3.0, 5.5, 0.0), "ty": (0.0, 2.0, 0.5, 1.5, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "playing": RigClipDefinition(
            name="playing",
            duration_ms=1350,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            expression="playing",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -11.0, 0.0, -8.5, 0.0), "sx": (1.0, 0.97, 1.035, 0.975, 1.0), "sy": (1.0, 1.04, 0.97, 1.03, 1.0)},
                    "body": {"rot": (0.0, -3.5, 3.5, -2.5, 0.0)},
                    "head": {"rot": (0.0, -7.5, 7.5, -5.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "sleeping": RigClipDefinition(
            name="sleeping",
            duration_ms=2600,
            loop=True,
            priority=8,
            interruptible=True,
            next_state=None,
            expression="sleepy",
            continuous=False,  # Sleeping stays ultra-lightweight (0 Hz timer between scheduled checks)
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, 2.5, 2.5), "sy": (1.0, 0.98, 0.98)},
                    "head": {"ty": (0.0, 3.5, 3.5), "rot": (0.0, 5.0, 5.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_pickup_graceful": RigClipDefinition(
            name="motion_pickup_graceful",
            duration_ms=1150,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="curious",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -7.0, -4.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.90, 0.94, 1.0)},
                    "body": {"rot": (0.0, 2.2, 1.5, 0.0)},
                    "head": {"rot": (0.0, -8.5, -5.0, 0.0), "ty": (0.0, -1.5, -1.0, 0.0)},
                    "arm_left": {"rot": (0.0, 12.0, 8.0, 0.0)},
                    "arm_right": {"rot": (0.0, -16.0, -10.0, 0.0)},
                    "wings": {"rot": (0.0, -8.0, 5.0, 0.0)},
                    "halo": {"ty": (0.0, -4.0, -2.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_pickup_bouncy": RigClipDefinition(
            name="motion_pickup_bouncy",
            duration_ms=1100,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            easing="ease_out_back",
            expression="excited",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -14.0, -4.0, -9.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.82, 0.95, 0.88, 1.0)},
                    "body": {"sy": (1.0, 1.05, 0.96, 1.03, 1.0), "rot": (0.0, -3.5, 3.0, -2.0, 0.0)},
                    "head": {"rot": (0.0, -6.5, 5.5, -3.0, 0.0)},
                    "arm_left": {"rot": (0.0, 34.0, 18.0, 28.0, 0.0)},
                    "arm_right": {"rot": (0.0, -34.0, -18.0, -28.0, 0.0)},
                    "wings": {"rot": (0.0, -15.0, 10.0, -12.0, 0.0)},
                    "hair_back": {"rot": (0.0, 7.0, -5.0, 4.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_pickup_flustered": RigClipDefinition(
            name="motion_pickup_flustered",
            duration_ms=1250,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="embarrassed",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -6.5, -3.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.91, 0.96, 1.0)},
                    "body": {"rot": (0.0, -3.8, -3.2, 0.0)},
                    "head": {"rot": (0.0, 11.5, 9.5, 0.0), "tx": (0.0, 2.5, 2.0, 0.0)},
                    "arm_left": {"rot": (0.0, -14.0, -12.0, 0.0)},
                    "arm_right": {"rot": (0.0, 14.0, 12.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_pickup_shy": RigClipDefinition(
            name="motion_pickup_shy",
            duration_ms=1300,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="shy",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -7.5, -4.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.90, 0.94, 1.0)},
                    "body": {"sy": (1.0, 0.97, 0.98, 1.0), "rot": (0.0, -2.5, -2.0, 0.0)},
                    "head": {"rot": (0.0, 8.0, 6.0, 0.0), "ty": (0.0, 2.0, 1.5, 0.0)},
                    "arm_left": {"rot": (0.0, -10.0, -8.0, 0.0)},
                    "arm_right": {"rot": (0.0, 10.0, 8.0, 0.0)},
                    "tail": {"rot": (0.0, -12.0, -9.0, 0.0), "ty": (0.0, 3.0, 2.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_pickup_curious": RigClipDefinition(
            name="motion_pickup_curious",
            duration_ms=1150,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="curious",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -9.5, -5.0, 0.0)},
                    "shadow": {"sx": (1.0, 0.88, 0.93, 1.0)},
                    "body": {"rot": (0.0, 2.8, -1.8, 0.0)},
                    "head": {"rot": (0.0, 12.5, 9.5, 0.0), "ty": (0.0, -1.5, -1.0, 0.0)},
                    "arm_left": {"rot": (0.0, 16.0, 10.0, 0.0)},
                    "arm_right": {"rot": (0.0, -20.0, -12.0, 0.0)},
                    "hair_back": {"rot": (0.0, 8.0, 5.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_fast_dizzy": RigClipDefinition(
            name="motion_fast_dizzy",
            duration_ms=1250,
            loop=False,
            priority=26,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="surprised",
            tracks=_scale_tracks(
                {
                    "root": {"tx": (0.0, -7.0, 7.0, -5.0, 0.0), "ty": (0.0, -5.0, -2.0, -4.0, 0.0)},
                    "body": {"rot": (0.0, -8.0, 8.0, -5.0, 0.0), "sx": (1.0, 0.96, 1.04, 0.98, 1.0)},
                    "head": {"rot": (0.0, -13.0, 13.0, -8.0, 0.0), "tx": (0.0, -3.5, 3.5, -2.0, 0.0)},
                    "arm_left": {"rot": (0.0, 32.0, -12.0, 24.0, 0.0)},
                    "arm_right": {"rot": (0.0, -32.0, 12.0, -24.0, 0.0)},
                    "wings": {"rot": (0.0, -16.0, 16.0, -10.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_fast_composed": RigClipDefinition(
            name="motion_fast_composed",
            duration_ms=1050,
            loop=False,
            priority=25,
            interruptible=True,
            next_state="idle",
            easing="ease_out_cubic",
            expression="surprised",
            tracks=_scale_tracks(
                {
                    "root": {"tx": (0.0, -4.0, 3.0, 0.0), "ty": (0.0, -4.5, -1.5, 0.0)},
                    "body": {"rot": (0.0, -4.5, 2.5, 0.0)},
                    "head": {"rot": (0.0, -6.5, 4.0, 0.0)},
                    "arm_left": {"rot": (0.0, 16.0, -4.0, 0.0)},
                    "arm_right": {"rot": (0.0, -16.0, 4.0, 0.0)},
                    "wings": {"rot": (0.0, -9.0, 6.0, 0.0)},
                    "halo": {"tx": (0.0, -3.0, 2.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_height_nervous": RigClipDefinition(
            name="motion_height_nervous",
            duration_ms=1350,
            loop=False,
            priority=26,
            interruptible=True,
            next_state="idle",
            easing="linear",
            expression="sad",
            tracks=_scale_tracks(
                {
                    "root": {"tx": (0.0, -2.5, 2.5, -2.2, 2.2, -1.5, 0.0)},
                    "body": {"ty": (0.0, 3.0, 3.5, 3.0, 2.0, 0.0), "sy": (1.0, 0.96, 0.96, 0.97, 0.98, 1.0)},
                    "head": {"rot": (0.0, -6.0, -3.0, -6.0, -3.0, 0.0), "ty": (0.0, 3.0, 3.0, 2.5, 1.5, 0.0)},
                    "arm_left": {"rot": (0.0, -14.0, -12.0, -14.0, -10.0, 0.0)},
                    "arm_right": {"rot": (0.0, 14.0, 12.0, 14.0, 10.0, 0.0)},
                    "tail": {"rot": (0.0, -18.0, -14.0, -18.0, -12.0, 0.0), "ty": (0.0, 5.0, 5.0, 4.0, 2.0, 0.0)},
                    "wings": {"rot": (0.0, -10.0, 6.0, -10.0, 6.0, 0.0)},
                    "halo": {"ty": (0.0, 2.0, -1.5, 2.0, -1.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_height_relief": RigClipDefinition(
            name="motion_height_relief",
            duration_ms=1300,
            loop=False,
            priority=22,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="happy",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, -2.5, 1.0, 0.0), "sy": (1.0, 1.025, 0.99, 1.0)},
                    "head": {"rot": (0.0, 4.5, -2.0, 0.0), "ty": (0.0, -1.0, 0.5, 0.0)},
                    "tail": {"rot": (0.0, 10.0, -4.0, 0.0), "ty": (0.0, -2.0, 0.0, 0.0)},
                    "wings": {"rot": (0.0, 6.0, -4.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_sudden_stop": RigClipDefinition(
            name="motion_sudden_stop",
            duration_ms=950,
            loop=False,
            priority=24,
            interruptible=True,
            next_state="idle",
            easing="ease_out_back",
            expression="surprised",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, 4.0, -3.5, 0.0)},
                    "shadow": {"sx": (1.0, 1.06, 0.95, 1.0)},
                    "body": {"rot": (0.0, 6.5, -3.5, 0.0), "sy": (1.0, 0.95, 1.03, 1.0)},
                    "head": {"rot": (0.0, -7.5, 4.5, 0.0)},
                    "arm_left": {"rot": (0.0, 22.0, -6.0, 0.0)},
                    "arm_right": {"rot": (0.0, -22.0, 6.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_position_happy": RigClipDefinition(
            name="motion_position_happy",
            duration_ms=1150,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            easing="ease_out_back",
            expression="happy",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -8.5, 0.0, -4.5, 0.0)},
                    "shadow": {"sx": (1.0, 0.89, 1.0, 0.94, 1.0)},
                    "head": {"rot": (0.0, 6.5, -4.5, 3.0, 0.0)},
                    "arm_left": {"rot": (0.0, 20.0, 8.0, 14.0, 0.0)},
                    "arm_right": {"rot": (0.0, -20.0, -8.0, -14.0, 0.0)},
                    "wings": {"rot": (0.0, -10.0, 6.0, -6.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_position_huff": RigClipDefinition(
            name="motion_position_huff",
            duration_ms=1200,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="shy",
            tracks=_scale_tracks(
                {
                    "body": {"rot": (0.0, 3.8, 3.5, 0.0), "ty": (0.0, 1.8, 1.8, 0.0)},
                    "head": {"rot": (0.0, -10.5, -9.5, 0.0), "tx": (0.0, -1.5, -1.2, 0.0)},
                    "arm_left": {"rot": (0.0, -14.0, -14.0, 0.0)},
                    "arm_right": {"rot": (0.0, 14.0, 14.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_attention_wave": RigClipDefinition(
            name="motion_attention_wave",
            duration_ms=1300,
            loop=False,
            priority=20,
            interruptible=True,
            next_state="idle",
            easing="ease_out_back",
            expression="playful",
            tracks=_scale_tracks(
                {
                    "root": {"ty": (0.0, -9.0, 0.0, -6.5, 0.0)},
                    "shadow": {"sx": (1.0, 0.89, 1.0, 0.92, 1.0)},
                    "head": {"rot": (0.0, 7.5, -3.5, 6.0, 0.0)},
                    "arm_right": {"rot": (0.0, -36.0, -16.0, -34.0, 0.0)},
                    "arm_left": {"rot": (0.0, 10.0, 6.0, 10.0, 0.0)},
                    "wings": {"rot": (0.0, -12.0, 8.0, -10.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
        "motion_recovery": RigClipDefinition(
            name="motion_recovery",
            duration_ms=1050,
            loop=False,
            priority=18,
            interruptible=True,
            next_state="idle",
            easing="ease_in_out",
            expression="calm",
            tracks=_scale_tracks(
                {
                    "body": {"ty": (0.0, -2.0, 0.5, 0.0), "rot": (0.0, 2.2, -1.5, 0.0)},
                    "head": {"rot": (0.0, -4.0, 2.5, 0.0)},
                    "arm_left": {"rot": (0.0, 6.0, -2.0, 0.0)},
                    "arm_right": {"rot": (0.0, -6.0, 2.0, 0.0)},
                    "tail": {"rot": (0.0, 5.0, -3.0, 0.0)},
                },
                amp=amp,
                bounce=bounce,
            ),
        ),
    }
    return clips


def _parse_manifest_tracks(raw_tracks: Any) -> dict[str, dict[str, tuple[float, ...]]]:
    parsed: dict[str, dict[str, tuple[float, ...]]] = {}
    if not isinstance(raw_tracks, Mapping):
        return parsed
    for key, seq in raw_tracks.items():
        if not isinstance(key, str) or "." not in key or not isinstance(seq, (list, tuple)) or not seq:
            continue
        target_part, channel = key.split(".", 1)
        ch = channel.strip().lower()
        if ch not in {"tx", "ty", "rot", "sx", "sy", "opacity"}:
            continue
        nums = tuple(float(v) for v in seq if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)))
        if nums:
            parsed.setdefault(target_part.strip(), {})[ch] = nums
    return parsed


def build_animation_profile_from_manifest(
    animation_profile_meta: Mapping[str, Any] | None,
) -> RigAnimationProfile:
    """Construct a complete ``RigAnimationProfile`` by merging manifest overrides cleanly."""
    raw = animation_profile_meta if isinstance(animation_profile_meta, Mapping) else {}
    preset = str(raw.get("preset") or "default_gentle").strip().lower()
    if preset not in {"default_gentle", "bouncy_chibi", "composed_grace"}:
        preset = "default_gentle"

    raw_blink = raw.get("blink_interval_ms")
    blink_min, blink_max = 2800, 5200
    if isinstance(raw_blink, (list, tuple)) and len(raw_blink) == 2:
        b0, b1 = raw_blink
        if isinstance(b0, int) and isinstance(b1, int) and 600 <= b0 <= b1 <= 30000:
            blink_min, blink_max = b0, b1

    blink_dur = int(raw.get("blink_duration_ms", 140)) if isinstance(raw.get("blink_duration_ms"), int) else 140
    blink_dur = max(60, min(500, blink_dur))
    breath_period = int(raw.get("breath_period_ms", 2400)) if isinstance(raw.get("breath_period_ms"), int) else 2400
    breath_period = max(900, min(8000, breath_period))

    idle_amp = raw.get("idle_amplitude", 1.0)
    idle_amp_f = max(0.2, min(2.5, float(idle_amp))) if isinstance(idle_amp, (int, float)) and not isinstance(idle_amp, bool) else 1.0
    bounce_sc = raw.get("bounce_scale", 1.0)
    bounce_sc_f = max(0.2, min(2.5, float(bounce_sc))) if isinstance(bounce_sc, (int, float)) and not isinstance(bounce_sc, bool) else 1.0
    blend_ms = int(raw.get("motion_smoothing_ms", 160)) if isinstance(raw.get("motion_smoothing_ms"), int) else 160
    blend_ms = max(0, min(600, blend_ms))
    idle_continuous = bool(raw.get("idle_continuous", False))
    idle_pulse_ms = int(raw.get("idle_pulse_interval_ms", 4200)) if isinstance(raw.get("idle_pulse_interval_ms"), int) else 4200
    idle_pulse_ms = max(1500, min(20000, idle_pulse_ms))

    clips = build_default_clips(
        preset=preset,
        idle_amplitude=idle_amp_f,
        bounce_scale=bounce_sc_f,
        breath_period_ms=breath_period,
        idle_continuous=idle_continuous,
    )

    raw_clips = raw.get("clips")
    if isinstance(raw_clips, Mapping):
        for clip_name, clip_cfg in raw_clips.items():
            if not isinstance(clip_name, str) or not clip_name.strip() or not isinstance(clip_cfg, Mapping):
                continue
            cname = clip_name.strip().lower()
            base_clip = clips.get(cname)
            tracks = _parse_manifest_tracks(clip_cfg.get("tracks"))
            if not tracks and base_clip is not None:
                tracks = {k: dict(v) for k, v in base_clip.tracks.items()}
            dur = int(clip_cfg.get("duration_ms", base_clip.duration_ms if base_clip else 1200))
            loop = bool(clip_cfg.get("loop", base_clip.loop if base_clip else False))
            priority = int(clip_cfg.get("priority", base_clip.priority if base_clip else 15))
            interruptible = bool(clip_cfg.get("interruptible", base_clip.interruptible if base_clip else True))
            next_st = clip_cfg.get("next_state", base_clip.next_state if base_clip else "idle")
            easing = str(clip_cfg.get("easing", base_clip.easing if base_clip else "ease_in_out"))
            expr = str(clip_cfg.get("expression", base_clip.expression if base_clip else "calm")).strip().lower()
            continuous = bool(clip_cfg.get("continuous", base_clip.continuous if base_clip else (not loop)))
            clips[cname] = RigClipDefinition(
                name=cname,
                duration_ms=max(120, min(10000, dur)),
                loop=loop,
                priority=max(0, min(100, priority)),
                interruptible=interruptible,
                next_state=str(next_st).strip().lower() if isinstance(next_st, str) and next_st.strip() else None,
                easing=easing,
                expression=expr if expr in EXPRESSION_PRESETS else "calm",
                tracks=tracks,
                continuous=continuous,
            )

    return RigAnimationProfile(
        preset=preset,
        blink_interval_ms=(blink_min, blink_max),
        blink_duration_ms=blink_dur,
        breath_period_ms=breath_period,
        idle_amplitude=idle_amp_f,
        bounce_scale=bounce_sc_f,
        blend_duration_ms=blend_ms,
        idle_continuous=idle_continuous,
        idle_pulse_interval_ms=idle_pulse_ms,
        clips=clips,
    )


def resolve_expression_variants(
    rig: CharacterRigDefinition,
    expression_name: str,
    *,
    is_blinking: bool = False,
) -> dict[str, str]:
    """Resolve concrete layer variant keys cleanly across facial parts with blink handling."""
    preset = EXPRESSION_PRESETS.get(expression_name.strip().lower(), EXPRESSION_PRESETS["calm"])
    overrides: dict[str, str] = {}

    for part_id, spec in rig.parts.items():
        if not spec.variants:
            continue
        slot_key = spec.slot
        if slot_key == "eyes" and is_blinking and "blink" in spec.variants:
            overrides[part_id] = "blink"
            continue

        candidates = preset.get(slot_key, ())
        chosen = next((cand for cand in candidates if cand in spec.variants), None)
        if chosen is None:
            chosen = spec.default_variant if spec.default_variant in spec.variants else next(iter(spec.variants))
        overrides[part_id] = chosen

    return overrides
