"""Admin: train the assistant.

- Approved answers: the company's own answers to common questions.
- Unanswered questions: what the bot could not answer, to turn into approved answers.
- Documents: upload PDFs (policies, product guides, company info). New uploads are drafts: test,
  then publish. The bot only uses published documents with customers.
- Company instructions: tone and house rules, added below the fixed safety rules.
- Test: ask the bot privately (optionally using drafts). Nothing is saved.

The fixed rules in app/ai/prompt.py cannot be edited here, on purpose.
"""

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.ai import documents
from app.ai.agent import preview_reply
from app.ai.prompt import EXTRA_INSTRUCTIONS_KEY, EXTRA_INSTRUCTIONS_MAX
from app.config import get_settings
from app.db import get_db
from app.models import (
    PRODUCT_CODES,
    AppSetting,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeEntry,
    Message,
    StaffUser,
    utcnow,
)
from app.ratelimit import client_ip, hit
from app.security import ADMIN_ONLY

router = APIRouter(prefix="/staff/training", tags=["staff-training"])

# The assistant's fixed "can't answer" sentence. Older chats used "...from our policy documents".
UNANSWERED_MARKS = ("confirm that from our documents", "confirm that from our policy documents")


def _iso(dt):
    return dt.isoformat() if dt else None


def _name(db: Session, staff_id: int | None) -> str | None:
    if not staff_id:
        return None
    u = db.get(StaffUser, staff_id)
    return u.name if u else None


def _log(db: Session, request: Request, user: StaffUser, action: str, entity_type: str, entity_id=None,
         details: dict | None = None) -> None:
    audit.record(db, actor_type="staff", actor_id=user.id, action=action, entity_type=entity_type,
                 entity_id=entity_id, details=details, ip_address=client_ip(request))


# ---- Approved answers ----------------------------------------------------------------


def _answer_out(e: KnowledgeEntry) -> dict:
    return {
        "id": e.id,
        "question": e.question,
        "answer": e.answer,
        "keywords": e.keywords or "",
        "product": e.product,
        "is_active": e.is_active,
        "times_used": e.times_used,
        "last_used_at": _iso(e.last_used_at),
        "updated_at": _iso(e.updated_at or e.created_at),
    }


