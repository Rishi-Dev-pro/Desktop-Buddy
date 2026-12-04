"""Tests for built-in companion collection, fallbacks, registry limits, and personalities."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import (
    MANDATORY_CHARACTER_STATES,
    AnimationState,
)
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.models import CharacterValidationError
from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.interaction import (
    InteractionCategory,
    InteractionContextManager,
    InteractionController,
    InteractionEvent,
    InteractionSource,
    resolve_emotion_and_state,
)
from desktop_buddy.personality import ResponseSelector, load_personality_profile


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _write_png(path: Path, width: int = 128, height: int = 128, color: QColor | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    if color is not None:
        img.setPixelColor(width // 2, height // 2, color)
    assert img.save(str(path), "PNG")


def _write_minimal_pack(root: Path, character_id: str, display_name: str, *, include_all_mandatory: bool = True) -> Path:
    char_dir = root / character_id
    states = list(MANDATORY_CHARACTER_STATES) if include_all_mandatory else ["idle"]
    animations = {}
    for idx, state in enumerate(states):
        rel = f"{state}/frame_001.png"
        _write_png(char_dir / rel, color=QColor(20 + idx * 15, 100, 200, 255))
        animations[state] = {
            "frames": [rel],
            "frame_duration_ms": 200,
            "loop": state not in {"happy", "excited"},
            "priority": 20 if state in {"happy", "excited"} else 0,
            "interruptible": state != "excited",
            "next_state": "idle" if state in {"happy", "excited"} else None,
        }
    manifest = {
        "schema_version": 1,
        "character_id": character_id,
        "display_name": display_name,
        "description": f"Custom {display_name}",
        "asset_version": "1.0.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": states,
        "animations": animations,
    }
    (char_dir / "character.json").write_text(json.dumps(manifest), encoding="utf-8")
    return char_dir


def test_all_five_builtins_load_distinct_artwork_and_mandatory_states() -> None:
    """Built-in collection loads Mochi, Byte, Bubbles, Boo, cutie gadhi with distinct art."""
    _ensure_qt_app()
    registry = CharacterRegistry()
    summaries = registry.list_characters(builtin_only=True)
    ids = [s.character_id for s in summaries]
    assert ids == ["default_buddy", "byte", "bubbles", "boo", "cutie_gadhi"]

    loader = CharacterAssetLoader()
    idle_digests: list[bytes] = []

    for cid in ids:
        manifest = registry.load_manifest(cid)
        assert manifest is not None
        assert manifest.is_builtin is True
        assert set(MANDATORY_CHARACTER_STATES).issubset(set(manifest.supported_states))

        for state in manifest.supported_states:
            clip = loader.load_animation(manifest, state)
            assert clip is not None, f"{cid} missing clip for {state}"
            assert clip.frame_count >= 2
            for frame in clip.frames:
                assert frame.width() == manifest.canvas_width
                assert frame.height() == manifest.canvas_height

        img = loader.load_animation(manifest, "idle").frames[0].toImage().convertToFormat(
            QImage.Format.Format_ARGB32
        )
        idle_digests.append(bytes(img.constBits()))

    # Verify Mochi, Byte, Bubbles, Boo, and cutie gadhi have genuinely distinct visual pixels.
    assert len(set(idle_digests)) == 5

    # Verify bonus character-specific states exist cleanly.
    assert "watching" in registry.load_manifest("byte").supported_states
    assert "hugging" in registry.load_manifest("bubbles").supported_states
    assert "listening" in registry.load_manifest("boo").supported_states
    assert "typing" in registry.load_manifest("cutie_gadhi").supported_states
    loader.clear_cache()


def test_registry_handles_custom_packs_duplicate_id_and_removal_guards(tmp_path: Path) -> None:
    """Registry separates custom packs, blocks built-in/active removal, and rejects duplicates."""
    _ensure_qt_app()
    custom_dir = tmp_path / "custom_chars"
    registry = CharacterRegistry(custom_dir=custom_dir)

    _write_minimal_pack(custom_dir, "pixel_fox", "Pixel Fox")
    # Duplicate ID colliding with built-in 'byte' must be ignored/rejected from catalog
    _write_minimal_pack(custom_dir, "byte", "Fake Byte")
    # Invalid broken pack must be skipped cleanly
    broken = custom_dir / "broken_pack"
    broken.mkdir(parents=True)
    (broken / "character.json").write_text("{corrupt", encoding="utf-8")

    summaries = registry.list_characters()
    ids = [s.character_id for s in summaries]
    assert "pixel_fox" in ids
    assert "broken_pack" not in ids
    assert ids.count("byte") == 1
    assert registry.is_builtin("byte") is True
    assert registry.is_builtin("pixel_fox") is False

    # Never allow deletion of built-in characters
    with pytest.raises(CharacterValidationError, match="built-in"):
        registry.remove_custom_character("default_buddy")
    with pytest.raises(CharacterValidationError, match="built-in"):
        registry.remove_custom_character("byte")

    # Never allow deletion of currently active custom character
    with pytest.raises(CharacterValidationError, match="Switch to another"):
        registry.remove_custom_character("pixel_fox", active_character_id="pixel_fox")

    # Removal succeeds cleanly once switched away
    registry.remove_custom_character("pixel_fox", active_character_id="default_buddy")
    assert not (custom_dir / "pixel_fox").exists()
    assert registry.has_character("pixel_fox") is False


def test_animation_semantic_fallbacks_across_built_ins() -> None:
    """Missing optional states resolve semantically while unknown garbage still rejects cleanly."""
    _ensure_qt_app()
    registry = CharacterRegistry()

    # Bubbles supports native 'hugging'; Mochi & Byte map hugging -> excited; Boo maps hugging -> happy.
    bubbles_ctrl = AnimationController(registry.load_manifest("bubbles"))
    assert bubbles_ctrl.start() is True
    assert bubbles_ctrl.request_state(AnimationState.HUGGING) is True
    assert bubbles_ctrl.current_state == "hugging"
    bubbles_ctrl.shutdown()

    mochi_ctrl = AnimationController(registry.load_manifest(DEFAULT_CHARACTER_ID))
    assert mochi_ctrl.start() is True
    assert mochi_ctrl.request_state(AnimationState.HUGGING) is True
    assert mochi_ctrl.current_state == "excited"
    assert mochi_ctrl.request_state(AnimationState.LISTENING, force=True) is True
    assert mochi_ctrl.current_state == "thinking"
    assert mochi_ctrl.request_state("bogus_state_name", force=True) is False
    mochi_ctrl.shutdown()

    # Emotion mapping follows character capabilities + overrides cleanly
    boo_profile = load_personality_profile("boo")
    boo_hug_state, _ = resolve_emotion_and_state(
        InteractionCategory.HUG,
        registry.load_manifest("boo").supported_states,
        profile_overrides=boo_profile.emotion_overrides,
    )
    assert boo_hug_state == "happy"

    bubbles_hug_state, _ = resolve_emotion_and_state(
        InteractionCategory.HUG,
        registry.load_manifest("bubbles").supported_states,
    )
    assert bubbles_hug_state == "hugging"


def test_character_personalities_distinct_and_respect_dnd_quiet_cooldowns(tmp_path: Path) -> None:
    """Built-in personalities have distinct voice & proactive cadence while honoring user limits."""
    _ensure_qt_app()
    registry = CharacterRegistry()
    selector = ResponseSelector(rng=random.Random(11))

    greetings = {}
    hugs = {}
    focus_msgs = {}
    tasks_msgs = {}
    for cid in ("default_buddy", "byte", "bubbles", "boo", "cutie_gadhi"):
        profile = load_personality_profile(cid)
        greetings[cid] = selector.select_response(profile, "greeting", user_name="Sam", buddy_display_name=profile.default_display_name)
        hugs[cid] = selector.select_response(profile, "hug", user_name="Sam", buddy_display_name=profile.default_display_name)
        focus_msgs[cid] = selector.select_response(profile, "utility_focus_done", user_name="Sam", buddy_display_name=profile.default_display_name)
        tasks_msgs[cid] = selector.select_response(profile, "utility_task_complete", user_name="Sam", buddy_display_name=profile.default_display_name)

    assert len(set(greetings.values())) == 5
    assert len(set(hugs.values())) == 5
    assert len(set(focus_msgs.values())) == 5
    assert len(set(tasks_msgs.values())) == 5

    # Boo has calm lower proactive frequency than Bubbles
    assert load_personality_profile("boo").proactive_frequency_multiplier < load_personality_profile("bubbles").proactive_frequency_multiplier

    # Even energetic Bubbles obeys quiet preference, DND, and cooldown limits strictly.
    anim = AnimationController(registry.load_manifest("bubbles"))
    anim.start()
    ctx = InteractionContextManager(user_name="Sam", buddy_display_name="Bubbles", interaction_preference="quiet")
    ctrl = InteractionController(
        anim,
        personality_profile=load_personality_profile("bubbles"),
        context_manager=ctx,
        enable_proactive_timer=True,
    )
    try:
        ctrl.start()
        assert ctx.policy.proactive_startup_delay_ms == 180_000
        # Energetic multiplier must NOT reduce quiet interval below base quiet interval
        assert ctrl._proactive_timer.interval() >= ctx.policy.proactive_startup_delay_ms

        ctx.set_utility_notification_policy(dnd_enabled=True)
        res_dnd = ctrl.handle_event(
            InteractionEvent(
                category=InteractionCategory.BUDDY_INITIATED,
                source=InteractionSource.BUDDY,
            )
        )
        assert res_dnd.accepted is False
        assert res_dnd.rejection_reason == "dnd"

        ctx.set_utility_notification_policy(dnd_enabled=False)
        first_pet = ctrl.pet()
        second_pet = ctrl.pet()
        assert first_pet.accepted is True
        assert second_pet.accepted is False
        assert second_pet.rejection_reason == "cooldown"
    finally:
        ctrl.shutdown()
        anim.shutdown()
