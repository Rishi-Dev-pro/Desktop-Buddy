"""Privacy-preserving OS idle-time inspection without keylogging or content capture."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import sys

logger = logging.getLogger("desktop_buddy.activity.platform")


if sys.platform == "win32":

    class _LASTINPUTINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.wintypes.UINT),
            ("dwTime", ctypes.wintypes.DWORD),
        ]

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    _user32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LASTINPUTINFO)]
    _user32.GetLastInputInfo.restype = ctypes.wintypes.BOOL
    _kernel32.GetTickCount.argtypes = []
    _kernel32.GetTickCount.restype = ctypes.wintypes.DWORD


def get_os_idle_seconds() -> float | None:
    """Return elapsed seconds since last global keyboard/mouse HID activity, or None if unavailable.

    Uses Windows ``user32.GetLastInputInfo`` paired with ``kernel32.GetTickCount``.
    This API returns only a single millisecond tick timestamp of the latest user
    input event and exposes zero key codes, characters, coordinates, or window info.
    """
    if sys.platform != "win32":
        return None

    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not _user32.GetLastInputInfo(ctypes.byref(lii)):
            return None
        current_ticks = int(_kernel32.GetTickCount()) & 0xFFFFFFFF
        last_input_ticks = int(lii.dwTime) & 0xFFFFFFFF
        elapsed_ms = (current_ticks - last_input_ticks) & 0xFFFFFFFF
        return elapsed_ms / 1000.0
    except (OSError, ctypes.ArgumentError, ValueError, TypeError) as exc:
        logger.debug("OS idle query failed (%s).", type(exc).__name__)
        return None
