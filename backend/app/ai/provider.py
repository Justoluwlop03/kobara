"""The ONLY file that talks to an AI provider.

Uses the OpenAI-compatible chat-completions format with tool calling, which
Groq (default), OpenAI, Together, Fireworks, a local vLLM, etc. all accept.

Several API keys can be configured: the .env key first, then keys an admin adds
in Settings (in their chosen order). If a key is rate limited, out of quota,
invalid or its provider is down, the next key is tried automatically and the
failing key is paused until it can be used again.

Only the conversation, the system prompt and tool results are sent: card
numbers, BVN/NIN and PINs are stripped earlier by app.privacy.
"""

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Protocol

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)

DEFAULT_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
}

RATE_LIMIT_DEFAULT_COOLDOWN = 60  # seconds, when the provider gives no Retry-After
MAX_COOLDOWN = 3600
INVALID_KEY_COOLDOWN = 600
PROVIDER_ERROR_COOLDOWN = 30


# ---- Errors -------------------------------------------------------------------


class AIUnavailable(Exception):
    """No configured key could produce a reply."""


class KeyFailure(Exception):
    kind = "error"

    def __init__(self, message: str, cooldown: float = PROVIDER_ERROR_COOLDOWN):
        super().__init__(message)
        self.cooldown = cooldown


class KeyRateLimited(KeyFailure):
    kind = "rate_limited"


class KeyInvalid(KeyFailure):
    kind = "invalid"


# ---- Response types -----------------------------------------------------------


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict
    raw_arguments: str = ""


@dataclass
class AssistantTurn:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)


