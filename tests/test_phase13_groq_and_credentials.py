"""Phase 13 tests for Groq Online Mode credentials, settings, privacy, non-blocking chat & fallback."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from desktop_buddy.config.preferences import validate_settings_dict
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import DEFAULT_GROQ_MODEL, DEFAULT_SETTINGS
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds
from desktop_buddy.windows.credentials import (
    GROQ_ENV_VAR_NAME,
    GroqCredentialStore,
    Win32CredentialBackend,
    mask_credential,
    validate_groq_api_key_format,
)


class _InMemoryCredentialBackend:
    """Isolated credential vault double so tests never mutate Windows Credential Manager."""

    def __init__(self, *, supported: bool = True) -> None:
        self._supported = supported
        self._store: dict[str, str] = {}

    @property
    def supported(self) -> bool:
        return self._supported

    def read_secret(self, target_name: str) -> str | None:
        return self._store.get(target_name)

    def write_secret(self, target_name: str, secret: str) -> bool:
        if not self._supported:
            return False
        self._store[target_name] = secret
        return True

    def delete_secret(self, target_name: str) -> bool:
        if not self._supported:
            return False
        self._store.pop(target_name, None)
        return True


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="PRIMARY",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def test_credential_store_masking_validation_env_fallback_and_delete() -> None:
    """Verify secure OS vault priority, env fallback, masking, format rejection & deletion."""
    backend = _InMemoryCredentialBackend(supported=True)
    env: dict[str, str] = {}
    store = GroqCredentialStore(backend=backend, env=env)

    # Empty initially
    assert store.get_api_key() == (None, "none")
    assert mask_credential(None) == "Not configured"

    # Reject malformed/whitespace/short keys cleanly
    assert validate_groq_api_key_format("")[0] is False
    assert validate_groq_api_key_format("short_key")[0] is False
    assert validate_groq_api_key_format("gsk_has spaces inside")[0] is False

    bad_res = store.save_api_key("short")
    assert bad_res.success is False

    # Env fallback works when no vault credential exists
    env[GROQ_ENV_VAR_NAME] = "gsk_env_fallback_token_123456"
    assert store.get_api_key() == ("gsk_env_fallback_token_123456", "environment_variable")

    # Vault credential takes priority over env var and masks output cleanly
    save_res = store.save_api_key("gsk_vault_secret_token_987654")
    assert save_res.success is True
    assert save_res.source == "windows_credential_manager"
    assert "987654" not in save_res.masked_preview or "gsk_********" in save_res.masked_preview
    assert "gsk_vault_secret_token_987654" not in save_res.masked_preview
    assert store.get_api_key() == ("gsk_vault_secret_token_987654", "windows_credential_manager")

    # Delete removes vault entry without crashing
    del_res = store.delete_api_key()
    assert del_res.success is True
    assert backend.read_secret("DesktopBuddy/GroqApiKey") is None

    # Unsupported backend falls back safely without exception
    unsupported_store = GroqCredentialStore(backend=_InMemoryCredentialBackend(supported=False), env={})
    fail_save = unsupported_store.save_api_key("gsk_valid_token_string_123456")
    assert fail_save.success is False
    assert Win32CredentialBackend().supported in (True, False)


def test_online_settings_defaults_and_validation() -> None:
    """Verify Offline Mode is default and global lock coerces any online setting back to offline."""
    assert DEFAULT_SETTINGS["conversation_mode"] == "offline"
    assert DEFAULT_SETTINGS["online_consent_granted"] is False
    assert DEFAULT_SETTINGS["groq_model"] == DEFAULT_GROQ_MODEL

    cleaned = validate_settings_dict(
        {
            "conversation_mode": "online",
            "online_consent_granted": True,
            "groq_model": "bad model with spaces!!!",
            "online_timeout_ms": 999999,
            "online_max_requests_per_minute": 999,
        }
    )
    assert cleaned["conversation_mode"] == "offline"
    assert cleaned["online_consent_granted"] is False
    assert cleaned["groq_model"] == DEFAULT_GROQ_MODEL
    assert cleaned["online_timeout_ms"] == 30000
    assert cleaned["online_max_requests_per_minute"] == 60


def test_app_settings_hides_online_ui_and_enforces_offline_lock(
    tmp_path: Path,
    caplog,
) -> None:
    """Verify Online Mode/API-key UI is absent, saving keys is locked, and chat stays offline."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": "cutie_gadhi",
            "character_display_name": "cutie gadhi",
            "conversation_mode": "online",
            "online_consent_granted": True,
        }
    )
    backend = _InMemoryCredentialBackend(supported=True)
    cred_store = GroqCredentialStore(backend=backend, env={})

    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
        credential_store=cred_store,
    )
    try:
        assert ctx.settings_window is not None
        assert ctx.interaction_controller is not None
        assert ctx.chat_window is not None
        ctx.chat_window.set_reply_delay_ms(0)

        sw = ctx.settings_window
        # User-facing Settings UI must not expose API-key or online-mode controls when locked
        assert sw.online_mode_combo is None
        assert sw.groq_model_combo is None
        assert sw.online_consent_cb is None
        assert sw.online_send_history_cb is None
        assert sw.groq_key_edit is None
        assert sw.save_groq_key_btn is None
        assert sw.remove_groq_key_btn is None
        assert sw.groq_key_status_label is None

        # Attempting to save a key through context fails safely and writes nothing
        secret_key = "gsk_privacy_check_never_leak_7788"
        with caplog.at_level(logging.DEBUG, logger="desktop_buddy"):
            res = ctx.save_groq_api_key(secret_key)
        assert res.success is False
        assert backend.read_secret("DesktopBuddy/GroqApiKey") is None
        assert secret_key not in (tmp_path / "settings.json").read_text(encoding="utf-8")
        assert secret_key not in "\n".join(caplog.messages)

        # Persisted/runtime online policy remains strictly locked to offline
        assert ctx.settings["conversation_mode"] == "offline"
        assert ctx.settings["online_consent_granted"] is False
        ctx.interaction_controller.set_online_conversation_policy(
            conversation_mode="online",
            consent_granted=True,
        )
        assert ctx.interaction_controller.conversation_mode == "offline"

        # Submitting a chat message completes cleanly via local offline engine without remote calls
        ctx.interaction_controller.start()
        ctx.chat_window.input_edit.setText("Hey cutie gadhi, offline lock check!")
        ctx.chat_window.send_btn.click()
        QApplication.processEvents()

        reply = ctx.interaction_controller.send_user_chat_message("How are you?")
        assert reply.accepted is True
        assert reply.engine_source in {"node_ts_engine", "python_offline_engine", "python_offline_fallback"}
        assert reply.fallback_reason == ""
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()


@pytest.mark.skip(reason="Online Groq mode is globally locked; live provider tests are disabled.")
def test_opt_in_live_groq_roundtrip(tmp_path: Path) -> None:
    """Explicit opt-in smoke test using the user's configured Groq credentials (skipped in standard CI/local runs)."""
    store = GroqCredentialStore()
    key, _src = store.get_api_key()
    assert key, "Set GROQ_API_KEY or save key in Windows Credential Manager before running live smoke test."

    from desktop_buddy.personality.node_bridge import NodePersonalityBridge

    bridge = NodePersonalityBridge()
    try:
        assert bridge.configure_online(enabled=True, consent_granted=True, api_key=key)
        reply = bridge.generate_reply(
            "Hey cutie gadhi!",
            profile_id="cutie_gadhi",
            user_name="Friend",
            conversation_mode="online",
        )
        assert reply is not None
        assert reply.engine_source == "groq_online"
        assert len(reply.text) > 0
    finally:
        bridge.shutdown()