def _check_product(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    if v not in PRODUCT_CODES:
        raise ValueError(f"product must be one of {PRODUCT_CODES}")
    return v


class AnswerIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    answer: str = Field(min_length=1, max_length=2000)
    keywords: str = Field(default="", max_length=300)
    product: str | None = None
    is_active: bool = True
    source_message_id: int | None = None

    @field_validator("product")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return _check_product(v)


class AnswerPatch(BaseModel):
    question: str | None = Field(default=None, min_length=3, max_length=300)
    answer: str | None = Field(default=None, min_length=1, max_length=2000)
    keywords: str | None = Field(default=None, max_length=300)
    product: str | None = None
    is_active: bool | None = None

    @field_validator("product")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return _check_product(v)


@router.get("/answers")
def list_answers(user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    rows = db.scalars(select(KnowledgeEntry).order_by(KnowledgeEntry.id.desc())).all()
    return {"answers": [_answer_out(e) for e in rows]}


@router.post("/answers")
def add_answer(body: AnswerIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
               db: Session = Depends(get_db)):
    e = KnowledgeEntry(
        question=body.question.strip(), answer=body.answer.strip(), keywords=body.keywords.strip() or None,
        product=body.product, is_active=body.is_active, source_message_id=body.source_message_id,
        created_by_id=user.id,
    )
    db.add(e)
    db.flush()
    _log(db, request, user, "training.answer_add", "knowledge_entry", e.id, {"question": e.question})
    db.commit()
    return _answer_out(e)


@router.patch("/answers/{entry_id}")
def update_answer(entry_id: int, body: AnswerPatch, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                  db: Session = Depends(get_db)):
    e = db.get(KnowledgeEntry, entry_id)
    if not e:
        raise HTTPException(404, "Answer not found")
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if isinstance(value, str):
            value = value.strip() or (None if field in ("keywords", "product") else value)
        setattr(e, field, value)
    e.updated_at = utcnow()
    _log(db, request, user, "training.answer_update", "knowledge_entry", e.id, {"fields": sorted(changes)})
    db.commit()
    return _answer_out(e)


@router.delete("/answers/{entry_id}")
def delete_answer(entry_id: int, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                  db: Session = Depends(get_db)):
    e = db.get(KnowledgeEntry, entry_id)
    if not e:
        raise HTTPException(404, "Answer not found")
    _log(db, request, user, "training.answer_delete", "knowledge_entry", e.id, {"question": e.question})
    db.delete(e)
    db.commit()
    return {"ok": True}


# ---- Unanswered questions -------------------------------------------------------------


@router.get("/gaps")
def list_gaps(user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    """Recent customer questions the bot answered with "I can't confirm that..."."""
    replies = db.scalars(
        select(Message)
        .where(Message.sender == "ai", or_(*(Message.content.ilike(f"%{m}%") for m in UNANSWERED_MARKS)))
        .order_by(Message.id.desc())
        .limit(300)
    ).all()
    fixed = set(db.scalars(select(KnowledgeEntry.source_message_id).where(
        KnowledgeEntry.source_message_id.is_not(None))))
    out = []
    for r in replies:
        if r.id in fixed or (r.meta or {}).get("gap_dismissed"):
            continue
        q = db.scalar(
            select(Message)
            .where(Message.conversation_id == r.conversation_id, Message.sender == "customer", Message.id < r.id)
            .order_by(Message.id.desc())
            .limit(1)
        )
        if q is None:
            continue
        out.append({"message_id": r.id, "question": q.content, "asked_at": _iso(q.created_at)})
        if len(out) >= 50:
            break
    return {"gaps": out}


@router.post("/gaps/{message_id}/dismiss")
def dismiss_gap(message_id: int, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                db: Session = Depends(get_db)):
    m = db.get(Message, message_id)
    if not m or m.sender != "ai":
        raise HTTPException(404, "Not found")
    m.meta = {**(m.meta or {}), "gap_dismissed": True}
    _log(db, request, user, "training.gap_dismiss", "message", m.id)
    db.commit()
    return {"ok": True}


# ---- Documents (uploaded PDFs) -------------------------------------------------------------


def _doc_out(db: Session, d: KnowledgeDocument) -> dict:
    return {
        "id": d.id,
        "title": d.title,
        "filename": d.filename,
        "file_size": d.file_size,
        "pages": d.pages,
        "passages": db.scalar(select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == d.id)),
        "text_chars": d.text_chars,
        "product": d.product,
        "status": d.status,
        "uploaded_at": _iso(d.created_at),
        "uploaded_by": _name(db, d.uploaded_by_id),
        "published_at": _iso(d.published_at),
        "published_by": _name(db, d.published_by_id),
        "times_used": d.times_used,
        "last_used_at": _iso(d.last_used_at),
    }


def _doc(db: Session, doc_id: int) -> KnowledgeDocument:
    d = db.get(KnowledgeDocument, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    return d


@router.get("/documents")
def list_documents(user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    rows = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.id.desc())).all()
    return {"documents": [_doc_out(db, d) for d in rows],
            "max_mb": get_settings().max_document_mb}


@router.post("/documents")
def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default="", max_length=200),
    product: str = Form(default=""),
    user: StaffUser = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
):
    hit("training-upload", str(user.id), limit=30, window_seconds=3600)
    try:
        product_code = _check_product(product)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    limit = get_settings().max_document_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    name = file.filename or "document.pdf"
    try:
        doc = documents.ingest_pdf(db, data, filename=name, title=title.strip() or Path(name).stem,
                                   product=product_code, user_id=user.id)
    except documents.DocumentError as e:
        db.rollback()
        raise HTTPException(400, str(e)) from e
    _log(db, request, user, "training.document_upload", "knowledge_document", doc.id,
         {"title": doc.title, "filename": doc.filename, "pages": doc.pages, "size": doc.file_size})
    db.commit()  # the file is stored in the same transaction, so a failed commit leaves nothing behind
    return _doc_out(db, doc)


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    """The text the bot reads, passage by passage, so an admin can check the PDF was read well."""
    d = _doc(db, doc_id)
    return {**_doc_out(db, d),
            "passages_text": [{"page": c.page, "text": c.text} for c in d.chunks]}


