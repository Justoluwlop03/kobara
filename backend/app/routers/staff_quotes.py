"""Staff side of quotes and call-backs (the agents' follow-up queue), and the price list admins edit."""

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit, quotes
from app.db import get_db
from app.models import Conversation, Product, QuoteRequest, Rate, StaffUser
from app.ratelimit import client_ip
from app.security import ADMIN_ONLY, CAN_QUOTES

router = APIRouter(prefix="/staff/requests", tags=["staff-requests"])
rates_router = APIRouter(prefix="/staff/rates", tags=["staff-rates"])


def _out(r: QuoteRequest, full: bool = False) -> dict:
    out = {
        "id": r.id,
        "reference": r.reference,
        "kind": r.kind,
        "product": r.product.name if r.product else None,
        "product_code": r.product.code if r.product else None,
        "full_name": r.full_name,
        "phone": r.phone,
        "email": r.email,
        "topic": r.topic,
        "visitor_type": r.visitor_type,
        "estimate": int(r.estimate) if r.estimate is not None else None,
        "status": r.status,
        "assigned_agent": r.assigned_agent.name if r.assigned_agent else None,
        "assigned_agent_id": r.assigned_agent_id,
        "conversation_id": r.conversation_id,
        "created_at": r.created_at.isoformat(),
    }
    if full:
        out.update(details=r.details or {}, breakdown=(r.estimate_breakdown or {}).get("lines", []),
                   missing_rates=(r.estimate_breakdown or {}).get("missing", []), notes=r.notes or "",
                   consent=r.consent_id is not None)
    return out


@router.get("")
def list_requests(
    status: str = Query("open", pattern="^(open|new|contacted|quoted|won|lost|closed|all)$"),
    kind: str | None = Query(None, pattern="^(quote|callback)$"),
    mine: bool = False,
    q: str | None = Query(None, max_length=80),
    staff: StaffUser = Depends(CAN_QUOTES),
    db: Session = Depends(get_db),
):
    stmt = select(QuoteRequest).order_by(QuoteRequest.created_at.desc()).limit(300)
    if status == "open":
        stmt = stmt.where(QuoteRequest.status.in_(("new", "contacted", "quoted")))
    elif status != "all":
        stmt = stmt.where(QuoteRequest.status == status)
    if kind:
        stmt = stmt.where(QuoteRequest.kind == kind)
    if mine:
        stmt = stmt.where(QuoteRequest.assigned_agent_id == staff.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(QuoteRequest.full_name.ilike(like), QuoteRequest.phone.ilike(like),
                              QuoteRequest.reference.ilike(like), QuoteRequest.email.ilike(like)))
    rows = db.scalars(stmt).all()
    counts = dict(db.execute(select(QuoteRequest.status, func.count()).group_by(QuoteRequest.status)).all())
    return {"requests": [_out(r) for r in rows], "counts": counts}


def _get(db: Session, req_id: int) -> QuoteRequest:
    r = db.get(QuoteRequest, req_id)
    if not r:
        raise HTTPException(404, "Request not found")
    return r


@router.get("/{req_id}")
def get_request(req_id: int, staff: StaffUser = Depends(CAN_QUOTES), db: Session = Depends(get_db)):
    r = _get(db, req_id)
    audit.record(db, actor_type="staff", actor_id=staff.id, action="request.viewed", entity_type="quote_request",
                 entity_id=r.reference)
    db.commit()
    return _out(r, full=True)


class RequestUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = Field(default=None, pattern="^(new|contacted|quoted|won|lost|closed)$")
    notes: str | None = Field(default=None, max_length=4000)
    assign_to_me: bool | None = None
    unassign: bool | None = None


@router.patch("/{req_id}")
def update_request(req_id: int, body: RequestUpdate, request: Request, staff: StaffUser = Depends(CAN_QUOTES),
                   db: Session = Depends(get_db)):
    r = _get(db, req_id)
    changes: dict = {}
    if body.status and body.status != r.status:
        changes["status"] = [r.status, body.status]
        r.status = body.status
    if body.notes is not None and body.notes != (r.notes or ""):
        r.notes = body.notes
        changes["notes"] = "edited"
    if body.assign_to_me and r.assigned_agent_id != staff.id:
        changes["assigned"] = staff.id
        r.assigned_agent_id = staff.id
    if body.unassign and r.assigned_agent_id is not None:
        if r.assigned_agent_id != staff.id and staff.role != "admin":
            raise HTTPException(403, "Only the assigned agent or an admin can unassign this request")
        changes["assigned"] = None
        r.assigned_agent_id = None
    if changes:
        audit.record(db, actor_type="staff", actor_id=staff.id, action="request.updated",
                     entity_type="quote_request", entity_id=r.reference, details=changes,
                     ip_address=client_ip(request))
        db.commit()
    return _out(r, full=True)


