"""One customer turn: store the message, let the AI call tools, store the reply."""

import json
import re
import logging
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.ai import documents
from app.ai.knowledge import find_answers, mark_used
from app.ai.prompt import CANT_SENTENCE, build_system_prompt
from app.ai.provider import AIUnavailable, KeyFailure, ToolCall, get_provider
from app.ai.tools import ToolContext, run_tool, tool_schemas
from app.models import Conversation, Message, StaffUser, utcnow
from app.privacy import redact

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4
HISTORY_LIMIT = 40

AI_DOWN_MESSAGE = (
    "Sorry, I'm having trouble replying right now. Please try again in a moment, "
    "or tap \"Talk to a person\" and our team will help you."
)
NO_ANSWER_MESSAGE = (
    "Sorry, I couldn't finish that. Would you like me to connect you to our team?"
)


def _history(db: Session, conv: Conversation) -> list[dict]:
    rows = list(
        db.scalars(
            select(Message).where(Message.conversation_id == conv.id).order_by(Message.id.desc()).limit(HISTORY_LIMIT)
        )
    )[::-1]
    # Never start mid tool-exchange: begin at the first customer message in the window.
    while rows and rows[0].sender != "customer":
        rows.pop(0)

    staff_names: dict[int, str] = {}
    out: list[dict] = []
    for m in rows:
        meta = m.meta or {}
        if m.sender == "customer":
            out.append({"role": "user", "content": m.content})
        elif m.sender == "ai" and meta.get("tool_calls"):
            out.append({"role": "assistant", "content": m.content or None, "tool_calls": meta["tool_calls"]})
        elif m.sender == "ai" and m.content:
            out.append({"role": "assistant", "content": m.content})
        elif m.sender == "tool":
            out.append({"role": "tool", "tool_call_id": meta.get("tool_call_id", ""), "content": m.content})
        elif m.sender == "staff":
            if m.staff_id and m.staff_id not in staff_names:
                s = db.get(StaffUser, m.staff_id)
                staff_names[m.staff_id] = s.name.split()[0] if s else "a staff member"
            who = staff_names.get(m.staff_id or 0, "a staff member")
            out.append({"role": "assistant", "content": f"(Message sent by staff member {who}) {m.content}"})
    return out


def store_customer_message(db: Session, conv: Conversation, text: str) -> Message:
    clean = redact(text.strip())
    msg = Message(conversation_id=conv.id, sender="customer", content=clean.text,
                  meta={"redacted": clean.removed} if clean.changed else None)
    db.add(msg)
    conv.updated_at = utcnow()
    if clean.changed:
        audit.record(db, actor_type="system", action="chat.sensitive_data_removed", entity_type="conversation",
                     entity_id=conv.public_id, details={"types": sorted(set(clean.removed))})
    return msg


def _latest_customer_text(db: Session, conv: Conversation) -> str:
    return db.scalar(
        select(Message.content)
        .where(Message.conversation_id == conv.id, Message.sender == "customer")
        .order_by(Message.id.desc())
        .limit(1)
    ) or ""


ToolCallback = Callable[[ToolCall, dict], None]


# Three or more ellipses in a row. Runs of spaces are collapsed first, so every pattern here
# works in linear time even on hostile input.
_ELLIPSIS_RUN = re.compile(r"(?: ?(?:\u2026|\.\.\.)){3,} ?")


def tidy_reply(text: str) -> str:
    """Clean up a model reply before anyone sees it. Models sometimes emit runs of "... ... ..." or
    stray no-break spaces; if what is left around the fixed can't-confirm sentence is only debris,
    reply with the sentence alone."""
    t = (text or "").replace("\xa0", " ")
    # Keep assistant replies free of dash punctuation and dash bullets. Hyphens
    # inside words, policy numbers and account details are preserved.
    t = t.replace("—", ", ").replace("–", ", ")
    t = re.sub(r"(?m)^\s*-\s+", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = _ELLIPSIS_RUN.sub(" ", t)
    t = re.sub(r" {2,}", " ", t)
    t = t.replace(" \n", "\n").replace("\n ", "\n")
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    if CANT_SENTENCE in t:
        rest = t.replace(CANT_SENTENCE, "")
        if len(re.findall(r"[A-Za-z]", rest)) < 25:
            return CANT_SENTENCE
    return t or NO_ANSWER_MESSAGE


def _converse(provider, system: str, history: list[dict], ctx: ToolContext,
              on_assistant: Callable[[str, list[dict]], None], on_tool: ToolCallback) -> str:
    """Let the model answer, running any tools it asks for. `history` grows in place."""
    for _ in range(MAX_TOOL_ROUNDS + 1):
        turn = provider.complete([{"role": "system", "content": system}, *history], tool_schemas())
        if not turn.tool_calls:
            return tidy_reply(turn.text or "")
        calls_meta = [
            {"id": c.id, "type": "function",
             "function": {"name": c.name, "arguments": c.raw_arguments or json.dumps(c.arguments)}}
            for c in turn.tool_calls
        ]
        history.append({"role": "assistant", "content": turn.text or None, "tool_calls": calls_meta})
        on_assistant(turn.text, calls_meta)
        for c in turn.tool_calls:
            result = run_tool(ctx, c.name, c.arguments)
            history.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(result)})
            on_tool(c, result)
    return NO_ANSWER_MESSAGE


