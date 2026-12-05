"""Per-user Windows Registry startup integration via HKCU Run (no admin required)."""

from __future__ import annotations

import logging
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from desktop_buddy.core.constants import APP_IDENTIFIER, APP_NAME

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]

logger = logging.getLogger("desktop_buddy.windows.startup")

RUN_KEY_PATH: str = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME: str = APP_NAME
LEGACY_RUN_VALUE_NAMES: tuple[str, ...] = ("DesktopBuddy", APP_IDENTIFIER)


class RegistryBackend(Protocol):
    """Minimal registry operations needed for testable per-user startup management."""

    @property
    def is_supported(self) -> bool:
        """Return whether this backend can inspect and modify HKCU Run values."""

    def read_run_values(self) -> dict[str, str]:
        """Return existing string values under HKCU Run."""

    def write_run_value(self, name: str, command: str) -> None:
        """Create or update a REG_SZ startup value under HKCU Run."""

    def delete_run_value(self, name: str) -> bool:
        """Delete a named startup value under HKCU Run; return True if deleted."""


class Win32HkcuRunBackend:
    """Real Windows current-user Registry Run backend (zero elevation required)."""

    @property
    def is_supported(self) -> bool:
        return sys.platform == "win32" and winreg is not None

    def read_run_values(self) -> dict[str, str]:
        if not self.is_supported:
            return {}
        result: dict[str, str] = {}
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
                index = 0
                while True:
                    try:
                        name, value, reg_type = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    index += 1
                    if isinstance(name, str) and isinstance(value, str) and reg_type in (
                        winreg.REG_SZ,
                        winreg.REG_EXPAND_SZ,
                    ):
                        result[name] = value
        except FileNotFoundError:
            return {}
        return result

    def write_run_value(self, name: str, command: str) -> None:
        if not self.is_supported:
            raise OSError("Windows Registry Run backend is only supported on Windows.")
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY_PATH,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_READ,
        ) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)

    def delete_run_value(self, name: str) -> bool:
        if not self.is_supported:
            raise OSError("Windows Registry Run backend is only supported on Windows.")
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                RUN_KEY_PATH,
                0,
                winreg.KEY_SET_VALUE | winreg.KEY_READ,
            ) as key:
                try:
                    winreg.DeleteValue(key, name)
                    return True
                except FileNotFoundError:
                    return False
        except FileNotFoundError:
            return False


class UnsupportedRegistryBackend:
    """Fallback backend when OS startup is unavailable or disabled in ephemeral environments."""

    @property
    def is_supported(self) -> bool:
        return False

    def read_run_values(self) -> dict[str, str]:
        return {}

    def write_run_value(self, name: str, command: str) -> None:
        raise OSError("Windows startup registration is unavailable in this environment.")

    def delete_run_value(self, name: str) -> bool:
        return False


def _quote_win_arg(value: str) -> str:
    return subprocess.list2cmdline([str(value)])


def is_ephemeral_runtime_path(path: Path | str | None) -> bool:
    """Return True when ``path`` lives under an OS temp folder or pytest sandbox."""
    if path is None:
        return False
    try:
        resolved = Path(path).resolve()
    except OSError:
        resolved = Path(path)

    norm_str = str(resolved).replace("/", "\\").lower()
    if "pytest-of-" in norm_str or "\\pytest-" in norm_str or re.search(r"\\_mei\d+", norm_str):
        return True

    temp_candidates: list[Path] = []
    for raw in (tempfile.gettempdir(), os.environ.get("TEMP"), os.environ.get("TMP")):
        if raw:
            try:
                temp_candidates.append(Path(raw).resolve())
            except OSError:
                temp_candidates.append(Path(raw))

    for temp_dir in temp_candidates:
        try:
            resolved.relative_to(temp_dir)
            return True
        except ValueError:
            continue
    return False


def _resolve_pythonw_sibling(executable_path: Path) -> Path:
    """Prefer ``pythonw.exe`` on Windows for non-frozen script launches so no console flashes."""
    if executable_path.name.lower() == "python.exe":
        candidate = executable_path.with_name("pythonw.exe")
        if candidate.is_file():
            return candidate
    return executable_path