@router.get("/documents/{doc_id}/file")
def download_document(doc_id: int, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    d = _doc(db, doc_id)
    data = documents.read_file(db, d)
    if data is None:
        raise HTTPException(404, "The stored file is missing")
    # RFC 5987 filename*, so names with spaces or non-ASCII characters download correctly.
    disposition = f"attachment; filename*=UTF-8''{quote(d.filename)}"
    return Response(data, media_type="application/pdf",
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
                             "Content-Disposition": disposition})


class DocumentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    product: str | None = None

    @field_validator("product")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return _check_product(v)


@router.patch("/documents/{doc_id}")
def update_document(doc_id: int, body: DocumentPatch, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                    db: Session = Depends(get_db)):
    d = _doc(db, doc_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes and changes["title"]:
        d.title = changes["title"].strip()
    if "product" in changes:
        d.product = changes["product"]
    _log(db, request, user, "training.document_update", "knowledge_document", d.id, changes)
    db.commit()
    return _doc_out(db, d)


@router.post("/documents/{doc_id}/publish")
def publish_document(doc_id: int, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                     db: Session = Depends(get_db)):
    d = _doc(db, doc_id)
    d.status, d.published_by_id, d.published_at = "published", user.id, utcnow()
    _log(db, request, user, "training.document_publish", "knowledge_document", d.id, {"title": d.title})
    db.commit()
    return _doc_out(db, d)


@router.post("/documents/{doc_id}/unpublish")
def unpublish_document(doc_id: int, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                       db: Session = Depends(get_db)):
    d = _doc(db, doc_id)
    d.status = "draft"
    _log(db, request, user, "training.document_unpublish", "knowledge_document", d.id, {"title": d.title})
    db.commit()
    return _doc_out(db, d)


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                    db: Session = Depends(get_db)):
    d = _doc(db, doc_id)
    _log(db, request, user, "training.document_delete", "knowledge_document", d.id,
         {"title": d.title, "filename": d.filename})
    # One statement for the passages: a long PDF has thousands of them.
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == d.id))
    documents.delete_file(db, d)
    db.delete(d)
    db.commit()
    return {"ok": True}


# ---- Company instructions -----------------------------------------------------------------


class InstructionsIn(BaseModel):
    text: str = Field(max_length=EXTRA_INSTRUCTIONS_MAX)


@router.get("/instructions")
def get_instructions(user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    row = db.get(AppSetting, EXTRA_INSTRUCTIONS_KEY)
    return {"text": row.value if row else "", "max_length": EXTRA_INSTRUCTIONS_MAX,
            "updated_at": _iso(row.updated_at) if row else None}


@router.put("/instructions")
def save_instructions(body: InstructionsIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                      db: Session = Depends(get_db)):
    row = db.get(AppSetting, EXTRA_INSTRUCTIONS_KEY)
    text = body.text.strip()
    if row is None:
        row = AppSetting(key=EXTRA_INSTRUCTIONS_KEY, value=text)
        db.add(row)
    else:
        row.value = text
    _log(db, request, user, "training.instructions_save", "setting", EXTRA_INSTRUCTIONS_KEY,
         {"length": len(text)})
    db.commit()
    return {"text": row.value, "max_length": EXTRA_INSTRUCTIONS_MAX, "updated_at": _iso(row.updated_at)}


# ---- Test the bot ---------------------------------------------------------------------------


class TestMessage(BaseModel):
    role: str
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("role")
    @classmethod
    def _r(cls, v: str) -> str:
        if v not in ("user", "assistant"):
            raise ValueError("role must be user or assistant")
        return v


class TestIn(BaseModel):
    messages: list[TestMessage] = Field(min_length=1, max_length=12)
    use_drafts: bool = False
    instructions: str | None = Field(default=None, max_length=EXTRA_INSTRUCTIONS_MAX)

    @model_validator(mode="after")
    def _ends_with_user(self):
        if self.messages[-1].role != "user":
            raise ValueError("The last message must be the question")
        return self


@router.post("/test")
def test_bot(body: TestIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    hit("training-test", str(user.id), limit=30, window_seconds=300)
    result = preview_reply(db, [m.model_dump() for m in body.messages], use_drafts=body.use_drafts,
                           extra_instructions=body.instructions)
    _log(db, request, user, "training.test", "assistant", None,
         {"use_drafts": body.use_drafts, "ok": result["ok"]})
    db.commit()
    return result