def run_ai_turn(db: Session, conv: Conversation) -> None:
    """Generate the AI's reply to the latest customer message. Commits."""
    provider = get_provider()
    ctx = ToolContext(db=db, conversation=conv)
    question = _latest_customer_text(db, conv)
    matches = find_answers(db, question)
    passages = documents.search(db, question)
    system = build_system_prompt(db, [(m.entry.question, m.entry.answer) for m in matches],
                                 passages=[(x.document, x.page, x.text) for x in passages])

    def on_assistant(text: str, calls_meta: list[dict]) -> None:
        db.add(Message(conversation_id=conv.id, sender="ai", content=text, meta={"tool_calls": calls_meta}))

    def on_tool(c: ToolCall, result: dict) -> None:
        db.add(Message(conversation_id=conv.id, sender="tool", content=json.dumps(result),
                       meta={"tool_call_id": c.id, "name": c.name}))
        # Commit (not just flush) so no write lock is held during the next, possibly slow, AI call.
        db.commit()

    try:
        reply = _converse(provider, system, _history(db, conv), ctx, on_assistant, on_tool)
        meta = {}
        if matches:
            meta["approved_answer_ids"] = [m.entry.id for m in matches]
        if passages:
            meta["document_ids"] = sorted({x.document_id for x in passages})
        db.add(Message(conversation_id=conv.id, sender="ai", content=reply, meta=meta or None))
        mark_used(matches)
        documents.mark_used(db, passages)
    except (AIUnavailable, KeyFailure) as e:
        log.warning("AI unavailable: %s", e)
        db.rollback()
        db.add(Message(conversation_id=conv.id, sender="system", content=AI_DOWN_MESSAGE, meta={"ai_error": True}))
        audit.record(db, actor_type="system", action="ai.unavailable", entity_type="conversation",
                     entity_id=conv.public_id)
    conv.updated_at = utcnow()
    db.commit()


def _step_summary(name: str, result: dict) -> str:
    if "error" in result:
        return f"Problem: {result['error']}"
    if name == "search_documents":
        found = result.get("passages") or []
        if not found:
            return "Searched the documents again: nothing matched"
        pages = ", ".join(f"{p['document']} p.{p['page']}" for p in found)
        return f"Searched the documents again and read: {pages}"
    return str(result.get("message") or "Done")


def preview_reply(db: Session, messages: list[dict], *, use_drafts: bool = False,
                  extra_instructions: str | None = None) -> dict:
    """The admin test screen: answer like the live bot, but save nothing.

    messages: [{"role": "user"|"assistant", "content": str}], ending with the user's question.
    """
    history = [
        {"role": m["role"], "content": redact(m["content"]).text if m["role"] == "user" else m["content"]}
        for m in messages
    ]
    question = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    matches = find_answers(db, question, include_inactive=use_drafts)
    answers = [{"id": m.entry.id, "question": m.entry.question, "active": m.entry.is_active} for m in matches]
    passages = documents.search(db, question, include_drafts=use_drafts)
    passages_out = [{"document": x.document, "page": x.page} for x in passages]
    steps: list[dict] = []
    ctx = ToolContext(db=db, conversation=None, preview=True, use_drafts=use_drafts)

    def on_tool(c: ToolCall, result: dict) -> None:
        steps.append({"tool": c.name, "arguments": c.arguments, "ok": "error" not in result,
                      "summary": _step_summary(c.name, result)})

    try:
        system = build_system_prompt(db, [(m.entry.question, m.entry.answer) for m in matches],
                                     extra_instructions=extra_instructions,
                                     passages=[(x.document, x.page, x.text) for x in passages])
        reply = _converse(get_provider(), system, history, ctx, lambda *_: None, on_tool)
        return {"ok": True, "reply": reply, "steps": steps, "approved_answers": answers, "passages": passages_out}
    except (AIUnavailable, KeyFailure) as e:
        log.warning("AI unavailable on test screen: %s", e)
        return {"ok": False, "reply": None, "error": f"The AI is not available: {e}", "steps": steps,
                "approved_answers": answers, "passages": passages_out}
    finally:
        db.rollback()  # the test screen never changes anything
