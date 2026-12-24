"""OS-backed Windows Credential Manager storage and safe masking for optional Groq API keys.

Never logs raw secrets, never stores credentials in settings.json or backups,
and falls back cleanly to the ``GROQ_API_KEY`` environment variable when unset.
"""

from __future__ import annotations

import ctypes
import logging
import os
import re
import sys
from collections.abc import Mapping
from ctypes import wintypes
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger("desktop_buddy.windows.credentials")

GROQ_CREDENTIAL_TARGET: str = "DesktopBuddy/GroqApiKey"
GROQ_ENV_VAR_NAME: str = "GROQ_API_KEY"

_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2
_ERROR_NOT_FOUND = 1168
_TOKEN_ASCII_RE = re.compile(r"^[A-Za-z0-9_.\-]{16,256}$")


@dataclass(frozen=True)
class CredentialResult:
    """Structured outcome returned by credential save/delete operations (never exposes raw keys)."""

    success: bool
    source: str
    masked_preview: str
    error_message: str = ""


class CredentialBackend(Protocol):
    """Abstract storage backend allowing safe isolated tests without touching real OS vault."""

    @property
    def supported(self) -> bool: ...

    def read_secret(self, target_name: str) -> str | None: ...

    def write_secret(self, target_name: str, secret: str) -> bool: ...

    def delete_secret(self, target_name: str) -> bool: ...


class _CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class Win32CredentialBackend:
    """Thin ctypes wrapper over Win32 advapi32 CredReadW / CredWriteW / CredDeleteW."""

    def __init__(self) -> None:
        self._advapi32 = None
        if sys.platform == "win32":
            try:
                dll = ctypes.WinDLL("advapi32", use_last_error=True)
                dll.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENTIALW))]
                dll.CredReadW.restype = wintypes.BOOL
                dll.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), wintypes.DWORD]
                dll.CredWriteW.restype = wintypes.BOOL
                dll.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
                dll.CredDeleteW.restype = wintypes.BOOL
                dll.CredFree.argtypes = [ctypes.c_void_p]
                dll.CredFree.restype = None
                self._advapi32 = dll
            except OSError:
                self._advapi32 = None

    @property
    def supported(self) -> bool:
        return self._advapi32 is not None

    def read_secret(self, target_name: str) -> str | None:
        if self._advapi32 is None:
            return None
        ptr = ctypes.POINTER(_CREDENTIALW)()
        ok = self._advapi32.CredReadW(target_name, _CRED_TYPE_GENERIC, 0, ctypes.byref(ptr))
        if not ok:
            return None
        try:
            cred = ptr.contents
            if not cred.CredentialBlob or cred.CredentialBlobSize <= 0:
                return None
            raw = bytes(cred.CredentialBlob[: cred.CredentialBlobSize])
            decoded = raw.decode("utf-16-le", errors="strict").strip("\x00").strip()
            return decoded or None
        except UnicodeDecodeError:
            return None
        finally:
            self._advapi32.CredFree(ptr)

    def write_secret(self, target_name: str, secret: str) -> bool:
        if self._advapi32 is None:
            return False
        blob_bytes = secret.encode("utf-16-le")
        buf = (ctypes.c_ubyte * len(blob_bytes)).from_buffer_copy(blob_bytes)
        cred = _CREDENTIALW()
        cred.Flags = 0
        cred.Type = _CRED_TYPE_GENERIC
        cred.TargetName = target_name
        cred.Comment = "Desktop Buddy optional Groq API key"
        cred.CredentialBlobSize = len(blob_bytes)
        cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
        cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = "DesktopBuddy"
        return bool(self._advapi32.CredWriteW(ctypes.byref(cred), 0))

    def delete_secret(self, target_name: str) -> bool:
        if self._advapi32 is None:
            return False
        ok = self._advapi32.CredDeleteW(target_name, _CRED_TYPE_GENERIC, 0)
        if not ok:
            err = ctypes.get_last_error()
            return err == _ERROR_NOT_FOUND
        return True


