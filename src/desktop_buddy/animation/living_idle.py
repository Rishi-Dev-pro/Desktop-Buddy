"""Phase 14 Living Idle System: character-specific breathing, blinking, secondary motion, and micro-action scheduler."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, field

from desktop_buddy.animation.rig_animations import sample_track_values
from desktop_buddy.animation.rig_models import (
    CharacterRigDefinition,
    RigPartTransform,
    add_transforms,
)


@dataclass(frozen=True)
class IdleMicroActionSpec:
    """Bounded, drift-free idle micro-action burst starting and ending cleanly at neutral (0/1)."""

    action_id: str
    duration_ms: int
    weight: float
    cooldown_ms: int
    expression: str | None = None
    blink_mode: str = "none"  # "none" | "single" | "double" | "slow"
    easing: str = "ease_in_out"
    tracks: Mapping[str, Mapping[str, tuple[float, ...]]] = field(default_factory=dict)

    def evaluate(self, phase: float, rig: CharacterRigDefinition | None = None) -> dict[str, RigPartTransform]:
        """Evaluate additive transform offsets cleanly over normalized ``phase`` in [0, 1]."""
        t = max(0.0, min(1.0, float(phase)))
        out: dict[str, RigPartTransform] = {}
        for part_id, channels in self.tracks.items():
            if rig is not None and part_id not in rig.parts:
                continue
            out[part_id] = RigPartTransform(
                tx=sample_track_values(channels.get("tx", (0.0,)), t, easing=self.easing),
                ty=sample_track_values(channels.get("ty", (0.0,)), t, easing=self.easing),
                rot=sample_track_values(channels.get("rot", (0.0,)), t, easing=self.easing),
                sx=1.0 + sample_track_values(channels.get("sx", (0.0,)), t, easing=self.easing),
                sy=1.0 + sample_track_values(channels.get("sy", (0.0,)), t, easing=self.easing),
                opacity=1.0,
                visible=True,
            )
        return out


@dataclass(frozen=True)
class CharacterIdleProfile:
    """Complete idle personality blueprint for one companion rig."""

    character_id: str
    archetype: str
    breath_amplitude: float
    breath_period_ms: int
    shoulder_breath_ratio: float
    head_sway_scale: float
    blink_interval_ms: tuple[int, int]
    blink_duration_ms: int
    double_blink_chance: float
    action_interval_ms: tuple[int, int]
    secondary_motion: Mapping[str, Mapping[str, tuple[float, ...]]] = field(default_factory=dict)
    micro_actions: tuple[IdleMicroActionSpec, ...] = ()

    @property
    def action_ids(self) -> tuple[str, ...]:
        return tuple(a.action_id for a in self.micro_actions)

    def get_action(self, action_id: str) -> IdleMicroActionSpec | None:
        for spec in self.micro_actions:
            if spec.action_id == action_id:
                return spec
        return None


def _pulse_action(
    action_id: str,
    *,
    duration_ms: int = 1350,
    weight: float = 1.0,
    cooldown_ms: int = 6500,
    expression: str | None = None,
    blink_mode: str = "single",
    easing: str = "ease_in_out",
    tracks: dict[str, dict[str, tuple[float, ...]]],
) -> IdleMicroActionSpec:
    return IdleMicroActionSpec(
        action_id=action_id,
        duration_ms=duration_ms,
        weight=weight,
        cooldown_ms=cooldown_ms,
        expression=expression,
        blink_mode=blink_mode,
        easing=easing,
        tracks=tracks,
    )


def _breath_base(amp: float, arm_sway: float, shadow_pulse: float = 0.025) -> dict[str, dict[str, tuple[float, ...]]]:
    """Reusable clean 0->peak->0 additive breathing delta for body, shoulders, arms, head & ground shadow."""
    return {
        "body": {
            "ty": (0.0, round(-3.4 * amp, 3), round(-1.2 * amp, 3), round(-2.6 * amp, 3), 0.0),
            "sy": (0.0, round(0.032 * amp, 4), 0.008, round(0.024 * amp, 4), 0.0),
            "sx": (0.0, round(-0.016 * amp, 4), -0.004, round(-0.012 * amp, 4), 0.0),
        },
        "head": {
            "ty": (0.0, round(-1.8 * amp, 3), round(-0.6 * amp, 3), round(-1.4 * amp, 3), 0.0),
        },
        "arm_rest_left": {
            "rot": (0.0, round(arm_sway, 3), 0.0, round(arm_sway * 0.7, 3), 0.0),
            "ty": (0.0, round(-1.4 * amp, 3), 0.0, round(-1.0 * amp, 3), 0.0),
        },
        "arm_rest_right": {
            "rot": (0.0, round(-arm_sway, 3), 0.0, round(-arm_sway * 0.7, 3), 0.0),
            "ty": (0.0, round(-1.4 * amp, 3), 0.0, round(-1.0 * amp, 3), 0.0),
        },
        "ground_shadow": {
            "sx": (0.0, -shadow_pulse, 0.0, -shadow_pulse * 0.6, 0.0),
        },
    }


def _merge_tracks(*track_dicts: Mapping[str, Mapping[str, tuple[float, ...]]]) -> dict[str, dict[str, tuple[float, ...]]]:
    merged: dict[str, dict[str, tuple[float, ...]]] = {}
    for td in track_dicts:
        for part_id, channels in td.items():
            target = merged.setdefault(part_id, {})
            for ch, vals in channels.items():
                target[ch] = tuple(float(v) for v in vals)
    return merged


def build_character_idle_profiles() -> dict[str, CharacterIdleProfile]:
    """Construct distinct, personality-calibrated Living Idle profiles for all 13 companions."""
    profiles: tuple[CharacterIdleProfile, ...] = (
        CharacterIdleProfile(
            character_id="shinobu",
            archetype="calm_grace",
            breath_amplitude=0.88,
            breath_period_ms=2750,
            shoulder_breath_ratio=0.75,
            head_sway_scale=0.90,
            blink_interval_ms=(3200, 5600),
            blink_duration_ms=185,
            double_blink_chance=0.12,
            action_interval_ms=(2600, 4800),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 2.8, 0.0, -1.6, 0.0)},
                "arm_rest_right": {"rot": (0.0, -2.8, 0.0, 1.6, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "graceful_head_tilt",
                    duration_ms=1650,
                    weight=1.35,
                    cooldown_ms=5200,
                    expression="curious",
                    blink_mode="slow",
                    tracks=_merge_tracks(
                        _breath_base(0.90, 3.2),
                        {"head": {"rot": (0.0, 6.2, 6.8, 3.0, 0.0), "tx": (0.0, 1.4, 1.6, 0.0)}, "body": {"rot": (0.0, 1.4, 1.4, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "composed_smile",
                    duration_ms=1550,
                    weight=1.25,
                    cooldown_ms=6800,
                    expression="happy",
                    blink_mode="slow",
                    tracks=_merge_tracks(
                        _breath_base(0.92, 4.0),
                        {"head": {"rot": (0.0, -2.8, 2.5, 0.0), "ty": (0.0, -2.2, -1.6, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "playful_butterfly_poise",
                    duration_ms=1500,
                    weight=1.0,
                    cooldown_ms=7200,
                    expression="playful",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(0.85, 5.2),
                        {
                            "head": {"rot": (0.0, -5.0, 4.0, 0.0), "ty": (0.0, -1.6, 0.0)},
                            "arm_rest_left": {"rot": (0.0, 6.5, 4.0, 0.0)},
                            "arm_rest_right": {"rot": (0.0, -5.5, -3.0, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "gentle_breath_sway",
                    duration_ms=1800,
                    weight=1.4,
                    cooldown_ms=3400,
                    expression=None,
                    blink_mode="slow",
                    tracks=_breath_base(1.0, 3.4),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="mitsuri",
            archetype="bright_cheerful",
            breath_amplitude=1.24,
            breath_period_ms=2150,
            shoulder_breath_ratio=1.15,
            head_sway_scale=1.22,
            blink_interval_ms=(2200, 4100),
            blink_duration_ms=130,
            double_blink_chance=0.40,
            action_interval_ms=(1900, 3600),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 4.8, 0.0, -3.2, 0.0)},
                "arm_rest_right": {"rot": (0.0, -4.8, 0.0, 3.2, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "happy_mini_bounce",
                    duration_ms=1280,
                    weight=1.5,
                    cooldown_ms=4200,
                    expression="happy",
                    blink_mode="double",
                    easing="ease_out_back",
                    tracks={
                        "root": {"ty": (0.0, -7.5, 0.5, -4.8, 0.0)},
                        "ground_shadow": {"sx": (0.0, -0.09, 0.0, -0.05, 0.0)},
                        "body": {"sy": (0.0, -0.04, 0.05, -0.02, 0.0), "rot": (0.0, -2.6, 2.8, 0.0)},
                        "head": {"rot": (0.0, 4.8, -4.2, 2.0, 0.0), "ty": (0.0, -2.4, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 12.0, 5.0, 9.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -12.0, -5.0, -9.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "excited_head_tilt",
                    duration_ms=1400,
                    weight=1.3,
                    cooldown_ms=5200,
                    expression="playful",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.25, 6.2),
                        {"head": {"rot": (0.0, 8.2, 7.6, -2.0, 0.0), "tx": (0.0, 2.2, 1.8, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "braid_sway_joy",
                    duration_ms=1450,
                    weight=1.15,
                    cooldown_ms=5800,
                    expression="shy",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.18, 7.4),
                        {
                            "body": {"rot": (0.0, -2.5, 2.5, 0.0)},
                            "head": {"rot": (0.0, 5.4, -5.4, 0.0), "ty": (0.0, 1.5, -1.5, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "cheerful_breath_pulse",
                    duration_ms=1400,
                    weight=1.2,
                    cooldown_ms=2600,
                    expression=None,
                    blink_mode="double",
                    tracks=_breath_base(1.28, 5.0),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="nezuko",
            archetype="cute_playful",
            breath_amplitude=1.10,
            breath_period_ms=2280,
            shoulder_breath_ratio=1.05,
            head_sway_scale=1.18,
            blink_interval_ms=(2300, 4400),
            blink_duration_ms=140,
            double_blink_chance=0.28,
            action_interval_ms=(2100, 3900),
            secondary_motion={
                "hair_back": {"rot": (0.0, 3.6, 0.0, -3.6, 0.0)},
                "arm_rest_left": {"rot": (0.0, 4.2, 0.0, -2.8, 0.0)},
                "arm_rest_right": {"rot": (0.0, -4.2, 0.0, 2.8, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "cute_head_tilt_curious",
                    duration_ms=1500,
                    weight=1.55,
                    cooldown_ms=4400,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.10, 4.8),
                        {
                            "head": {"rot": (0.0, 9.5, 9.0, 0.0), "tx": (0.0, 2.2, 2.0, 0.0)},
                            "hair_back": {"rot": (0.0, 7.5, 6.5, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "happy_kimono_bob",
                    duration_ms=1320,
                    weight=1.30,
                    cooldown_ms=5200,
                    expression="happy",
                    blink_mode="double",
                    tracks={
                        "root": {"ty": (0.0, -5.2, 0.0, -3.2, 0.0)},
                        "ground_shadow": {"sx": (0.0, -0.06, 0.0, -0.04, 0.0)},
                        "body": {"sy": (0.0, 0.036, 0.0, 0.025, 0.0)},
                        "head": {"rot": (0.0, -4.5, 4.5, 0.0)},
                        "hair_back": {"rot": (0.0, -6.5, 6.5, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 8.5, 3.0, 7.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -8.5, -3.0, -7.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "playful_peek_blink",
                    duration_ms=1420,
                    weight=1.20,
                    cooldown_ms=5800,
                    expression="playful",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.05, 5.2),
                        {
                            "head": {"rot": (0.0, -6.5, 5.2, 0.0), "ty": (0.0, -1.8, 0.0)},
                            "hair_back": {"rot": (0.0, -5.5, 5.0, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "ribbon_hair_breath",
                    duration_ms=1480,
                    weight=1.25,
                    cooldown_ms=2900,
                    expression=None,
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.12, 4.2),
                        {"hair_back": {"rot": (0.0, 4.8, 0.0, -4.2, 0.0)}},
                    ),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="tanjiro",
            archetype="warm_attentive",
            breath_amplitude=1.04,
            breath_period_ms=2350,
            shoulder_breath_ratio=0.95,
            head_sway_scale=1.0,
            blink_interval_ms=(2600, 4900),
            blink_duration_ms=140,
            double_blink_chance=0.18,
            action_interval_ms=(2400, 4500),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 3.6, 0.0, -2.0, 0.0)},
                "arm_rest_right": {"rot": (0.0, -3.6, 0.0, 2.0, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "friendly_smile",
                    duration_ms=1450,
                    weight=1.4,
                    cooldown_ms=5200,
                    expression="happy",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.08, 4.5),
                        {"head": {"ty": (0.0, 2.4, -1.5, 1.8, 0.0), "rot": (0.0, 3.2, -2.2, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "attentive_posture_adjust",
                    duration_ms=1550,
                    weight=1.3,
                    cooldown_ms=5600,
                    expression="calm",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.05, 6.2),
                        {
                            "body": {"rot": (0.0, -2.0, 2.0, 0.0)},
                            "head": {"rot": (0.0, 4.0, 0.0, -3.2, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "curious_look_around",
                    duration_ms=1500,
                    weight=1.15,
                    cooldown_ms=6400,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(0.98, 3.6),
                        {"head": {"rot": (0.0, -6.5, 5.5, 0.0), "tx": (0.0, -2.0, 2.0, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "warm_breath_settle",
                    duration_ms=1500,
                    weight=1.25,
                    cooldown_ms=3000,
                    expression=None,
                    blink_mode="single",
                    tracks=_breath_base(1.06, 3.8),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="giyu",
            archetype="quiet_composed",
            breath_amplitude=0.76,
            breath_period_ms=3150,
            shoulder_breath_ratio=0.55,
            head_sway_scale=0.65,
            blink_interval_ms=(3600, 6200),
            blink_duration_ms=175,
            double_blink_chance=0.05,
            action_interval_ms=(3200, 5600),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 1.8, 0.0, -1.0, 0.0)},
                "arm_rest_right": {"rot": (0.0, -1.8, 0.0, 1.0, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "reserved_glance_left",
                    duration_ms=1700,
                    weight=1.4,
                    cooldown_ms=6000,
                    expression="calm",
                    blink_mode="slow",
                    tracks=_merge_tracks(
                        _breath_base(0.75, 2.2),
                        {"head": {"rot": (0.0, -4.6, -4.8, 0.0), "tx": (0.0, -1.8, -1.8, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "reserved_glance_right",
                    duration_ms=1650,
                    weight=1.25,
                    cooldown_ms=6400,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(0.75, 2.2),
                        {"head": {"rot": (0.0, 4.4, 4.6, 0.0), "tx": (0.0, 1.6, 1.6, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "calm_quiet_exhale",
                    duration_ms=1850,
                    weight=1.5,
                    cooldown_ms=3600,
                    expression=None,
                    blink_mode="slow",
                    tracks=_breath_base(0.82, 2.0, shadow_pulse=0.015),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="obanai",
            archetype="reserved_tsundere",
            breath_amplitude=0.82,
            breath_period_ms=2850,
            shoulder_breath_ratio=0.70,
            head_sway_scale=0.80,
            blink_interval_ms=(3300, 5800),
            blink_duration_ms=155,
            double_blink_chance=0.10,
            action_interval_ms=(2800, 5200),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 2.4, 0.0, -1.2, 0.0)},
                "arm_rest_right": {"rot": (0.0, -2.4, 0.0, 1.2, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "shy_micro_tuck",
                    duration_ms=1550,
                    weight=1.35,
                    cooldown_ms=6400,
                    expression="shy",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(0.80, 3.6),
                        {
                            "body": {"ty": (0.0, 1.8, 1.6, 0.0), "rot": (0.0, -2.0, -2.0, 0.0)},
                            "head": {"rot": (0.0, 5.2, 5.4, 0.0), "ty": (0.0, 1.6, 1.6, 0.0)},
                            "arm_rest_left": {"rot": (0.0, -5.5, -5.0, 0.0)},
                            "arm_rest_right": {"rot": (0.0, 5.5, 5.0, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "kaburamaru_shoulder_weave",
                    duration_ms=1650,
                    weight=1.35,
                    cooldown_ms=5400,
                    expression="curious",
                    blink_mode="single",
                    tracks={
                        "body": {"rot": (0.0, -2.2, 2.2, -1.4, 0.0), "sy": (0.0, 0.02, 0.0, 0.015, 0.0)},
                        "head": {"rot": (0.0, 3.2, -3.5, 1.5, 0.0), "tx": (0.0, 1.2, -1.2, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 3.0, -1.5, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -3.0, 1.5, 0.0)},
                    },
                ),
                _pulse_action(
                    "guarded_glance",
                    duration_ms=1450,
                    weight=1.2,
                    cooldown_ms=5800,
                    expression="curious",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(0.80, 2.5),
                        {"head": {"rot": (0.0, -5.8, -5.2, 0.0), "tx": (0.0, -1.8, -1.6, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "poised_breath",
                    duration_ms=1650,
                    weight=1.3,
                    cooldown_ms=3400,
                    expression=None,
                    blink_mode="single",
                    tracks=_breath_base(0.85, 2.4),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="snowman",
            archetype="bouncy_snowball",
            breath_amplitude=1.26,
            breath_period_ms=2100,
            shoulder_breath_ratio=1.25,
            head_sway_scale=1.15,
            blink_interval_ms=(2200, 4200),
            blink_duration_ms=135,
            double_blink_chance=0.26,
            action_interval_ms=(2000, 3800),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 6.2, 0.0, -4.5, 0.0)},
                "arm_rest_right": {"rot": (0.0, -6.2, 0.0, 4.5, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "snowball_squish_bounce",
                    duration_ms=1280,
                    weight=1.45,
                    cooldown_ms=4200,
                    expression="happy",
                    blink_mode="double",
                    easing="ease_out_back",
                    tracks={
                        "root": {"ty": (0.0, -7.2, 0.0, -4.2, 0.0), "sx": (0.0, -0.025, 0.035, -0.015, 0.0), "sy": (0.0, 0.035, -0.04, 0.02, 0.0)},
                        "ground_shadow": {"sx": (0.0, -0.09, 0.04, -0.05, 0.0)},
                        "head": {"rot": (0.0, -5.0, 5.0, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 14.0, 4.0, 10.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -14.0, -4.0, -10.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "twig_wave_gesture",
                    duration_ms=1450,
                    weight=1.4,
                    cooldown_ms=5200,
                    expression="playful",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.18, 6.0),
                        {
                            "arm_rest_left": {"rot": (0.0, 18.0, 6.0, 16.0, 0.0)},
                            "arm_rest_right": {"rot": (0.0, -12.0, -4.0, -10.0, 0.0)},
                            "head": {"rot": (0.0, 6.2, -4.2, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "curious_carrot_tilt",
                    duration_ms=1380,
                    weight=1.15,
                    cooldown_ms=5600,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.15, 5.2),
                        {"head": {"rot": (0.0, -8.5, -8.0, 0.0), "tx": (0.0, -2.0, -1.8, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "soft_snow_breath",
                    duration_ms=1400,
                    weight=1.25,
                    cooldown_ms=2600,
                    expression=None,
                    blink_mode="single",
                    tracks=_breath_base(1.26, 5.8),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="minecraft_steve",
            archetype="blocky_voxel",
            breath_amplitude=0.90,
            breath_period_ms=2500,
            shoulder_breath_ratio=0.90,
            head_sway_scale=1.0,
            blink_interval_ms=(2600, 4800),
            blink_duration_ms=125,
            double_blink_chance=0.14,
            action_interval_ms=(2300, 4300),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 3.8, 0.0, -2.4, 0.0)},
                "arm_rest_right": {"rot": (0.0, -3.8, 0.0, 2.4, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "blocky_look_left",
                    duration_ms=1400,
                    weight=1.45,
                    cooldown_ms=4800,
                    expression="curious",
                    blink_mode="single",
                    easing="linear",
                    tracks={
                        "head": {"rot": (0.0, -6.5, -6.5, 0.0), "tx": (0.0, -4.5, -4.5, 0.0)},
                        "body": {"ty": (0.0, -2.0, -2.0, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 6.0, 6.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -4.0, -4.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "blocky_look_right",
                    duration_ms=1400,
                    weight=1.35,
                    cooldown_ms=5200,
                    expression="calm",
                    blink_mode="single",
                    easing="linear",
                    tracks={
                        "head": {"rot": (0.0, 6.5, 6.5, 0.0), "tx": (0.0, 4.5, 4.5, 0.0)},
                        "body": {"ty": (0.0, -2.0, -2.0, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 4.0, 4.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -6.0, -6.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "voxel_posture_shift",
                    duration_ms=1300,
                    weight=1.2,
                    cooldown_ms=5600,
                    expression="happy",
                    blink_mode="double",
                    easing="linear",
                    tracks={
                        "root": {"ty": (0.0, -4.0, 0.0, -3.0, 0.0)},
                        "ground_shadow": {"sx": (0.0, -0.05, 0.0, -0.04, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 10.0, 2.0, 8.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -10.0, -2.0, -8.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "voxel_idle_breath",
                    duration_ms=1450,
                    weight=1.2,
                    cooldown_ms=2800,
                    expression=None,
                    blink_mode="single",
                    easing="linear",
                    tracks=_breath_base(0.92, 4.0),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="yuki",
            archetype="curious_snow_fox",
            breath_amplitude=1.02,
            breath_period_ms=2400,
            shoulder_breath_ratio=0.95,
            head_sway_scale=1.15,
            blink_interval_ms=(2400, 4600),
            blink_duration_ms=140,
            double_blink_chance=0.24,
            action_interval_ms=(2100, 3900),
            secondary_motion={
                "back_accessory": {"rot": (0.0, 8.0, 0.0, -6.5, 0.0)},
                "arm_rest_left": {"rot": (0.0, 3.6, 0.0, -2.4, 0.0)},
                "arm_rest_right": {"rot": (0.0, -3.6, 0.0, 2.4, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "fox_ear_twitch_and_tilt",
                    duration_ms=1420,
                    weight=1.55,
                    cooldown_ms=4200,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.02, 4.2),
                        {
                            "head": {"rot": (0.0, 9.2, 5.2, 8.6, 0.0), "ty": (0.0, -2.8, 0.0, -2.0, 0.0)},
                            "back_accessory": {"rot": (0.0, 14.0, -8.0, 12.0, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "fluffy_tail_sway",
                    duration_ms=1550,
                    weight=1.45,
                    cooldown_ms=4600,
                    expression="happy",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.05, 4.5),
                        {
                            "back_accessory": {"rot": (0.0, 16.0, -14.0, 12.0, 0.0), "sx": (0.0, 0.03, -0.02, 0.02, 0.0)},
                            "head": {"rot": (0.0, -4.0, 4.0, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "shy_fox_peek",
                    duration_ms=1480,
                    weight=1.10,
                    cooldown_ms=6200,
                    expression="shy",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(0.95, 3.6),
                        {
                            "head": {"rot": (0.0, -6.5, -6.0, 0.0), "ty": (0.0, 1.8, 1.8, 0.0)},
                            "back_accessory": {"rot": (0.0, -10.0, -6.0, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "snow_fox_breath_wag",
                    duration_ms=1500,
                    weight=1.25,
                    cooldown_ms=2700,
                    expression=None,
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.04, 3.8),
                        {"back_accessory": {"rot": (0.0, 9.5, 0.0, -8.0, 0.0)}},
                    ),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="ginger",
            archetype="energetic_gingerbread",
            breath_amplitude=1.30,
            breath_period_ms=1980,
            shoulder_breath_ratio=1.25,
            head_sway_scale=1.25,
            blink_interval_ms=(2000, 3900),
            blink_duration_ms=125,
            double_blink_chance=0.34,
            action_interval_ms=(1800, 3400),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 5.5, 0.0, -4.0, 0.0)},
                "arm_rest_right": {"rot": (0.0, -5.5, 0.0, 4.0, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "ginger_happy_bounce",
                    duration_ms=1220,
                    weight=1.55,
                    cooldown_ms=3800,
                    expression="happy",
                    blink_mode="double",
                    easing="ease_out_back",
                    tracks={
                        "root": {"ty": (0.0, -8.5, 0.5, -5.5, 0.0)},
                        "ground_shadow": {"sx": (0.0, -0.10, 0.02, -0.06, 0.0)},
                        "body": {"sy": (0.0, -0.04, 0.055, -0.02, 0.0), "rot": (0.0, -3.5, 3.5, 0.0)},
                        "head": {"rot": (0.0, 6.2, -6.2, 2.5, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 14.0, 5.0, 11.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -14.0, -5.0, -11.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "playful_icing_wiggle",
                    duration_ms=1350,
                    weight=1.35,
                    cooldown_ms=4600,
                    expression="playful",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.28, 7.2),
                        {
                            "head": {"rot": (0.0, -7.8, 7.8, -3.0, 0.0), "tx": (0.0, -2.0, 2.0, 0.0)},
                            "body": {"rot": (0.0, -2.8, 2.8, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "curious_cookie_peek",
                    duration_ms=1320,
                    weight=1.15,
                    cooldown_ms=5200,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.22, 5.6),
                        {"head": {"rot": (0.0, 8.8, 8.0, 0.0), "ty": (0.0, -2.2, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "perky_breath_hop",
                    duration_ms=1300,
                    weight=1.2,
                    cooldown_ms=2400,
                    expression=None,
                    blink_mode="double",
                    tracks=_breath_base(1.30, 5.8),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="peppermint",
            archetype="bubbly_candy_fairy",
            breath_amplitude=1.22,
            breath_period_ms=2080,
            shoulder_breath_ratio=1.15,
            head_sway_scale=1.22,
            blink_interval_ms=(2100, 4000),
            blink_duration_ms=130,
            double_blink_chance=0.35,
            action_interval_ms=(1900, 3500),
            secondary_motion={
                "back_accessory": {"sx": (0.0, 0.045, 0.0, 0.032, 0.0), "sy": (0.0, 0.025, 0.0, 0.018, 0.0), "rot": (0.0, 2.2, 0.0, -2.2, 0.0)},
                "arm_rest_left": {"rot": (0.0, 5.0, 0.0, -3.5, 0.0)},
                "arm_rest_right": {"rot": (0.0, -5.0, 0.0, 3.5, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "mint_wing_flutter",
                    duration_ms=1360,
                    weight=1.55,
                    cooldown_ms=4000,
                    expression="happy",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.22, 6.2),
                        {
                            "root": {"ty": (0.0, -6.0, 0.0, -3.8, 0.0)},
                            "ground_shadow": {"sx": (0.0, -0.07, 0.0, -0.04, 0.0)},
                            "back_accessory": {"sx": (0.0, 0.08, -0.02, 0.07, 0.0), "sy": (0.0, 0.04, 0.0, 0.035, 0.0), "rot": (0.0, -3.5, 3.5, 0.0)},
                            "head": {"rot": (0.0, 5.0, -4.5, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "twintail_bounce_tilt",
                    duration_ms=1380,
                    weight=1.35,
                    cooldown_ms=4800,
                    expression="playful",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.20, 6.5),
                        {
                            "head": {"rot": (0.0, 8.2, -6.8, 2.5, 0.0), "ty": (0.0, -2.5, 0.0)},
                            "back_accessory": {"sx": (0.0, 0.05, 0.02, 0.04, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "candy_curious_glance",
                    duration_ms=1350,
                    weight=1.15,
                    cooldown_ms=5400,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.16, 5.0),
                        {
                            "head": {"rot": (0.0, -7.5, -7.0, 0.0)},
                            "back_accessory": {"sx": (0.0, 0.04, 0.02, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "bubbly_wing_breath",
                    duration_ms=1380,
                    weight=1.25,
                    cooldown_ms=2500,
                    expression=None,
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.24, 5.2),
                        {"back_accessory": {"sx": (0.0, 0.05, 0.0, 0.035, 0.0)}},
                    ),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="lumi",
            archetype="serene_angel",
            breath_amplitude=0.88,
            breath_period_ms=2900,
            shoulder_breath_ratio=0.75,
            head_sway_scale=0.85,
            blink_interval_ms=(3200, 5600),
            blink_duration_ms=180,
            double_blink_chance=0.14,
            action_interval_ms=(2600, 4800),
            secondary_motion={
                "halo": {"ty": (0.0, -3.5, 0.0, -2.5, 0.0), "rot": (0.0, 1.8, 0.0, -1.8, 0.0)},
                "back_accessory": {"sx": (0.0, 0.035, 0.0, 0.025, 0.0), "rot": (0.0, 1.5, 0.0, -1.5, 0.0)},
                "arm_rest_left": {"rot": (0.0, 2.5, 0.0, -1.5, 0.0)},
                "arm_rest_right": {"rot": (0.0, -2.5, 0.0, 1.5, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "serene_angel_float",
                    duration_ms=1750,
                    weight=1.55,
                    cooldown_ms=4800,
                    expression="happy",
                    blink_mode="slow",
                    tracks=_merge_tracks(
                        _breath_base(0.90, 3.2),
                        {
                            "root": {"ty": (0.0, -6.2, -3.0, -5.0, 0.0)},
                            "ground_shadow": {"sx": (0.0, -0.07, -0.04, -0.06, 0.0)},
                            "halo": {"ty": (0.0, -5.5, -2.5, -4.5, 0.0), "rot": (0.0, 3.0, -2.5, 0.0)},
                            "back_accessory": {"sx": (0.0, 0.055, 0.02, 0.045, 0.0), "sy": (0.0, 0.03, 0.0, 0.025, 0.0)},
                            "head": {"rot": (0.0, 3.5, -2.8, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "halo_shimmer_tilt",
                    duration_ms=1650,
                    weight=1.30,
                    cooldown_ms=5800,
                    expression="curious",
                    blink_mode="slow",
                    tracks=_merge_tracks(
                        _breath_base(0.86, 2.8),
                        {
                            "halo": {"ty": (0.0, -4.2, -4.0, 0.0), "rot": (0.0, 5.2, 5.0, 0.0)},
                            "head": {"rot": (0.0, 5.6, 5.2, 0.0)},
                            "back_accessory": {"sx": (0.0, 0.035, 0.03, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "peaceful_calm_sigh",
                    duration_ms=1750,
                    weight=1.20,
                    cooldown_ms=6400,
                    expression="sleepy",
                    blink_mode="slow",
                    tracks=_merge_tracks(
                        _breath_base(0.95, 2.6),
                        {
                            "halo": {"ty": (0.0, -2.8, 0.0)},
                            "back_accessory": {"sx": (0.0, 0.025, 0.0)},
                        },
                    ),
                ),
            ),
        ),
        CharacterIdleProfile(
            character_id="holly",
            archetype="festive_reindeer",
            breath_amplitude=1.18,
            breath_period_ms=2120,
            shoulder_breath_ratio=1.15,
            head_sway_scale=1.18,
            blink_interval_ms=(2200, 4200),
            blink_duration_ms=130,
            double_blink_chance=0.30,
            action_interval_ms=(1950, 3700),
            secondary_motion={
                "arm_rest_left": {"rot": (0.0, 4.8, 0.0, -3.0, 0.0)},
                "arm_rest_right": {"rot": (0.0, -4.8, 0.0, 3.0, 0.0)},
            },
            micro_actions=(
                _pulse_action(
                    "reindeer_ear_twitch",
                    duration_ms=1380,
                    weight=1.55,
                    cooldown_ms=4200,
                    expression="curious",
                    blink_mode="single",
                    tracks=_merge_tracks(
                        _breath_base(1.16, 5.2),
                        {
                            "head": {"rot": (0.0, -7.8, 3.5, -6.5, 0.0), "ty": (0.0, -2.6, 0.0, -1.8, 0.0)},
                            "arm_rest_left": {"rot": (0.0, 7.5, 3.0, 6.0, 0.0)},
                            "arm_rest_right": {"rot": (0.0, -7.5, -3.0, -6.0, 0.0)},
                        },
                    ),
                ),
                _pulse_action(
                    "festive_bell_hop",
                    duration_ms=1260,
                    weight=1.40,
                    cooldown_ms=4800,
                    expression="happy",
                    blink_mode="double",
                    easing="ease_out_back",
                    tracks={
                        "root": {"ty": (0.0, -7.0, 0.0, -4.2, 0.0)},
                        "ground_shadow": {"sx": (0.0, -0.08, 0.0, -0.05, 0.0)},
                        "body": {"sy": (0.0, -0.03, 0.04, 0.0), "rot": (0.0, -2.5, 2.5, 0.0)},
                        "head": {"rot": (0.0, 5.5, -5.0, 2.0, 0.0)},
                        "arm_rest_left": {"rot": (0.0, 11.0, 4.0, 8.0, 0.0)},
                        "arm_rest_right": {"rot": (0.0, -11.0, -4.0, -8.0, 0.0)},
                    },
                ),
                _pulse_action(
                    "playful_antler_tilt",
                    duration_ms=1400,
                    weight=1.20,
                    cooldown_ms=5400,
                    expression="playful",
                    blink_mode="double",
                    tracks=_merge_tracks(
                        _breath_base(1.18, 5.5),
                        {"head": {"rot": (0.0, 7.6, 6.8, 0.0), "tx": (0.0, 1.8, 1.6, 0.0)}},
                    ),
                ),
                _pulse_action(
                    "energetic_holly_breath",
                    duration_ms=1350,
                    weight=1.2,
                    cooldown_ms=2600,
                    expression=None,
                    blink_mode="single",
                    tracks=_breath_base(1.22, 4.8),
                ),
            ),
        ),
    )
    return {profile.character_id: profile for profile in profiles}


def get_character_idle_profile(character_id: str | None) -> CharacterIdleProfile | None:
    """Return the tailored Living Idle profile for ``character_id`` if registered."""
    if not character_id:
        return None
    return _ALL_CHARACTER_IDLE_PROFILES.get(str(character_id).strip().lower())


_ALL_CHARACTER_IDLE_PROFILES: dict[str, CharacterIdleProfile] = build_character_idle_profiles()


class LivingIdleScheduler:
    """Weighted, cooldown-aware, zero-drift idle micro-action and natural blink scheduler."""

    def __init__(
        self,
        profile: CharacterIdleProfile | None = None,
        *,
        rng: random.Random | None = None,
    ) -> None:
        self._profile = profile
        self._rng = rng or random.Random(202614)
        self._clock_ms: float = 0.0
        self._last_action_id: str | None = None
        self._cooldown_until_ms: dict[str, float] = {}
        self._active_action: IdleMicroActionSpec | None = None
        self._action_elapsed_ms: float = 0.0
        self._pending_double_blink_ms: float | None = None
        self._history: list[str] = []

    @property
    def profile(self) -> CharacterIdleProfile | None:
        return self._profile

    @property
    def active_action(self) -> IdleMicroActionSpec | None:
        return self._active_action

    @property
    def last_action_id(self) -> str | None:
        return self._last_action_id

    @property
    def history(self) -> tuple[str, ...]:
        return tuple(self._history)

    @property
    def has_active_motion(self) -> bool:
        return self._active_action is not None

    @property
    def current_expression(self) -> str | None:
        if self._active_action is None:
            return None
        return self._active_action.expression

    def reset_for_character(self, profile: CharacterIdleProfile | None) -> None:
        self._profile = profile
        self._clock_ms = 0.0
        self._last_action_id = None
        self._cooldown_until_ms.clear()
        self._active_action = None
        self._action_elapsed_ms = 0.0
        self._pending_double_blink_ms = None
        self._history.clear()

    def cancel_active_action(self) -> None:
        """Immediately halt active idle micro-action without accumulating transforms."""
        self._active_action = None
        self._action_elapsed_ms = 0.0
        self._pending_double_blink_ms = None

    def next_wake_delay_ms(self) -> int:
        if self._profile is None:
            return 3400
        lo, hi = self._profile.action_interval_ms
        return self._rng.randint(lo, hi)

    def select_next_action(self) -> IdleMicroActionSpec | None:
        """Choose next micro-action using weights, cooldowns, and consecutive-repeat guard."""
        if self._profile is None or not self._profile.micro_actions:
            return None

        actions = self._profile.micro_actions
        ready = [
            spec
            for spec in actions
            if spec.action_id != self._last_action_id
            and self._clock_ms >= self._cooldown_until_ms.get(spec.action_id, 0.0)
        ]
        if not ready:
            ready = [spec for spec in actions if spec.action_id != self._last_action_id]
        if not ready:
            ready = list(actions)

        weights = [max(0.05, float(spec.weight)) for spec in ready]
        chosen = self._rng.choices(ready, weights=weights, k=1)[0]
        self._last_action_id = chosen.action_id
        self._cooldown_until_ms[chosen.action_id] = self._clock_ms + float(max(0, chosen.cooldown_ms))
        self._history.append(chosen.action_id)
        if len(self._history) > 32:
            del self._history[:-32]
        return chosen

    def trigger_next_event(self) -> tuple[IdleMicroActionSpec | None, int | None]:
        """Start the next weighted micro-action and return optional immediate blink duration ms."""
        action = self.select_next_action()
        if action is None:
            return None, None
        self._active_action = action
        self._action_elapsed_ms = 0.0
        self._pending_double_blink_ms = None

        blink_dur: int | None = None
        if self._profile is not None:
            base_dur = self._profile.blink_duration_ms
            mode = action.blink_mode
            if mode == "none" and self._rng.random() < self._profile.double_blink_chance * 0.5:
                mode = "single"
            if mode == "slow":
                blink_dur = max(base_dur, 185)
            elif mode == "single":
                blink_dur = base_dur
            elif mode == "double":
                blink_dur = max(95, int(base_dur * 0.85))
                self._pending_double_blink_ms = 240.0
        return action, blink_dur

    def advance_ms(self, dt_ms: float) -> tuple[bool, int | None]:
        """Advance scheduler elapsed clock and active micro-action; returns ``(still_active, queued_blink_ms)``."""
        dt = max(0.0, float(dt_ms))
        self._clock_ms += dt
        queued_blink: int | None = None
        if self._pending_double_blink_ms is not None and self._active_action is not None:
            self._pending_double_blink_ms -= dt
            if self._pending_double_blink_ms <= 0.0:
                overshoot = abs(self._pending_double_blink_ms)
                self._pending_double_blink_ms = None
                base_dur = self._profile.blink_duration_ms if self._profile is not None else 140
                remaining = max(95, int(base_dur * 0.85)) - overshoot
                if remaining > 0.0:
                    queued_blink = max(1, round(remaining))

        if self._active_action is None:
            return False, queued_blink

        self._action_elapsed_ms += dt
        if self._action_elapsed_ms >= self._active_action.duration_ms:
            self.cancel_active_action()
            return False, queued_blink
        return True, queued_blink

    def evaluate_active_transforms(
        self,
        base_transforms: dict[str, RigPartTransform],
        rig: CharacterRigDefinition | None = None,
    ) -> dict[str, RigPartTransform]:
        """Layer active idle micro-action deltas cleanly atop ``base_transforms`` with zero drift."""
        if self._active_action is None or self._active_action.duration_ms <= 0:
            return base_transforms
        phase = max(0.0, min(1.0, self._action_elapsed_ms / float(self._active_action.duration_ms)))
        deltas = self._active_action.evaluate(phase, rig=rig)
        if not deltas:
            return base_transforms

        out = dict(base_transforms)
        for part_id, delta in deltas.items():
            base = out.get(part_id, RigPartTransform())
            out[part_id] = add_transforms(base, delta)
        return out
