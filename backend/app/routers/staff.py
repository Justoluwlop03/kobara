"""Staff dashboard endpoints (Phase 1: overview, audit log, demo reset)."""

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.db import get_db
from app.models import AuditLog, Claim, Conversation, KnowledgeDocument, Policy, QuoteRequest, StaffUser
from app.ratelimit import client_ip
from app.security import ADMIN_ONLY, current_staff
from app.seed.seed import reset_demo_data

router = APIRouter(prefix="/staff", tags=["staff"])

OPEN_CLAIM_STATUSES = ("submitted", "under_review", "more_info_needed")


@router.get("/overview")
def overview(user: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    today = date.today()
    now = datetime.now(timezone.utc)

    def count(stmt) -> int:
        return db.scalar(stmt) or 0

    open_claims = db.scalars(select(Claim).where(Claim.status.in_(OPEN_CLAIM_STATUSES))).all()

    def age_days(c: Claim) -> int:
        n = c.notified_at if c.notified_at.tzinfo else c.notified_at.replace(tzinfo=timezone.utc)
        return (now - n).days

    return {
        "new_quotes": count(select(func.count(QuoteRequest.id)).where(QuoteRequest.status == "new")),
        "open_claims": len(open_claims),
        # NIIRA 2025: admitted claims must be settled within 60 days of notification.
        "claims_over_45_days": sum(1 for c in open_claims if age_days(c) >= 45),
        "expiring_30_days": count(
            select(func.count(Policy.id)).where(
                Policy.status == "active",
                Policy.expiry_date >= today,
                Policy.expiry_date <= today + timedelta(days=30),
            )
        ),
        "chats_waiting_for_staff": count(
            select(func.count(Conversation.id)).where(Conversation.mode == "staff", Conversation.status == "open")
        ),
        "active_policies": count(select(func.count(Policy.id)).where(Policy.status == "active")),
        # The assistant answers only from published documents: say so loudly when there are none.
        "published_documents": count(
            select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.status == "published")
        ),
        "draft_documents": count(select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.status == "draft")),
    }


@router.get("/audit-log")
def audit_log(
    user: StaffUser = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    action: str | None = None,
):
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    rows = db.scalars(stmt.offset(offset).limit(limit)).all()
    staff_names = {s.id: s.name for s in db.scalars(select(StaffUser))}
    return [
        {
            "id": r.id,
            "created_at": r.created_at.isoformat(),
            "actor_type": r.actor_type,
            "actor": staff_names.get(int(r.actor_id)) if r.actor_type == "staff" and r.actor_id else r.actor_id,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details,
            "ip_address": r.ip_address,
        }
        for r in rows
    ]


@router.post("/demo/reset")
def reset_demo(request: Request, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    if not get_settings().demo_mode:
        raise HTTPException(403, "Reset is only available in demo mode")
    reset_demo_data(db)
    audit.record(db, actor_type="staff", actor_id=user.id, action="demo.reset", ip_address=client_ip(request))
    db.commit()
    return {"ok": True}
