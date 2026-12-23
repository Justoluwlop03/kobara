"""Multiple AI keys: failover, and the admin screen for managing them."""

import httpx
import pytest
from sqlalchemy import select

from app.ai import provider as prov
from app.ai.provider import AIUnavailable, FailoverProvider, KeyConfig, KeyInvalid
from app.crypto import decrypt
from app.models import AIKey, AuditLog
from app.routers import staff_ai
from tests.conftest import login

SECRET = "gsk_test_SECRET_value_1234567890_WXYZ"


class FakeHTTP:
    """Answers by API key: {key: [(status, body, headers?), ...]}"""

    def __init__(self, script):
        self.script = {k: list(v) for k, v in script.items()}
        self.calls: list[str] = []

    def __call__(self, url, json=None, headers=None, timeout=None):
        key = headers["Authorization"].removeprefix("Bearer ")
        self.calls.append(key)
        status, body, *rest = self.script[key].pop(0)
        return httpx.Response(status, json=body, headers=rest[0] if rest else None)


def ok(text="hi"):
    return (200, {"choices": [{"message": {"content": text}}]})


def keys(*names):
    return [KeyConfig(ref=n, label=n, base_url="https://x/v1", api_key=n, model="m") for n in names]


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)


# ---- Failover --------------------------------------------------------------------


def test_rate_limited_key_fails_over_to_next(monkeypatch):
    http = FakeHTTP({"A": [(429, {"error": "quota"}, {"retry-after": "300"})], "B": [ok("from B"), ok("B again")]})
    monkeypatch.setattr(prov.httpx, "post", http)
    p = FailoverProvider(keys("A", "B"), 5)
    assert p.complete([], []).text == "from B"
    # A is now paused: the next request goes straight to B.
    assert p.complete([], []).text == "B again"
    assert http.calls == ["A", "B", "B"]


def test_invalid_key_skipped_and_audited(monkeypatch, db):
    http = FakeHTTP({"A": [(401, {"error": "bad"})], "B": [ok("B")]})
    monkeypatch.setattr(prov.httpx, "post", http)
    assert FailoverProvider(keys("A", "B"), 5).complete([], []).text == "B"
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "ai.key_invalid"))
    assert entry.details["switched_to"] == "B"


def test_all_keys_failing_raises_ai_unavailable(monkeypatch):
    http = FakeHTTP({"A": [(429, {}, {"retry-after": "60"})], "B": [(500, {}), (500, {})]})
    monkeypatch.setattr(prov.httpx, "post", http)
    p = FailoverProvider(keys("A", "B"), 5)
    with pytest.raises(AIUnavailable):
        p.complete([], [])
    with pytest.raises(AIUnavailable, match="paused"):
        p.complete([], [])  # both paused now, no network call
    assert len(http.calls) == 3


def test_chat_uses_admin_key_when_env_key_missing(admin, monkeypatch, db):
    """End to end: a key added in Settings answers customers."""
    monkeypatch.setattr(staff_ai, "list_models", lambda base, key: ["openai/gpt-oss-120b"])
    admin.post("/staff/ai-keys", json={"label": "Backup", "provider": "groq", "api_key": SECRET,
                                       "model": "openai/gpt-oss-120b"})
    http = FakeHTTP({SECRET: [ok("Answer from backup key")]})
    monkeypatch.setattr(prov.httpx, "post", http)
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        c.post("/chat/conversations", json={})
        r = c.post("/chat/messages", json={"content": "hello"})
    assert r.json()["messages"][-1]["content"] == "Answer from backup key"
    db.expire_all()
    assert db.scalar(select(AIKey)).last_used_at is not None


# ---- Admin screen ------------------------------------------------------------------------


@pytest.fixture
def models_ok(monkeypatch):
    monkeypatch.setattr(staff_ai, "list_models", lambda base, key: ["openai/gpt-oss-120b", "openai/gpt-oss-20b"])


