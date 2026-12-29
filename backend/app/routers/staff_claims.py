"""Staff claim review queue and claim history."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.models import Claim, ClaimEvent, Customer, Policy, StaffUser
from app.ratelimit import client_ip
from app.security import CAN_CLAIMS

router = APIRouter(prefix="/staff/claims", tags=["staff-claims"])
STATUSES = ("submitted", "under_review", "more_info_needed", "approved", "rejected", "paid")
OPEN = ("submitted", "under_review", "more_info_needed")


def _claim(db: Session, claim_id: int) -> Claim:
    row = db.get(Claim, claim_id)
    if row is None:
        raise HTTPException(404, "Claim not found")
    return row


def _out(c: Claim, full: bool = False) -> dict:
    out = {
        "id": c.id,
        "claim_number": c.claim_number,
        "customer": c.customer.full_name,
        "phone": c.customer.phone,
        "policy_number": c.policy.policy_number,
        "product": c.policy.product.name,
        "incident_date": c.incident_date.isoformat() if c.incident_date else None,
        "notified_at": c.notified_at.isoformat(),
        "status": c.status,
        "estimated_loss": float(c.estimated_loss) if c.estimated_loss is not None else None,
        "assigned_officer": c.assigned_officer.name if c.assigned_officer else None,
        "assigned_officer_id": c.assigned_officer_id,
        "updated_at": c.updated_at.isoformat(),
    }
    if full:
        out.update(
            location=c.location,
            description=c.description,
            details=c.details or {},
            files=[{"id": f.id, "name": f.original_name, "content_type": f.content_type,
                    "size_bytes": f.size_bytes, "status": f.status} for f in c.files],
            events=[{"id": e.id, "from_status": e.from_status, "to_status": e.to_status,
                     "note": e.note, "actor": e.staff.name if e.staff else ("Customer" if e.actor_type == "customer" else "System"),
                     "created_at": e.created_at.isoformat()} for e in c.events],
        )
    return out


@router.get("")
def list_claims(
    status: str = Query("open", pattern="^(open|submitted|under_review|more_info_needed|approved|rejected|paid|all)$"),
    mine: bool = False,
    q: str | None = Query(None, max_length=100),
    staff: StaffUser = Depends(CAN_CLAIMS),
    db: Session = Depends(get_db),
):
    stmt = select(Claim).join(Customer, Claim.customer_id == Customer.id).join(Policy, Claim.policy_id == Policy.id)
    if status == "open":
        stmt = stmt.where(Claim.status.in_(OPEN))
    elif status != "all":
        stmt = stmt.where(Claim.status == status)
    if mine:
        stmt = stmt.where(Claim.assigned_officer_id == staff.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Claim.claim_number.ilike(like), Customer.full_name.ilike(like),
                              Customer.phone.ilike(like), Policy.policy_number.ilike(like)))
    rows = db.scalars(stmt.order_by(Claim.updated_at.desc()).limit(300)).all()
    counts = dict(db.execute(select(Claim.status, func.count()).group_by(Claim.status)).all())
    return {"claims": [_out(c) for c in rows], "counts": counts}


@router.get("/{claim_id}")
def get_claim(claim_id: int, staff: StaffUser = Depends(CAN_CLAIMS), db: Session = Depends(get_db)):
    c = _claim(db, claim_id)
    audit.record(db, actor_type="staff", actor_id=staff.id, action="claim.viewed",
                 entity_type="claim", entity_id=c.claim_number)
    db.commit()
    return _out(c, full=True)


class ClaimUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str | None = Field(default=None, pattern="^(submitted|under_review|more_info_needed|approved|rejected|paid)$")
    note: str | None = Field(default=None, max_length=4000)
    assign_to_me: bool = False
    unassign: bool = False


@router.patch("/{claim_id}")
def update_claim(claim_id: int, body: ClaimUpdate, request: Request,
                 staff: StaffUser = Depends(CAN_CLAIMS), db: Session = Depends(get_db)):
    c = _claim(db, claim_id)
    changes: dict = {}
    old_status = c.status
    if body.status is not None and body.status != c.status:
        changes["status"] = [c.status, body.status]
        c.status = body.status
    if body.assign_to_me and c.assigned_officer_id != staff.id:
        changes["assigned_officer_id"] = [c.assigned_officer_id, staff.id]
        c.assigned_officer_id = staff.id
    if body.unassign and c.assigned_officer_id is not None:
        if c.assigned_officer_id != staff.id and staff.role != "admin":
            raise HTTPException(403, "Only the assigned officer or an admin can unassign this claim")
        changes["assigned_officer_id"] = [c.assigned_officer_id, None]
        c.assigned_officer_id = None
    note = body.note.strip() if body.note else None
    if note:
        db.add(ClaimEvent(claim_id=c.id, from_status=old_status if c.status != old_status else None,
                          to_status=c.status, note=note, actor_type="staff", staff_id=staff.id))
        changes["note_added"] = True
    elif c.status != old_status:
        db.add(ClaimEvent(claim_id=c.id, from_status=old_status, to_status=c.status,
                          actor_type="staff", staff_id=staff.id))
    elif "assigned_officer_id" in changes:
        assignment_note = "Claim assigned to this staff member" if c.assigned_officer_id == staff.id else "Claim unassigned"
        db.add(ClaimEvent(claim_id=c.id, from_status=None, to_status=c.status,
                          note=assignment_note, actor_type="staff", staff_id=staff.id))
    if changes:
        c.updated_at = datetime.now(timezone.utc)
        audit.record(db, actor_type="staff", actor_id=staff.id, action="claim.updated",
                     entity_type="claim", entity_id=c.claim_number, details=changes,
                     ip_address=client_ip(request))
        db.commit()
        db.refresh(c)
    return _out(c, full=True)
