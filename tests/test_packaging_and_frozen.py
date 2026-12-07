"""Unit & invariant tests for Phase 11 frozen-mode compatibility and packaging config."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtGui import QIcon, QPixmap

from desktop_buddy.characters.registry import (
    BUILTIN_ORDER,
    CharacterRegistry,
    get_characters_dir,
)
from desktop_buddy.core.constants import APP_NAME, APP_VERSION, get_platform_info
from desktop_buddy.logging.logger import (
    configure_logging,
    log_startup,
    shutdown_logging,
)
from desktop_buddy.utils.paths import (
    get_app_data_dir,
    get_app_icon_path,
    get_bundle_root,
    get_resource_path,
    is_frozen,
)
from desktop_buddy.windows.startup import (
    WindowsStartupManager,
    is_ephemeral_runtime_path,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class _MemRegistryBackend:
    def __init__(self, initial: dict[str, str] | None = None) -> None:
        self.values: dict[str, str] = dict(initial or {})

    @property
    def is_supported(self) -> bool:
        return True

    def read_run_values(self) -> dict[str, str]:
        return dict(self.values)

    def write_run_value(self, name: str, command: str) -> None:
        self.values[name] = command

    def delete_run_value(self, name: str) -> bool:
        return self.values.pop(name, None) is not None


def test_frozen_resource_paths_and_builtin_characters_resolve_from_meipass(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """When frozen (onedir _internal or onefile _MEI*), resources resolve from sys._MEIPASS while AppData stays per-user."""
    meipass_root = tmp_path / "Temp" / "_MEI54321"
    # Mirror built-in characters & icons into the simulated extraction root via directory junctions/copies.
    import shutil

    shutil.copytree(REPO_ROOT / "assets" / "characters", meipass_root / "assets" / "characters")
    shutil.copytree(REPO_ROOT / "assets" / "icons", meipass_root / "assets" / "icons")

    fake_install_dir = tmp_path / "LocalPrograms" / "Desktop Buddy"
    fake_install_dir.mkdir(parents=True)
    fake_exe = fake_install_dir / "Desktop Buddy.exe"
    fake_exe.write_bytes(b"MZ")

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(meipass_root), raising=False)
    monkeypatch.setattr("sys.executable", str(fake_exe))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "FakeLocalAppData"))

    assert is_frozen() is True
    assert get_bundle_root() == meipass_root.resolve()
    assert get_characters_dir() == (meipass_root / "assets" / "characters").resolve()
    assert get_resource_path("assets", "icons", "desktop_buddy.ico").is_file()
    assert get_app_icon_path() is not None

    # Registry loads all 5 built-in companions (including cutie_gadhi) from frozen _MEIPASS.
    registry = CharacterRegistry()
    manifests = registry.discover_manifests()
    for cid in BUILTIN_ORDER:
        assert cid in manifests
        assert manifests[cid].is_builtin is True

    # User data remains strictly per-user inside LOCALAPPDATA\DesktopBuddy (never install dir or _MEIPASS).
    resolved_user_data = get_app_data_dir()
    assert resolved_user_data == tmp_path / "FakeLocalAppData" / "DesktopBuddy"
    assert not resolved_user_data.is_relative_to(meipass_root)
    assert not resolved_user_data.is_relative_to(fake_install_dir)

    # HKCU startup in frozen mode points to permanent installed EXE, refuses _MEI temp dir, preserves unrelated keys.
    perm_install_exe = Path(r"C:\Users\SampleUser\AppData\Local\Programs\Desktop Buddy\Desktop Buddy.exe")
    assert is_ephemeral_runtime_path(meipass_root) is True
    assert is_ephemeral_runtime_path(perm_install_exe) is False

    # Refuses registering an EXE located inside temporary extraction root _MEI*
    bad_mgr = WindowsStartupManager(
        backend=_MemRegistryBackend(),
        executable=meipass_root / "Desktop Buddy.exe",
        frozen=True,
        app_data_dir=Path(r"C:\Users\SampleUser\AppData\Local\DesktopBuddy"),
        allow_ephemeral_paths=False,
        allow_nonexistent_executable=True,
    )
    assert bad_mgr.apply_enabled(True).success is False

    backend = _MemRegistryBackend(initial={"OtherTool": r'"C:\Tools\other.exe"'})
    startup_mgr = WindowsStartupManager(
        backend=backend,
        executable=perm_install_exe,
        frozen=True,
        app_data_dir=Path(r"C:\Users\SampleUser\AppData\Local\DesktopBuddy"),
        allow_ephemeral_paths=False,
        allow_nonexistent_executable=True,
    )
    res_on = startup_mgr.apply_enabled(True)
    assert res_on.success is True
    assert backend.values["Desktop Buddy"] == f'"{perm_install_exe}" --autostart'
    assert "_mei" not in backend.values["Desktop Buddy"].lower()
    assert backend.values["OtherTool"] == r'"C:\Tools\other.exe"'

    res_off = startup_mgr.apply_enabled(False)
    assert res_off.success is True
    assert "Desktop Buddy" not in backend.values
    assert backend.values["OtherTool"] == r'"C:\Tools\other.exe"'


def test_frozen_windowed_logging_tolerates_none_stderr_and_logs_frozen_runtime(
    tmp_path: Path,
    monkeypatch,
    caplog,
) -> None:
    """GUI frozen mode (sys.stderr=None) never crashes logger configuration and records runtime=frozen."""
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.stderr", None)
    assert get_platform_info()["frozen"] is True

    with caplog.at_level(logging.INFO, logger="desktop_buddy"):
        logger = configure_logging(app_data_dir=tmp_path, enable_console=True)
        log_startup(logger)
        shutdown_logging()

    log_text = (tmp_path / "logs" / "desktop_buddy.log").read_text(encoding="utf-8")
    assert f"Starting {APP_NAME} v{APP_VERSION}" in log_text
    assert "runtime=frozen" in log_text


def test_packaging_artifacts_icons_and_inno_setup_data_preservation_invariants() -> None:
    """Packaging spec, icon, version metadata, build verifier, and Inno script enforce safety invariants."""
    ico_path = REPO_ROOT / "assets" / "icons" / "desktop_buddy.ico"
    png_path = REPO_ROOT / "assets" / "icons" / "desktop_buddy.png"
    assert ico_path.is_file() and ico_path.stat().st_size > 1000
    assert png_path.is_file() and png_path.stat().st_size > 1000
    assert not QPixmap(str(png_path)).isNull()
    assert not QIcon(str(ico_path)).isNull()

    spec_text = (REPO_ROOT / "packaging" / "desktop_buddy.spec").read_text(encoding="utf-8")
    assert "console=False" in spec_text
    assert "desktop_buddy.ico" in spec_text
    assert "version_info.txt" in spec_text
    assert "PySide6.QtWebEngineCore" in spec_text  # heavy unused Qt module excluded cleanly

    ver_text = (REPO_ROOT / "packaging" / "version_info.txt").read_text(encoding="utf-8")
    assert "0.1.3.0" in ver_text
    assert "Desktop Buddy.exe" in ver_text

    iss_text = (REPO_ROOT / "packaging" / "desktop_buddy.iss").read_text(encoding="utf-8")
    assert "PrivilegesRequired=lowest" in iss_text
    assert r"DefaultDirName={localappdata}\Programs\{#MyAppName}" in iss_text
    assert 'AppUserModelID: "{#MyAppUserModelID}"' in iss_text
    # Optional startup registration is best-effort: a host denying HKCU Run writes must not abort install.
    assert "noerror" in iss_text
    assert "Windows permissions" in iss_text
    # Critical data safety rule: installer must never auto-delete %LOCALAPPDATA%\DesktopBuddy!
    assert "[UninstallDelete]" not in iss_text

    # Build verification helper rejects dev/user leakage and validates all 5 companions.
    import importlib.util

    build_mod_spec = importlib.util.spec_from_file_location(
        "build_windows", REPO_ROOT / "scripts" / "build_windows.py"
    )
    assert build_mod_spec is not None and build_mod_spec.loader is not None
    build_mod = importlib.util.module_from_spec(build_mod_spec)
    build_mod_spec.loader.exec_module(build_mod)

    missing_errors = build_mod.verify_onedir_contents(REPO_ROOT / "nonexistent_dist_dir")
    assert any("Missing executable" in e for e in missing_errors)
