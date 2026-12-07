"""Windows desktop notification routing and gentle non-blocking sound alerts."""

from __future__ import annotations

import io
import logging
import math
import struct
import sys
import tempfile
import threading
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from desktop_buddy.utilities.break_reminder import is_in_quiet_hours
from desktop_buddy.utilities.models import UtilitySettings

try:
    import winsound
except ImportError:  # pragma: no cover - non-Windows fallback
    winsound = None  # type: ignore[assignment]

logger = logging.getLogger("desktop_buddy.windows.notifications")


def build_soft_chime_wav(sample_rate: int = 22050) -> bytes:
    """Synthesize a soft two-tone sine chime (16-bit mono PCM WAV) cleanly in memory."""
    segments: tuple[tuple[float, float, float], ...] = (
        (523.25, 0.11, 0.22),  # C5 soft tone
        (659.25, 0.16, 0.20),  # E5 gentle lift
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for freq_hz, dur_s, amp in segments:
            total = max(1, int(sample_rate * dur_s))
            attack = max(1, int(sample_rate * 0.015))
            release = max(1, int(sample_rate * 0.045))
            for idx in range(total):
                if idx < attack:
                    env = idx / attack
                elif idx > total - release:
                    env = max(0.0, (total - idx) / release)
                else:
                    env = 1.0
                sample = math.sin(2.0 * math.pi * freq_hz * (idx / sample_rate)) * amp * env
                frames.extend(struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767)))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class SoundPlaybackBackend(Protocol):
    """Testable audio playback interface for non-blocking desktop alerts."""

    def play_chime_async(self, wav_bytes: bytes) -> bool:
        """Play synthesized chime asynchronously; return True when dispatched."""


