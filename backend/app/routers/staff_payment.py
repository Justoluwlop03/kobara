"""Admin-managed bank details with explicit approval before AI disclosure."""

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.models import AppSetting, StaffUser
from app.ratelimit import client_ip
from app.security import ADMIN_ONLY

router = APIRouter(prefix="/staff/payment-details", tags=["staff-payment-details"])
DRAFT_KEY = "payment_bank_draft"
APPROVED_KEY = "payment_bank_approved"
APPROVED_BY_KEY = "payment_bank_approved_by"
APPROVED_AT_KEY = "payment_bank_approved_at"


def _get(db: Session, key: str) -> str:
    row = db.get(AppSetting, key)
    return row.value if row else ""


def _set(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def _details(raw: str) -> dict:
    try:
        value = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


@router.get("")
def get_payment_details(admin: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    return {"draft": _details(_get(db, DRAFT_KEY)), "approved": _details(_get(db, APPROVED_KEY)),
            "approved_by": _get(db, APPROVED_BY_KEY) or None, "approved_at": _get(db, APPROVED_AT_KEY) or None}


class BankDetailsIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    bank_name: str = Field(min_length=2, max_length=120)
    account_name: str = Field(min_length=2, max_length=160)
    account_number: str = Field(min_length=6, max_length=34, pattern=r"^[A-Za-z0-9 -]+$")
    payment_instructions: str = Field(default="", max_length=500)


@router.put("")
def save_draft(body: BankDetailsIn, request: Request, admin: StaffUser = Depends(ADMIN_ONLY),
               db: Session = Depends(get_db)):
    data = body.model_dump()
    _set(db, DRAFT_KEY, json.dumps(data))
    # Any edit suspends disclosure until an admin explicitly approves the latest draft.
    _set(db, APPROVED_KEY, "")
    _set(db, APPROVED_BY_KEY, "")
    _set(db, APPROVED_AT_KEY, "")
    audit.record(db, actor_type="staff", actor_id=admin.id, action="payment_details.draft_saved",
                 entity_type="payment_details", details={"fields": list(data)}, ip_address=client_ip(request))
    db.commit()
    return {"draft": data, "approved": {}, "approved_by": None, "approved_at": None}


@router.post("/approve")
def approve_draft(request: Request, admin: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    draft_raw = _get(db, DRAFT_KEY)
    draft = _details(draft_raw)
    if not all(str(draft.get(k, "")).strip() for k in ("bank_name", "account_name", "account_number")):
        raise HTTPException(409, "Save complete bank details before approving them.")
    _set(db, APPROVED_KEY, json.dumps(draft))
    _set(db, APPROVED_BY_KEY, admin.name)
    _set(db, APPROVED_AT_KEY, datetime.now(timezone.utc).isoformat())
    audit.record(db, actor_type="staff", actor_id=admin.id, action="payment_details.approved",
                 entity_type="payment_details", details={"bank_name": draft["bank_name"]},
                 ip_address=client_ip(request))
    db.commit()
    return {"draft": draft, "approved": draft, "approved_by": admin.name, "approved_at": _get(db, APPROVED_AT_KEY)}
