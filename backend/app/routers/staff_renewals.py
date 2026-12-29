"""Renewal work queue and auditable reminder previews."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.models import Customer, Policy, RenewalReminder, StaffUser
from app.ratelimit import client_ip
from app.security import CAN_RENEWALS

router = APIRouter(prefix="/staff/renewals", tags=["staff-renewals"])


def _policy_out(p: Policy, today: date) -> dict:
    days = (p.expiry_date - today).days
    return {"id": p.id, "policy_number": p.policy_number, "customer": p.customer.full_name,
            "phone": p.customer.phone, "email": p.customer.email, "product": p.product.name,
            "expiry_date": p.expiry_date.isoformat(), "days_until_expiry": days,
            "premium": float(p.premium), "status": p.status,
            "renewal_requested": p.renewal_requested_at is not None}


@router.get("")
def list_renewals(
    window: int = Query(90, ge=1, le=365),
    q: str | None = Query(None, max_length=100),
    staff: StaffUser = Depends(CAN_RENEWALS),
    db: Session = Depends(get_db),
):
    today = date.today()
    stmt = (select(Policy).join(Customer, Policy.customer_id == Customer.id)
            .where(Policy.status == "active", Policy.expiry_date >= today,
                   Policy.expiry_date <= today + timedelta(days=window)))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Policy.policy_number.ilike(like), Customer.full_name.ilike(like),
                              Customer.phone.ilike(like), Customer.email.ilike(like)))
    policies = db.scalars(stmt.order_by(Policy.expiry_date, Policy.id).limit(500)).all()
    reminders = db.scalars(select(RenewalReminder).where(
        RenewalReminder.reminder_date >= today - timedelta(days=30)
    ).order_by(RenewalReminder.created_at.desc()).limit(100)).all()
    return {"today": today.isoformat(), "policies": [_policy_out(p, today) for p in policies],
            "reminders": [{"id": r.id, "policy_number": r.policy.policy_number,
                           "customer": r.policy.customer.full_name, "days_before": r.days_before,
                           "reminder_date": r.reminder_date.isoformat(), "delivery": r.delivery,
                           "subject": r.subject, "body": r.body} for r in reminders]}


class PreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days_before: list[int] = Field(default_factory=lambda: [30, 14, 7], max_length=5)


@router.post("/preview")
def generate_previews(body: PreviewInput, request: Request,
                      staff: StaffUser = Depends(CAN_RENEWALS), db: Session = Depends(get_db)):
    today = date.today()
    windows = sorted(set(body.days_before))
    if any(d < 1 or d > 120 for d in windows):
        raise HTTPException(422, "Reminder windows must be between 1 and 120 days")
    created = 0
    for days in windows:
        due = today + timedelta(days=days)
        policies = db.scalars(select(Policy).where(Policy.status == "active", Policy.expiry_date == due)).all()
        for p in policies:
            exists = db.scalar(select(RenewalReminder.id).where(
                RenewalReminder.policy_id == p.id, RenewalReminder.reminder_date == today))
            if exists:
                continue
            customer = p.customer
            subject = f"Your {p.product.name} policy is due for renewal"
            contact = customer.phone or customer.email or "our customer service team"
            text = (f"Hello {customer.full_name}, your policy {p.policy_number} expires on "
                    f"{p.expiry_date.isoformat()}. Please contact {contact} to discuss renewal.")
            db.add(RenewalReminder(policy_id=p.id, reminder_date=today, days_before=days,
                                   channel="email" if customer.email else "manual", subject=subject,
                                   body=text, delivery="preview"))
            created += 1
    audit.record(db, actor_type="staff", actor_id=staff.id, action="renewal.previews_generated",
                 entity_type="renewal_reminder", details={"created": created, "windows": windows},
                 ip_address=client_ip(request))
    db.commit()
    return {"created": created, "message": f"Created {created} reminder preview(s). No messages were sent."}
