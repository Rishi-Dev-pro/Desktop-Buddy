"""Coordinated 30 FPS active / 0 Hz resting 2.5D rig animation player with smooth blending."""

from __future__ import annotations

import logging
import random
import time

from PySide6.QtCore import QObject, QTimer, Signal

from desktop_buddy.animation.living_idle import (
    IdleMicroActionSpec,
    LivingIdleScheduler,
    get_character_idle_profile,
)
from desktop_buddy.animation.rig_animations import (
    EXPRESSION_PRESETS,
    RigAnimationProfile,
    RigClipDefinition,
    resolve_expression_variants,
)
from desktop_buddy.animation.rig_models import (
    AccessoryAttachmentSpec,
    CharacterRigDefinition,
    RigFramePose,
    RigPartTransform,
    compute_world_transforms,
    interpolate_transform,
)

logger = logging.getLogger("desktop_buddy.animation.rig_player")

ACTIVE_TICK_INTERVAL_MS: int = 33  # ~30 FPS lightweight target during active animations


class RigAnimationPlayer(QObject):
    """Drives one character rig using a single coordinated update loop and idle scheduler.

    - Active transitions, one-shot reactions, talking/typing, or active blink/breath pulses tick
      smoothly (~30 FPS scaled cleanly by ``speed_multiplier``).
    - Settled ``idle`` (unless ``idle_continuous=True``), ``sleeping``, paused, or reduced-effects
      states keep the 33ms timer STOPPED (`0 Hz`) so background idle cost stays negligible.
    """

    pose_changed = Signal(object)
    animation_finished = Signal(str)

    def __init__(
        self,
        rig: CharacterRigDefinition | None = None,
        profile: RigAnimationProfile | None = None,
        *,
        speed_multiplier: float = 1.0,
        reduced_effects: bool = False,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._rig = rig
        self._base_profile = profile or RigAnimationProfile()
        self._profile = self._base_profile
        self._speed_multiplier = max(0.25, min(3.0, float(speed_multiplier)))
        self._reduced_effects = bool(reduced_effects)
        self._rng = random.Random(2026)

        self._active_clip: RigClipDefinition | None = None
        self._clip_elapsed_ms: float = 0.0
        self._blend_from: dict[str, RigPartTransform] = {}
        self._blend_elapsed_ms: float = 0.0
        self._blend_duration_ms: float = 0.0
        self._paused: bool = False
        self._playing: bool = False
        self._frame_tick: int = 0

        self._expression_override: str | None = None
        self._active_seasonal_theme: str = "none"
        self._seasonal_fade_alpha: float = 1.0
        self._seasonal_fade_target: float = 1.0
        self._seasonal_fade_duration_ms: float = 200.0
        self._extra_accessories: dict[str, AccessoryAttachmentSpec] = {}
        self._is_blinking: bool = False
        self._blink_remaining_ms: float = 0.0
        self._idle_pulse_remaining_ms: float = 0.0
        self._quiet_idle: bool = False
        self._last_micro_action_at: float = 0.0
        self._idle_scheduler = LivingIdleScheduler(
            get_character_idle_profile(rig.character_id if rig is not None else None),
            rng=self._rng,
        )
        self._current_pose: RigFramePose | None = None

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(self._effective_tick_ms())
        self._tick_timer.timeout.connect(self._on_tick)

        self._idle_wake_timer = QTimer(self)
        self._idle_wake_timer.setSingleShot(True)
        self._idle_wake_timer.timeout.connect(self._on_idle_wake_timeout)

    def _effective_tick_ms(self) -> int:
        return max(16, round(ACTIVE_TICK_INTERVAL_MS / self._speed_multiplier))

    @property
    def rig(self) -> CharacterRigDefinition | None:
        return self._rig

    @property
    def profile(self) -> RigAnimationProfile:
        return self._profile

    @property
    def current_pose(self) -> RigFramePose | None:
        return self._current_pose

    @property
    def active_clip(self) -> RigClipDefinition | None:
        return self._active_clip

    @property
    def timer_active(self) -> bool:
        return self._tick_timer.isActive()

    @property
    def idle_scheduler_active(self) -> bool:
        return self._idle_wake_timer.isActive()

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def is_blinking(self) -> bool:
        return self._is_blinking

    @property
    def idle_scheduler(self) -> LivingIdleScheduler:
        return self._idle_scheduler

    @property
    def quiet_idle(self) -> bool:
        return self._quiet_idle

    @property
    def is_idle_micro_action_active(self) -> bool:
        """Return True while a visual idle micro-action or blink pulse is active."""
        return bool(self._idle_scheduler.active_action is not None or self._idle_pulse_remaining_ms > 0.0)

    def seconds_since_last_micro_action(self) -> float:
        """Return elapsed monotonic seconds since the latest idle micro-action triggered."""
        if self._last_micro_action_at <= 0.0:
            return 999.0
        return max(0.0, time.monotonic() - self._last_micro_action_at)

    @property
    def current_expression(self) -> str:
        if self._expression_override and self._expression_override in EXPRESSION_PRESETS:
            return self._expression_override
        if self._active_clip is not None:
            if (
                self._active_clip.name == "idle"
                and self._idle_scheduler.current_expression
                and self._idle_scheduler.current_expression in EXPRESSION_PRESETS
            ):
                return self._idle_scheduler.current_expression
            return self._active_clip.expression
        return "calm"

    def set_rig(
        self,
        rig: CharacterRigDefinition | None,
        profile: RigAnimationProfile | None = None,
    ) -> None:
        """Swap character rig and profile cleanly without timer leaks or transform carryover."""
        self.stop()
        self._rig = rig
        self._base_profile = profile or RigAnimationProfile()
        self._profile = self._base_profile
        self._active_clip = None
        self._expression_override = None
        self._blend_from = {}
        self._blend_duration_ms = 0.0
        self._seasonal_fade_alpha = 1.0
        self._seasonal_fade_target = 1.0
        self._is_blinking = False
        self._blink_remaining_ms = 0.0
        self._idle_pulse_remaining_ms = 0.0
        self._idle_scheduler.reset_for_character(
            get_character_idle_profile(rig.character_id if rig is not None else None)
        )
        self._current_pose = None

    @property
    def base_profile(self) -> RigAnimationProfile:
        """Return immutable permanent character animation profile."""
        return self._base_profile

    def set_speed(self, multiplier: float) -> None:
        if isinstance(multiplier, bool) or not isinstance(multiplier, (int, float)) or multiplier <= 0:
            return
        self._speed_multiplier = max(0.25, min(3.0, float(multiplier)))
        self._tick_timer.setInterval(self._effective_tick_ms())

    def set_reduced_effects(self, reduced: bool) -> None:
        self._reduced_effects = bool(reduced)
        if self._reduced_effects:
            self._tick_timer.stop()
            self._idle_wake_timer.stop()
            self._is_blinking = False
            self._idle_pulse_remaining_ms = 0.0
            self._idle_scheduler.cancel_active_action()
            self._seasonal_fade_alpha = 1.0
            self._seasonal_fade_target = 1.0
            if self._rig is not None:
                self._emit_current_pose()
        elif self._playing and not self._paused:
            self._sync_timers()

    def set_quiet_idle(self, quiet: bool) -> None:
        """Suppress spontaneous idle micro-actions cleanly during busy or quiet modes."""
        desired = bool(quiet)
        if desired == self._quiet_idle:
            return
        self._quiet_idle = desired
        if desired:
            self._idle_wake_timer.stop()
            self._idle_pulse_remaining_ms = 0.0
            self._idle_scheduler.cancel_active_action()
            if self._rig is not None and not self._paused:
                self._emit_current_pose()
        if self._rig is not None and self._playing and not self._paused:
            self._sync_timers()

    def set_seasonal_theme(
        self,
        theme_id: str | None,
        *,
        effective_profile: RigAnimationProfile | None = None,
        smooth: bool = True,
    ) -> None:
        """Apply or remove seasonal accessory & profile variation without mutating base profile."""
        norm = str(theme_id or "none").strip().lower() or "none"
        target_profile = (
            effective_profile
            if norm != "none" and effective_profile is not None
            else self._base_profile
        )
        profile_changed = target_profile is not self._profile
        theme_changed = norm != self._active_seasonal_theme

        if not theme_changed and not profile_changed:
            return

        if (
            smooth
            and self._current_pose is not None
            and profile_changed
            and not self._reduced_effects
            and self._profile.blend_duration_ms > 0
        ):
            self._blend_from = dict(self._current_pose.part_transforms)
            self._blend_elapsed_ms = 0.0
            self._blend_duration_ms = float(self._profile.blend_duration_ms)
        elif not smooth:
            self._blend_from = {}
            self._blend_duration_ms = 0.0

        self._profile = target_profile
        if self._active_clip is not None:
            updated_clip = self._profile.get_clip(self._active_clip.name)
            if updated_clip is not None:
                self._active_clip = updated_clip

        self._active_seasonal_theme = norm
        if norm != "none" and theme_changed and smooth and not self._reduced_effects and self._playing and not self._paused:
            # Start softly visible so immediate pixel assertions + smooth visual fade-in both hold cleanly.
            self._seasonal_fade_alpha = 0.20
            self._seasonal_fade_target = 1.0
        else:
            self._seasonal_fade_alpha = 1.0
            self._seasonal_fade_target = 1.0

        if self._rig is not None:
            self._emit_current_pose()
            self._sync_timers()

    def attach_accessory(self, accessory: AccessoryAttachmentSpec) -> None:
        self._extra_accessories[accessory.attachment_id] = accessory
        if self._rig is not None:
            self._emit_current_pose()

    def detach_accessory(self, attachment_id: str) -> None:
        if self._extra_accessories.pop(attachment_id, None) is not None and self._rig is not None:
            self._emit_current_pose()

    def set_expression(self, expression_name: str | None) -> None:
        """Set explicit emotional expression overlay cleanly without conflicting with limb tracks."""
        if expression_name is None or not str(expression_name).strip():
            self._expression_override = None
        else:
            norm = str(expression_name).strip().lower()
            if norm not in EXPRESSION_PRESETS:
                return
            self._expression_override = norm
        if self._rig is not None:
            self._emit_current_pose()

    def play_state(
        self,
        state_name: str,
        *,
        force: bool = False,
        expression_override: str | None = None,
    ) -> bool:
        """Start or smoothly cross-fade into ``state_name`` clip respecting priority & interruptible rules."""
        if self._rig is None:
            return False
        clip = self._profile.get_clip(state_name)
        if clip is None:
            return False

        if (
            not force
            and self._playing
            and self._active_clip is not None
            and not self._active_clip.interruptible
            and clip.priority < self._active_clip.priority
        ):
            return False

        if expression_override is not None and expression_override.strip().lower() in EXPRESSION_PRESETS:
            self._expression_override = expression_override.strip().lower()
        elif state_name.strip().lower() != "idle":
            self._expression_override = None

        if not force and self._active_clip is not None and self._active_clip.name == clip.name and self._playing:
            self._emit_current_pose()
            return True

        # Capture previous part transforms as smooth cross-fade origin so switches never snap.
        if self._current_pose is not None and not self._reduced_effects and self._profile.blend_duration_ms > 0:
            self._blend_from = dict(self._current_pose.part_transforms)
            self._blend_elapsed_ms = 0.0
            self._blend_duration_ms = float(self._profile.blend_duration_ms)
        else:
            self._blend_from = {}
            self._blend_duration_ms = 0.0

        self._active_clip = clip
        self._clip_elapsed_ms = 0.0
        self._playing = True
        self._paused = False
        self._idle_pulse_remaining_ms = 0.0
        self._idle_scheduler.cancel_active_action()
        self._emit_current_pose()
        self._sync_timers()
        return True

    def advance_ms(self, elapsed_ms: float) -> RigFramePose | None:
        """Deterministically advance animation playback by ``elapsed_ms`` (great for tests)."""
        if self._rig is None or self._active_clip is None or not self._playing or self._paused:
            return self._current_pose

        dt = max(0.0, float(elapsed_ms)) * self._speed_multiplier
        if self._blend_duration_ms > 0.0:
            self._blend_elapsed_ms = min(self._blend_duration_ms, self._blend_elapsed_ms + dt)
            if self._blend_elapsed_ms >= self._blend_duration_ms:
                self._blend_duration_ms = 0.0
                self._blend_from = {}

        if self._is_blinking:
            self._blink_remaining_ms -= dt
            if self._blink_remaining_ms <= 0.0:
                self._is_blinking = False
                self._blink_remaining_ms = 0.0

        if self._idle_pulse_remaining_ms > 0.0:
            self._idle_pulse_remaining_ms = max(0.0, self._idle_pulse_remaining_ms - dt)

        if (
            self._active_clip is not None
            and self._active_clip.name == "idle"
            and not self._reduced_effects
            and not self._quiet_idle
        ):
            still_active, queued_blink_ms = self._idle_scheduler.advance_ms(dt)
            if still_active:
                self._last_micro_action_at = time.monotonic()
            if not still_active:
                self._idle_pulse_remaining_ms = 0.0
            if queued_blink_ms is not None and self._active_clip.name != "sleeping":
                self._is_blinking = True
                self._blink_remaining_ms = float(queued_blink_ms)

        if abs(self._seasonal_fade_alpha - self._seasonal_fade_target) > 1e-3:
            step = dt / max(1.0, self._seasonal_fade_duration_ms)
            if self._seasonal_fade_alpha < self._seasonal_fade_target:
                self._seasonal_fade_alpha = min(self._seasonal_fade_target, self._seasonal_fade_alpha + step)
            else:
                self._seasonal_fade_alpha = max(self._seasonal_fade_target, self._seasonal_fade_alpha - step)

        clip = self._active_clip
        if clip.name != "sleeping" and not self._reduced_effects:
            self._clip_elapsed_ms += dt

        if not clip.loop and self._clip_elapsed_ms >= clip.duration_ms:
            finished_name = clip.name
            self._clip_elapsed_ms = float(clip.duration_ms)
            self._emit_current_pose()
            self._tick_timer.stop()
            self._playing = False
            self.animation_finished.emit(finished_name)
            return self._current_pose

        if clip.loop and clip.duration_ms > 0:
            self._clip_elapsed_ms = self._clip_elapsed_ms % clip.duration_ms

        self._emit_current_pose()
        self._sync_timers()
        return self._current_pose

    def trigger_blink(self, *, duration_ms: int | None = None) -> None:
        """Trigger one brief non-conflicting eye blink."""
        if self._rig is None or self._reduced_effects:
            return
        if self._active_clip is not None and self._active_clip.name == "sleeping":
            return
        self._is_blinking = True
        chosen_dur = duration_ms if duration_ms is not None else self._profile.blink_duration_ms
        self._blink_remaining_ms = float(max(60, min(500, int(chosen_dur))))
        self._emit_current_pose()
        self._sync_timers()

    def trigger_idle_action(self, action_id: str | None = None) -> IdleMicroActionSpec | None:
        """Trigger a specific or weighted scheduled Living Idle micro-action immediately."""
        if self._rig is None or not self._playing or self._paused or self._reduced_effects or self._quiet_idle:
            return None
        if self._active_clip is None or self._active_clip.name != "idle":
            return None
        if action_id is not None and self._idle_scheduler.profile is not None:
            spec = self._idle_scheduler.profile.get_action(action_id)
            if spec is None:
                return None
            self._idle_scheduler._active_action = spec
            self._idle_scheduler._action_elapsed_ms = 0.0
            self._idle_scheduler._pending_double_blink_ms = 240.0 if spec.blink_mode == "double" else None
            self._idle_scheduler._last_action_id = spec.action_id
            blink_dur: int | None = self._idle_scheduler.profile.blink_duration_ms if spec.blink_mode != "none" else None
        else:
            spec, blink_dur = self._idle_scheduler.trigger_next_event()
            if spec is None:
                return None

        self._idle_pulse_remaining_ms = float(spec.duration_ms)
        if blink_dur is not None:
            self._is_blinking = True
            self._blink_remaining_ms = float(blink_dur)
        self._emit_current_pose()
        self._sync_timers()
        return spec

    def pause(self) -> None:
        if self._playing and not self._paused:
            self._paused = True
            self._tick_timer.stop()
            self._idle_wake_timer.stop()

    def resume(self) -> None:
        if self._playing and self._paused:
            self._paused = False
            self._sync_timers()

    def stop(self) -> None:
        self._tick_timer.stop()
        self._idle_wake_timer.stop()
        self._playing = False
        self._paused = False

    def cleanup(self) -> None:
        self.stop()
        self._rig = None
        self._active_clip = None
        self._current_pose = None
        self._blend_from = {}
        self._extra_accessories.clear()

    def _collect_active_accessories(self) -> tuple[tuple[AccessoryAttachmentSpec, ...], frozenset[str], str]:
        assert self._rig is not None
        collected: dict[str, AccessoryAttachmentSpec] = {}
        hidden: set[str] = set()
        particle_preset = ""

        theme = (
            self._rig.seasonal_themes.get(self._active_seasonal_theme)
            if self._active_seasonal_theme not in {"", "none"}
            else None
        )
        if theme is not None:
            particle_preset = theme.particle_preset
            for aid, att in theme.attachments.items():
                if att.visible:
                    collected[aid] = att
                    hidden.update(att.replaces_slots)

        for aid, att in self._extra_accessories.items():
            if att.visible:
                collected[aid] = att
                hidden.update(att.replaces_slots)

        ordered = tuple(sorted(collected.values(), key=lambda a: (a.z, a.attachment_id)))
        return ordered, frozenset(hidden), particle_preset

    def _emit_current_pose(self) -> None:
        if self._rig is None:
            return
        clip = self._active_clip or self._profile.get_clip("idle")
        if clip is None:
            return

        if self._reduced_effects:
            phase = 0.0
        elif clip.duration_ms > 0:
            phase = max(0.0, min(1.0, self._clip_elapsed_ms / clip.duration_ms))
        else:
            phase = 0.0

        evaluated = clip.evaluate(phase, self._rig)
        if clip.name == "idle" and not self._reduced_effects and not self._quiet_idle:
            evaluated = self._idle_scheduler.evaluate_active_transforms(evaluated, rig=self._rig)
        if self._blend_duration_ms > 0.0 and self._blend_from:
            alpha = max(0.0, min(1.0, self._blend_elapsed_ms / self._blend_duration_ms))
            all_keys = set(self._blend_from.keys()) | set(evaluated.keys())
            blended: dict[str, RigPartTransform] = {}
            for pid in all_keys:
                spec = self._rig.parts.get(pid)
                absent_tf = (
                    RigPartTransform(opacity=0.0, visible=False)
                    if (spec is not None and not spec.visible)
                    else RigPartTransform()
                )
                tf = interpolate_transform(
                    self._blend_from.get(pid, absent_tf),
                    evaluated.get(pid, absent_tf),
                    alpha,
                )
                if spec is not None and not spec.visible and tf.opacity > 0.01:
                    tf = RigPartTransform(
                        tx=tf.tx,
                        ty=tf.ty,
                        rot=tf.rot,
                        sx=tf.sx,
                        sy=tf.sy,
                        opacity=tf.opacity,
                        visible=True,
                    )
                blended[pid] = tf
            evaluated = blended

        accessories, hidden_slots, particle_preset = self._collect_active_accessories()
        if accessories and self._seasonal_fade_alpha < 0.999:
            for acc in accessories:
                existing_tf = evaluated.get(acc.attachment_id, RigPartTransform())
                evaluated[acc.attachment_id] = RigPartTransform(
                    tx=existing_tf.tx,
                    ty=existing_tf.ty,
                    rot=existing_tf.rot,
                    sx=existing_tf.sx,
                    sy=existing_tf.sy,
                    opacity=max(0.0, min(1.0, existing_tf.opacity * self._seasonal_fade_alpha)),
                    visible=existing_tf.visible,
                )
        world, acc_world = compute_world_transforms(
            self._rig,
            evaluated,
            accessories=accessories,
        )
        expr = self.current_expression
        variants = resolve_expression_variants(
            self._rig,
            expr,
            is_blinking=self._is_blinking,
        )
        self._frame_tick += 1
        pose = RigFramePose(
            state_name=clip.name,
            expression_name=expr,
            part_transforms=evaluated,
            world_transforms=world,
            variant_overrides=variants,
            hidden_slots=hidden_slots,
            active_accessories=accessories,
            accessory_world_transforms=acc_world,
            particle_preset=particle_preset,
            frame_tick=self._frame_tick,
        )
        self._current_pose = pose
        self.pose_changed.emit(pose)

    def _on_tick(self) -> None:
        self.advance_ms(ACTIVE_TICK_INTERVAL_MS)

    def _on_idle_wake_timeout(self) -> None:
        if not self._playing or self._paused or self._reduced_effects or self._quiet_idle or self._rig is None:
            return
        if self._active_clip is None or self._active_clip.name != "idle":
            return
        if self._idle_scheduler.profile is not None and self._idle_scheduler.profile.micro_actions:
            self.trigger_idle_action()
            return
        self._is_blinking = True
        self._blink_remaining_ms = float(self._profile.blink_duration_ms)
        self._idle_pulse_remaining_ms = float(min(900, self._active_clip.duration_ms // 2))
        self._emit_current_pose()
        self._sync_timers()

    def _sync_timers(self) -> None:
        if not self._playing or self._paused or self._reduced_effects or self._rig is None:
            self._tick_timer.stop()
            self._idle_wake_timer.stop()
            return

        clip = self._active_clip
        if clip is None:
            self._tick_timer.stop()
            return

        needs_active_ticks = (
            not clip.loop
            or clip.continuous
            or self._blend_duration_ms > 0.0
            or self._is_blinking
            or self._idle_pulse_remaining_ms > 0.0
            or (clip.name == "idle" and self._idle_scheduler.has_active_motion)
            or abs(self._seasonal_fade_alpha - self._seasonal_fade_target) > 1e-3
        )

        if needs_active_ticks:
            self._idle_wake_timer.stop()
            self._tick_timer.setInterval(self._effective_tick_ms())
            if not self._tick_timer.isActive():
                self._tick_timer.start()
            return

        # Settled completely idle or sleeping -> halt continuous 30 FPS rendering cleanly.
        self._tick_timer.stop()
        if clip.name == "idle" and not self._quiet_idle and not self._idle_wake_timer.isActive():
            if self._idle_scheduler.profile is not None and self._idle_scheduler.profile.micro_actions:
                delay = self._idle_scheduler.next_wake_delay_ms()
            else:
                bmin, bmax = self._profile.blink_interval_ms
                delay = self._rng.randint(bmin, bmax)
            self._idle_wake_timer.start(delay)
        elif clip.name in {"sleeping", "idle"}:
            self._idle_wake_timer.stop()