def add(admin, **over):
    body = {"label": "Backup 1", "provider": "groq", "api_key": SECRET, "model": "openai/gpt-oss-120b", **over}
    return admin.post("/staff/ai-keys", json=body)


def test_add_key_encrypts_and_never_returns_it(admin, models_ok, db):
    r = add(admin)
    assert r.status_code == 200, r.text
    assert r.json()["key_hint"] == "…WXYZ"
    listing = admin.get("/staff/ai-keys")
    assert SECRET not in r.text and SECRET not in listing.text
    row = db.scalar(select(AIKey))
    assert SECRET not in row.key_encrypted and decrypt(row.key_encrypted) == SECRET
    assert all(SECRET not in str(a.details) for a in db.scalars(select(AuditLog)))
    assert db.scalar(select(AuditLog).where(AuditLog.action == "ai_key.add"))


def test_add_rejects_bad_key(admin, monkeypatch, db):
    def bad(base, key):
        raise KeyInvalid("The provider rejected this key")

    monkeypatch.setattr(staff_ai, "list_models", bad)
    r = add(admin)
    assert r.status_code == 400 and "rejected" in r.json()["detail"]
    assert db.scalar(select(AIKey)) is None


def test_add_rejects_unknown_model(admin, models_ok):
    assert add(admin, model="not-a-model").status_code == 400


def test_check_returns_models(admin, models_ok):
    r = admin.post("/staff/ai-keys/check", json={"provider": "groq", "api_key": SECRET})
    assert r.json()["models"] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_custom_provider_requires_https(admin, models_ok):
    r = add(admin, provider="custom", base_url="http://insecure.example/v1")
    assert r.status_code == 422


def test_only_admin_can_manage_keys(agent):
    assert agent.get("/staff/ai-keys").status_code == 403
    assert agent.post("/staff/ai-keys", json={}).status_code in (403, 422)


def test_pause_resume_reorder_delete(admin, models_ok, db):
    a = add(admin, label="A").json()["id"]
    b = add(admin, label="B", api_key=SECRET + "2").json()["id"]

    order = [k["label"] for k in admin.get("/staff/ai-keys").json()["keys"]]
    assert order == ["A", "B"]
    assert admin.post("/staff/ai-keys/reorder", json={"ids": [b, a]}).status_code == 200
    assert [k["label"] for k in admin.get("/staff/ai-keys").json()["keys"]] == ["B", "A"]

    assert admin.patch(f"/staff/ai-keys/{a}", json={"is_active": False}).json()["is_active"] is False
    loaded = [k.label for k in prov.load_keys()]
    assert loaded == ["B"]  # paused key not used

    assert admin.delete(f"/staff/ai-keys/{b}").status_code == 200
    assert [k["label"] for k in admin.get("/staff/ai-keys").json()["keys"]] == ["A"]


def test_test_button_marks_status(admin, models_ok, monkeypatch):
    kid = add(admin).json()["id"]

    def limited(base, key):
        raise prov.KeyRateLimited("This key is rate limited right now", 60)

    monkeypatch.setattr(staff_ai, "list_models", limited)
    r = admin.post(f"/staff/ai-keys/{kid}/test").json()
    assert r["ok"] is False and r["key"]["status"] == "rate_limited"


def test_invalid_keys_excluded_from_pool(admin, models_ok, db):
    add(admin)
    row = db.scalar(select(AIKey))
    row.status = "invalid"
    db.commit()
    assert prov.load_keys() == []


def test_env_key_shown_masked(admin, monkeypatch):
    from app.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "ai_api_key", "gsk_envkey_ABCD")
    monkeypatch.setattr(s, "ai_model", "openai/gpt-oss-120b")
    env = admin.get("/staff/ai-keys").json()["env_key"]
    assert env == {"configured": True, "provider": "groq", "model": "openai/gpt-oss-120b",
                   "key_hint": "…ABCD", "paused": False}
