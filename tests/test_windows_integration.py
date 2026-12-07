"""Automated mocked & lifecycle tests for Phase 10 Windows Integration.

All OS-level checks here use injected mock backends or isolated temporary data
directories under Qt's ``offscreen`` platform so the host Windows Registry
and live Explorer tray are never polluted by test execution.
"""

from __future__ import annotations

import io
import tempfile
import wave
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application, run_application
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds
from desktop_buddy.utilities.models import AlarmEntry, UtilitySettings
from desktop_buddy.windows.notifications import (
    DesktopNotificationManager,
    NotificationPayload,
    SoundEffectPlayer,
    build_soft_chime_wav,
)
from desktop_buddy.windows.single_instance import SingleInstanceGuard
from desktop_buddy.windows.startup import (
    RUN_VALUE_NAME,
    WindowsStartupManager,
    build_startup_command,
    is_ephemeral_runtime_path,
)


class FakeRegistryBackend:
    """In-memory mock HKCU Run store supporting fault injection and path checks."""

    def __init__(self, initial: dict[str, str] | None = None, *, supported: bool = True) -> None:
        self._supported = supported
        self.values: dict[str, str] = dict(initial or {})
        self.fail_on_write: Exception | None = None
        self.fail_on_read: Exception | None = None
        self.fail_on_delete: Exception | None = None

    @property
    def is_supported(self) -> bool:
        return self._supported

    def read_run_values(self) -> dict[str, str]:
        if self.fail_on_read is not None:
            raise self.fail_on_read
        return dict(self.values)

    def write_run_value(self, name: str, command: str) -> None:
        if self.fail_on_write is not None:
            raise self.fail_on_write
        self.values[name] = command

    def delete_run_value(self, name: str) -> bool:
        if self.fail_on_delete is not None:
            raise self.fail_on_delete
        return self.values.pop(name, None) is not None


class FakeTrayWidget(QObject):
    """Test double implementing Qt's QSystemTrayIcon surface for mocked tray tests."""

    activated = Signal(object)
    messageClicked = Signal()

    def __init__(self, parent: QObject | None = None, *, supports_messages: bool = True) -> None:
        super().__init__(parent)
        self.visible = False
        self.icon = QIcon()
        self.tooltip = ""
        self.context_menu = None
        self.supports_messages_flag = supports_messages
        self.messages: list[tuple[str, str, int]] = []
        self.deleted = False

    def setIcon(self, icon: QIcon) -> None:
        self.icon = icon

    def setToolTip(self, tip: str) -> None:
        self.tooltip = tip

    def setContextMenu(self, menu: object) -> None:
        self.context_menu = menu

    def show(self) -> None:
        self.visible = True

    def hide(self) -> None:
        self.visible = False

    def supportsMessages(self) -> bool:
        return self.supports_messages_flag

    def showMessage(self, title: str, message: str, icon: object, msecs: int) -> None:
        self.messages.append((title, message, int(msecs)))

    def deleteLater(self) -> None:
        self.deleted = True
        super().deleteLater()


class FakeSoundBackend:
    """Mock async chime backend that captures synthesized WAV bytes or injects errors."""

    def __init__(self, *, fail_with: Exception | None = None) -> None:
        self.fail_with = fail_with
        self.calls: list[bytes] = []

    def play_chime_async(self, wav_bytes: bytes) -> bool:
        if self.fail_with is not None:
            raise self.fail_with
        self.calls.append(wav_bytes)
        return True


def _screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1920, 1080),
            available_geometry=QRect(0, 0, 1920, 1040),
            is_primary=True,
        ),
        ScreenBounds(
            name="DISPLAY2",
            geometry=QRect(1920, 0, 1280, 720),
            available_geometry=QRect(1920, 0, 1280, 680),
            is_primary=False,
        ),
    ]


def _setup_user(tmp_path: Path, **overrides: object) -> None:
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Sam",
            "character_id": DEFAULT_CHARACTER_ID,
            "character_display_name": "Mochi",
            **overrides,
        }
    )


