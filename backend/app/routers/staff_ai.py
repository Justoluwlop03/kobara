"""Admin: manage AI provider keys (add backups for when one runs out).

Keys are encrypted at rest and never returned: only the last 4 characters.
Every change is audited without the key itself.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.ai.provider import (
    DEFAULT_BASE_URLS,
    KeyFailure,
    _paused,
    base_url_for,
    clear_pause,
    list_models,
)
from app.config import get_settings
from app.crypto import DecryptError, decrypt, encrypt, last4
from app.db import get_db
from app.models import AIKey, StaffUser, utcnow
from app.ratelimit import client_ip, hit
from app.security import ADMIN_ONLY

router = APIRouter(prefix="/staff/ai-keys", tags=["staff-ai-keys"])

PROVIDERS = ("groq", "openai", "custom")


def _out(k: AIKey) -> dict:
    return {
        "id": k.id,
        "label": k.label,
        "provider": k.provider,
        "base_url": k.base_url,
        "model": k.model,
        "key_hint": f"…{k.key_last4}",
        "priority": k.priority,
        "is_active": k.is_active,
        "status": k.status,
        "paused": _paused(f"db:{k.id}"),
        "last_error": k.last_error,
        "last_error_at": k.last_error_at.isoformat() if k.last_error_at else None,
        "cooldown_until": k.cooldown_until.isoformat() if k.cooldown_until else None,
        "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
        "created_at": k.created_at.isoformat(),
    }


def _get(db: Session, key_id: int) -> AIKey:
    k = db.get(AIKey, key_id)
    if not k:
        raise HTTPException(404, "Key not found")
    return k


@router.get("")
def list_keys(user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    s = get_settings()
    keys = db.scalars(select(AIKey).order_by(AIKey.priority, AIKey.id)).all()
    return {
        "env_key": {
            "configured": bool(s.ai_api_key and s.ai_model),
            "provider": s.ai_provider,
            "model": s.ai_model or None,
            "key_hint": f"…{last4(s.ai_api_key)}" if s.ai_api_key else None,
            "paused": _paused("env"),
        },
        "default_model": s.ai_model or None,
        "providers": {p: DEFAULT_BASE_URLS.get(p) for p in PROVIDERS},
        "keys": [_out(k) for k in keys],
    }


class CheckIn(BaseModel):
    provider: str = "groq"
    base_url: str | None = None
    api_key: str = Field(min_length=8, max_length=500)

    @field_validator("provider")
    @classmethod
    def _p(cls, v: str) -> str:
        if v not in PROVIDERS:
            raise ValueError(f"provider must be one of {PROVIDERS}")
        return v

    @field_validator("base_url")
    @classmethod
    def _u(cls, v: str | None) -> str | None:
        if v and not v.startswith("https://"):
            raise ValueError("base_url must start with https://")
        return v or None


def _base(body: CheckIn) -> str:
    if body.provider == "custom" and not body.base_url:
        raise HTTPException(422, "A custom provider needs a base URL")
    return base_url_for(body.provider, body.base_url if body.provider == "custom" else None)


@router.post("/check")
def check_key(body: CheckIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY)):
    """Validate a key before saving it and return the models it can use."""
    hit("ai-key-check", str(user.id), limit=20, window_seconds=300)
    try:
        models = list_models(_base(body), body.api_key.strip())
    except KeyFailure as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True, "models": models}


class AddIn(CheckIn):
    label: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=120)


@router.post("")
def add_key(body: AddIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    hit("ai-key-check", str(user.id), limit=20, window_seconds=300)
    secret = body.api_key.strip()
    try:
        models = list_models(_base(body), secret)
    except KeyFailure as e:
        raise HTTPException(400, f"Key not saved: {e}") from e
    if models and body.model not in models:
        raise HTTPException(400, f"Model '{body.model}' is not available for this key")

    max_priority = db.scalar(select(func.max(AIKey.priority))) or 0
    k = AIKey(
        label=body.label.strip(),
        provider=body.provider,
        base_url=body.base_url if body.provider == "custom" else None,
        model=body.model,
        key_encrypted=encrypt(secret),
        key_last4=last4(secret),
        priority=max_priority + 10,
        status="ok",
        created_by_id=user.id,
    )
    db.add(k)
    db.flush()
    audit.record(db, actor_type="staff", actor_id=user.id, action="ai_key.add", entity_type="ai_key",
                 entity_id=k.id, details={"label": k.label, "provider": k.provider, "model": k.model,
                                          "key_hint": k.key_last4}, ip_address=client_ip(request))
    db.commit()
    return _out(k)


class UpdateIn(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    model: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None


@router.patch("/{key_id}")
def update_key(key_id: int, body: UpdateIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
               db: Session = Depends(get_db)):
    k = _get(db, key_id)
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(k, field, value.strip() if isinstance(value, str) else value)
    if "model" in changes or changes.get("is_active"):
        k.status = "untested" if "model" in changes else k.status
        clear_pause(f"db:{k.id}")
    audit.record(db, actor_type="staff", actor_id=user.id, action="ai_key.update", entity_type="ai_key",
                 entity_id=k.id, details=changes, ip_address=client_ip(request))
    db.commit()
    return _out(k)


@router.post("/{key_id}/test")
def test_key(key_id: int, request: Request, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    hit("ai-key-check", str(user.id), limit=20, window_seconds=300)
    k = _get(db, key_id)
    now = utcnow()
    try:
        secret = decrypt(k.key_encrypted)
        models = list_models(base_url_for(k.provider, k.base_url), secret)
        if models and k.model not in models:
            raise KeyFailure(f"Model '{k.model}' is not available for this key")
        k.status, k.last_error, k.cooldown_until = "ok", None, None
        clear_pause(f"db:{k.id}")
        ok, message = True, "Key works."
    except DecryptError:
        k.status, k.last_error, k.last_error_at = "invalid", "Cannot be decrypted. Delete it and add it again.", now
        ok, message = False, k.last_error
    except KeyFailure as e:
        k.status, k.last_error, k.last_error_at = e.kind, str(e)[:500], now
        ok, message = False, str(e)
    audit.record(db, actor_type="staff", actor_id=user.id, action="ai_key.test", entity_type="ai_key",
                 entity_id=k.id, details={"ok": ok}, ip_address=client_ip(request))
    db.commit()
    return {"ok": ok, "message": message, "key": _out(k)}


class ReorderIn(BaseModel):
    ids: list[int]


@router.post("/reorder")
def reorder(body: ReorderIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    keys = {k.id: k for k in db.scalars(select(AIKey))}
    if sorted(body.ids) != sorted(keys):
        raise HTTPException(422, "Send every key id exactly once")
    for i, key_id in enumerate(body.ids):
        keys[key_id].priority = (i + 1) * 10
    audit.record(db, actor_type="staff", actor_id=user.id, action="ai_key.reorder", entity_type="ai_key",
                 details={"order": body.ids}, ip_address=client_ip(request))
    db.commit()
    return {"ok": True}


@router.delete("/{key_id}")
def delete_key(key_id: int, request: Request, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    k = _get(db, key_id)
    audit.record(db, actor_type="staff", actor_id=user.id, action="ai_key.delete", entity_type="ai_key",
                 entity_id=k.id, details={"label": k.label, "key_hint": k.key_last4}, ip_address=client_ip(request))
    db.delete(k)
    clear_pause(f"db:{key_id}")
    db.commit()
    return {"ok": True}
