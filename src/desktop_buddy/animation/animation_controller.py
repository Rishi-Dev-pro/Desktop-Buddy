"""UI-independent animation state machine, semantic fallbacks, and live switching."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap

from desktop_buddy.animation.animation_player import AnimationPlayer
from desktop_buddy.animation.animation_state import (
    AnimationState,
    normalize_animation_state,
    resolve_fallback_state,
)
from desktop_buddy.animation.response_metadata import (
    map_metadata_to_rig_reaction,
    validate_response_metadata,
)
from desktop_buddy.animation.rig_animations import build_animation_profile_from_manifest
from desktop_buddy.animation.rig_models import RigFramePose
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigAssetBundle, RigRenderer
from desktop_buddy.seasonal.manager import SeasonalThemeManager, SeasonalThemeState

if TYPE_CHECKING:
    from desktop_buddy.characters.asset_loader import CharacterAssetLoader
    from desktop_buddy.characters.models import CharacterManifest

logger = logging.getLogger("desktop_buddy.animation.controller")


class AnimationController(QObject):
    """Coordinates character animation states, priorities, fallbacks, and runtime swaps."""

    state_changed = Signal(str)
    frame_ready = Signal(object)
    state_rejected = Signal(str, str)
    rig_bundle_changed = Signal(object)
    pose_ready = Signal(object)
    seasonal_state_changed = Signal(object)
    seasonal_effect_changed = Signal(object)

    def __init__(
        self,
        manifest: CharacterManifest | None,
        *,
        asset_loader: CharacterAssetLoader | None = None,
        player: AnimationPlayer | None = None,
        rig_player: RigAnimationPlayer | None = None,
        seasonal_manager: SeasonalThemeManager | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._manifest = manifest
        if asset_loader is None:
            from desktop_buddy.characters.asset_loader import (
                CharacterAssetLoader as _Loader,
            )

            asset_loader = _Loader()
        self._asset_loader = asset_loader
        self._player = player or AnimationPlayer(parent=self)
        self._rig_player = rig_player or RigAnimationPlayer(parent=self)
        self._seasonal_manager = seasonal_manager or SeasonalThemeManager()
        self._rig_bundle: RigAssetBundle | None = None
        self._active_seasonal_theme: str = "none"
        self._reduced_visual_effects: bool = False
        self._last_metadata_signature: tuple[str, str, str, str] | None = None
        self._started: bool = False
        self._current_state: str = (
            manifest.default_animation if manifest is not None else AnimationState.IDLE.value
        )

        self._player.pixmap_changed.connect(self.frame_ready.emit)
        self._player.animation_finished.connect(self._on_animation_finished)
        self._rig_player.pose_changed.connect(self.pose_ready.emit)
        self._rig_player.animation_finished.connect(self._on_rig_animation_finished)

    @property
    def manifest(self) -> CharacterManifest | None:
        """Return the active character manifest."""
        return self._manifest

    @property
    def player(self) -> AnimationPlayer:
        """Return the underlying animation player."""
        return self._player

    @property
    def asset_loader(self) -> CharacterAssetLoader:
        """Return the character asset loader."""
        return self._asset_loader

    @property
    def current_state(self) -> str:
        """Return the active animation state name."""
        return self._current_state

    @property
    def available_states(self) -> tuple[str, ...]:
        """Return the supported animation states for the active character."""
        if self._manifest is None:
            return ()
        return self._manifest.supported_states

    def current_pixmap(self) -> QPixmap | None:
        """Return the currently active character frame or composite rig snapshot QPixmap."""
        if self._rig_bundle is not None:
            pose = self._rig_player.current_pose
            if pose is not None:
                return RigRenderer.render_to_pixmap(self._rig_bundle, pose)
        return self._player.current_pixmap

    @property
    def rig_player(self) -> RigAnimationPlayer:
        """Return the coordinated 2.5D rig animation player."""
        return self._rig_player

    def is_visual_micro_busy(self, min_gap_seconds: float = 1.5) -> bool:
        """Return True if a rig idle micro-action is running or finished very recently."""
        if self._rig_bundle is None:
            return False
        if self._rig_player.is_idle_micro_action_active:
            return True
        return self._rig_player.seconds_since_last_micro_action() < max(0.0, float(min_gap_seconds))

    def is_layered_rig_active(self) -> bool:
        """Return True when the active character uses the 2.5D layered rig renderer."""
        return self._rig_bundle is not None

    def active_rig_bundle(self) -> RigAssetBundle | None:
        """Return the loaded 2.5D rig asset bundle for the active character, if any."""
        return self._rig_bundle

    def active_rig_pose(self) -> RigFramePose | None:
        """Return the current evaluated 2.5D rig pose, if active."""
        return self._rig_player.current_pose if self._rig_bundle is not None else None

    @property
    def seasonal_manager(self) -> SeasonalThemeManager:
        """Return the active SeasonalThemeManager instance."""
        return self._seasonal_manager

    @property
    def seasonal_state(self) -> SeasonalThemeState:
        """Return the latest resolved immutable seasonal snapshot."""
        return self._seasonal_manager.state

    def configure_seasonal(
        self,
        *,
        enabled: bool,
        theme_id: str | None = None,
        snowfall_enabled: bool = False,
        reduced_seasonal_effects: bool = False,
        reduced_visual_effects: bool | None = None,
        smooth: bool = True,
    ) -> SeasonalThemeState:
        """Activate, update, or deactivate seasonal theme, accessories, animations, and effects."""
        if reduced_visual_effects is not None:
            self._reduced_visual_effects = bool(reduced_visual_effects)
            self._rig_player.set_reduced_effects(self._reduced_visual_effects)

        char_id = self._manifest.character_id if self._manifest is not None else ""
        self._seasonal_manager.configure(
            enabled=enabled,
            theme_id=theme_id,
            snowfall_enabled=snowfall_enabled,
            reduced_seasonal_effects=reduced_seasonal_effects,
            reduced_visual_effects=self._reduced_visual_effects,
            character_id=char_id,
        )
        return self._sync_seasonal_runtime(smooth=smooth)

    def _sync_seasonal_runtime(self, *, smooth: bool = True) -> SeasonalThemeState:
        char_id = self._manifest.character_id if self._manifest is not None else ""
        state = self._seasonal_manager.resolve_for_character(
            character_id=char_id,
            manifest=self._manifest,
            rig_bundle=self._rig_bundle,
        )
        eff_theme = state.theme_id if state.enabled else "none"
        self._active_seasonal_theme = eff_theme

        if self._rig_bundle is not None:
            eff_profile = self._seasonal_manager.apply_animation_variation(
                self._rig_player.base_profile,
                character_id=char_id,
                theme_id=eff_theme,
            )
            self._rig_player.set_seasonal_theme(
                eff_theme,
                effective_profile=eff_profile,
                smooth=smooth,
            )

        self.seasonal_state_changed.emit(state)
        self.seasonal_effect_changed.emit(state.effect_config)
        return state

    def set_seasonal_theme(self, theme_id: str | None) -> None:
        """Toggle optional seasonal attachment layer cleanly (OFF / 'none' by default)."""
        norm = str(theme_id or "none").strip().lower() or "none"
        current_state = self._seasonal_manager.state
        self.configure_seasonal(
            enabled=(norm != "none"),
            theme_id=norm,
            snowfall_enabled=current_state.snowfall_enabled,
            reduced_seasonal_effects=current_state.reduced_seasonal_effects,
            reduced_visual_effects=self._reduced_visual_effects,
            smooth=True,
        )

    def set_reduced_visual_effects(self, reduced: bool) -> None:
        """Apply reduced-motion policy cleanly to the 2.5D rig and seasonal effects."""
        self._reduced_visual_effects = bool(reduced)
        self._rig_player.set_reduced_effects(self._reduced_visual_effects)
        cur = self._seasonal_manager.state
        self.configure_seasonal(
            enabled=cur.enabled,
            theme_id=cur.theme_id,
            snowfall_enabled=cur.snowfall_enabled,
            reduced_seasonal_effects=cur.reduced_seasonal_effects,
            reduced_visual_effects=self._reduced_visual_effects,
            smooth=False,
        )

    def set_quiet_idle(self, quiet: bool) -> None:
        """Enable or disable quiet idle suppression during busy mode or quiet preference."""
        self._rig_player.set_quiet_idle(quiet)

    def _activate_rig_if_configured(self, manifest: CharacterManifest) -> bool:
        """Try activating the 2.5D rig pipeline if ``manifest`` declares ``layered_2_5d``."""
        bundle = self._asset_loader.load_rig_bundle(manifest)
        if bundle is None:
            self._deactivate_rig()
            return False
        profile = build_animation_profile_from_manifest(manifest.animation_profile_meta)
        self._player.stop()
        self._rig_bundle = bundle
        self._rig_player.set_rig(bundle.rig, profile)
        self._rig_player.set_speed(self._player.speed_multiplier)
        self._rig_player.set_reduced_effects(self._reduced_visual_effects)
        self.frame_ready.emit(None)
        self.rig_bundle_changed.emit(bundle)
        self._sync_seasonal_runtime(smooth=False)
        return True

    def _deactivate_rig(self) -> None:
        """Clear 2.5D rig state cleanly before returning to flat PNG/GIF playback."""
        had_rig = self._rig_bundle is not None
        self._rig_bundle = None
        self._rig_player.set_rig(None, None)
        if had_rig:
            self.pose_ready.emit(None)
            self.rig_bundle_changed.emit(None)

    def resolve_state(self, state: str | AnimationState) -> str | None:
        """Resolve a state directly or via explicit/semantic fallbacks for this manifest."""
        if self._manifest is None:
            return None
        if self.is_layered_rig_active():
            requested = normalize_animation_state(state)
            if requested in self._rig_player.profile.clips:
                return requested
        return resolve_fallback_state(
            state,
            self._manifest.supported_states,
            explicit_fallbacks=self._manifest.state_fallbacks,
            default_state=self._manifest.default_animation,
        )

    def start(self) -> bool:
        """Load the default animation state (typically idle) and start playback."""
        if self._manifest is None:
            logger.warning("Starting AnimationController without a valid character manifest.")
            self._started = True
            self._current_state = AnimationState.IDLE.value
            self.frame_ready.emit(None)
            return False

        return self.request_state(self._manifest.default_animation, force=True)

    def switch_character(self, new_manifest: CharacterManifest) -> bool:
        """Safely swap to ``new_manifest`` in idle without timer leaks or blank frames."""
        idle_state = new_manifest.default_animation
        old_id = self._manifest.character_id if self._manifest is not None else None
        was_started = self._started
        previous_state = self._current_state

        new_rig_bundle = self._asset_loader.load_rig_bundle(new_manifest)
        if new_rig_bundle is not None:
            self._player.stop()
            self._manifest = new_manifest
            self._current_state = idle_state
            self._started = True
            self._last_metadata_signature = None
            profile = build_animation_profile_from_manifest(new_manifest.animation_profile_meta)
            self._rig_bundle = new_rig_bundle
            self._rig_player.set_rig(new_rig_bundle.rig, profile)
            self._rig_player.set_speed(self._player.speed_multiplier)
            self._rig_player.set_reduced_effects(self._reduced_visual_effects)
            self.frame_ready.emit(None)
            self.rig_bundle_changed.emit(new_rig_bundle)
            self._rig_player.play_state(idle_state, force=True)
            self._sync_seasonal_runtime(smooth=False)
            if old_id and old_id != new_manifest.character_id:
                self._asset_loader.evict_character(old_id)
            if not was_started or previous_state != self._current_state:
                self.state_changed.emit(self._current_state)
            return True

        idle_clip = self._asset_loader.load_animation(new_manifest, idle_state)
        if idle_clip is None or idle_clip.frame_count == 0:
            logger.error(
                "Aborting character switch to '%s': default state '%s' failed to load.",
                new_manifest.character_id,
                idle_state,
            )
            return False

        self._deactivate_rig()
        self._player.stop()
        self._manifest = new_manifest
        self._current_state = idle_state
        self._started = True
        self._last_metadata_signature = None
        self._player.play(idle_clip)
        self._sync_seasonal_runtime(smooth=True)

        if old_id and old_id != new_manifest.character_id:
            self._asset_loader.evict_character(old_id)

        if not was_started or previous_state != self._current_state:
            self.state_changed.emit(self._current_state)
        return True

    def request_state(
        self,
        state: str | AnimationState,
        *,
        force: bool = False,
        expression_override: str | None = None,
    ) -> bool:
        """Request transition to ``state`` respecting active state, priorities, and fallbacks."""
        requested = normalize_animation_state(state)

        if self._manifest is None:
            logger.warning("Cannot switch to state '%s': no character manifest loaded.", requested)
            self.state_rejected.emit(requested, "no_manifest")
            return False

        # Activate 2.5D layered rig on initial start() if manifest specifies one.
        if not self._started and not self.is_layered_rig_active() and self._manifest.rig_meta is not None:
            self._activate_rig_if_configured(self._manifest)

        if self.is_layered_rig_active():
            clip = self._rig_player.profile.clips.get(requested)
            target = requested if clip is not None else self.resolve_state(requested)
            if target is None:
                logger.warning(
                    "Unsupported rig animation state '%s' for character '%s'; keeping '%s'.",
                    requested,
                    self._manifest.character_id,
                    self._current_state,
                )
                self.state_rejected.emit(requested, "unsupported")
                return False

            if not self._rig_player.play_state(target, force=force, expression_override=expression_override):
                self.state_rejected.emit(target, "priority")
                return False
            previous_state = self._current_state
            was_started = self._started
            self._started = True
            self._current_state = target
            if not was_started or previous_state != target:
                self.state_changed.emit(target)
            return True

        target = self.resolve_state(requested)
        if target is None:
            logger.warning(
                "Unsupported animation state '%s' for character '%s'; keeping '%s'.",
                requested,
                self._manifest.character_id,
                self._current_state,
            )
            self.state_rejected.emit(requested, "unsupported")
            return False

        if target != requested:
            logger.debug(
                "Mapped state '%s' -> fallback '%s' for character '%s'.",
                requested,
                target,
                self._manifest.character_id,
            )

        if not force and self._started and self._current_state == target and self._player.is_playing:
            return True

        if not force and self._started and self._player.is_playing:
            current_def = self._manifest.get_animation(self._current_state)
            target_def = self._manifest.get_animation(target)
            if current_def is not None and target_def is not None:
                if not current_def.interruptible and target_def.priority < current_def.priority:
                    logger.debug(
                        "Ignoring transition '%s' (priority=%d) during uninterruptible '%s' (priority=%d).",
                        target,
                        target_def.priority,
                        self._current_state,
                        current_def.priority,
                    )
                    self.state_rejected.emit(target, "priority")
                    return False

        clip = self._asset_loader.load_animation(self._manifest, target)
        if clip is None or clip.frame_count == 0:
            logger.error(
                "Unable to play state '%s' for character '%s'; falling back cleanly.",
                target,
                self._manifest.character_id,
            )
            self.state_rejected.emit(target, "load_failed")
            default_state = self._manifest.default_animation
            if target != default_state:
                self.request_state(default_state, force=True)
                return False
            self._player.stop()
            self._started = True
            self._current_state = default_state
            self.frame_ready.emit(None)
            return False

        previous_state = self._current_state
        was_started = self._started
        self._started = True
        self._current_state = target
        self._player.play(clip)

        if not was_started or previous_state != target:
            self.state_changed.emit(target)
        return True

    def _on_animation_finished(self, finished_state: str) -> None:
        """Return cleanly to next_state or default idle when a non-looping clip ends."""
        if self._manifest is None:
            return
        finished_def = self._manifest.get_animation(finished_state)
        next_state = (
            finished_def.next_state
            if finished_def is not None and finished_def.next_state is not None
            else self._manifest.default_animation
        )
        self.request_state(next_state, force=True)

    def _on_rig_animation_finished(self, finished_state: str) -> None:
        """Return cleanly to clip ``next_state`` or idle when a one-shot rig animation ends."""
        if self._manifest is None or not self.is_layered_rig_active():
            return
        finished_clip = self._rig_player.profile.get_clip(finished_state)
        next_state = (
            finished_clip.next_state
            if finished_clip is not None and finished_clip.next_state is not None
            else self._manifest.default_animation
        )
        self.request_state(next_state, force=True)

    def apply_response_metadata(self, raw_metadata: object) -> bool:
        """Consume validated Phase 03 response metadata for active character expressions/reactions."""
        if self._manifest is None or raw_metadata is None:
            return False
        validated = validate_response_metadata(
            raw_metadata,
            active_character_id=self._manifest.character_id,
        )
        if validated is None:
            return False

        mapped = map_metadata_to_rig_reaction(validated)
        if mapped.signature == self._last_metadata_signature:
            return False
        self._last_metadata_signature = mapped.signature

        if self.is_layered_rig_active():
            self._rig_player.set_expression(mapped.expression)
            return self.request_state(
                mapped.rig_state,
                force=False,
                expression_override=mapped.expression,
            )

        # Legacy flat PNG packs do not switch animations beyond supported states unless compatible.
        resolved = self.resolve_state(mapped.rig_state)
        if resolved is None:
            return False
        return self.request_state(resolved, force=False)

    def pause(self) -> None:
        """Pause active animation playback."""
        self._player.pause()
        self._rig_player.pause()

    def resume(self) -> None:
        """Resume paused animation playback."""
        self._player.resume()
        self._rig_player.resume()

    def restart(self) -> None:
        """Restart the current animation from frame 0."""
        self._player.restart()
        if self.is_layered_rig_active():
            self._rig_player.play_state(self._current_state, force=True)

    def set_speed(self, multiplier: float) -> None:
        """Adjust playback speed multiplier."""
        self._player.set_speed(multiplier)
        self._rig_player.set_speed(multiplier)

    def shutdown(self) -> None:
        """Stop timers and release cached resources cleanly."""
        self._player.cleanup()
        self._rig_player.cleanup()
        self._rig_bundle = None
        self._last_metadata_signature = None
        self._asset_loader.clear_cache()
        self._started = False