def test_startup_manager_command_generation_dedup_mismatch_and_ephemeral_guard(tmp_path: Path) -> None:
    """Startup manager creates canonical HKCU Run entries, cleans duplicates, detects mismatch, and blocks temp paths."""
    fake_install_dir = Path("C:/Apps/DesktopBuddy")
    fake_exe = fake_install_dir / "Desktop Buddy.exe"
    cmd_frozen = build_startup_command(
        executable=fake_exe,
        frozen=True,
        allow_nonexistent_executable=True,
    )
    assert cmd_frozen == '"C:\\Apps\\DesktopBuddy\\Desktop Buddy.exe" --autostart'

    # Temp / pytest paths are flagged as ephemeral and refused automatically unless explicitly bypassed in unit mocks.
    temp_file = Path(tempfile.gettempdir()) / "pytest-of-test" / "python.exe"
    assert is_ephemeral_runtime_path(temp_file) is True
    mgr_real_path_guard = WindowsStartupManager(
        backend=FakeRegistryBackend(),
        executable=tmp_path / "python.exe",
        frozen=False,
        app_data_dir=tmp_path,
        allow_ephemeral_paths=False,
        allow_nonexistent_executable=True,
    )
    refused = mgr_real_path_guard.apply_enabled(True)
    assert refused.success is False
    assert refused.enabled is False

    # Normal install path enables cleanly and cleans duplicate legacy keys.
    backend = FakeRegistryBackend(
        initial={
            "DesktopBuddy": '"C:\\Old\\DesktopBuddy.exe" --autostart',
            "com.desktopbuddy.desktop": '"C:\\Old\\python.exe" -m desktop_buddy',
            "UnrelatedOtherApp": '"C:\\Program Files\\Other\\app.exe"',
        }
    )
    mgr = WindowsStartupManager(
        backend=backend,
        executable=fake_exe,
        frozen=True,
        app_data_dir=fake_install_dir / "Data",
        allow_ephemeral_paths=False,
        allow_nonexistent_executable=True,
    )
    status_before = mgr.inspect_status(preference_enabled=True)
    assert len(status_before.duplicate_entries) == 2

    res = mgr.apply_enabled(True)
    assert res.success is True
    assert res.enabled is True
    assert RUN_VALUE_NAME in backend.values
    assert "DesktopBuddy" not in backend.values
    assert "com.desktopbuddy.desktop" not in backend.values
    assert "UnrelatedOtherApp" in backend.values

    # Simulate user moving app -> inspect_status reports mismatch and synchronize_on_launch repairs it.
    backend.values[RUN_VALUE_NAME] = '"C:\\OldMoved\\Desktop Buddy.exe" --autostart'
    mismatch = mgr.inspect_status(preference_enabled=True)
    assert mismatch.enabled is True
    assert mismatch.has_mismatch is True

    repaired = mgr.synchronize_on_launch(True)
    assert repaired is not None and repaired.success is True
    assert mgr.inspect_status(preference_enabled=True).path_matches is True

    disabled = mgr.apply_enabled(False)
    assert disabled.success is True
    assert disabled.enabled is False
    assert RUN_VALUE_NAME not in backend.values


def test_startup_failure_never_lies_and_updates_settings_ui_honestly(tmp_path: Path) -> None:
    """When Windows registry write raises PermissionError, UI reverts state and shows truthful error."""
    _setup_user(tmp_path, start_with_windows=False)
    backend = FakeRegistryBackend()
    backend.fail_on_write = PermissionError("Access is denied by policy")

    startup_mgr = WindowsStartupManager(
        backend=backend,
        executable=Path("C:/Apps/DesktopBuddy/Desktop Buddy.exe"),
        frozen=True,
        allow_ephemeral_paths=True,
        allow_nonexistent_executable=True,
    )
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        startup_manager=startup_mgr,
    )
    try:
        sw = context.settings_window
        assert sw is not None
        sw.select_tab("general")
        sw.start_with_windows_cb.setChecked(True)
        QApplication.processEvents()

        assert context.last_startup_result is not None
        assert context.last_startup_result.success is False
        assert context.settings["start_with_windows"] is False
        assert sw.start_with_windows_cb.isChecked() is False
        assert "Access is denied" in sw.startup_status_label.text()
        assert sw.status_pill.objectName() == "statusWarningPill"

        # Verify persisted config on disk also stays False.
        assert SettingsManager(app_data_dir=tmp_path).load()["start_with_windows"] is False
    finally:
        context.exit_application()
        shutdown_logging()