def build_startup_command(
    *,
    executable: Path | str | None = None,
    frozen: bool | None = None,
    package_root: Path | str | None = None,
    allow_nonexistent_executable: bool = False,
) -> str:
    """Construct the canonical HKCU Run command string for Desktop Buddy."""
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    raw_exe = executable if executable is not None else sys.executable
    if not str(raw_exe).strip():
        raise ValueError("Cannot determine executable path for Windows startup command.")

    exe_path = Path(raw_exe)
    try:
        exe_path = exe_path.resolve()
    except OSError:
        pass

    if not allow_nonexistent_executable and not exe_path.is_file():
        raise FileNotFoundError(f"Startup executable does not exist: {exe_path}")

    if is_frozen:
        return f"{_quote_win_arg(str(exe_path))} --autostart"

    launch_exe = _resolve_pythonw_sibling(exe_path)
    if package_root is not None:
        pkg_path = Path(package_root)
        try:
            pkg_path = pkg_path.resolve()
        except OSError:
            pass
        if is_ephemeral_runtime_path(pkg_path) and not allow_nonexistent_executable:
            raise ValueError(f"Refusing to register ephemeral package directory: {pkg_path}")

    return f"{_quote_win_arg(str(launch_exe))} -m desktop_buddy --autostart"


def _extract_executable_from_command(command: str) -> str:
    cleaned = command.strip()
    if not cleaned:
        return ""
    if cleaned.startswith('"'):
        end_idx = cleaned.find('"', 1)
        if end_idx > 1:
            return cleaned[1:end_idx]
    parts = shlex.split(cleaned, posix=False)
    return parts[0].strip('"') if parts else ""


def _normalize_command_for_compare(command: str) -> str:
    return " ".join(command.strip().split()).lower()


def _looks_like_desktop_buddy_entry(name: str, command: str) -> bool:
    low_name = name.strip().lower()
    low_cmd = command.strip().lower()
    if low_name == RUN_VALUE_NAME.lower() or low_name in {n.lower() for n in LEGACY_RUN_VALUE_NAMES}:
        return True
    return "desktop_buddy" in low_cmd or "desktop buddy.exe" in low_cmd or "desktop-buddy" in low_cmd


@dataclass(frozen=True)
class StartupStatus:
    """Truthful reflection of Windows per-user HKCU Run startup registration state."""

    supported: bool
    available: bool
    enabled: bool
    preference_enabled: bool
    value_name: str
    configured_command: str | None
    expected_command: str | None
    path_matches: bool
    duplicate_entries: tuple[str, ...]
    error_message: str = ""

    @property
    def has_mismatch(self) -> bool:
        return bool(self.enabled and self.expected_command and not self.path_matches)

    def summary_text(self) -> str:
        """Return clear user-facing summary text for Settings UI."""
        if self.error_message:
            return f"Startup error: {self.error_message}"
        if not self.supported or not self.available:
            return "Unavailable in this environment (saved preference only)."
        if self.enabled:
            if self.has_mismatch:
                return (
                    "Enabled in Windows, but the registered path differs from this installation. "
                    "Toggle or save again to refresh it."
                )
            if self.duplicate_entries:
                return "Enabled at Windows sign-in (stale alias entries cleaned up on next save)."
            return "Enabled: Desktop Buddy is registered in your current-user Windows Startup list."
        if self.preference_enabled:
            return "Preference is on, but Windows Startup currently has no active entry for Desktop Buddy."
        return "Disabled: Desktop Buddy will not launch automatically when you sign in."


@dataclass(frozen=True)
class StartupOperationResult:
    """Result returned when attempting to enable, disable, or repair HKCU Run startup."""

    success: bool
    enabled: bool
    status: StartupStatus
    error_message: str = ""
    cleaned_duplicates: tuple[str, ...] = ()