def mask_credential(secret: str | None) -> str:
    """Return a non-recoverable masked credential preview for safe UI/diagnostic display."""
    cleaned = str(secret or "").strip()
    if not cleaned:
        return "Not configured"
    if len(cleaned) <= 8:
        return "Configured (hidden)"
    prefix = cleaned[:4]
    suffix = cleaned[-4:]
    return f"{prefix}{'*' * 8}{suffix}"


def validate_groq_api_key_format(api_key: str | None) -> tuple[bool, str]:
    """Validate format locally before storing (never inspects contents in logs)."""
    cleaned = str(api_key or "").strip()
    if not cleaned:
        return False, "API key cannot be empty."
    if any(ch.isspace() for ch in cleaned):
        return False, "API key must not contain spaces or line breaks."
    if not _TOKEN_ASCII_RE.match(cleaned):
        return False, "API key must be 16–256 valid token characters (letters, numbers, '_', '.', '-')."
    return True, ""


class GroqCredentialStore:
    """Manages optional Groq API credentials safely with OS vault priority + env fallback."""

    def __init__(
        self,
        *,
        backend: CredentialBackend | None = None,
        env: Mapping[str, str] | None = None,
        target_name: str = GROQ_CREDENTIAL_TARGET,
    ) -> None:
        self._backend: CredentialBackend = backend or Win32CredentialBackend()
        self._env = env if env is not None else os.environ
        self._target_name = target_name

    @property
    def backend_supported(self) -> bool:
        return bool(self._backend.supported)

    def get_api_key(self) -> tuple[str | None, str]:
        """Return ``(secret, source)`` checking OS Credential Manager first, then env var."""
        if self._backend.supported:
            saved = self._backend.read_secret(self._target_name)
            if saved:
                return saved, "windows_credential_manager"
        env_val = str(self._env.get(GROQ_ENV_VAR_NAME, "") or "").strip()
        if env_val:
            return env_val, "environment_variable"
        return None, "none"

    def status_summary(self) -> tuple[bool, str, str]:
        """Return ``(configured, source, masked_preview)`` safe for UI display and diagnostics."""
        secret, source = self.get_api_key()
        return bool(secret), source, mask_credential(secret)

    def save_api_key(self, api_key: str) -> CredentialResult:
        """Validate format and write the credential into OS Credential Manager cleanly."""
        ok, err = validate_groq_api_key_format(api_key)
        if not ok:
            return CredentialResult(success=False, source="none", masked_preview="Not configured", error_message=err)
        cleaned = str(api_key).strip()
        if not self._backend.supported:
            return CredentialResult(
                success=False,
                source="none",
                masked_preview="Not configured",
                error_message="Windows Credential Manager is unavailable on this platform; use GROQ_API_KEY env fallback.",
            )
        if not self._backend.write_secret(self._target_name, cleaned):
            logger.warning("Failed to save Groq API key to Windows Credential Manager.")
            return CredentialResult(
                success=False,
                source="none",
                masked_preview="Not configured",
                error_message="Could not write credential to Windows Credential Manager.",
            )
        masked = mask_credential(cleaned)
        logger.info("Saved Groq API key in Windows Credential Manager (%s).", masked)
        return CredentialResult(success=True, source="windows_credential_manager", masked_preview=masked)

    def delete_api_key(self) -> CredentialResult:
        """Remove any saved credential from Windows Credential Manager cleanly."""
        if not self._backend.supported:
            _, src, masked = self.status_summary()
            return CredentialResult(success=True, source=src, masked_preview=masked)
        deleted = self._backend.delete_secret(self._target_name)
        if not deleted:
            return CredentialResult(
                success=False,
                source="none",
                masked_preview="Not configured",
                error_message="Could not remove saved credential from Windows Credential Manager.",
            )
        _configured, src, masked = self.status_summary()
        logger.info("Removed saved Groq API key from Windows Credential Manager.")
        return CredentialResult(success=True, source=src, masked_preview=masked)