class ChatProvider(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> AssistantTurn: ...


def base_url_for(provider: str, base_url: str | None) -> str:
    if base_url:
        return base_url.rstrip("/")
    return DEFAULT_BASE_URLS.get((provider or "groq").lower(), DEFAULT_BASE_URLS["groq"])


def _retry_after(r: httpx.Response) -> float:
    for h in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        v = r.headers.get(h)
        if not v:
            continue
        try:
            return min(max(float(v.rstrip("s")), 1.0), MAX_COOLDOWN)
        except ValueError:
            continue
    return RATE_LIMIT_DEFAULT_COOLDOWN


# ---- One key -------------------------------------------------------------------


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def complete(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.2,  # factual, consistent answers
            "max_tokens": 700,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        last: KeyFailure | None = None
        for attempt in range(2):  # one retry on the same key for brief/transient problems
            try:
                r = httpx.post(f"{self.base_url}/chat/completions", json=payload, headers=headers,
                               timeout=self.timeout)
            except httpx.HTTPError as e:
                last = KeyFailure(f"Network error: {type(e).__name__}")
                time.sleep(0.5)
                continue
            if r.status_code == 200:
                return self._parse(r.json())

            log.warning("AI provider error %s: %s", r.status_code, r.text[:300])
            if r.status_code in (401, 403):
                raise KeyInvalid(f"Key rejected by provider ({r.status_code})", INVALID_KEY_COOLDOWN)
            if r.status_code == 429:
                wait = _retry_after(r)
                if wait <= 2 and attempt == 0:  # momentary limit: wait and retry this key
                    time.sleep(wait)
                    continue
                raise KeyRateLimited(f"Rate limit or quota reached (retry in ~{int(wait)}s)", wait)
            if r.status_code == 404 or (r.status_code == 400 and "model" in r.text.lower()
                                        and "tool_use_failed" not in r.text):
                raise KeyFailure(f"Model '{self.model}' not available for this key", INVALID_KEY_COOLDOWN)
            if r.status_code == 400 and "tool_use_failed" in r.text:
                last = KeyFailure("Model produced a malformed tool call")
                time.sleep(0.3)
                continue
            if r.status_code >= 500:
                last = KeyFailure(f"Provider error {r.status_code}")
                time.sleep(0.8 * (attempt + 1))
                continue
            raise KeyFailure(f"Provider returned {r.status_code}")
        raise last or KeyFailure("Unknown provider error")

    @staticmethod
    def _parse(data: dict) -> AssistantTurn:
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError) as e:
            raise KeyFailure("Unexpected AI response") from e
        calls = []
        for tc in msg.get("tool_calls") or []:
            raw = tc.get("function", {}).get("arguments") or "{}"
            try:
                args = json.loads(raw)
                if not isinstance(args, dict):
                    args = {}
            except json.JSONDecodeError:
                args = {}
            calls.append(ToolCall(id=tc.get("id", ""), name=tc.get("function", {}).get("name", ""),
                                  arguments=args, raw_arguments=raw))
        return AssistantTurn(text=(msg.get("content") or "").strip(), tool_calls=calls)


# ---- Key pool with failover ---------------------------------------------------------


@dataclass
class KeyConfig:
    ref: str  # "env" or "db:<id>"
    label: str
    base_url: str
    api_key: str
    model: str
    db_id: int | None = None


# In-memory pauses, shared by all requests in this process.
_cooldowns: dict[str, float] = {}
_cool_lock = threading.Lock()


def _paused(ref: str) -> bool:
    with _cool_lock:
        return _cooldowns.get(ref, 0) > time.monotonic()


def _pause(ref: str, seconds: float) -> None:
    with _cool_lock:
        _cooldowns[ref] = time.monotonic() + seconds


def clear_pause(ref: str) -> None:
    with _cool_lock:
        _cooldowns.pop(ref, None)


def reset_pauses() -> None:
    with _cool_lock:
        _cooldowns.clear()


def load_keys() -> list[KeyConfig]:
    """The .env key first, then active admin keys by priority. Keys that cannot be
    decrypted or were marked invalid are left out."""
    from sqlalchemy import select

    from app.crypto import DecryptError, decrypt
    from app.db import SessionLocal
    from app.models import AIKey

    s = get_settings()
    keys: list[KeyConfig] = []
    if s.ai_api_key and s.ai_model:
        keys.append(KeyConfig("env", "Server key (.env)", base_url_for(s.ai_provider, s.ai_base_url),
                              s.ai_api_key, s.ai_model))
    with SessionLocal() as db:
        rows = db.scalars(
            select(AIKey).where(AIKey.is_active, AIKey.status != "invalid").order_by(AIKey.priority, AIKey.id)
        ).all()
        for k in rows:
            try:
                secret = decrypt(k.key_encrypted)
            except DecryptError:
                continue
            keys.append(KeyConfig(f"db:{k.id}", k.label, base_url_for(k.provider, k.base_url), secret, k.model, k.id))
    return keys


def _record(key: KeyConfig, *, ok: bool, failure: KeyFailure | None = None, switched_to: str | None = None) -> None:
    """Persist key health for admin keys and audit failovers. Never raises."""
    try:
        from app import audit
        from app.db import SessionLocal
        from app.models import AIKey

        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            if key.db_id is not None:
                row = db.get(AIKey, key.db_id)
                if row:
                    if ok:
                        row.status, row.last_used_at, row.cooldown_until = "ok", now, None
                    elif failure:
                        row.status = failure.kind
                        row.last_error = str(failure)[:500]
                        row.last_error_at = now
                        row.cooldown_until = now + timedelta(seconds=failure.cooldown)
            if failure:
                audit.record(db, actor_type="system", action=f"ai.key_{failure.kind}",
                             entity_type="ai_key", entity_id=key.ref,
                             details={"key": key.label, "reason": str(failure)[:200], "switched_to": switched_to})
            db.commit()
    except Exception:  # noqa: BLE001 - bookkeeping must never break a customer reply
        log.exception("Could not record AI key status")


class FailoverProvider:
    def __init__(self, keys: list[KeyConfig], timeout: float):
        self.keys = keys
        self.timeout = timeout

    def complete(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        ready = [k for k in self.keys if not _paused(k.ref)]
        if not ready:
            raise AIUnavailable("All AI keys are paused (rate limited or failing)")
        for i, key in enumerate(ready):
            try:
                turn = OpenAICompatibleProvider(key.base_url, key.api_key, key.model, self.timeout).complete(
                    messages, tools)
            except KeyFailure as f:
                _pause(key.ref, f.cooldown)
                nxt = ready[i + 1].label if i + 1 < len(ready) else None
                _record(key, ok=False, failure=f, switched_to=nxt)
                continue
            if key.db_id is not None:
                _record(key, ok=True)
            return turn
        raise AIUnavailable("Every AI key failed")


class NotConfiguredProvider:
    def complete(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        raise AIUnavailable("No AI key configured")


_override: ChatProvider | None = None


def get_provider() -> ChatProvider:
    if _override is not None:
        return _override
    keys = load_keys()
    if not keys:
        return NotConfiguredProvider()
    return FailoverProvider(keys, get_settings().ai_timeout_seconds)


def set_provider_override(provider: ChatProvider | None) -> None:
    """For tests: plug in a scripted provider."""
    global _override
    _override = provider


# ---- Key checks for the admin screen --------------------------------------------------


def list_models(base_url: str, api_key: str, timeout: float = 15) -> list[str]:
    """Validate a key by listing its models (costs no tokens)."""
    try:
        r = httpx.get(f"{base_url.rstrip('/')}/models", headers={"Authorization": f"Bearer {api_key}"},
                      timeout=timeout)
    except httpx.HTTPError as e:
        raise KeyFailure(f"Could not reach the provider: {type(e).__name__}") from e
    if r.status_code in (401, 403):
        raise KeyInvalid("The provider rejected this key")
    if r.status_code == 429:
        raise KeyRateLimited("This key is rate limited right now", _retry_after(r))
    if r.status_code != 200:
        raise KeyFailure(f"Provider returned {r.status_code}")
    data = r.json().get("data", [])
    # Hide speech, guard and other non-chat models.
    skip = ("whisper", "orpheus", "guard", "tts", "embed")
    return sorted(m["id"] for m in data if m.get("active", True) and not any(s in m["id"] for s in skip))
