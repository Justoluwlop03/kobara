"""Customer chat API.

The conversation is identified only by a signed, HTTP-only cookie: a browser
can never read or write another customer's conversation by guessing an ID.
State-changing calls must be JSON (forces a CORS preflight, blocking CSRF from
other sites).
"""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from itsdangerous import BadSignature, URLSafeSerializer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.agent import run_ai_turn, store_customer_message
from app.ai.tools import request_handover
from app.config import get_settings
from app.db import get_db
from app.models import Conversation, Message, StaffUser
from app.ratelimit import client_ip, hit
from app.routers.public import load_settings

router = APIRouter(prefix="/chat", tags=["chat"])

CHAT_COOKIE = "kobara_chat"
VISIBLE_SENDERS = ("customer", "ai", "staff", "system")


def _signer() -> URLSafeSerializer:
    return URLSafeSerializer(get_settings().secret_key, salt="kobara-chat")


def _set_cookie(response: Response, conv: Conversation) -> None:
    s = get_settings()
    response.set_cookie(CHAT_COOKIE, _signer().dumps(conv.public_id), httponly=True, secure=s.is_production,
                        samesite="lax", max_age=s.chat_session_days * 86400, path="/")


def _require_json(request: Request) -> None:
    if not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Send JSON")


def _conversation(request: Request, db: Session) -> Conversation | None:
    token = request.cookies.get(CHAT_COOKIE)
    if not token:
        return None
    try:
        public_id = _signer().loads(token)
    except BadSignature:
        return None
    conv = db.scalar(select(Conversation).where(Conversation.public_id == public_id))
    return conv if conv and conv.status == "open" else None


def _require_conversation(request: Request, db: Session) -> Conversation:
    conv = _conversation(request, db)
    if not conv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No active chat. Please start a new one.")
    return conv


def serialize(db: Session, messages: list[Message]) -> list[dict]:
    names: dict[int, str] = {}
    out = []
    for m in messages:
        if m.sender not in VISIBLE_SENDERS or not m.content:
            continue
        item = {"id": m.id, "sender": m.sender, "content": m.content, "created_at": m.created_at.isoformat()}
        if m.sender == "staff" and m.staff_id:
            if m.staff_id not in names:
                s = db.get(StaffUser, m.staff_id)
                names[m.staff_id] = s.name.split()[0] if s else "Staff"
            item["staff_name"] = names[m.staff_id]
        out.append(item)
    return out


def _state(db: Session, conv: Conversation, after_id: int = 0) -> dict:
    msgs = db.scalars(
        select(Message).where(Message.conversation_id == conv.id, Message.id > after_id).order_by(Message.id)
    ).all()
    staff = db.get(StaffUser, conv.assigned_staff_id) if conv.assigned_staff_id else None
    return {
        "mode": conv.mode,
        "staff_name": staff.name.split()[0] if staff else None,
        "messages": serialize(db, list(msgs)),
    }


@router.post("/conversations")
def start_or_resume(request: Request, response: Response, db: Session = Depends(get_db)):
    """Resume the chat in this browser, or start a new one with the welcome message."""
    _require_json(request)
    conv = _conversation(request, db)
    if conv is None:
        hit("chat-start", client_ip(request), limit=20, window_seconds=3600)
        conv = Conversation(public_id=secrets.token_urlsafe(24))
        db.add(conv)
        db.flush()
        welcome = load_settings(db).get("welcome_message") or "Hello! How can I help today?"
        db.add(Message(conversation_id=conv.id, sender="ai", content=welcome))
        db.commit()
    _set_cookie(response, conv)
    return _state(db, conv)


@router.get("/messages")
def poll(request: Request, after: int = 0, db: Session = Depends(get_db)):
    """New messages since `after` (used to show live staff replies)."""
    conv = _require_conversation(request, db)
    return _state(db, conv, after)


class SendIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    after: int = 0  # last message id the browser already has


@router.post("/messages")
def send(body: SendIn, request: Request, db: Session = Depends(get_db)):
    _require_json(request)
    conv = _require_conversation(request, db)
    hit("chat-ip", client_ip(request), limit=40, window_seconds=60)
    hit("chat-conv", conv.public_id, limit=15, window_seconds=60)
    text = body.content.strip()
    if not text:
        raise HTTPException(422, "Message is empty")

    store_customer_message(db, conv, text)
    db.commit()
    if conv.mode == "ai":
        run_ai_turn(db, conv)
    db.refresh(conv)
    return _state(db, conv, body.after)


class HandoverIn(BaseModel):
    after: int = 0


@router.post("/handover")
def customer_handover(body: HandoverIn, request: Request, db: Session = Depends(get_db)):
    """The 'Talk to a person' button: works even when the AI is down."""
    _require_json(request)
    conv = _require_conversation(request, db)
    hours = load_settings(db).get("working_hours", "working hours")
    if conv.mode != "staff":
        request_handover(db, conv, reason="customer asked for a person", summary="", actor_type="customer")
        db.add(Message(conversation_id=conv.id, sender="system",
                       content=f"Our team will reply here during {hours}. You can keep this page open or come back later."))
        db.commit()
    return _state(db, conv, body.after)
