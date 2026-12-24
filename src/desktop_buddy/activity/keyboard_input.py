"""Windows Raw Input keyboard-only timestamp detector (zero keystroke inspection)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import sys
import time
from collections.abc import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QWidget

logger = logging.getLogger("desktop_buddy.activity.input")

_WM_INPUT = 0x00FF
_RID_HEADER = 0x10000005
_RIM_TYPEKEYBOARD = 1
_HID_USAGE_PAGE_GENERIC = 0x01
_HID_USAGE_GENERIC_KEYBOARD = 0x06
_RIDEV_INPUTSINK = 0x00000100
_RIDEV_REMOVE = 0x00000001
_RAW_ERROR = 0xFFFFFFFF


if sys.platform == "win32":

    class _RAWINPUTDEVICE(ctypes.Structure):
        _fields_ = [
            ("usUsagePage", ctypes.wintypes.USHORT),
            ("usUsage", ctypes.wintypes.USHORT),
            ("dwFlags", ctypes.wintypes.DWORD),
            ("hwndTarget", ctypes.wintypes.HWND),
        ]

    class _RAWINPUTHEADER(ctypes.Structure):
        _fields_ = [
            ("dwType", ctypes.wintypes.DWORD),
            ("dwSize", ctypes.wintypes.DWORD),
            ("hDevice", ctypes.wintypes.HANDLE),
            ("wParam", ctypes.wintypes.WPARAM),
        ]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.RegisterRawInputDevices.argtypes = [
        ctypes.POINTER(_RAWINPUTDEVICE),
        ctypes.wintypes.UINT,
        ctypes.wintypes.UINT,
    ]
    _user32.RegisterRawInputDevices.restype = ctypes.wintypes.BOOL
    _user32.GetRawInputData.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.wintypes.UINT,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.wintypes.UINT),
        ctypes.wintypes.UINT,
    ]
    _user32.GetRawInputData.restype = ctypes.wintypes.UINT


class _RawInputNativeFilter(QAbstractNativeEventFilter):
    """Lightweight Qt native event filter decoding ONLY Win32 RAWINPUTHEADER dwType."""

    def __init__(
        self,
        on_signal: Callable[[float], None],
        *,
        monotonic_fn: Callable[[], float],
    ) -> None:
        super().__init__()
        self._on_signal = on_signal
        self._monotonic = monotonic_fn
        self._active: bool = False

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    def nativeEventFilter(self, event_type, message) -> tuple[bool, int]:
        if not self._active or sys.platform != "win32" or message is None:
            return False, 0

        try:
            etype = bytes(event_type) if not isinstance(event_type, (bytes, bytearray)) else event_type
        except (TypeError, ValueError):
            return False, 0
        if not etype.startswith(b"windows_"):
            return False, 0

        try:
            msg = ctypes.wintypes.MSG.from_address(int(message))
        except (TypeError, ValueError, OverflowError, OSError):
            return False, 0
        if msg.message != _WM_INPUT:
            return False, 0

        header = _RAWINPUTHEADER()
        hdr_size = ctypes.sizeof(_RAWINPUTHEADER)
        cb_size = ctypes.wintypes.UINT(hdr_size)
        # RID_HEADER retrieves strictly header metadata (dwType) without ever reading key codes/scancodes.
        res = _user32.GetRawInputData(
            ctypes.wintypes.HANDLE(msg.lParam),
            _RID_HEADER,
            ctypes.byref(header),
            ctypes.byref(cb_size),
            hdr_size,
        )
        if res == _RAW_ERROR or res < hdr_size:
            return False, 0

        if header.dwType == _RIM_TYPEKEYBOARD:
            self._on_signal(self._monotonic())
        return False, 0


class RawInputKeyboardDetector(QObject):
    """Emits monotonic timestamps for Win32 RIM_TYPEKEYBOARD events without reading input content.

    Mouse clicks and mouse movement produce ``RIM_TYPEMOUSE`` and are strictly ignored.
    On non-Windows hosts or headless ``offscreen`` platforms, degrades cleanly to inactive
    status without silently treating mouse movement as keyboard input.
    """

    activity_observed = Signal(float)  # monotonic timestamp only

    def __init__(
        self,
        *,
        monotonic_fn: Callable[[], float] | None = None,
        enable_native: bool | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._monotonic = monotonic_fn or time.monotonic
        if enable_native is None:
            app = QCoreApplication.instance()
            plat = (
                QApplication.platformName().lower()
                if isinstance(app, QApplication)
                else ""
            )
            self._native_allowed = sys.platform == "win32" and plat not in {"offscreen", "minimal"}
        else:
            self._native_allowed = bool(enable_native) and sys.platform == "win32"

        self._listening: bool = False
        self._native_active: bool = False
        self._host_widget: QWidget | None = None
        self._native_filter: _RawInputNativeFilter | None = None
        self._status_reason: str = "uninitialized"

    @property
    def is_listening(self) -> bool:
        """Return True while listener is started."""
        return self._listening

    @property
    def raw_input_active(self) -> bool:
        """Return True if Win32 RegisterRawInputDevices is actively receiving WM_INPUT."""
        return self._native_active

    @property
    def status_reason(self) -> str:
        """Diagnostic status string without exposing sensitive OS state."""
        return self._status_reason

    def start(self) -> bool:
        """Start listening cleanly; returns True if Win32 Raw Input hook is live."""
        if self._listening and self._native_active:
            return True
        self._listening = True
        if not self._native_allowed:
            self._native_active = False
            self._status_reason = "unsupported_or_offscreen"
            return False

        app = QCoreApplication.instance()
        if not isinstance(app, QApplication):
            self._native_active = False
            self._status_reason = "no_qapplication"
            return False

        if self._host_widget is None:
            host = QWidget()
            host.setObjectName("rawInputMessageHost")
            host.setWindowFlags(Qt.WindowType.Tool)
            host.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
            host.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self._host_widget = host

        hwnd = int(self._host_widget.winId())
        if not hwnd:
            self._native_active = False
            self._status_reason = "no_hwnd"
            return False

        if self._native_filter is None:
            self._native_filter = _RawInputNativeFilter(
                self._emit_timestamp,
                monotonic_fn=self._monotonic,
            )
        app.installNativeEventFilter(self._native_filter)
        self._native_filter.set_active(True)

        device = _RAWINPUTDEVICE(
            _HID_USAGE_PAGE_GENERIC,
            _HID_USAGE_GENERIC_KEYBOARD,
            _RIDEV_INPUTSINK,
            hwnd,
        )
        ok = bool(_user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(_RAWINPUTDEVICE)))
        if not ok:
            err = ctypes.get_last_error()
            logger.debug("RegisterRawInputDevices unavailable (err=%s); native hook disabled.", err)
            self._native_filter.set_active(False)
            app.removeNativeEventFilter(self._native_filter)
            self._native_active = False
            self._status_reason = f"register_failed_{err}"
            return False

        self._native_active = True
        self._status_reason = "active"
        return True

    def stop(self) -> None:
        """Stop Raw Input delivery and remove the native filter safely."""
        self._listening = False
        was_native = self._native_active
        self._native_active = False
        self._status_reason = "stopped"

        if self._native_filter is not None:
            self._native_filter.set_active(False)
            app = QCoreApplication.instance()
            if app is not None:
                try:
                    app.removeNativeEventFilter(self._native_filter)
                except RuntimeError:
                    pass

        if was_native and sys.platform == "win32":
            remove_dev = _RAWINPUTDEVICE(
                _HID_USAGE_PAGE_GENERIC,
                _HID_USAGE_GENERIC_KEYBOARD,
                _RIDEV_REMOVE,
                None,
            )
            _user32.RegisterRawInputDevices(ctypes.byref(remove_dev), 1, ctypes.sizeof(_RAWINPUTDEVICE))

    def shutdown(self) -> None:
        """Unregister devices, detach native filter, and dispose message host completely."""
        self.stop()
        self._native_filter = None
        if self._host_widget is not None:
            try:
                self._host_widget.close()
                self._host_widget.deleteLater()
            except RuntimeError:
                pass
            self._host_widget = None

    def _emit_timestamp(self, ts: float) -> None:
        if self._listening and self._native_active:
            self.activity_observed.emit(ts)
