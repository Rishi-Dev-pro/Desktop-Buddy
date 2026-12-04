"""JSON character manifest parser and strict structural validator."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from desktop_buddy.animation.animation_definition import AnimationDefinition
from desktop_buddy.animation.animation_state import normalize_animation_state
from desktop_buddy.characters.models import CharacterManifest, CharacterValidationError

_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_ALLOWED_IMAGE_SUFFIXES = frozenset({".png"})


def _require_non_empty_str(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CharacterValidationError(f"Manifest field '{key}' must be a non-empty string.")
    return value.strip()


def _require_positive_int(mapping: Mapping[str, Any], key: str) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise CharacterValidationError(f"Manifest field '{key}' must be a positive integer.")
    return value


def _require_positive_number(mapping: Mapping[str, Any], key: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise CharacterValidationError(f"Manifest field '{key}' must be a positive number.")
    return float(value)


def _resolve_safe_frame_path(
    raw_frame_path: Any,
    *,
    character_root: Path,
    animation_name: str,
    verify_files_exist: bool,
) -> Path:
    """Resolve a relative PNG path while preventing directory traversal and script paths."""
    if not isinstance(raw_frame_path, str) or not raw_frame_path.strip():
        raise CharacterValidationError(
            f"Animation '{animation_name}' contains an empty or non-string frame path."
        )

    candidate_rel = Path(raw_frame_path.strip())
    if candidate_rel.is_absolute() or ".." in candidate_rel.parts:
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
            f"Animation '{animation_name}' frame '{raw_frame_path}' must use a .png image extension."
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

    frame_paths = tuple(
        _resolve_safe_frame_path(
            item,
            character_root=character_root,
            animation_name=state_name,
            verify_files_exist=verify_files_exist,
        )
        for item in raw_frames
    )

    frame_duration_ms = _require_positive_int(raw_entry, "frame_duration_ms")

    loop = raw_entry.get("loop", True)
    if not isinstance(loop, bool):
        raise CharacterValidationError(f"Animation '{state_name}' field 'loop' must be a boolean.")

    priority = raw_entry.get("priority", 0)
    if isinstance(priority, bool) or not isinstance(priority, int) or priority < 0:
        raise CharacterValidationError(
            f"Animation '{state_name}' field 'priority' must be a non-negative integer."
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

    return AnimationDefinition(
        name=state_name,
        frame_paths=frame_paths,
        frame_duration_ms=frame_duration_ms,
        loop=loop,
        priority=priority,
        interruptible=interruptible,
        next_state=next_state,
    )


def parse_character_manifest(
    payload: Mapping[str, Any],
    *,
    manifest_path: Path,
    verify_files_exist: bool = False,
) -> CharacterManifest:
    """Validate an already-parsed JSON manifest mapping and return ``CharacterManifest``."""
    schema_version = _require_positive_int(payload, "schema_version")
    character_id = _require_non_empty_str(payload, "character_id")
    if not _ID_PATTERN.match(character_id):
        raise CharacterValidationError(
            f"Invalid character_id '{character_id}'; expected lowercase alphanumeric/hyphen/underscore."
        )

    display_name = _require_non_empty_str(payload, "display_name")
    asset_version = _require_non_empty_str(payload, "asset_version")
    canvas_width = _require_positive_int(payload, "canvas_width")
    canvas_height = _require_positive_int(payload, "canvas_height")
    default_scale = _require_positive_number(payload, "default_scale")

    raw_animations = payload.get("animations")
    if not isinstance(raw_animations, Mapping) or not raw_animations:
        raise CharacterValidationError("Manifest field 'animations' must be a non-empty object.")

    character_root = manifest_path.parent.resolve()
    animations: dict[str, AnimationDefinition] = {}
    for raw_name, raw_entry in raw_animations.items():
        parsed = _parse_animation_entry(
            raw_name,
            raw_entry,
            character_root=character_root,
            verify_files_exist=verify_files_exist,
        )
        if parsed.name in animations:
            raise CharacterValidationError(f"Duplicate animation state '{parsed.name}' in manifest.")
        animations[parsed.name] = parsed

    for anim in animations.values():
        if anim.next_state is not None and anim.next_state not in animations:
            raise CharacterValidationError(
                f"Animation '{anim.name}' references unknown next_state '{anim.next_state}'."
            )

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
    )


def load_character_manifest(
    manifest_path: Path | str,
    *,
    verify_files_exist: bool = False,
) -> CharacterManifest:
    """Read and validate a ``character.json`` manifest file from disk."""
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
    )
