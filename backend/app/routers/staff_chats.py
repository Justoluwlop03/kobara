"""Staff side of conversations: list, read, take over, reply live, hand back."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.models import Conversation, Message, StaffUser, utcnow
from app.ratelimit import client_ip
from app.routers.public import load_settings
from app.security import CAN_CHATS

router = APIRouter(prefix="/staff/conversations", tags=["staff-chats"])


def _get(db: Session, conv_id: int) -> Conversation:
    conv = db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv


def _summary(db: Session, c: Conversation) -> dict:
    last = db.scalar(
        select(Message)
        .where(Message.conversation_id == c.id, Message.sender.in_(("customer", "ai", "staff")), Message.content != "")
        .order_by(Message.id.desc())
        .limit(1)
    )
    count = db.scalar(select(func.count(Message.id)).where(Message.conversation_id == c.id,
                                                           Message.sender == "customer")) or 0
    return {
        "id": c.id,
        "mode": c.mode,
        "status": c.status,
        "waiting": c.mode == "staff" and c.assigned_staff_id is None,
        "assigned_staff": c.assigned_staff.name if c.assigned_staff else None,
        "assigned_staff_id": c.assigned_staff_id,
        "handover_reason": c.handover_reason,
        "handover_summary": c.handover_summary,
        "visitor_type": c.visitor_type,
        "verified": c.verified_customer_id is not None,
        "customer_messages": count,
        "last_message": (last.content[:140] if last else ""),
        "updated_at": c.updated_at.isoformat(),
        "created_at": c.created_at.isoformat(),
    }


@router.get("")
def list_conversations(
    filter: str = Query("active", pattern="^(waiting|mine|active|all)$"),
    visitor: str | None = Query(None, pattern="^(customer|prospect|investor|other|unknown)$"),
    staff: StaffUser = Depends(CAN_CHATS),
    db: Session = Depends(get_db),
):
    stmt = select(Conversation).order_by(Conversation.updated_at.desc()).limit(200)
    if visitor == "unknown":
        stmt = stmt.where(Conversation.visitor_type.is_(None))
    elif visitor:
        stmt = stmt.where(Conversation.visitor_type == visitor)
    if filter == "waiting":
        stmt = stmt.where(Conversation.mode == "staff", Conversation.assigned_staff_id.is_(None))
    elif filter == "mine":
        stmt = stmt.where(Conversation.assigned_staff_id == staff.id)
    elif filter == "active":
        stmt = stmt.where(Conversation.status == "open")
    rows = db.scalars(stmt).all()
    # Hide chats where the customer never typed anything (just opened the widget).
    return [s for s in (_summary(db, c) for c in rows) if s["customer_messages"] > 0 or s["mode"] == "staff"]


class VisitorIn(BaseModel):
    visitor_type: str | None = Field(default=None, pattern="^(customer|prospect|investor|other)$")


@router.put("/{conv_id}/visitor-type")
def set_visitor_type(conv_id: int, body: VisitorIn, request: Request, staff: StaffUser = Depends(CAN_CHATS),
                     db: Session = Depends(get_db)):
    """Staff can correct who the visitor is (the assistant's guess can be wrong)."""
    conv = _get(db, conv_id)
    before = conv.visitor_type
    conv.visitor_type = body.visitor_type
    audit.record(db, actor_type="staff", actor_id=staff.id, action="chat.visitor_type_set",
                 entity_type="conversation", entity_id=conv.id,
                 details={"from": before, "to": body.visitor_type}, ip_address=client_ip(request))
    db.commit()
    return _summary(db, conv)


@router.get("/{conv_id}")
def get_conversation(conv_id: int, staff: StaffUser = Depends(CAN_CHATS), db: Session = Depends(get_db)):
    conv = _get(db, conv_id)
    names = {s.id: s.name for s in db.scalars(select(StaffUser))}
    messages = []
    for m in conv.messages:
        meta = m.meta or {}
        if m.sender == "tool":
            messages.append({"id": m.id, "sender": "tool", "content": f"Tool result: {meta.get('name', '')}",
                             "created_at": m.created_at.isoformat()})
        elif m.sender == "ai" and meta.get("tool_calls"):
            names_called = ", ".join(tc["function"]["name"] for tc in meta["tool_calls"])
            messages.append({"id": m.id, "sender": "tool", "content": f"AI called: {names_called}",
                             "created_at": m.created_at.isoformat()})
            if m.content:
                messages.append({"id": m.id, "sender": "ai", "content": m.content,
                                 "created_at": m.created_at.isoformat()})
        elif m.content:
            messages.append({"id": m.id, "sender": m.sender, "content": m.content,
                             "staff_name": names.get(m.staff_id) if m.staff_id else None,
                             "created_at": m.created_at.isoformat()})
    return {**_summary(db, conv), "messages": messages}


def _first(name: str) -> str:
    return name.split()[0]


@router.post("/{conv_id}/takeover")
def take_over(conv_id: int, request: Request, staff: StaffUser = Depends(CAN_CHATS), db: Session = Depends(get_db)):
    conv = _get(db, conv_id)
    if conv.assigned_staff_id and conv.assigned_staff_id != staff.id and staff.role != "admin":
        raise HTTPException(409, "Another staff member is already handling this chat")
    if conv.assigned_staff_id != staff.id:
        company = load_settings(db).get("company_name", "our team")
        conv.mode = "staff"
        conv.assigned_staff_id = staff.id
        conv.updated_at = utcnow()
        db.add(Message(conversation_id=conv.id, sender="system",
                       content=f"{_first(staff.name)} from {company} has joined the chat."))
        audit.record(db, actor_type="staff", actor_id=staff.id, action="chat.takeover", entity_type="conversation",
                     entity_id=conv.id, ip_address=client_ip(request))
        db.commit()
    return {"ok": True}


class ReplyIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


@router.post("/{conv_id}/messages")
def reply(conv_id: int, body: ReplyIn, request: Request, staff: StaffUser = Depends(CAN_CHATS),
          db: Session = Depends(get_db)):
    conv = _get(db, conv_id)
    if conv.mode != "staff" or conv.assigned_staff_id != staff.id:
        raise HTTPException(409, "Take over the chat before replying")
    text = body.content.strip()
    if not text:
        raise HTTPException(422, "Message is empty")
    db.add(Message(conversation_id=conv.id, sender="staff", staff_id=staff.id, content=text))
    conv.updated_at = utcnow()
    audit.record(db, actor_type="staff", actor_id=staff.id, action="chat.staff_reply", entity_type="conversation",
                 entity_id=conv.id, ip_address=client_ip(request))
    db.commit()
    return {"ok": True}


@router.post("/{conv_id}/handback")
def hand_back(conv_id: int, request: Request, staff: StaffUser = Depends(CAN_CHATS), db: Session = Depends(get_db)):
    conv = _get(db, conv_id)
    if conv.mode != "staff":
        return {"ok": True}
    if conv.assigned_staff_id not in (None, staff.id) and staff.role != "admin":
        raise HTTPException(409, "Only the staff member handling this chat can hand it back")
    assistant = load_settings(db).get("assistant_name", "our assistant")
    conv.mode = "ai"
    conv.assigned_staff_id = None
    conv.handover_reason = None
    conv.updated_at = utcnow()
    db.add(Message(conversation_id=conv.id, sender="system",
                   content=f"You're now chatting with {assistant} (AI) again."))
    audit.record(db, actor_type="staff", actor_id=staff.id, action="chat.handback", entity_type="conversation",
                 entity_id=conv.id, ip_address=client_ip(request))
    db.commit()
    return {"ok": True}


@router.post("/{conv_id}/close")
def close(conv_id: int, request: Request, staff: StaffUser = Depends(CAN_CHATS), db: Session = Depends(get_db)):
    conv = _get(db, conv_id)
    conv.status = "closed"
    conv.updated_at = utcnow()
    audit.record(db, actor_type="staff", actor_id=staff.id, action="chat.close", entity_type="conversation",
                 entity_id=conv.id, ip_address=client_ip(request))
    db.commit()
    return {"ok": True}
