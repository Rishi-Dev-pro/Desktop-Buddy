"""Persistent stdio JSON sidecar bridge for the standalone TypeScript Personality Engine.

Isolated cleanly from PySide6 and from personality domain rules:
- Communicates with `personality_engine/dist/src/bridge/stdioServer.js` over NDJSON stdin/stdout.
- Reuses one persistent Node.js child process (no process-per-message overhead).
- Supports non-blocking Future-based async calls and bounded-timeout sync calls.
- Never logs user message text; fails gracefully back to offline Python replies when unavailable.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import uuid
from collections.abc import Mapping
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.core.constants import ONLINE_INTELLIGENCE_ENABLED
from desktop_buddy.interaction.companion_memory import (
    CompanionMemoryItem,
    CompanionMemoryStore,
)
from desktop_buddy.interaction.events import InteractionCategory
from desktop_buddy.personality.conversation import ConversationReply
from desktop_buddy.utils.atomic_io import atomic_write_bytes
from desktop_buddy.utils.paths import get_resource_path, is_frozen

logger = logging.getLogger("desktop_buddy.personality.node_bridge")

NODE_ENGINE_PROFILE_IDS: frozenset[str] = frozenset(
    {
        "cutie_gadhi",
        "affectionate",
        "best_friend",
        "playful_teaser",
        "tsundere",
        "chaotic_gremlin",
        "calm_companion",
        "sleepy_companion",
    }
)
RELATIONSHIP_STATE_FILENAME = "relationship_state.json"


def default_engine_entrypoint() -> Path:
    """Resolve compiled TypeScript stdio sidecar entrypoint cleanly in source & frozen builds."""
    return get_resource_path("personality_engine", "dist", "src", "bridge", "stdioServer.js")


def default_node_executable() -> str | None:
    """Resolve bundled Node.js runtime first in frozen builds, then host PATH ``node``."""
    if is_frozen():
        exe_dir = Path(sys.executable).resolve().parent
        bundled_candidates = (
            get_resource_path("runtime", "node", "node.exe"),
            exe_dir / "runtime" / "node" / "node.exe",
            exe_dir / "_internal" / "runtime" / "node" / "node.exe",
            exe_dir / "node.exe",
        )
        for candidate in bundled_candidates:
            if candidate.is_file():
                return str(candidate)
    return shutil.which("node")


@dataclass(frozen=True)
class NodeBridgeConfig:
    """Configuration for locating and communicating with the Node.js personality engine sidecar."""

    node_executable: str | None = None
    entrypoint: Path | None = None
    request_timeout_seconds: float = 1.5
    startup_enabled: bool = True
    relationship_state_path: Path | None = None
    companion_memory_path: Path | None = None
    memory_enabled: bool = True
    default_character_id: str | None = None


def _map_interaction_event_to_category(event_type: str) -> InteractionCategory:
    cleaned = str(event_type or "").strip().lower()
    if cleaned.startswith("pet_"):
        return InteractionCategory.PET
    if cleaned == "hug":
        return InteractionCategory.HUG
    if cleaned == "play":
        return InteractionCategory.PLAY
    if cleaned in {"click", "repeated_click", "click_cool_off"}:
        return InteractionCategory.CLICK
    return InteractionCategory.BUDDY_INITIATED


def map_node_intent_to_category(
    primary_intent: str,
    user_message: str,
) -> InteractionCategory:
    """Map standalone engine intent taxonomy onto Desktop Buddy InteractionCategory."""
    lower = user_message.lower()
    if any(w in lower for w in ("yay", "woohoo", "passed", "won", "finished", "celebrate", "victory", "recital", "got the job")):
        return InteractionCategory.POSITIVE_SHARE
    if any(w in lower for w in ("hug", "huggy", "cuddle", "squeeze", "squish")):
        return InteractionCategory.HUG
    if any(w in lower for w in ("pet", "pat", "boop", "headpat")):
        return InteractionCategory.PET

    mapping: dict[str, InteractionCategory] = {
        "greeting": InteractionCategory.GREETING,
        "emotional_support": InteractionCategory.NEGATIVE_SHARE,
        "compliment_affection": InteractionCategory.COMPLIMENT,
        "joke_teasing": InteractionCategory.PLAY,
        "romantic_roleplay": InteractionCategory.HUG,
        "playful_suggestive_banter": InteractionCategory.PLAY,
    }
    return mapping.get(primary_intent, InteractionCategory.CONVERSATION_REPLY)


def _normalize_animation(anim_name: str) -> str:
    valid = {state.value for state in AnimationState}
    cleaned = str(anim_name or "").strip().lower()
    return cleaned if cleaned in valid else AnimationState.TALKING.value


class NodePersonalityBridge:
    """Thread-safe persistent Node.js stdio sidecar client with automatic fallback safety."""

    def __init__(self, config: NodeBridgeConfig | None = None) -> None:
        self._cfg = config or NodeBridgeConfig()
        if self._cfg.node_executable is not None:
            candidate = str(self._cfg.node_executable).strip()
            resolved = shutil.which(candidate) if candidate else None
            self._node_path = (
                resolved
                if resolved
                else (candidate if candidate and Path(candidate).is_file() else None)
            )
        else:
            self._node_path = default_node_executable()
        self._entrypoint = self._cfg.entrypoint or default_engine_entrypoint()
        self._timeout = max(0.1, float(self._cfg.request_timeout_seconds))

        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._reader_thread: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        self._last_stderr_line: str = ""
        self._pending: dict[str, Future[dict[str, Any]]] = {}
        self._closed = False
        self.last_error: str | None = None
        self.fallback_count: int = 0
        self.success_count: int = 0
        self._memory_enabled: bool = bool(self._cfg.memory_enabled)
        self._online_settings: dict[str, Any] = {
            "enabled": False,
            "userConsentGranted": False,
            "allowHistoryTransmission": False,
            "model": "llama-3.1-8b-instant",
            "timeoutMs": 8000,
            "maxRequestsPerMinute": 15,
        }
        self._online_api_key: str | None = None

    @property
    def is_available(self) -> bool:
        """Return True when Node.js binary and compiled engine entrypoint are present."""
        if self._closed or not self._cfg.startup_enabled:
            return False
        if not self._node_path or not self._entrypoint.is_file():
            return False
        return Path(self._node_path).is_file()

    @property
    def is_running(self) -> bool:
        """Return True while the persistent child process is alive."""
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def prewarm_async(self) -> None:
        """Start the persistent sidecar on a daemon thread without blocking callers/UI."""
        if not self.is_available:
            return
        threading.Thread(
            target=self._safe_ensure_started,
            name="node-personality-prewarm",
            daemon=True,
        ).start()

    def _safe_ensure_started(self) -> bool:
        try:
            return self._ensure_started()
        except (OSError, RuntimeError, ValueError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False

    def _ensure_started(self) -> bool:
        with self._lock:
            if self._closed or not self.is_available:
                return False
            if self._proc is not None and self._proc.poll() is None:
                return True

            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
            clean_default_cid = normalize_character_id(self._cfg.default_character_id)
            child_env: dict[str, str] | None = None
            if (
                self._cfg.relationship_state_path is not None
                or self._cfg.companion_memory_path is not None
                or clean_default_cid is not None
            ):
                child_env = os.environ.copy()
                if self._cfg.relationship_state_path is not None:
                    child_env["DESKTOP_BUDDY_RELATIONSHIP_STATE_PATH"] = str(self._cfg.relationship_state_path)
                if self._cfg.companion_memory_path is not None:
                    child_env["DESKTOP_BUDDY_COMPANION_MEMORY_PATH"] = str(self._cfg.companion_memory_path)
                if clean_default_cid is not None:
                    child_env["DESKTOP_BUDDY_DEFAULT_CHARACTER_ID"] = clean_default_cid
                child_env["DESKTOP_BUDDY_MEMORY_ENABLED"] = "1" if self._memory_enabled else "0"
            try:
                proc = subprocess.Popen(
                    [str(self._node_path), str(self._entrypoint)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    bufsize=1,
                    env=child_env,
                    creationflags=creation_flags,
                )
            except OSError as exc:
                self.last_error = f"spawn_failed:{type(exc).__name__}"
                logger.warning("Node personality sidecar failed to start (%s).", type(exc).__name__)
                return False

            self._proc = proc
            self._reader_thread = threading.Thread(
                target=self._read_stdout_loop,
                args=(proc,),
                name="node-personality-stdout",
                daemon=True,
            )
            self._reader_thread.start()
            self._stderr_thread = threading.Thread(
                target=self._drain_stderr_loop,
                args=(proc,),
                name="node-personality-stderr",
                daemon=True,
            )
            self._stderr_thread.start()
            if self._online_settings.get("enabled") and self._online_settings.get("userConsentGranted"):
                self._write_online_config_frame(proc)
            return True

    def _write_online_config_frame(self, proc: subprocess.Popen[str]) -> None:
        if proc.stdin is None or proc.poll() is not None:
            return
        params = dict(self._online_settings)
        if self._online_api_key:
            params["apiKey"] = self._online_api_key
        else:
            params["clearApiKey"] = True
        frame = json.dumps({"id": f"init-{uuid.uuid4().hex}", "method": "configure_online", "params": params}, ensure_ascii=False)
        try:
            with self._write_lock:
                proc.stdin.write(frame + "\n")
                proc.stdin.flush()
        except (OSError, ValueError):
            logger.debug("Deferred configure_online sync on newly started Node process.")

    def _drain_stderr_loop(self, proc: subprocess.Popen[str]) -> None:
        """Continuously drain child stderr so Windows pipe buffers never deadlock Node."""
        stderr = proc.stderr
        if stderr is None:
            return
        try:
            for raw_line in stderr:
                cleaned = raw_line.strip()
                if cleaned:
                    # Keep only bounded error snippet; never echo user conversation content.
                    self._last_stderr_line = cleaned[:160]
        except (OSError, ValueError):
            pass

    def _read_stdout_loop(self, proc: subprocess.Popen[str]) -> None:
        stdout = proc.stdout
        if stdout is None:
            return
        try:
            for raw_line in stdout:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    self.last_error = "invalid_json_from_sidecar"
                    continue
                if not isinstance(payload, dict):
                    continue
                req_id = str(payload.get("id", ""))
                with self._lock:
                    fut = self._pending.pop(req_id, None)
                if fut is not None and not fut.done():
                    fut.set_result(payload)
        finally:
            self._fail_pending_for_proc(proc, RuntimeError("sidecar_stream_closed"))

    def _fail_pending_for_proc(self, proc: subprocess.Popen[str], exc: Exception) -> None:
        with self._lock:
            if self._proc is proc:
                self._proc = None
            pending = list(self._pending.values())
            self._pending.clear()
        for fut in pending:
            if not fut.done():
                fut.set_exception(exc)

    def submit_request(self, method: str, params: dict[str, Any] | None = None) -> Future[dict[str, Any]]:
        """Send one structured JSON request asynchronously and return a Future."""
        fut: Future[dict[str, Any]] = Future()
        if not self._ensure_started():
            fut.set_exception(RuntimeError(self.last_error or "node_sidecar_unavailable"))
            return fut

        req_id = uuid.uuid4().hex
        frame = json.dumps({"id": req_id, "method": method, "params": params or {}}, ensure_ascii=False)

        with self._lock:
            proc = self._proc
            if self._closed or proc is None or proc.poll() is not None or proc.stdin is None:
                fut.set_exception(RuntimeError("node_sidecar_not_running"))
                return fut
            self._pending[req_id] = fut

        try:
            with self._write_lock:
                proc.stdin.write(frame + "\n")
                proc.stdin.flush()
        except (OSError, ValueError) as exc:
            with self._lock:
                self._pending.pop(req_id, None)
            self._fail_pending_for_proc(proc, exc)
        return fut

    def request(self, method: str, params: dict[str, Any] | None = None, *, timeout: float | None = None) -> dict[str, Any]:
        """Execute a structured request synchronously with bounded timeout."""
        fut = self.submit_request(method, params)
        try:
            payload = fut.result(timeout=timeout if timeout is not None else self._timeout)
        except FutureTimeoutError as exc:
            with self._lock:
                stale_ids = [rid for rid, pending_fut in self._pending.items() if pending_fut is fut]
                for rid in stale_ids:
                    self._pending.pop(rid, None)
            self.last_error = f"timeout:{method}"
            raise TimeoutError(f"Node personality request '{method}' timed out.") from exc

        if not payload.get("ok"):
            err = payload.get("error") or {}
            raise RuntimeError(f"{err.get('code', 'ENGINE_ERROR')}: {err.get('message', 'Unknown error')}")
        result = payload.get("result")
        return result if isinstance(result, dict) else {"value": result}

    def configure_online(
        self,
        *,
        enabled: bool,
        consent_granted: bool,
        api_key: str | None = None,
        clear_api_key: bool = False,
        model: str = "llama-3.1-8b-instant",
        timeout_ms: int = 8000,
        allow_history_transmission: bool = True,
        max_requests_per_minute: int = 15,
    ) -> bool:
        """Configure opt-in Groq online settings in Node sidecar memory without logging credentials."""
        effective_enabled = bool(ONLINE_INTELLIGENCE_ENABLED and enabled and consent_granted)
        effective_consent = bool(ONLINE_INTELLIGENCE_ENABLED and consent_granted)
        with self._lock:
            self._online_settings = {
                "enabled": effective_enabled,
                "userConsentGranted": effective_consent,
                "allowHistoryTransmission": bool(allow_history_transmission) if ONLINE_INTELLIGENCE_ENABLED else False,
                "model": str(model or "llama-3.1-8b-instant").strip(),
                "timeoutMs": max(1000, min(30000, int(timeout_ms))),
                "maxRequestsPerMinute": max(1, min(60, int(max_requests_per_minute))),
            }
            if clear_api_key or not ONLINE_INTELLIGENCE_ENABLED:
                self._online_api_key = None
            elif api_key is not None:
                cleaned = str(api_key).strip()
                self._online_api_key = cleaned or None

            if not self.is_running:
                return True
            params = dict(self._online_settings)
            if self._online_api_key:
                params["apiKey"] = self._online_api_key
            else:
                params["clearApiKey"] = True

        try:
            self.request("configure_online", params)
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Failed to push online configuration to Node sidecar (%s).", type(exc).__name__)
            return False

    def generate_reply(
        self,
        user_message: str,
        *,
        profile_id: str,
        character_id: str | None = None,
        user_name: str = "",
        buddy_display_name: str = "",
        character_identity: Mapping[str, Any] | None = None,
        recent_messages: tuple[str, ...] | list[str] = (),
        had_unanswered: bool = False,
        is_busy: bool = False,
        conversation_mode: str = "offline",
        persist_memory: bool | None = None,
    ) -> ConversationReply | None:
        """Call Node `process_message` cleanly and adapt result into ConversationReply (or None on fallback)."""
        if not self.is_available:
            self.fallback_count += 1
            return None

        effective_mode = "online" if (ONLINE_INTELLIGENCE_ENABLED and conversation_mode == "online") else "offline"
        req_timeout = self._timeout
        if effective_mode == "online":
            online_sec = float(self._online_settings.get("timeoutMs", 8000)) / 1000.0
            req_timeout = max(self._timeout, online_sec + 1.5)

        clean_cid = normalize_character_id(
            character_id or (character_identity.get("characterId") if character_identity else None)
        )
        try:
            payload: dict[str, Any] = {
                "userMessage": user_message,
                "profileId": profile_id,
                "userName": user_name,
                "buddyDisplayName": buddy_display_name,
                "recentMessages": list(recent_messages),
                "hadUnanswered": bool(had_unanswered),
                "isBusy": bool(is_busy),
                "conversationMode": effective_mode,
                "persistMemory": self._memory_enabled if persist_memory is None else bool(persist_memory),
            }
            if clean_cid:
                payload["characterId"] = clean_cid
            if character_identity:
                payload["characterIdentity"] = dict(character_identity)
            result = self.request(
                "process_message",
                payload,
                timeout=req_timeout,
            )
            text = str(result.get("text", "")).strip()
            if not text:
                self.fallback_count += 1
                return None

            primary_intent = str(result.get("primaryIntent", "casual_conversation"))
            category = (
                InteractionCategory.GREETING
                if had_unanswered
                else map_node_intent_to_category(primary_intent, user_message)
            )
            anim_state = _normalize_animation(str(result.get("preferredAnimation", "talking")))
            visual_fx = str(result.get("visualFeedback", ""))
            engine_mood = str(result.get("mood", "")).strip().lower()
            rel_data = result.get("relationship")
            rel_tier = str(rel_data.get("tier", "")) if isinstance(rel_data, dict) else ""
            online_used = bool(result.get("onlineProviderUsed", False))
            fallback_reason = str(result.get("fallbackReason") or "")
            raw_meta = result.get("responseMetadata")
            response_meta = dict(raw_meta) if isinstance(raw_meta, Mapping) else None
            self.success_count += 1
            return ConversationReply(
                text=text,
                category=category,
                preferred_animation=anim_state,
                intent_tag=primary_intent,
                visual_feedback=visual_fx,
                engine_mood=engine_mood,
                engine_source="groq_online" if online_used else "node_ts_engine",
                relationship_tier=rel_tier,
                fallback_reason=fallback_reason,
                response_metadata=response_meta,
            )
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self.fallback_count += 1
            logger.warning("Node personality sidecar failed (%s); falling back to Python engine.", type(exc).__name__)
            return None

    def generate_interaction_reaction(
        self,
        event_type: str,
        *,
        profile_id: str,
        character_id: str | None = None,
        user_name: str = "",
        buddy_display_name: str = "",
        character_identity: Mapping[str, Any] | None = None,
        recent_messages: tuple[str, ...] | list[str] = (),
        interaction_count: int = 1,
        streak_count: int = 1,
        pet_duration_seconds: float = 0.0,
        motion_context: Mapping[str, Any] | None = None,
        is_busy: bool = False,
        is_quiet_preference: bool = False,
    ) -> ConversationReply | None:
        """Generate a character-aware direct or spontaneous interaction reply via Node sidecar."""
        if not self.is_available:
            self.fallback_count += 1
            return None

        clean_cid = normalize_character_id(
            character_id or (character_identity.get("characterId") if character_identity else None)
        )
        try:
            payload: dict[str, Any] = {
                "eventType": str(event_type or "click"),
                "profileId": profile_id,
                "userName": user_name,
                "buddyDisplayName": buddy_display_name,
                "recentMessages": list(recent_messages),
                "interactionCount": int(interaction_count),
                "streakCount": int(streak_count),
                "petDurationSeconds": float(pet_duration_seconds),
                "isBusy": bool(is_busy),
                "isQuietPreference": bool(is_quiet_preference),
            }
            if clean_cid:
                payload["characterId"] = clean_cid
            if character_identity:
                payload["characterIdentity"] = dict(character_identity)
            if motion_context:
                payload["motionContext"] = dict(motion_context)
            result = self.request("process_interaction_event", payload, timeout=self._timeout)
            text = str(result.get("text", "")).strip()
            if not text:
                self.fallback_count += 1
                return None

            resolved_type = str(result.get("eventType", event_type))
            anim_state = _normalize_animation(str(result.get("preferredAnimation", "happy")))
            visual_fx = str(result.get("visualFeedback", ""))
            engine_mood = str(result.get("mood", "")).strip().lower()
            rel_data = result.get("relationship")
            rel_tier = str(rel_data.get("tier", "")) if isinstance(rel_data, dict) else ""
            raw_meta = result.get("responseMetadata")
            response_meta = dict(raw_meta) if isinstance(raw_meta, Mapping) else None
            self.success_count += 1
            return ConversationReply(
                text=text,
                category=_map_interaction_event_to_category(resolved_type),
                preferred_animation=anim_state,
                intent_tag=resolved_type,
                visual_feedback=visual_fx,
                engine_mood=engine_mood,
                engine_source="node_ts_engine",
                relationship_tier=rel_tier,
                response_metadata=response_meta,
            )
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self.fallback_count += 1
            logger.warning("Node interaction event call failed (%s); using Python fallback.", type(exc).__name__)
            return None

    def set_profile(self, profile_id: str) -> bool:
        """Switch active profile on the persistent Node sidecar if running/available."""
        if not self.is_available:
            return False
        try:
            self.request("set_profile", {"profileId": profile_id})
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False

    def set_character(self, character_id: str, profile_id: str | None = None) -> bool:
        """Switch active isolated character bucket on the persistent Node sidecar."""
        clean_cid = normalize_character_id(character_id)
        if not clean_cid or not self.is_available:
            return False
        params: dict[str, Any] = {"characterId": clean_cid}
        if profile_id:
            params["profileId"] = profile_id
        try:
            self.request("set_character", params)
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False

    def clear_context(
        self,
        *,
        preserve_durable_memory: bool = False,
        character_id: str | None = None,
    ) -> None:
        """Reset conversation context inside the Node sidecar when history/profile resets."""
        if not self.is_running:
            return
        clean_cid = normalize_character_id(character_id) if character_id else None
        params: dict[str, Any] = {"preserveDurableMemory": bool(preserve_durable_memory)}
        if clean_cid:
            params["characterId"] = clean_cid
        try:
            self.request("clear_context", params)
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            logger.debug("Ignoring clear_context failure on Node sidecar (%s).", type(exc).__name__)

    def set_memory_policy(self, enabled: bool) -> bool:
        """Enable or pause durable companion memory writes across Node sidecar & fallback."""
        with self._lock:
            self._memory_enabled = bool(enabled)
            running = self._proc is not None and self._proc.poll() is None
        if not running:
            return True
        try:
            self.request("set_memory_policy", {"enabled": bool(enabled)})
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False

    def get_memory_items(
        self,
        *,
        include_superseded: bool = False,
        character_id: str | None = None,
    ) -> list[CompanionMemoryItem]:
        """List non-PII structured companion memory items from live sidecar or disk store."""
        clean_cid = normalize_character_id(character_id) if character_id else None
        if self.is_running:
            try:
                params: dict[str, Any] = {"includeSuperseded": bool(include_superseded)}
                if clean_cid:
                    params["characterId"] = clean_cid
                res = self.request("get_memory", params)
                raw_items = res.get("items", [])
                out: list[CompanionMemoryItem] = []
                if isinstance(raw_items, list):
                    for row in raw_items:
                        if not isinstance(row, dict):
                            continue
                        out.append(
                            CompanionMemoryItem(
                                item_id=str(row.get("id", "")),
                                item_type=str(row.get("itemType", "fact")),
                                category=str(row.get("category", "project")),
                                subject=str(row.get("subject", "")),
                                value=str(row.get("value", "")),
                                epistemic_status=str(row.get("epistemicStatus", "confirmed_fact")),
                                confidence=float(row.get("confidence", 0.5)),
                                provenance=str(row.get("provenance", "user_statement")),
                                updated_at=str(row.get("updatedAt", "")),
                                expires_at=str(row["expiresAt"]) if row.get("expiresAt") else None,
                                is_temporary=bool(row.get("isTemporary", False)),
                                active=bool(row.get("active", True)),
                            )
                        )
                return out
            except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"

        mem_path = self._cfg.companion_memory_path
        if mem_path is not None:
            return CompanionMemoryStore(app_data_dir=mem_path.parent).list_items(
                include_superseded=include_superseded,
                character_id=clean_cid,
            )
        return []

    def delete_memory_item(self, item_id: str, *, character_id: str | None = None) -> bool:
        """Delete one stored companion memory item from both live sidecar context and disk."""
        clean_id = str(item_id or "").strip()
        if not clean_id:
            return False
        clean_cid = normalize_character_id(character_id) if character_id else None
        if self.is_running:
            try:
                params: dict[str, Any] = {"itemId": clean_id}
                if clean_cid:
                    params["characterId"] = clean_cid
                res = self.request("delete_memory_item", params)
                return bool(res.get("deleted", False))
            except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                return False
        mem_path = self._cfg.companion_memory_path
        if mem_path is not None:
            return CompanionMemoryStore(app_data_dir=mem_path.parent).delete_item(clean_id, character_id=clean_cid)
        return False

    def clear_companion_memory(self, *, character_id: str | None = None) -> bool:
        """Wipe all stored companion memory or strictly one character's bucket."""
        clean_cid = normalize_character_id(character_id) if character_id else None
        if self.is_running:
            try:
                params: dict[str, Any] = {"characterId": clean_cid} if clean_cid else {}
                self.request("clear_memory", params)
                return True
            except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                return False
        mem_path = self._cfg.companion_memory_path
        if mem_path is not None:
            try:
                CompanionMemoryStore(app_data_dir=mem_path.parent).clear(character_id=clean_cid)
                return True
            except OSError as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                return False
        return True

    def reload_companion_memory(self) -> bool:
        """Reload persisted companion_memory.json into a running Node sidecar cleanly."""
        if not self.is_running:
            return True
        try:
            self.request("reload_memory", {})
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False

    def reload_relationship(self) -> bool:
        """Reload persisted relationship_state.json inside a running Node sidecar."""
        if not self.is_running:
            return True
        try:
            self.request("reload_relationship", {})
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False

    def reset_relationship(self, profile_id: str | None = None, *, character_id: str | None = None) -> bool:
        """Reset persisted relationship/familiarity state globally or per character/profile."""
        clean_cid = normalize_character_id(character_id) if character_id else None
        if self.is_running:
            try:
                params: dict[str, Any] = {}
                if clean_cid:
                    params["characterId"] = clean_cid
                elif profile_id:
                    params["profileId"] = profile_id
                self.request("reset_relationship", params)
                return True
            except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                return False

        state_path = self._cfg.relationship_state_path
        if state_path is not None:
            try:
                if clean_cid is None and profile_id is None:
                    if state_path.exists():
                        state_path.unlink()
                    return True
                if state_path.is_file():
                    try:
                        parsed = json.loads(state_path.read_text(encoding="utf-8"))
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                        parsed = {}
                    if not isinstance(parsed, dict):
                        return True
                    stamp = datetime.now(UTC).isoformat()
                    changed = False
                    if clean_cid is not None:
                        characters = parsed.get("characters")
                        if isinstance(characters, dict) and clean_cid in characters:
                            existing_entry = characters.get(clean_cid)
                            entry_pid = (
                                str(existing_entry.get("profileId", clean_cid))
                                if isinstance(existing_entry, dict)
                                else clean_cid
                            )
                            characters = dict(characters)
                            characters[clean_cid] = {
                                "profileId": entry_pid,
                                "characterId": clean_cid,
                                "familiarity": 0.15,
                                "trust": 0.25,
                                "comfort": 0.25,
                                "affection": 0.2,
                                "sharedInteractions": 0,
                                "positiveMoments": 0,
                                "sharedTopics": [],
                                "tier": "stranger_new",
                                "updatedAt": stamp,
                                "sessionCount": 0,
                                "sessionStartAt": stamp,
                                "sessionLastInteractionAt": stamp,
                                "sessionTurns": 0,
                                "sessionMeaningfulTurns": 0,
                                "sessionStartFamiliarity": 0.15,
                            }
                            parsed["characters"] = characters
                            parsed["schemaVersion"] = 2
                            parsed["updatedAt"] = stamp
                            changed = True
                    elif profile_id is not None:
                        pid = profile_id.strip().lower()
                        if pid and isinstance(parsed.get("profiles"), dict) and pid in parsed["profiles"]:
                            profiles = dict(parsed["profiles"])
                            profiles[pid] = {
                                "profileId": pid,
                                "familiarity": 0.15,
                                "trust": 0.25,
                                "comfort": 0.25,
                                "affection": 0.2,
                                "sharedInteractions": 0,
                                "positiveMoments": 0,
                                "sharedTopics": [],
                                "tier": "stranger_new",
                                "updatedAt": stamp,
                                "sessionCount": 0,
                                "sessionStartAt": stamp,
                                "sessionLastInteractionAt": stamp,
                                "sessionTurns": 0,
                                "sessionMeaningfulTurns": 0,
                                "sessionStartFamiliarity": 0.15,
                            }
                            parsed["profiles"] = profiles
                            parsed["updatedAt"] = stamp
                            changed = True
                    if changed:
                        payload_bytes = (json.dumps(parsed, indent=2) + "\n").encode("utf-8")
                        atomic_write_bytes(state_path, payload_bytes)
            except OSError as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                return False
        return True

    def shutdown(self) -> None:
        """Gracefully terminate the persistent Node.js child process without leaving orphans."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            proc = self._proc

        if proc is None:
            return

        try:
            if proc.poll() is None and proc.stdin is not None:
                try:
                    req_id = uuid.uuid4().hex
                    proc.stdin.write(json.dumps({"id": req_id, "method": "shutdown", "params": {}}) + "\n")
                    proc.stdin.flush()
                    proc.stdin.close()
                except (OSError, ValueError):
                    pass
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=0.5)
                    except subprocess.TimeoutExpired:
                        pass
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except (OSError, ValueError):
                        pass
            cur_thread = threading.current_thread()
            for th in (self._reader_thread, self._stderr_thread):
                if th is not None and th.is_alive() and th is not cur_thread:
                    th.join(timeout=0.3)
            self._reader_thread = None
            self._stderr_thread = None
            self._fail_pending_for_proc(proc, RuntimeError("bridge_shutdown"))
