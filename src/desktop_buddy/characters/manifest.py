"""JSON character manifest parser and strict structural + security validator."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from desktop_buddy.animation.animation_definition import AnimationDefinition
from desktop_buddy.animation.animation_state import (
    MANDATORY_CHARACTER_STATES,
    is_canonical_animation_state,
    normalize_animation_state,
)
from desktop_buddy.characters.catalog import is_valid_character_id
from desktop_buddy.characters.models import (
    CharacterIdentityMeta,
    CharacterManifest,
    CharacterValidationError,
)

_ALLOWED_IMAGE_SUFFIXES = frozenset({".png", ".gif"})
_WINDOWS_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")

MAX_SCHEMA_VERSION: int = 2
MAX_CANVAS_SIZE: int = 512
MIN_FRAME_DURATION_MS: int = 16
MAX_FRAME_DURATION_MS: int = 60_000
MAX_FRAMES_PER_ANIMATION: int = 64
MAX_TOTAL_FRAMES: int = 512
MIN_DEFAULT_SCALE: float = 0.25
MAX_DEFAULT_SCALE: float = 3.0
MAX_TEXT_LENGTH: int = 280
MAX_TEMPLATE_LINES_PER_CAT: int = 12
_ALLOWED_CHARACTER_CATEGORIES = frozenset({"classic", "anime", "original", "christmas", "custom"})
_MAX_RIG_PARTS: int = 24
_MAX_VARIANTS_PER_PART: int = 16
_MAX_SEASONAL_THEMES: int = 6
_MAX_SEASONAL_ATTACHMENTS: int = 12

_CHAT_MOOD_CATEGORIES: frozenset[str] = frozenset(
    f"chat_mood_{mood_name}"
    for mood_name in (
        "happy",
        "excited",
        "curious",
        "calm",
        "shy",
        "sleepy",
        "bored",
        "sad",
        "playful",
        "frustrated",
    )
)
_ALLOWED_PERSONALITY_CATEGORIES: frozenset[str] = frozenset(
    {
        "greeting",
        "pet",
        "hug",
        "play",
        "compliment",
        "encouragement",
        "conversation_start",
        "conversation_reply",
        "positive_share",
        "negative_share",
        "buddy_initiated",
        "click",
        "user_returned",
        "utility_timer_start",
        "utility_timer_done",
        "utility_alarm_done",
        "utility_focus_start",
        "utility_focus_done",
        "utility_break_start",
        "utility_break_done",
        "utility_break_reminder",
        "utility_task_complete",
        # Phase 10.0 Living Companion response categories
        "proactive_curiosity",
        "proactive_affection",
        "proactive_play_invite",
        "proactive_checkin",
        "proactive_focus_cheer",
        "proactive_sleep_reminder",
        "proactive_quiet_company",
        "proactive_followup",
        "unanswered_1",
        "unanswered_2",
        "unanswered_3",
        "reconnected",
        "busy_confirmed",
        "busy_ended",
        "chat_sleepy",
        "chat_thanks",
        "chat_curious_reply",
        "chat_mood_status",
        *_CHAT_MOOD_CATEGORIES,
    }
)
_ALLOWED_EMOTION_OVERRIDE_KEYS: frozenset[str] = frozenset(
    {
        "greeting",
        "pet",
        "hug",
        "play",
        "click",
        "compliment",
        "conversation_start",
        "conversation_reply",
        "positive_share",
        "negative_share",
        "encouragement",
        "buddy_initiated",
        "unanswered_prompt",
        "busy_confirmed",
        "activity_sleep",
        "user_returned",
        "utility_timer_start",
        "utility_timer_done",
        "utility_alarm_done",
        "utility_focus_start",
        "utility_focus_done",
        "utility_break_start",
        "utility_break_done",
        "utility_break_reminder",
        "utility_task_complete",
    }
)


def _require_non_empty_str(mapping: Mapping[str, Any], key: str, *, max_len: int = MAX_TEXT_LENGTH) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CharacterValidationError(f"Manifest field '{key}' must be a non-empty string.")
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise CharacterValidationError(f"Manifest field '{key}' exceeds maximum length ({max_len}).")
    return cleaned


def _optional_str(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: str = "",
    max_len: int = MAX_TEXT_LENGTH,
) -> str:
    value = mapping.get(key)
    if value is None:
        return default
    if not isinstance(value, str):
        raise CharacterValidationError(f"Manifest field '{key}' must be a string when provided.")
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise CharacterValidationError(f"Manifest field '{key}' exceeds maximum length ({max_len}).")
    return cleaned


def _require_positive_int(mapping: Mapping[str, Any], key: str, *, maximum: int | None = None) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise CharacterValidationError(f"Manifest field '{key}' must be a positive integer.")
    if maximum is not None and value > maximum:
        raise CharacterValidationError(f"Manifest field '{key}' exceeds maximum limit ({maximum}).")
    return value


def _require_positive_number(
    mapping: Mapping[str, Any],
    key: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise CharacterValidationError(f"Manifest field '{key}' must be a positive number.")
    num = float(value)
    if (minimum is not None and num < minimum) or (maximum is not None and num > maximum):
        raise CharacterValidationError(f"Manifest field '{key}' out of valid range.")
    return num


def _resolve_safe_frame_path(
    raw_frame_path: Any,
    *,
    character_root: Path,
    animation_name: str,
    verify_files_exist: bool,
) -> Path:
    """Resolve a safe relative PNG/GIF path strictly inside ``character_root``."""
    if not isinstance(raw_frame_path, str) or not raw_frame_path.strip():
        raise CharacterValidationError(
            f"Animation '{animation_name}' contains an empty or non-string frame path."
        )

    raw_str = raw_frame_path.strip()
    if (
        "\x00" in raw_str
        or raw_str.startswith(("/", "\\"))
        or _WINDOWS_DRIVE_PREFIX.match(raw_str)
        or ":" in raw_str
    ):
        raise CharacterValidationError(
            f"Animation '{animation_name}' has unsafe frame path '{raw_frame_path}'."
        )

    normalized_sep = raw_str.replace("\\", "/")
    candidate_rel = Path(normalized_sep)
    if candidate_rel.is_absolute() or ".." in candidate_rel.parts or "." in candidate_rel.parts:
        raise CharacterValidationError(
            f"Animation '{animation_name}' has unsafe frame path '{raw_frame_path}'."
        )

    resolved_root = character_root.resolve()
    resolved_frame = (resolved_root / candidate_rel).resolve()
    if not resolved_frame.is_relative_to(resolved_root):
        raise CharacterValidationError(
            f"Animation '{animation_name}' frame path escapes character directory: '{raw_frame_path}'."
        )

    if resolved_frame.suffix.lower() not in _ALLOWED_IMAGE_SUFFIXES:
        raise CharacterValidationError(
            f"Animation '{animation_name}' frame '{raw_frame_path}' must use a .png or .gif image extension."
        )

    if verify_files_exist and not resolved_frame.is_file():
        raise CharacterValidationError(
            f"Animation '{animation_name}' is missing frame file: '{raw_frame_path}'."
        )

    return resolved_frame


def _parse_animation_entry(
    raw_name: Any,
    raw_entry: Any,
    *,
    character_root: Path,
    verify_files_exist: bool,
) -> AnimationDefinition:
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise CharacterValidationError("Animation key must be a non-empty string.")
    state_name = normalize_animation_state(raw_name)

    if not isinstance(raw_entry, Mapping):
        raise CharacterValidationError(f"Animation '{state_name}' definition must be a JSON object.")

    raw_frames = raw_entry.get("frames")
    if not isinstance(raw_frames, list) or not raw_frames:
        raise CharacterValidationError(
            f"Animation '{state_name}' must declare a non-empty 'frames' list."
        )
    if len(raw_frames) > MAX_FRAMES_PER_ANIMATION:
        raise CharacterValidationError(
            f"Animation '{state_name}' exceeds maximum frame count ({MAX_FRAMES_PER_ANIMATION})."
        )

    frame_paths = tuple(
        _resolve_safe_frame_path(
            item,
            character_root=character_root,
            animation_name=state_name,
            verify_files_exist=verify_files_exist,
        )
        for item in raw_frames
    )

    frame_duration_ms = _require_positive_int(
        raw_entry,
        "frame_duration_ms",
        maximum=MAX_FRAME_DURATION_MS,
    )
    if frame_duration_ms < MIN_FRAME_DURATION_MS:
        raise CharacterValidationError(
            f"Animation '{state_name}' frame_duration_ms must be >= {MIN_FRAME_DURATION_MS}ms."
        )

    loop = raw_entry.get("loop", True)
    if not isinstance(loop, bool):
        raise CharacterValidationError(f"Animation '{state_name}' field 'loop' must be a boolean.")

    priority = raw_entry.get("priority", 0)
    if isinstance(priority, bool) or not isinstance(priority, int) or priority < 0 or priority > 1000:
        raise CharacterValidationError(
            f"Animation '{state_name}' field 'priority' must be an integer between 0 and 1000."
        )

    interruptible = raw_entry.get("interruptible", True)
    if not isinstance(interruptible, bool):
        raise CharacterValidationError(
            f"Animation '{state_name}' field 'interruptible' must be a boolean."
        )

    raw_next_state = raw_entry.get("next_state")
    if raw_next_state is None:
        next_state: str | None = None
    elif isinstance(raw_next_state, str) and raw_next_state.strip():
        next_state = normalize_animation_state(raw_next_state)
    else:
        raise CharacterValidationError(
            f"Animation '{state_name}' field 'next_state' must be null or a non-empty string."
        )

    raw_fallback = raw_entry.get("fallback_state")
    if raw_fallback is None:
        fallback_state: str | None = None
    elif isinstance(raw_fallback, str) and raw_fallback.strip():
        fallback_state = normalize_animation_state(raw_fallback)
    else:
        raise CharacterValidationError(
            f"Animation '{state_name}' field 'fallback_state' must be null or a non-empty string."
        )

    return AnimationDefinition(
        name=state_name,
        frame_paths=frame_paths,
        frame_duration_ms=frame_duration_ms,
        loop=loop,
        priority=priority,
        interruptible=interruptible,
        next_state=next_state,
        fallback_state=fallback_state,
    )


def _parse_inline_personality(
    raw_personality: Any,
    *,
    defined_animations: set[str] | frozenset[str] | None = None,
) -> dict[str, Any] | None:
    """Validate optional safe JSON personality data cleanly without code hooks."""
    if raw_personality is None:
        return None
    if not isinstance(raw_personality, Mapping):
        raise CharacterValidationError("Manifest field 'personality' must be a JSON object.")

    allowed_keys = {
        "traits",
        "tone_summary",
        "proactive_frequency_multiplier",
        "responses",
        "emotion_overrides",
        "base_profile_id",
        "fallback_python_profile_id",
        "trait_deltas",
        "behaviour",
    }
    unknown = set(raw_personality.keys()) - allowed_keys
    if unknown:
        raise CharacterValidationError(
            f"Unsupported keys in manifest 'personality': {', '.join(sorted(unknown))}."
        )

    cleaned: dict[str, Any] = {}
    for pid_key in ("base_profile_id", "fallback_python_profile_id"):
        if pid_key in raw_personality and raw_personality[pid_key] is not None:
            cleaned[pid_key] = _require_non_empty_str(raw_personality, pid_key, max_len=48)

    if "trait_deltas" in raw_personality and raw_personality["trait_deltas"] is not None:
        raw_deltas = raw_personality["trait_deltas"]
        if not isinstance(raw_deltas, Mapping) or len(raw_deltas) > 12:
            raise CharacterValidationError("Personality 'trait_deltas' must be a compact JSON object.")
        parsed_deltas: dict[str, float] = {}
        for k, v in raw_deltas.items():
            if not isinstance(k, str) or not k.strip() or len(k.strip()) > 32:
                raise CharacterValidationError("Personality 'trait_deltas' key must be a short string.")
            if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) < -0.5 or float(v) > 0.5:
                raise CharacterValidationError(f"Personality trait_deltas['{k}'] must be within [-0.5, 0.5].")
            parsed_deltas[k.strip()] = float(v)
        cleaned["trait_deltas"] = parsed_deltas

    if "behaviour" in raw_personality and raw_personality["behaviour"] is not None:
        raw_beh = raw_personality["behaviour"]
        if not isinstance(raw_beh, Mapping):
            raise CharacterValidationError("Personality 'behaviour' metadata must be a JSON object.")
        cleaned["behaviour"] = _validate_behaviour_meta(raw_beh)

    if "traits" in raw_personality:
        raw_traits = raw_personality["traits"]
        if not isinstance(raw_traits, list) or not raw_traits or len(raw_traits) > 8:
            raise CharacterValidationError("Personality 'traits' must be a list of 1..8 strings.")
        traits: list[str] = []
        for item in raw_traits:
            if not isinstance(item, str) or not item.strip() or len(item.strip()) > 32:
                raise CharacterValidationError("Each personality trait must be a short string.")
            traits.append(item.strip())
        cleaned["traits"] = tuple(traits)

    if "tone_summary" in raw_personality:
        cleaned["tone_summary"] = _require_non_empty_str(raw_personality, "tone_summary")

    if "proactive_frequency_multiplier" in raw_personality:
        mult = _require_positive_number(
            raw_personality,
            "proactive_frequency_multiplier",
            minimum=0.25,
            maximum=1.5,
        )
        cleaned["proactive_frequency_multiplier"] = mult

    if "responses" in raw_personality:
        raw_resp = raw_personality["responses"]
        if not isinstance(raw_resp, Mapping):
            raise CharacterValidationError("Personality 'responses' must be a JSON object.")
        parsed_resp: dict[str, tuple[str, ...]] = {}
        for raw_cat, raw_lines in raw_resp.items():
            if not isinstance(raw_cat, str):
                raise CharacterValidationError("Personality response categories must be strings.")
            cat = raw_cat.strip().lower()
            if cat not in _ALLOWED_PERSONALITY_CATEGORIES:
                raise CharacterValidationError(f"Unsupported personality category '{raw_cat}'.")
            if not isinstance(raw_lines, list) or not raw_lines or len(raw_lines) > MAX_TEMPLATE_LINES_PER_CAT:
                raise CharacterValidationError(
                    f"Personality responses for '{cat}' must contain 1..{MAX_TEMPLATE_LINES_PER_CAT} lines."
                )
            lines: list[str] = []
            for line in raw_lines:
                if not isinstance(line, str) or not line.strip() or len(line.strip()) > MAX_TEXT_LENGTH:
                    raise CharacterValidationError(
                        f"Personality line in '{cat}' must be a non-empty string <= {MAX_TEXT_LENGTH} chars."
                    )
                lines.append(line.strip())
            parsed_resp[cat] = tuple(lines)
        cleaned["responses"] = parsed_resp

    if "emotion_overrides" in raw_personality:
        raw_overrides = raw_personality["emotion_overrides"]
        if not isinstance(raw_overrides, Mapping) or len(raw_overrides) > 32:
            raise CharacterValidationError(
                "Personality 'emotion_overrides' must be a JSON object with at most 32 entries."
            )
        parsed_overrides: dict[str, str] = {}
        for raw_cat, raw_state in raw_overrides.items():
            if not isinstance(raw_cat, str) or not isinstance(raw_state, str):
                raise CharacterValidationError(
                    "Personality 'emotion_overrides' keys and animation states must be strings."
                )
            cat_key = raw_cat.strip().lower()
            if cat_key not in _ALLOWED_EMOTION_OVERRIDE_KEYS:
                raise CharacterValidationError(
                    f"Unsupported emotion_overrides category '{raw_cat}'."
                )
            state_key = normalize_animation_state(raw_state)
            if not state_key or (
                not is_canonical_animation_state(state_key)
                and (defined_animations is None or state_key not in defined_animations)
            ):
                raise CharacterValidationError(
                    f"Unsupported emotion_overrides animation state '{raw_state}'."
                )
            parsed_overrides[cat_key] = state_key
        cleaned["emotion_overrides"] = parsed_overrides

    return cleaned


def _validate_behaviour_meta(raw_beh: Mapping[str, Any]) -> dict[str, Any]:
    allowed_beh = {
        "speech_quirks",
        "catchphrases",
        "mannerisms",
        "avoid_phrases",
        "topic_preferences",
        "seasonal_tags",
        "reaction_biases",
    }
    unknown = set(raw_beh.keys()) - allowed_beh
    if unknown:
        raise CharacterValidationError(
            f"Unsupported keys in personality behaviour metadata: {', '.join(sorted(unknown))}."
        )
    out: dict[str, Any] = {}
    for list_key in ("speech_quirks", "catchphrases", "mannerisms", "avoid_phrases", "topic_preferences", "seasonal_tags"):
        if list_key in raw_beh and raw_beh[list_key] is not None:
            raw_list = raw_beh[list_key]
            if not isinstance(raw_list, list) or len(raw_list) > 16:
                raise CharacterValidationError(f"Behaviour field '{list_key}' must be a list of at most 16 strings.")
            vals: list[str] = []
            for entry in raw_list:
                if not isinstance(entry, str) or not entry.strip() or len(entry.strip()) > 140:
                    raise CharacterValidationError(f"Invalid string item in behaviour '{list_key}'.")
                vals.append(entry.strip())
            out[list_key] = tuple(vals)
    if "reaction_biases" in raw_beh and raw_beh["reaction_biases"] is not None:
        rb = raw_beh["reaction_biases"]
        if not isinstance(rb, Mapping) or len(rb) > 16:
            raise CharacterValidationError("Behaviour 'reaction_biases' must be a compact JSON object.")
        out["reaction_biases"] = {str(k).strip(): str(v).strip()[:64] for k, v in rb.items() if isinstance(k, str) and isinstance(v, str)}
    return out


def _parse_identity_meta(raw_identity: Any) -> CharacterIdentityMeta | None:
    if raw_identity is None:
        return None
    if not isinstance(raw_identity, Mapping):
        raise CharacterValidationError("Manifest field 'identity' must be a JSON object.")
    universe = _optional_str(raw_identity, "universe", default="desktop_buddy", max_len=48) or "desktop_buddy"
    species = _optional_str(raw_identity, "species_or_form", default="", max_len=64)
    traits_raw = raw_identity.get("visual_traits")
    traits_out: list[str] = []
    if traits_raw is not None:
        if not isinstance(traits_raw, list) or len(traits_raw) > 12:
            raise CharacterValidationError("Manifest identity 'visual_traits' must be a list of at most 12 strings.")
        for t in traits_raw:
            if not isinstance(t, str) or not t.strip() or len(t.strip()) > 48:
                raise CharacterValidationError("Each visual_traits entry must be a short non-empty string.")
            traits_out.append(t.strip())
    return CharacterIdentityMeta(universe=universe, species_or_form=species, visual_traits=tuple(traits_out))


def _optional_vec2(
    mapping: Mapping[str, Any],
    key: str,
    *,
    minimum: float = -512.0,
    maximum: float = 1024.0,
) -> list[float] | None:
    if key not in mapping or mapping[key] is None:
        return None
    val = mapping[key]
    if not isinstance(val, (list, tuple)) or len(val) != 2:
        raise CharacterValidationError(f"Manifest field '{key}' must be a 2-element [x, y] list.")
    out: list[float] = []
    for item in val:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise CharacterValidationError(f"Manifest field '{key}' must contain finite numbers.")
        num = float(item)
        if num < minimum or num > maximum:
            raise CharacterValidationError(f"Manifest field '{key}' value {num} out of bounds.")
        out.append(num)
    return out


def _optional_finite_number(
    mapping: Mapping[str, Any],
    key: str,
    *,
    minimum: float,
    maximum: float,
) -> float | None:
    if key not in mapping or mapping[key] is None:
        return None
    val = mapping[key]
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise CharacterValidationError(f"Manifest field '{key}' must be a finite number.")
    num = float(val)
    if num < minimum or num > maximum:
        raise CharacterValidationError(f"Manifest field '{key}' out of bounds [{minimum}, {maximum}].")
    return num


def _optional_scale_field(mapping: Mapping[str, Any], key: str = "scale") -> float | list[float] | None:
    if key not in mapping or mapping[key] is None:
        return None
    val = mapping[key]
    if not isinstance(val, bool) and isinstance(val, (int, float)):
        num = float(val)
        if num < 0.05 or num > 4.0:
            raise CharacterValidationError(f"Manifest field '{key}' out of bounds [0.05, 4.0].")
        return num
    return _optional_vec2(mapping, key, minimum=0.05, maximum=4.0)


def _validate_rig_meta(
    raw_rig: Any,
    *,
    character_root: Path,
    verify_files_exist: bool,
) -> dict[str, Any] | None:
    if raw_rig is None:
        return None
    if not isinstance(raw_rig, Mapping):
        raise CharacterValidationError("Manifest field 'rig' must be a JSON object.")
    render_mode = _optional_str(raw_rig, "render_mode", default="layered_2_5d", max_len=32)
    if render_mode not in {"layered_2_5d", "flat"}:
        raise CharacterValidationError(f"Unsupported rig render_mode '{render_mode}'.")
    raw_parts = raw_rig.get("parts")
    if not isinstance(raw_parts, Mapping) or not raw_parts or len(raw_parts) > _MAX_RIG_PARTS:
        raise CharacterValidationError(f"Rig 'parts' must define 1..{_MAX_RIG_PARTS} layer parts.")
    validated_parts: dict[str, dict[str, Any]] = {}
    for raw_pid, raw_part in raw_parts.items():
        if not isinstance(raw_pid, str) or not raw_pid.strip() or len(raw_pid.strip()) > 48:
            raise CharacterValidationError("Rig part ID must be a valid short string.")
        if not isinstance(raw_part, Mapping):
            raise CharacterValidationError(f"Rig part '{raw_pid}' must be a JSON object.")
        part_entry: dict[str, Any] = {}
        if "image" in raw_part and raw_part["image"] is not None:
            resolved_img = _resolve_safe_frame_path(
                raw_part["image"],
                character_root=character_root,
                animation_name=f"rig:{raw_pid}",
                verify_files_exist=verify_files_exist,
            )
            part_entry["image"] = str(resolved_img)
        if "variants" in raw_part and raw_part["variants"] is not None:
            raw_vars = raw_part["variants"]
            if not isinstance(raw_vars, Mapping) or not raw_vars or len(raw_vars) > _MAX_VARIANTS_PER_PART:
                raise CharacterValidationError(f"Rig part '{raw_pid}' variants must have 1..{_MAX_VARIANTS_PER_PART} entries.")
            part_entry["variants"] = {
                str(vk).strip(): str(
                    _resolve_safe_frame_path(
                        vv,
                        character_root=character_root,
                        animation_name=f"rig:{raw_pid}:{vk}",
                        verify_files_exist=verify_files_exist,
                    )
                )
                for vk, vv in raw_vars.items()
            }
        if "image" not in part_entry and "variants" not in part_entry:
            raise CharacterValidationError(f"Rig part '{raw_pid}' must declare 'image' or 'variants'.")
        if "z" in raw_part:
            z_val = raw_part["z"]
            if isinstance(z_val, bool) or not isinstance(z_val, int) or z_val < 0 or z_val > 1000:
                raise CharacterValidationError(f"Rig part '{raw_pid}' z-index must be 0..1000.")
            part_entry["z"] = z_val
        if "parent" in raw_part and raw_part["parent"] is not None:
            part_entry["parent"] = _require_non_empty_str(raw_part, "parent", max_len=48)
        slot_val = _optional_str(raw_part, "slot", default="", max_len=48)
        if slot_val:
            part_entry["slot"] = slot_val
        for vec_key, min_v, max_v in (
            ("pivot", -512.0, 1024.0),
            ("offset", -512.0, 512.0),
            ("position", -512.0, 512.0),
            ("sprite_pivot", -512.0, 512.0),
        ):
            vec = _optional_vec2(raw_part, vec_key, minimum=min_v, maximum=max_v)
            if vec is not None:
                mapped_key = "offset" if vec_key == "position" else vec_key
                part_entry[mapped_key] = vec
        rot_val = _optional_finite_number(raw_part, "rotation", minimum=-360.0, maximum=360.0)
        if rot_val is not None:
            part_entry["rotation"] = rot_val
        scale_val = _optional_scale_field(raw_part, "scale")
        if scale_val is not None:
            part_entry["scale"] = scale_val
        opacity_val = _optional_finite_number(raw_part, "opacity", minimum=0.0, maximum=1.0)
        if opacity_val is not None:
            part_entry["opacity"] = opacity_val
        if "visible" in raw_part:
            if not isinstance(raw_part["visible"], bool):
                raise CharacterValidationError(f"Rig part '{raw_pid}' visible must be a boolean.")
            part_entry["visible"] = raw_part["visible"]
        default_var = _optional_str(raw_part, "default_variant", default="", max_len=32)
        if default_var:
            part_entry["default_variant"] = default_var
        sprite_origin = _optional_str(raw_part, "sprite_origin", default="", max_len=24)
        if sprite_origin:
            part_entry["sprite_origin"] = sprite_origin
        swing_val = _optional_finite_number(raw_part, "swing_lag", minimum=0.0, maximum=1.0)
        if swing_val is not None:
            part_entry["swing_lag"] = swing_val
        validated_parts[raw_pid.strip()] = part_entry

    rig_out: dict[str, Any] = {"render_mode": render_mode, "parts": validated_parts}
    for dim_key in ("logical_width", "logical_height"):
        if dim_key in raw_rig and raw_rig[dim_key] is not None:
            rig_out[dim_key] = _require_positive_int(raw_rig, dim_key, maximum=MAX_CANVAS_SIZE)
    anchor_ground = _optional_vec2(raw_rig, "anchor_ground", minimum=0.0, maximum=float(MAX_CANVAS_SIZE))
    if anchor_ground is not None:
        rig_out["anchor_ground"] = anchor_ground
    return rig_out


def _validate_seasonal_appearance(
    raw_seasonal: Any,
    *,
    character_root: Path,
    verify_files_exist: bool,
) -> dict[str, Any] | None:
    if raw_seasonal is None:
        return None
    if not isinstance(raw_seasonal, Mapping) or len(raw_seasonal) > _MAX_SEASONAL_THEMES:
        raise CharacterValidationError("Manifest 'seasonal_appearance' must be a compact JSON object.")
    validated_themes: dict[str, Any] = {}
    for theme_key, theme_val in raw_seasonal.items():
        if not isinstance(theme_key, str) or not theme_key.strip():
            raise CharacterValidationError("Seasonal theme key must be a non-empty string.")
        norm_theme = theme_key.strip().lower()
        if not is_valid_character_id(norm_theme):
            raise CharacterValidationError(f"Invalid seasonal theme key '{theme_key}'.")
        if not isinstance(theme_val, Mapping):
            raise CharacterValidationError(f"Seasonal theme '{norm_theme}' must be a JSON object.")
        attachments_raw = theme_val.get("attachments", {})
        if not isinstance(attachments_raw, Mapping) or len(attachments_raw) > _MAX_SEASONAL_ATTACHMENTS:
            raise CharacterValidationError(f"Seasonal theme '{norm_theme}' attachments must be a compact object.")
        validated_atts: dict[str, Any] = {}
        for att_key, att_obj in attachments_raw.items():
            if not isinstance(att_key, str) or not att_key.strip() or not isinstance(att_obj, Mapping):
                raise CharacterValidationError(f"Invalid seasonal attachment inside '{norm_theme}'.")
            resolved_att = _resolve_safe_frame_path(
                att_obj.get("image"),
                character_root=character_root,
                animation_name=f"seasonal:{norm_theme}:{att_key}",
                verify_files_exist=verify_files_exist,
            )
            att_entry: dict[str, Any] = {
                "image": str(resolved_att),
                "parent": _optional_str(att_obj, "parent", default="head", max_len=48) or "head",
            }
            if "z" in att_obj:
                z_val = att_obj["z"]
                if isinstance(z_val, bool) or not isinstance(z_val, int) or z_val < 0 or z_val > 1000:
                    raise CharacterValidationError(f"Seasonal attachment '{att_key}' z-index must be 0..1000.")
                att_entry["z"] = z_val
            for vec_key, min_v, max_v in (
                ("pivot", -512.0, 1024.0),
                ("offset", -512.0, 512.0),
                ("sprite_pivot", -512.0, 512.0),
            ):
                vec = _optional_vec2(att_obj, vec_key, minimum=min_v, maximum=max_v)
                if vec is not None:
                    att_entry[vec_key] = vec
            rot_val = _optional_finite_number(att_obj, "rotation", minimum=-360.0, maximum=360.0)
            if rot_val is not None:
                att_entry["rotation"] = rot_val
            scale_val = _optional_scale_field(att_obj, "scale")
            if scale_val is not None:
                att_entry["scale"] = scale_val
            opacity_val = _optional_finite_number(att_obj, "opacity", minimum=0.0, maximum=1.0)
            if opacity_val is not None:
                att_entry["opacity"] = opacity_val
            swing_val = _optional_finite_number(att_obj, "swing_lag", minimum=0.0, maximum=1.0)
            if swing_val is not None:
                att_entry["swing_lag"] = swing_val
            if "visible" in att_obj:
                if not isinstance(att_obj["visible"], bool):
                    raise CharacterValidationError(f"Seasonal attachment '{att_key}' visible must be a boolean.")
                att_entry["visible"] = att_obj["visible"]
            if "replaces_slots" in att_obj and att_obj["replaces_slots"] is not None:
                raw_rep = att_obj["replaces_slots"]
                if not isinstance(raw_rep, list) or len(raw_rep) > 8:
                    raise CharacterValidationError(f"Seasonal attachment '{att_key}' replaces_slots must be a short list.")
                att_entry["replaces_slots"] = [
                    str(s).strip().lower() for s in raw_rep if isinstance(s, str) and s.strip()
                ]
            sprite_origin = _optional_str(att_obj, "sprite_origin", default="", max_len=24)
            if sprite_origin:
                att_entry["sprite_origin"] = sprite_origin
            validated_atts[att_key.strip()] = att_entry
        validated_themes[norm_theme] = {
            "display_label": _optional_str(theme_val, "display_label", default=norm_theme.title(), max_len=48),
            "particle_preset": _optional_str(theme_val, "particle_preset", default="", max_len=48),
            "attachments": validated_atts,
        }
    return validated_themes


def parse_character_manifest(
    payload: Mapping[str, Any],
    *,
    manifest_path: Path,
    verify_files_exist: bool = False,
    require_mandatory_states: bool = False,
    is_builtin: bool = True,
) -> CharacterManifest:
    """Validate an already-parsed JSON manifest mapping (Schema v1 or v2) and return ``CharacterManifest``."""
    schema_version = _require_positive_int(payload, "schema_version", maximum=MAX_SCHEMA_VERSION)
    character_id = _require_non_empty_str(payload, "character_id", max_len=48)
    if not is_valid_character_id(character_id):
        raise CharacterValidationError(
            f"Invalid character_id '{character_id}'; expected safe lowercase alphanumeric/hyphen/underscore (non-reserved)."
        )

    display_name = _require_non_empty_str(payload, "display_name", max_len=40)
    asset_version = _require_non_empty_str(payload, "asset_version", max_len=32)
    canvas_width = _require_positive_int(payload, "canvas_width", maximum=MAX_CANVAS_SIZE)
    canvas_height = _require_positive_int(payload, "canvas_height", maximum=MAX_CANVAS_SIZE)
    default_scale = _require_positive_number(
        payload,
        "default_scale",
        minimum=MIN_DEFAULT_SCALE,
        maximum=MAX_DEFAULT_SCALE,
    )

    description = _optional_str(payload, "description")
    tagline = _optional_str(payload, "tagline", default=description, max_len=140)
    author = _optional_str(payload, "author", default="Desktop Buddy", max_len=64)
    art_style = _optional_str(payload, "art_style", default="2d_illustrated", max_len=48)

    raw_animations = payload.get("animations")
    if not isinstance(raw_animations, Mapping) or not raw_animations:
        raise CharacterValidationError("Manifest field 'animations' must be a non-empty object.")

    character_root = manifest_path.parent.resolve()
    animations: dict[str, AnimationDefinition] = {}
    total_frames = 0
    for raw_name, raw_entry in raw_animations.items():
        parsed = _parse_animation_entry(
            raw_name,
            raw_entry,
            character_root=character_root,
            verify_files_exist=verify_files_exist,
        )
        if parsed.name in animations:
            raise CharacterValidationError(f"Duplicate animation state '{parsed.name}' in manifest.")
        total_frames += len(parsed.frame_paths)
        if total_frames > MAX_TOTAL_FRAMES:
            raise CharacterValidationError(
                f"Character pack exceeds maximum total frame limit ({MAX_TOTAL_FRAMES})."
            )
        animations[parsed.name] = parsed

    if require_mandatory_states:
        missing_mandatory = [s for s in MANDATORY_CHARACTER_STATES if s not in animations]
        if missing_mandatory:
            raise CharacterValidationError(
                f"Character pack missing required animation state(s): {', '.join(missing_mandatory)}."
            )

    for anim in animations.values():
        if anim.next_state is not None and anim.next_state not in animations:
            raise CharacterValidationError(
                f"Animation '{anim.name}' references unknown next_state '{anim.next_state}'."
            )
        if anim.fallback_state is not None and anim.fallback_state not in animations:
            raise CharacterValidationError(
                f"Animation '{anim.name}' references unknown fallback_state '{anim.fallback_state}'."
            )

    state_fallbacks: dict[str, str] = {}
    raw_fallbacks = payload.get("state_fallbacks")
    if raw_fallbacks is not None:
        if not isinstance(raw_fallbacks, Mapping):
            raise CharacterValidationError("Manifest field 'state_fallbacks' must be a JSON object.")
        for src_raw, dst_raw in raw_fallbacks.items():
            if not isinstance(src_raw, str) or not src_raw.strip():
                raise CharacterValidationError("Fallback source state must be a non-empty string.")
            if not isinstance(dst_raw, str) or not dst_raw.strip():
                raise CharacterValidationError("Fallback target state must be a non-empty string.")
            src_state = normalize_animation_state(src_raw)
            dst_state = normalize_animation_state(dst_raw)
            if dst_state not in animations:
                raise CharacterValidationError(
                    f"Fallback '{src_state}' -> '{dst_state}' references undefined animation."
                )
            state_fallbacks[src_state] = dst_state

    raw_default_anim = _require_non_empty_str(payload, "default_animation")
    default_animation = normalize_animation_state(raw_default_anim)
    if default_animation not in animations:
        raise CharacterValidationError(
            f"Manifest default_animation '{default_animation}' is not defined in animations."
        )

    raw_supported = payload.get("supported_states")
    if raw_supported is None:
        supported_states = tuple(animations.keys())
    else:
        if not isinstance(raw_supported, list) or not raw_supported:
            raise CharacterValidationError(
                "Manifest field 'supported_states' must be a non-empty list when provided."
            )
        normalized_states: list[str] = []
        for item in raw_supported:
            if not isinstance(item, str) or not item.strip():
                raise CharacterValidationError("All entries in 'supported_states' must be non-empty strings.")
            state = normalize_animation_state(item)
            if state not in animations:
                raise CharacterValidationError(
                    f"Supported state '{state}' has no animation entry in manifest."
                )
            if state not in normalized_states:
                normalized_states.append(state)
        if default_animation not in normalized_states:
            raise CharacterValidationError(
                f"Default animation '{default_animation}' must be included in 'supported_states'."
            )
        supported_states = tuple(normalized_states)

    preview_path: Path | None = None
    if payload.get("preview") is not None:
        preview_path = _resolve_safe_frame_path(
            payload.get("preview"),
            character_root=character_root,
            animation_name="preview",
            verify_files_exist=verify_files_exist,
        )

    raw_cat = payload.get("character_category")
    if raw_cat is not None:
        if not isinstance(raw_cat, str) or raw_cat.strip().lower() not in _ALLOWED_CHARACTER_CATEGORIES:
            raise CharacterValidationError(
                f"Unsupported character_category '{raw_cat}'; expected one of {sorted(_ALLOWED_CHARACTER_CATEGORIES)}."
            )
        character_category = raw_cat.strip().lower()
    else:
        character_category = "classic" if is_builtin else "custom"

    identity_meta = _parse_identity_meta(payload.get("identity"))
    rig_meta = _validate_rig_meta(
        payload.get("rig"),
        character_root=character_root,
        verify_files_exist=verify_files_exist,
    )
    anim_profile_meta: dict[str, Any] | None = None
    if payload.get("animation_profile") is not None:
        if not isinstance(payload["animation_profile"], Mapping):
            raise CharacterValidationError("Manifest field 'animation_profile' must be a JSON object.")
        anim_profile_meta = dict(payload["animation_profile"])
    seasonal_meta = _validate_seasonal_appearance(
        payload.get("seasonal_appearance"),
        character_root=character_root,
        verify_files_exist=verify_files_exist,
    )

    personality_profile_id: str | None = None
    if payload.get("personality_profile_id") is not None:
        personality_profile_id = _require_non_empty_str(payload, "personality_profile_id", max_len=48)
    elif payload.get("personality_profile") is not None:
        personality_profile_id = _require_non_empty_str(payload, "personality_profile", max_len=48)
    inline_personality = _parse_inline_personality(
        payload.get("personality"),
        defined_animations=set(animations.keys()),
    )
    if personality_profile_id is None and inline_personality and inline_personality.get("base_profile_id"):
        personality_profile_id = str(inline_personality["base_profile_id"])
    fallback_py_id = (
        str(inline_personality["fallback_python_profile_id"])
        if inline_personality and inline_personality.get("fallback_python_profile_id")
        else None
    )
    behaviour_meta = (
        dict(inline_personality["behaviour"])
        if inline_personality and isinstance(inline_personality.get("behaviour"), Mapping)
        else None
    )

    return CharacterManifest(
        schema_version=schema_version,
        character_id=character_id,
        display_name=display_name,
        asset_version=asset_version,
        canvas_width=canvas_width,
        canvas_height=canvas_height,
        default_scale=default_scale,
        default_animation=default_animation,
        supported_states=supported_states,
        animations=animations,
        root_dir=character_root,
        manifest_path=manifest_path.resolve(),
        description=description,
        tagline=tagline,
        author=author,
        art_style=art_style,
        personality_profile_id=personality_profile_id,
        fallback_python_profile_id=fallback_py_id,
        inline_personality=inline_personality,
        state_fallbacks=state_fallbacks,
        preview_path=preview_path,
        is_builtin=is_builtin,
        character_category=character_category,
        identity_meta=identity_meta,
        rig_meta=rig_meta,
        animation_profile_meta=anim_profile_meta,
        seasonal_appearance_meta=seasonal_meta,
        behaviour_meta=behaviour_meta,
    )


def load_character_manifest(
    manifest_path: Path | str,
    *,
    verify_files_exist: bool = False,
    require_mandatory_states: bool = False,
    is_builtin: bool = True,
) -> CharacterManifest:
    """Read and validate a ``character.json`` or ``buddy.json`` manifest file from disk."""
    path = Path(manifest_path)
    if not path.is_file():
        raise CharacterValidationError(f"Character manifest not found: {path}")

    try:
        raw_text = path.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CharacterValidationError(
            f"Unable to parse character manifest '{path}' ({type(exc).__name__})."
        ) from exc

    if not isinstance(parsed, Mapping):
        raise CharacterValidationError(
            f"Character manifest '{path}' root must be a JSON object."
        )

    return parse_character_manifest(
        parsed,
        manifest_path=path,
        verify_files_exist=verify_files_exist,
        require_mandatory_states=require_mandatory_states,
        is_builtin=is_builtin,
    )