class WindowsStartupManager:
    """Manage Desktop Buddy's HKCU Run startup entry safely and transparently."""

    def __init__(
        self,
        *,
        backend: RegistryBackend | None = None,
        executable: Path | str | None = None,
        frozen: bool | None = None,
        package_root: Path | str | None = None,
        app_data_dir: Path | str | None = None,
        allow_ephemeral_paths: bool = False,
        allow_nonexistent_executable: bool = False,
        app_logger: logging.Logger | None = None,
    ) -> None:
        self._logger = app_logger or logger
        self._executable = executable
        self._frozen = frozen
        self._package_root = package_root
        self._app_data_dir = Path(app_data_dir) if app_data_dir is not None else None
        self._allow_ephemeral_paths = bool(allow_ephemeral_paths)
        self._allow_nonexistent_executable = bool(allow_nonexistent_executable)

        if backend is not None:
            self._backend: RegistryBackend = backend
        elif "PYTEST_CURRENT_TEST" in os.environ and not self._allow_ephemeral_paths:
            # Never touch host HKCU Run entries automatically during pytest unless tests inject a mock backend.
            self._backend = UnsupportedRegistryBackend()
        else:
            self._backend = Win32HkcuRunBackend()

    def build_expected_command(self) -> str:
        """Build the current installation's canonical HKCU Run command string."""
        cmd = build_startup_command(
            executable=self._executable,
            frozen=self._frozen,
            package_root=self._package_root,
            allow_nonexistent_executable=self._allow_nonexistent_executable,
        )
        exe_used = _extract_executable_from_command(cmd)
        if not self._allow_ephemeral_paths and (
            is_ephemeral_runtime_path(exe_used) or is_ephemeral_runtime_path(self._app_data_dir)
        ):
            raise ValueError("Refusing to register an ephemeral temp/pytest location for Windows startup.")
        return cmd

    def inspect_status(self, *, preference_enabled: bool = False) -> StartupStatus:
        """Inspect actual HKCU Run state without modifying registry keys."""
        if not self._backend.is_supported:
            return StartupStatus(
                supported=False,
                available=False,
                enabled=False,
                preference_enabled=bool(preference_enabled),
                value_name=RUN_VALUE_NAME,
                configured_command=None,
                expected_command=None,
                path_matches=False,
                duplicate_entries=(),
            )

        expected_error = ""
        expected_cmd: str | None = None
        try:
            expected_cmd = self.build_expected_command()
        except (OSError, ValueError) as exc:
            expected_error = str(exc)

        try:
            values = self._backend.read_run_values()
        except OSError as exc:
            return StartupStatus(
                supported=True,
                available=False,
                enabled=False,
                preference_enabled=bool(preference_enabled),
                value_name=RUN_VALUE_NAME,
                configured_command=None,
                expected_command=expected_cmd,
                path_matches=False,
                duplicate_entries=(),
                error_message=f"Could not read Windows startup registry ({type(exc).__name__}: {exc}).",
            )

        canonical_cmd = values.get(RUN_VALUE_NAME)
        duplicates = tuple(
            sorted(
                name
                for name, cmd in values.items()
                if name != RUN_VALUE_NAME and _looks_like_desktop_buddy_entry(name, cmd)
            )
        )
        path_matches = bool(
            canonical_cmd is not None
            and expected_cmd is not None
            and _normalize_command_for_compare(canonical_cmd)
            == _normalize_command_for_compare(expected_cmd)
        )
        return StartupStatus(
            supported=True,
            available=expected_cmd is not None,
            enabled=canonical_cmd is not None,
            preference_enabled=bool(preference_enabled),
            value_name=RUN_VALUE_NAME,
            configured_command=canonical_cmd,
            expected_command=expected_cmd,
            path_matches=path_matches,
            duplicate_entries=duplicates,
            error_message=expected_error,
        )

    def _cleanup_duplicate_entries(self, existing_values: Mapping[str, str]) -> list[str]:
        cleaned: list[str] = []
        for name, cmd in existing_values.items():
            if name != RUN_VALUE_NAME and _looks_like_desktop_buddy_entry(name, cmd):
                try:
                    if self._backend.delete_run_value(name):
                        cleaned.append(name)
                except OSError as exc:
                    self._logger.warning("Failed deleting duplicate startup value %s (%s).", name, type(exc).__name__)
        return cleaned

    def apply_enabled(self, enabled: bool) -> StartupOperationResult:
        """Enable or disable Desktop Buddy under HKCU Run with strict truth verification."""
        desired = bool(enabled)
        current_before = self.inspect_status(preference_enabled=desired)
        if not self._backend.is_supported:
            return StartupOperationResult(
                success=False,
                enabled=False,
                status=current_before,
                error_message="Windows Registry startup is unavailable in this environment.",
            )

        try:
            existing_values = self._backend.read_run_values()
        except OSError as exc:
            status = self.inspect_status(preference_enabled=desired)
            msg = f"Cannot access HKCU Startup key ({type(exc).__name__}: {exc})."
            return StartupOperationResult(success=False, enabled=status.enabled, status=status, error_message=msg)

        cleaned = self._cleanup_duplicate_entries(existing_values)

        if desired:
            try:
                expected_cmd = self.build_expected_command()
            except (OSError, ValueError) as exc:
                status = self.inspect_status(preference_enabled=desired)
                return StartupOperationResult(
                    success=False,
                    enabled=status.enabled,
                    status=status,
                    error_message=str(exc),
                    cleaned_duplicates=tuple(cleaned),
                )

            try:
                self._backend.write_run_value(RUN_VALUE_NAME, expected_cmd)
            except OSError as exc:
                status = self.inspect_status(preference_enabled=desired)
                msg = f"Could not enable Windows startup ({type(exc).__name__}: {exc})."
                self._logger.warning(msg)
                return StartupOperationResult(
                    success=False,
                    enabled=status.enabled,
                    status=status,
                    error_message=msg,
                    cleaned_duplicates=tuple(cleaned),
                )

            verified = self.inspect_status(preference_enabled=True)
            if not verified.enabled or not verified.path_matches:
                return StartupOperationResult(
                    success=False,
                    enabled=verified.enabled,
                    status=verified,
                    error_message="Startup registration could not be verified after writing.",
                    cleaned_duplicates=tuple(cleaned),
                )
            self._logger.info("Windows HKCU Run startup enabled (%s).", RUN_VALUE_NAME)
            return StartupOperationResult(
                success=True,
                enabled=True,
                status=verified,
                cleaned_duplicates=tuple(cleaned),
            )

        try:
            self._backend.delete_run_value(RUN_VALUE_NAME)
        except OSError as exc:
            status = self.inspect_status(preference_enabled=False)
            msg = f"Could not disable Windows startup ({type(exc).__name__}: {exc})."
            self._logger.warning(msg)
            return StartupOperationResult(
                success=False,
                enabled=status.enabled,
                status=status,
                error_message=msg,
                cleaned_duplicates=tuple(cleaned),
            )

        verified = self.inspect_status(preference_enabled=False)
        self._logger.info("Windows HKCU Run startup disabled (%s).", RUN_VALUE_NAME)
        return StartupOperationResult(
            success=not verified.enabled,
            enabled=verified.enabled,
            status=verified,
            error_message="" if not verified.enabled else "Startup entry remained present after removal.",
            cleaned_duplicates=tuple(cleaned),
        )

    def synchronize_on_launch(self, preference_enabled: bool) -> StartupOperationResult | None:
        """Repair stale/missing startup command cleanly when preference is True at app launch."""
        if not self._backend.is_supported:
            return None
        status = self.inspect_status(preference_enabled=bool(preference_enabled))
        if bool(preference_enabled):
            if not status.enabled or not status.path_matches or status.duplicate_entries:
                return self.apply_enabled(True)
            return StartupOperationResult(success=True, enabled=True, status=status)
        return StartupOperationResult(success=True, enabled=status.enabled, status=status)