def test_tray_hide_keeps_utilities_alive_and_delivers_hidden_notifications_with_sound(tmp_path: Path) -> None:
    """Hiding/closing to tray pauses animations & monitoring while timers/alarms finish and notify with chime."""
    _setup_user(
        tmp_path,
        utility_sound_enabled=True,
        windows_notifications_enabled=True,
        close_to_tray_on_close=True,
    )
    fake_tray_box: list[FakeTrayWidget] = []

    def make_tray(parent: QObject | None) -> FakeTrayWidget:
        widget = FakeTrayWidget(parent, supports_messages=True)
        fake_tray_box.append(widget)
        return widget

    sound_backend = FakeSoundBackend()
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        system_tray_available_fn=lambda: True,
        sound_player=SoundEffectPlayer(backend=sound_backend),
    )
    # Swap tray factory before starting tray so we can inspect Qt menu & messages deterministically.
    assert context.tray_controller is not None
    context.tray_controller._tray_factory = make_tray
    try:
        context._start_tray_if_configured()
        context.show_buddy()
        QApplication.processEvents()

        assert len(fake_tray_box) == 1
        tray_widget = fake_tray_box[0]
        assert tray_widget.visible is True
        assert context.tray_controller.is_active is True

        # Start countdown timer and focus session, then close BuddyWindow -> minimizes to tray!
        assert context.utility_timer is not None and context.focus_manager is not None
        context.utility_timer.start(30, label="Tea")
        context.focus_manager.start_session("classic")
        context.buddy_window.close()  # close_to_tray_on_close=True -> hides instead of closing!
        QApplication.processEvents()

        assert context.buddy_window.isVisible() is False
        assert context.activity_monitor is not None and context.activity_monitor.is_running is False
        assert context.utility_timer.is_running is True
        assert context.focus_manager.is_active is True
        assert len(tray_widget.messages) == 1  # one-time close-to-tray tip shown

        # Opening & closing Settings while Buddy is hidden must NOT quit QApplication or kill timers!
        context.open_settings_dialog("general")
        assert context.settings_window is not None and context.settings_window.isVisible()
        context.settings_window.close()
        QApplication.processEvents()
        assert context.utility_timer.is_running is True

        # Complete timer while Buddy is still hidden -> fires tray notification + async sound chime!
        context.utility_timer._finish_completion()
        QApplication.processEvents()
        assert len(tray_widget.messages) >= 2
        assert "Tea" in tray_widget.messages[-1][1]
        assert len(sound_backend.calls) == 1

        # Also test alarm completion while hidden fires tray notification!
        assert context.alarm_scheduler is not None
        context.alarm_scheduler.alarm_triggered.emit(
            AlarmEntry(alarm_id="a1", label="Stand Up", trigger_wall_epoch=0.0)
        )
        QApplication.processEvents()
        assert "Stand Up" in tray_widget.messages[-1][1]
        assert len(sound_backend.calls) == 2

        # Clicking tray notification restores Buddy & opens Utilities panel!
        tray_widget.messageClicked.emit()
        QApplication.processEvents()
        assert context.buddy_window.isVisible() is True
        assert context.utility_panel is not None and context.utility_panel.isVisible()

        # Tray Pause/Resume Companion Activity stops idle polling while leaving utilities functional.
        pause_action = context.tray_controller._pause_action
        assert pause_action is not None
        pause_action.trigger()
        QApplication.processEvents()
        assert context.companion_paused is True
        assert context.activity_monitor.is_running is False
        assert "Resume" in pause_action.text()

        pause_action.trigger()
        QApplication.processEvents()
        assert context.companion_paused is False
        assert context.activity_monitor.is_running is True
    finally:
        context.exit_application()
        shutdown_logging()

    assert fake_tray_box[0].visible is False