@router.get("/{req_id}/conversation")
def request_conversation(req_id: int, staff: StaffUser = Depends(CAN_QUOTES), db: Session = Depends(get_db)):
    """The chat a request came from, so the agent can read it before calling."""
    r = _get(db, req_id)
    if not r.conversation_id:
        raise HTTPException(404, "This request has no chat")
    conv = db.get(Conversation, r.conversation_id)
    if not conv:
        raise HTTPException(404, "The chat was deleted")
    msgs = [{"sender": m.sender, "content": m.content, "created_at": m.created_at.isoformat()}
            for m in conv.messages if m.sender in ("customer", "ai", "staff") and m.content]
    return {"conversation_id": conv.id, "messages": msgs}


# ---- Prices (rates) ----------------------------------------------------------------------------


def _rates_payload(db: Session) -> list[dict]:
    out = []
    for p in db.scalars(select(Product).order_by(Product.sort_order, Product.id)):
        if p.code not in quotes.RATE_SCHEMA:
            continue
        current = quotes.rate_values(db, p)
        out.append({
            "product": p.code,
            "name": p.name,
            "missing": quotes.missing_rates(db, p),
            "rates": [
                {"key": key, "label": current[key].label if key in current else label, "unit": unit,
                 "value": format(current[key].value.normalize(), "f") if key in current else None,
                 "plan": key in quotes.HEALTH_PLANS}
                for key, label, unit in quotes.RATE_SCHEMA[p.code]
            ],
        })
    return out


@rates_router.get("")
def get_rates(staff: StaffUser = Depends(CAN_QUOTES), db: Session = Depends(get_db)):
    return {"products": _rates_payload(db)}


class RateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product: str
    key: str
    value: str | None = Field(default=None, max_length=24)  # None or "" = not set (removes the rate)
    label: str | None = Field(default=None, max_length=60)  # health plan names only

    @field_validator("value")
    @classmethod
    def _value(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        try:
            d = Decimal(v.replace(",", ""))
        except InvalidOperation:
            raise ValueError("Enter a number") from None
        if not d.is_finite():
            raise ValueError("Enter a number")
        return str(d)


class RatesIn(BaseModel):
    rates: list[RateIn] = Field(min_length=1, max_length=60)


@rates_router.put("")
def save_rates(body: RatesIn, request: Request, staff: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    products = {p.code: p for p in db.scalars(select(Product))}
    changed = []
    for item in body.rates:
        schema = {k: (label, unit) for k, label, unit in quotes.RATE_SCHEMA.get(item.product, [])}
        if item.product not in products or item.key not in schema:
            raise HTTPException(422, f"Unknown price: {item.product} {item.key}")
        default_label, unit = schema[item.key]
        p = products[item.product]
        row = db.scalar(select(Rate).where(Rate.product_id == p.id, Rate.key == item.key))
        if item.value is None:
            if row is not None:
                db.delete(row)
                changed.append(f"{item.product}.{item.key}=unset")
            continue
        value = Decimal(item.value)
        low, high = quotes.UNIT_LIMITS[unit]
        if not low <= value <= high:
            raise HTTPException(422, f"{default_label}: must be between {low} and {high}")
        label = default_label
        if item.key in quotes.HEALTH_PLANS and item.label:
            if len(item.label) < 2:
                raise HTTPException(422, "Plan names need at least 2 characters")
            label = item.label
        if row is None:
            db.add(Rate(product_id=p.id, key=item.key, label=label, value=value, unit=unit, updated_by_id=staff.id))
            changed.append(f"{item.product}.{item.key}={value}")
        elif row.value != value or row.label != label:
            row.value, row.label, row.updated_by_id = value, label, staff.id
            changed.append(f"{item.product}.{item.key}={value}")
    if changed:
        audit.record(db, actor_type="staff", actor_id=staff.id, action="rates.updated", details={"changed": changed},
                     ip_address=client_ip(request))
    db.commit()
    return {"products": _rates_payload(db)}


class PreviewIn(BaseModel):
    product: str
    details: dict


@rates_router.post("/preview")
def preview_estimate(body: PreviewIn, staff: StaffUser = Depends(CAN_QUOTES), db: Session = Depends(get_db)):
    """Try the calculator with sample details (nothing is saved)."""
    p = db.scalar(select(Product).where(Product.code == body.product))
    if not p:
        raise HTTPException(422, "Unknown product")
    plan_keys = set(quotes.health_plan_names(db, p)) if p.code == "health" else None
    try:
        details = quotes.parse_details(p.code, body.details, plan_keys or None)
    except quotes.QuoteError as e:
        raise HTTPException(422, str(e)) from None
    est = quotes.estimate(db, p, details)
    return {"estimate": int(est.amount) if est.amount is not None else None, "lines": est.lines,
            "missing": est.missing}
