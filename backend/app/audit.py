"""Audit log helper. Every staff action and every AI tool call goes through here.

Never pass one-time codes, passwords or tokens in `details`: they are scrubbed
defensively anyway.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog

_SECRET_KEYS = {"code", "otp", "password", "password_hash", "token", "csrf", "secret", "api_key", "authorization"}


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("[redacted]" if k.lower() in _SECRET_KEYS else _scrub(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def record(
    db: Session,
    *,
    actor_type: str,
    action: str,
    actor_id: str | int | None = None,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=str(actor_id) if actor_id is not None else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=_scrub(details) if details else None,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