def test_tray_unavailable_falls_back_gracefully_and_close_exits(tmp_path: Path) -> None:
    """When OS System Tray is unavailable, close-to-tray never traps buddy invisible on close."""
    _setup_user(tmp_path, close_to_tray_on_close=True)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        system_tray_available_fn=lambda: False,
    )
    try:
        started = context._start_tray_if_configured()
        assert started is False
        assert context.tray_controller is not None and context.tray_controller.is_active is False
        context.show_buddy()
        assert context.buddy_window._close_to_tray is False

        closed_flags: list[bool] = []
        context.buddy_window.closed.connect(lambda: closed_flags.append(True))
        context.buddy_window.close()
        QApplication.processEvents()
        assert closed_flags == [True]
    finally:
        context.exit_application()
        shutdown_logging()


def test_notification_manager_respects_dnd_quiet_hours_busy_mode_and_sound_errors() -> None:
    """Desktop notifications & chime honor DND, Quiet Hours, Busy Mode, deduplication, and audio errors."""
    wav = build_soft_chime_wav()
    with wave.open(io.BytesIO(wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getnframes() > 100

    # Audio errors must never raise exceptions.
    failing_player = SoundEffectPlayer(backend=FakeSoundBackend(fail_with=OSError("no audio device")))
    assert failing_player.play_gentle_chime() is False

    # Build notification manager with fake tray & controllable clock.
    now_holder = [datetime(2026, 6, 1, 14, 0)]
    mono_holder = [100.0]

    class SimpleTray:
        def __init__(self) -> None:
            self.sent: list[tuple[str, str]] = []

        def show_notification(self, title: str, message: str, **kwargs: object) -> bool:
            self.sent.append((title, message))
            return True

    tray = SimpleTray()
    sound_backend = FakeSoundBackend()
    mgr = DesktopNotificationManager(
        tray_provider=lambda: tray,
        sound_player=SoundEffectPlayer(backend=sound_backend),
        now_provider=lambda: now_holder[0],
        monotonic_provider=lambda: mono_holder[0],
        dedup_window_seconds=3.0,
    )

    timer_payload = NotificationPayload(
        event_key="utility_timer_done",
        title="Mochi • Timer",
        message="Done!",
        tab_target="timer",
        priority="utility",
    )
    break_payload = NotificationPayload(
        event_key="utility_break_reminder",
        title="Mochi • Break",
        message="Stretch!",
        tab_target="breaks",
        priority="break",
    )

    # Normal delivery with sound on.
    mgr.update_policy(
        utility_settings=UtilitySettings(sound_enabled=True),
        windows_notifications_enabled=True,
        busy_mode_active=False,
    )
    banner, sound, reason = mgr.notify(timer_payload)
    assert (banner, sound, reason) == (True, True, "")

    # Duplicate event inside 3s window suppressed cleanly.
    banner, sound, reason = mgr.notify(timer_payload)
    assert (banner, sound, reason) == (False, False, "duplicate_suppressed")

    # DND suppresses both desktop notifications and sound.
    mono_holder[0] = 110.0
    mgr.update_policy(
        utility_settings=UtilitySettings(dnd_enabled=True, sound_enabled=True),
        windows_notifications_enabled=True,
        busy_mode_active=False,
    )
    banner, sound, reason = mgr.notify(timer_payload)
    assert (banner, sound, reason) == (False, False, "dnd_enabled")

    # Quiet hours suppresses alerts cleanly during configured window.
    now_holder[0] = datetime(2026, 6, 1, 23, 30)
    mgr.update_policy(
        utility_settings=UtilitySettings(
            quiet_hours_enabled=True,
            quiet_hours_start="22:00",
            quiet_hours_end="07:00",
            sound_enabled=True,
        ),
        windows_notifications_enabled=True,
        busy_mode_active=False,
    )
    banner, sound, reason = mgr.notify(timer_payload)
    assert (banner, sound, reason) == (False, False, "quiet_hours")

    # Outside quiet hours, Busy Mode suppresses break reminders while allowing completed timers.
    now_holder[0] = datetime(2026, 6, 1, 10, 0)
    mgr.update_policy(
        utility_settings=UtilitySettings(quiet_hours_enabled=True, sound_enabled=False),
        windows_notifications_enabled=True,
        busy_mode_active=True,
    )
    banner, sound, reason = mgr.notify(break_payload)
    assert (banner, sound, reason) == (False, False, "busy_mode_active")
    banner, sound, reason = mgr.notify(timer_payload)
    assert (banner, sound, reason) == (True, False, "")
    assert len(sound_backend.calls) == 1


def test_single_instance_guard_prevents_duplicates_and_activates_running_buddy(tmp_path: Path) -> None:
    """Second instance notifies existing listener over QLocalServer and returns False cleanly."""
    _ = QApplication.instance() or QApplication(["desktop-buddy"])
    primary = SingleInstanceGuard(tmp_path)
    secondary = SingleInstanceGuard(tmp_path)
    activations: list[str] = []
    primary.activation_requested.connect(activations.append)

    try:
        assert primary.acquire() is True
        assert primary.is_listening is True

        assert secondary.acquire() is False
        for _ in range(20):
            QApplication.processEvents()
            if activations:
                break
        assert activations == ["SHOW"]
    finally:
        secondary.stop()
        primary.stop()

    # After clean stop, a fresh launch acquires immediately without lingering lock errors.
    restarted = SingleInstanceGuard(tmp_path)
    try:
        assert restarted.acquire() is True
    finally:
        restarted.stop()


def test_settings_and_utility_panel_sync_sound_and_windows_notifications(tmp_path: Path) -> None:
    """Settings Notifications controls sync utility_sound_enabled & windows_notifications_enabled with UtilityPanel."""
    _setup_user(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        system_tray_available_fn=lambda: False,
    )
    try:
        sw = context.settings_window
        up = context.utility_panel
        assert sw is not None and up is not None

        # Headless CI must never call Qt tray-availability statics (they abort).
        assert context.notification_manager is not None
        assert "unavailable" in context.notification_manager.capability_note().lower()

        sw.select_tab("notifications")
        sw.notif_sound_cb.setChecked(True)
        sw.notif_windows_cb.setChecked(False)
        QApplication.processEvents()

        assert context.settings["utility_sound_enabled"] is True
        assert context.settings["windows_notifications_enabled"] is False
        assert up._sound_cb.isChecked() is True
        assert context.notification_manager is not None
        assert context.notification_manager._windows_notifications_enabled is False

        # Toggling UtilityPanel sound checkbox back updates SettingsWindow cleanly too.
        up._sound_cb.setChecked(False)
        QApplication.processEvents()
        assert sw.notif_sound_cb.isChecked() is False
        assert context.settings["utility_sound_enabled"] is False
    finally:
        context.exit_application()
        shutdown_logging()


def test_run_application_hidden_flag_and_explicit_exit_cleans_up_tray(tmp_path: Path, monkeypatch) -> None:
    """run_application honors --hidden when tray is available and cleans up tray & guard on exit."""
    _setup_user(tmp_path, buddy_visible=True)
    fake_trays: list[FakeTrayWidget] = []

    def make_fake_tray(parent=None) -> FakeTrayWidget:
        w = FakeTrayWidget(parent, supports_messages=True)
        fake_trays.append(w)
        return w

    # Preserve ActivationReason enum attributes needed by BuddyTrayController
    fake_cls = type(
        "PatchedTrayCls",
        (),
        {
            "isSystemTrayAvailable": staticmethod(lambda: True),
            "supportsMessages": staticmethod(lambda: True),
            "MessageIcon": QSystemTrayIcon.MessageIcon,
            "ActivationReason": QSystemTrayIcon.ActivationReason,
        },
    )
    monkeypatch.setattr("desktop_buddy.ui.tray_icon.QSystemTrayIcon", fake_cls)

    from desktop_buddy.ui.buddy_window import BuddyWindow
    from desktop_buddy.ui.tray_icon import BuddyTrayController

    orig_init = BuddyTrayController.__init__

    def patched_tray_init(self, *args, **kwargs):
        kwargs.setdefault("tray_factory", make_fake_tray)
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(BuddyTrayController, "__init__", patched_tray_init)

    observed: dict[str, object] = {}

    def fake_exec(self: QApplication) -> int:
        vis_buddies = [w for w in QApplication.topLevelWidgets() if isinstance(w, BuddyWindow) and w.isVisible()]
        observed["visible_buddies"] = len(vis_buddies)
        observed["tray_visible"] = fake_trays[0].visible if fake_trays else False
        return 0

    monkeypatch.setattr(QApplication, "exec", fake_exec)
    exit_code = run_application(
        argv=["desktop-buddy", "--hidden"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        single_instance=True,
        system_tray_available_fn=lambda: True,
    )
    assert exit_code == 0
    assert observed["visible_buddies"] == 0
    assert observed["tray_visible"] is True
    assert fake_trays[0].visible is False

    # Verify IPC server is clean after exit_application / finally cleanup.
    probe = SingleInstanceGuard(tmp_path)
    try:
        assert probe.notify_running_instance() is False
    finally:
        probe.stop()


def test_cli_arg_parsing_reads_sys_argv_when_none_and_sound_cache_writes_cleanly(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """_parse_cli_args inspects sys.argv when argv=None and Win32AsyncSoundBackend caches WAV cleanly."""
    from desktop_buddy.core.application import _parse_cli_args
    from desktop_buddy.windows.notifications import Win32AsyncSoundBackend

    monkeypatch.setattr(
        "sys.argv",
        ["desktop_buddy", "--app-data-dir", str(tmp_path), "--autostart", "--hidden", "--ignored-qt-flag"],
    )
    parsed = _parse_cli_args(None)
    assert parsed.app_data_dir == str(tmp_path)
    assert parsed.autostart is True
    assert parsed.hidden is True

    wav = build_soft_chime_wav()
    backend = Win32AsyncSoundBackend(cache_dir=tmp_path / "cache")
    chime_file = backend._ensure_chime_file(wav)
    assert chime_file.is_file()
    assert chime_file.read_bytes() == wav


def _tray_test_context(tmp_path: Path, trays: list[FakeTrayWidget], *, available=True):
    """Initialize a context whose tray controller records fake tray widgets."""
    _setup_user(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        system_tray_available_fn=lambda: available,
    )
    assert context.tray_controller is not None

    def make_tray(parent: QObject | None) -> FakeTrayWidget:
        widget = FakeTrayWidget(parent, supports_messages=True)
        trays.append(widget)
        return widget

    context.tray_controller._tray_factory = make_tray
    return context


def test_tray_menu_exposes_enabled_visible_exit_action(tmp_path: Path) -> None:
    """The tray context menu always ends with an enabled, visible Exit Desktop Buddy action."""
    trays: list[FakeTrayWidget] = []
    context = _tray_test_context(tmp_path, trays)
    try:
        assert context._start_tray_if_configured() is True
        menu = context.tray_controller.menu
        assert menu is not None

        labels = [action.text() for action in menu.actions() if not action.isSeparator()]
        assert labels[-1] == "Exit Desktop Buddy"

        exit_action = context.tray_controller.exit_action
        assert exit_action is not None
        assert exit_action.isEnabled() is True
        assert exit_action.isVisible() is True
        assert exit_action.objectName() == "trayExitAction"

        # State refreshes (hide/pause, hidden buddy) must never drop or disable Exit.
        context.tray_controller.update_state(buddy_visible=False, activity_paused=True)
        QApplication.processEvents()
        labels = [action.text() for action in menu.actions() if not action.isSeparator()]
        assert labels.count("Exit Desktop Buddy") == 1
        assert exit_action.isEnabled() is True
        assert exit_action.isVisible() is True

        tray = trays[0]
        assert tray.context_menu is menu
    finally:
        context.exit_application()
        shutdown_logging()


def test_tray_exit_action_is_connected_and_emits_exit_request(tmp_path: Path) -> None:
    """Selecting the tray Exit action emits the controller exit signal."""
    trays: list[FakeTrayWidget] = []
    context = _tray_test_context(tmp_path, trays)
    try:
        assert context._start_tray_if_configured() is True
        exit_action = context.tray_controller.exit_action
        assert exit_action is not None

        emitted: list[bool] = []
        context.tray_controller.exit_requested.connect(lambda: emitted.append(True))
        exit_action.trigger()
        QApplication.processEvents()
        assert emitted == [True]
    finally:
        context.exit_application()
        shutdown_logging()


def test_tray_exit_action_performs_orderly_shutdown(tmp_path: Path) -> None:
    """Exit stops timers, services, the tray icon and the single-instance IPC endpoint."""
    trays: list[FakeTrayWidget] = []
    guard = SingleInstanceGuard(tmp_path)
    assert guard.acquire() is True
    context = _tray_test_context(tmp_path, trays)
    context.single_instance_guard = guard
    try:
        assert context._start_tray_if_configured() is True
        context.show_buddy()
        QApplication.processEvents()

        tray = trays[0]
        assert tray.visible is True
        assert context.activity_monitor is not None and context.activity_monitor.is_running is True
        assert context.utility_timer is not None
        context.utility_timer.start(600, label="Focus block")

        exit_action = context.tray_controller.exit_action
        assert exit_action is not None
        exit_action.trigger()
        QApplication.processEvents()

        # Tray icon and menu are removed, not just hidden.
        assert tray.visible is False
        assert tray.deleted is True
        assert context.tray_controller.tray_icon is None
        assert context.tray_controller.menu is None
        assert context.buddy_window.isVisible() is False

        # Background services and timers stop.
        assert context.activity_monitor.is_running is False
        assert context.utility_timer._ui_timer.isActive() is False
        assert context.break_reminder is not None
        assert context.focus_manager is not None and context.focus_manager.is_active is False

        # Single-instance IPC server is released so a later launch can take over.
        probe = SingleInstanceGuard(tmp_path)
        try:
            assert probe.notify_running_instance() is False
        finally:
            probe.stop()

        assert context._exit_completed is True
    finally:
        context.exit_application()
        guard.stop()
        shutdown_logging()


def test_repeated_exit_from_tray_is_safe(tmp_path: Path) -> None:
    """Triggering tray Exit repeatedly is idempotent and never raises."""
    trays: list[FakeTrayWidget] = []
    context = _tray_test_context(tmp_path, trays)
    try:
        assert context._start_tray_if_configured() is True
        exit_action = context.tray_controller.exit_action
        assert exit_action is not None

        exit_action.trigger()
        QApplication.processEvents()
        context.exit_application()
        context.exit_application()
        QApplication.processEvents()

        assert trays[0].visible is False
        assert context._exit_completed is True
        assert context.tray_controller.tray_icon is None
    finally:
        context.exit_application()
        shutdown_logging()


def test_tray_start_retries_until_host_becomes_available(tmp_path: Path) -> None:
    """A tray host that is not ready at launch is retried so the Exit menu still appears."""
    trays: list[FakeTrayWidget] = []
    availability = {"ready": False}
    _setup_user(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        system_tray_available_fn=lambda: availability["ready"],
    )
    assert context.tray_controller is not None

    def make_tray(parent: QObject | None) -> FakeTrayWidget:
        widget = FakeTrayWidget(parent, supports_messages=True)
        trays.append(widget)
        return widget

    context.tray_controller._tray_factory = make_tray
    try:
        assert context._start_tray_if_configured() is False
        assert context._tray_retry_timer is not None
        assert context._tray_retry_timer.isActive() is True

        availability["ready"] = True
        context._tray_retry_timer.stop()
        context._retry_tray_start()
        QApplication.processEvents()

        assert context.tray_controller.is_active is True
        assert context._tray_retry_timer is None
        menu = context.tray_controller.menu
        assert menu is not None
        labels = [action.text() for action in menu.actions() if not action.isSeparator()]
        assert labels[-1] == "Exit Desktop Buddy"
    finally:
        context.exit_application()
        shutdown_logging()


def test_notification_capability_note_avoids_qt_statics_and_reflects_tray_state(monkeypatch) -> None:
    """capability_note inspects active tray provider safely across desktop and offscreen platforms."""
    app = QApplication.instance() or QApplication(["desktop-buddy"])
    tray_state = {"is_active": False, "supports": True}

    class StubTray:
        @property
        def is_active(self) -> bool:
            return tray_state["is_active"]

        def supportsMessages(self) -> bool:
            return tray_state["supports"]

    mgr = DesktopNotificationManager(
        tray_provider=lambda: StubTray(),
        sound_player=SoundEffectPlayer(backend=FakeSoundBackend()),
    )

    monkeypatch.setattr("desktop_buddy.windows.notifications.sys.platform", "linux")
    assert "qt system tray" in mgr.capability_note().lower()

    monkeypatch.setattr("desktop_buddy.windows.notifications.sys.platform", "win32")
    monkeypatch.setattr(app, "platformName", lambda: "offscreen")
    assert "unavailable" in mgr.capability_note().lower()

    monkeypatch.setattr(app, "platformName", lambda: "windows")
    assert "unavailable" in mgr.capability_note().lower()

    tray_state["is_active"] = True
    tray_state["supports"] = False
    assert "balloon/toast messages are unavailable" in mgr.capability_note().lower()

    tray_state["supports"] = True
    assert "native windows system tray notifications" in mgr.capability_note().lower()


def test_run_application_stops_tray_retry_timer_on_exit_without_leaking(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """run_application cleans up _tray_retry_timer so no background retry timer outlives exit."""
    from PySide6.QtCore import QTimer

    _setup_user(tmp_path)
    app = QApplication.instance() or QApplication(["desktop-buddy"])
    before_timers = {id(t) for t in app.findChildren(QTimer) if t.isActive()}

    monkeypatch.setattr(QApplication, "exec", lambda _self: 0)
    exit_code = run_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
        single_instance=False,
        system_tray_available_fn=lambda: False,
    )
    QApplication.processEvents()
    after_timers = [t for t in app.findChildren(QTimer) if t.isActive() and id(t) not in before_timers]
    assert exit_code == 0
    assert after_timers == []


def test_single_instance_guard_destruction_before_process_events_is_safe(tmp_path: Path) -> None:
    """Collecting stopped SingleInstanceGuard wrappers before event draining never triggers UAF."""
    import gc

    from PySide6.QtCore import QCoreApplication, QEvent

    _ = QApplication.instance() or QApplication(["desktop-buddy"])

    def _run_exchange() -> list[str]:
        primary = SingleInstanceGuard(tmp_path / "ipc")
        secondary = SingleInstanceGuard(tmp_path / "ipc")
        activations: list[str] = []
        primary.activation_requested.connect(activations.append)
        try:
            assert primary.acquire() is True
            assert secondary.acquire() is False
            for _ in range(20):
                QApplication.processEvents()
                if activations:
                    break
            return activations
        finally:
            secondary.stop()
            primary.stop()

    assert _run_exchange() == ["SHOW"]
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
