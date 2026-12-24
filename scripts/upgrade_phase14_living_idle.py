"""Upgrade all 13 redesign_rigs/*/character.json base idle clips cleanly without altering PNG artwork."""

from __future__ import annotations

import json
from pathlib import Path

from desktop_buddy.animation.living_idle import build_character_idle_profiles

REPO_ROOT = Path(__file__).resolve().parents[1]
RIG_ROOT = REPO_ROOT / "assets" / "redesign_rigs"


def upgrade_all_13_idle_manifests() -> list[Path]:
    """Update only ``animation_profile.clips.idle`` and timing metadata cleanly for all 13 rigs."""
    profiles = build_character_idle_profiles()
    updated: list[Path] = []
    for cid, idle_prof in profiles.items():
        manifest_path = RIG_ROOT / cid / "character.json"
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        rig_parts = data["rig"]["parts"]
        anim_prof = data["animation_profile"]

        anim_prof["blink_interval_ms"] = list(idle_prof.blink_interval_ms)
        anim_prof["blink_duration_ms"] = idle_prof.blink_duration_ms
        anim_prof["breath_period_ms"] = idle_prof.breath_period_ms
        anim_prof["idle_amplitude"] = round(idle_prof.breath_amplitude, 3)

        amp = idle_prof.breath_amplitude
        arm_sway = round(3.8 * idle_prof.shoulder_breath_ratio, 3)
        head_rot = round(2.6 * idle_prof.head_sway_scale, 3)

        tracks: dict[str, list[float]] = {
            "body.ty": [0.0, round(-2.8 * amp, 3), 0.0, round(-1.8 * amp, 3), 0.0],
            "body.sy": [1.0, round(1.0 + 0.028 * amp, 4), 1.0, round(1.0 + 0.018 * amp, 4), 1.0],
            "body.sx": [1.0, round(1.0 - 0.014 * amp, 4), 1.0, round(1.0 - 0.009 * amp, 4), 1.0],
            "head.rot": [0.0, head_rot, 0.0, round(-0.85 * head_rot, 3), 0.0],
            "head.ty": [0.0, round(-1.3 * amp, 3), 0.0, round(-0.8 * amp, 3), 0.0],
            "ground_shadow.sx": [1.0, round(1.0 - 0.022 * amp, 4), 1.0, round(1.0 - 0.014 * amp, 4), 1.0],
        }
        if "arm_rest_left" in rig_parts:
            tracks["arm_rest_left.rot"] = [0.0, arm_sway, 0.0, round(-0.65 * arm_sway, 3), 0.0]
        if "arm_rest_right" in rig_parts:
            tracks["arm_rest_right.rot"] = [0.0, -arm_sway, 0.0, round(0.65 * arm_sway, 3), 0.0]

        if cid == "lumi":
            tracks["root.ty"] = [0.0, -3.2, 0.0, -2.0, 0.0]
            tracks["halo.ty"] = [0.0, -4.0, -1.0, -3.0, 0.0]
            tracks["back_accessory.sx"] = [1.0, 1.032, 1.0, 1.022, 1.0]
        elif cid == "peppermint":
            tracks["root.ty"] = [0.0, -2.4, 0.0, -1.5, 0.0]
            tracks["back_accessory.sx"] = [1.0, 1.045, 1.0, 1.03, 1.0]
            tracks["back_accessory.sy"] = [1.0, 1.022, 1.0, 1.015, 1.0]
        elif cid == "yuki":
            tracks["back_accessory.rot"] = [0.0, 8.0, 0.0, -6.5, 0.0]
        elif cid == "nezuko" and "hair_back" in rig_parts:
            tracks["hair_back.rot"] = [0.0, 3.2, 0.0, -3.2, 0.0]
        elif cid in {"mitsuri", "ginger", "snowman", "holly"}:
            tracks["root.ty"] = [0.0, round(-2.6 * amp, 3), 0.0, round(-1.5 * amp, 3), 0.0]
        elif cid == "minecraft_steve":
            tracks["head.tx"] = [0.0, -1.8, 0.0, 1.8, 0.0]

        anim_prof["clips"]["idle"] = {
            "duration_ms": idle_prof.breath_period_ms,
            "loop": True,
            "priority": 0,
            "interruptible": True,
            "next_state": None,
            "easing": "linear" if cid == "minecraft_steve" else "ease_in_out",
            "expression": "calm",
            "continuous": False,
            "tracks": tracks,
        }
        manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        updated.append(manifest_path)
    return updated


def main() -> None:
    paths = upgrade_all_13_idle_manifests()
    for p in paths:
        print(f"Upgraded Living Idle clip: {p}")


if __name__ == "__main__":
    main()