class Win32AsyncSoundBackend:
    """Non-blocking Windows PCM chime playback via ``winsound.PlaySound``."""

    def __init__(self, cache_dir: Path | str | None = None) -> None:
        self._cache_dir = Path(cache_dir) if cache_dir is not None else None
        self._chime_path: Path | None = None

    def _ensure_chime_file(self, wav_bytes: bytes) -> Path:
        base_dir = self._cache_dir if self._cache_dir is not None else Path(tempfile.gettempdir())
        base_dir.mkdir(parents=True, exist_ok=True)
        target = base_dir / "desktop_buddy_chime.wav"
        if not target.is_file() or target.stat().st_size != len(wav_bytes):
            target.write_bytes(wav_bytes)
        self._chime_path = target
        return target

    def play_chime_async(self, wav_bytes: bytes) -> bool:
        if sys.platform == "win32" and winsound is not None:
            try:
                chime_path = self._ensure_chime_file(wav_bytes)
                winsound.PlaySound(
                    str(chime_path),
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
                return True
            except (OSError, RuntimeError):
                # Fallback to non-blocking memory playback if cache directory is read-only.
                def _bg_play() -> None:
                    try:
                        winsound.PlaySound(wav_bytes, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
                    except (OSError, RuntimeError):
                        pass

                threading.Thread(target=_bg_play, name="DesktopBuddyChime", daemon=True).start()
                return True
        if QApplication.instance() is not None:
            QApplication.beep()
            return True
        return False

    def stop(self) -> None:
        if sys.platform == "win32" and winsound is not None:
            try:
                winsound.PlaySound(None, 0)
            except (OSError, RuntimeError):
                pass


class SoundEffectPlayer:
    """Lightweight, non-blocking chime player guarded against audio failures."""

    def __init__(
        self,
        *,
        backend: SoundPlaybackBackend | None = None,
        cache_dir: Path | str | None = None,
        app_logger: logging.Logger | None = None,
    ) -> None:
        self._logger = app_logger or logger
        self._backend: SoundPlaybackBackend = backend or Win32AsyncSoundBackend(cache_dir=cache_dir)
        self._chime_wav: bytes | None = None
        self._warned_once: bool = False
        self.played_count: int = 0

    def _get_wav(self) -> bytes:
        if self._chime_wav is None:
            self._chime_wav = build_soft_chime_wav()
        return self._chime_wav

    def play_gentle_chime(self) -> bool:
        """Play the built-in soft chime asynchronously without raising on audio errors."""
        try:
            dispatched = bool(self._backend.play_chime_async(self._get_wav()))
            if dispatched:
                self.played_count += 1
            return dispatched
        except (OSError, RuntimeError, ValueError) as exc:
            if not self._warned_once:
                self._warned_once = True
                self._logger.warning("Sound playback unavailable (%s).", type(exc).__name__)
            return False

    def stop(self) -> None:
        """Stop any asynchronous sound playback cleanly on application exit."""
        stop_fn = getattr(self._backend, "stop", None)
        if callable(stop_fn):
            stop_fn()


@dataclass(frozen=True)
class NotificationPayload:
    """Structured notification payload emitted cleanly to Tray/Toast UI."""

    event_key: str
    title: str
    message: str
    tab_target: str = "timer"
    priority: str = "utility"  # "utility" | "break" | "companion"


class DesktopNotificationManager(QObject):
    """Routes utility and key companion alerts to Windows tray notifications and chimes."""

    notification_dispatched = Signal(object)

    def __init__(
        self,
        *,
        tray_provider: Callable[[], object | None] | None = None,
        sound_player: SoundEffectPlayer | None = None,
        now_provider: Callable[[], datetime] | None = None,
        monotonic_provider: Callable[[], float] | None = None,
        dedup_window_seconds: float = 2.5,
        parent: QObject | None = None,
        app_logger: logging.Logger | None = None,
    ) -> None:
        super().__init__(parent)
        self._logger = app_logger or logger
        self._tray_provider = tray_provider
        self._sound_player = sound_player or SoundEffectPlayer(app_logger=self._logger)
        self._now_provider = now_provider or datetime.now
        self._monotonic_provider = monotonic_provider or time.monotonic
        self._dedup_window_seconds = max(0.0, float(dedup_window_seconds))

        self._windows_notifications_enabled: bool = True
        self._busy_mode_active: bool = False
        self._utility_settings = UtilitySettings()
        self._recent_events: dict[tuple[str, str], float] = {}
        self.last_tab_target: str = "timer"
        self.dispatched_history: list[NotificationPayload] = []

    @property
    def sound_player(self) -> SoundEffectPlayer:
        return self._sound_player

    def update_policy(
        self,
        *,
        utility_settings: UtilitySettings,
        windows_notifications_enabled: bool,
        busy_mode_active: bool,
    ) -> None:
        """Update cached DND, quiet hours, sound, busy, and Windows notification settings."""
        self._utility_settings = utility_settings
        self._windows_notifications_enabled = bool(windows_notifications_enabled)
        self._busy_mode_active = bool(busy_mode_active)

    def set_busy_mode(self, active: bool) -> None:
        self._busy_mode_active = bool(active)

    def is_quiet_hours_active(self) -> bool:
        if not self._utility_settings.quiet_hours_enabled:
            return False
        now_local = self._now_provider()
        return is_in_quiet_hours(
            now_local,
            self._utility_settings.quiet_hours_start,
            self._utility_settings.quiet_hours_end,
        )

    def should_allow_event(self, payload: NotificationPayload) -> tuple[bool, str]:
        """Evaluate user DND, quiet hours, busy mode, and category filters."""
        if self._utility_settings.dnd_enabled:
            return (False, "dnd_enabled")
        if self.is_quiet_hours_active():
            return (False, "quiet_hours")

        key = payload.event_key
        if key in {"utility_timer_done", "utility_alarm_done"} and not self._utility_settings.timer_notifications_enabled:
            return (False, "timer_notifications_disabled")
        if key in {"utility_focus_done", "utility_break_start", "utility_break_done"} and not self._utility_settings.focus_notifications_enabled:
            return (False, "focus_notifications_disabled")
        if key == "utility_break_reminder":
            if not self._utility_settings.break_reminder_enabled:
                return (False, "break_reminder_disabled")
            if self._busy_mode_active:
                return (False, "busy_mode_active")
        if payload.priority == "companion" and self._busy_mode_active:
            return (False, "busy_mode_active")
        return (True, "")

    def notify(
        self,
        payload: NotificationPayload,
        *,
        allow_sound: bool = True,
        allow_desktop_banner: bool = True,
    ) -> tuple[bool, bool, str]:
        """Dispatch desktop notification and/or gentle chime respecting all user guards.

        Returns ``(banner_dispatched, sound_played, suppression_reason)``.
        """
        allowed, reason = self.should_allow_event(payload)
        if not allowed:
            return (False, False, reason)

        now_mono = float(self._monotonic_provider())
        dedup_key = (payload.event_key, payload.message)
        last_sent = self._recent_events.get(dedup_key)
        if last_sent is not None and (now_mono - last_sent) < self._dedup_window_seconds:
            return (False, False, "duplicate_suppressed")
        self._recent_events[dedup_key] = now_mono

        banner_sent = False
        if allow_desktop_banner and self._windows_notifications_enabled and self._tray_provider is not None:
            tray = self._tray_provider()
            if tray is not None:
                try:
                    sent = tray.show_notification(
                        payload.title,
                        payload.message,
                        icon=QSystemTrayIcon.MessageIcon.Information,
                        timeout_ms=5000,
                    )
                    banner_sent = bool(sent)
                except (RuntimeError, AttributeError) as exc:
                    self._logger.debug("Tray notification call failed (%s).", type(exc).__name__)

        sound_played = False
        if allow_sound and self._utility_settings.sound_enabled:
            sound_played = self._sound_player.play_gentle_chime()

        if banner_sent or sound_played:
            self.last_tab_target = payload.tab_target
            self.dispatched_history.append(payload)
            if len(self.dispatched_history) > 50:
                self.dispatched_history = self.dispatched_history[-50:]
            self.notification_dispatched.emit(payload)
            return (banner_sent, sound_played, "")

        if not self._windows_notifications_enabled and not self._utility_settings.sound_enabled:
            return (False, False, "desktop_alerts_disabled")
        return (False, False, "tray_unavailable" if allow_desktop_banner else "sound_disabled")

    def capability_note(self) -> str:
        """Describe honest OS notification mechanism and Phase 11 Toast identity boundary."""
        if sys.platform != "win32":
            return "Desktop notifications follow Qt System Tray behavior on supported desktops."
        # Qt's tray-availability statics can abort the interpreter when no real
        # desktop session / notification area exists (notably headless CI using
        # the offscreen platform), so never call them unless a tray host has
        # actually been activated for this application instance.
        app = QApplication.instance()
        platform_name = ""
        if app is not None:
            try:
                platform_name = str(app.platformName())
            except RuntimeError:
                platform_name = ""
        if app is None or platform_name in {"offscreen", "minimal", "minimalegl"}:
            return "Windows System Tray notifications are currently unavailable in this session."
        tray = None
        tray_provider = getattr(self, "_tray_provider", None)
        if callable(tray_provider):
            try:
                tray = tray_provider()
            except (OSError, RuntimeError, AttributeError):
                tray = None
        if tray is None or not getattr(tray, "is_active", False):
            return "Windows System Tray notifications are currently unavailable in this session."
        supports_messages = getattr(tray, "supportsMessages", None)
        if callable(supports_messages):
            try:
                if not bool(supports_messages()):
                    return "System Tray icon is active, but OS balloon/toast messages are unavailable here."
            except (OSError, RuntimeError, AttributeError):
                return "Windows System Tray notifications are currently unavailable in this session."
        return (
            "Uses native Windows System Tray notifications (compatible without admin rights). "
            "Branded Start-Menu AppUserModelID Toast templates will finish in Phase 11 installer packaging."
        )
