"""Admin training: approved answers, unanswered questions, document drafts, instructions, test screen."""

import io

from sqlalchemy import func, select

from app.ai.knowledge import find_answers
from app.ai import documents
from app.config import get_settings
from app.models import StoredFile, AuditLog, Conversation, KnowledgeChunk, KnowledgeDocument, KnowledgeEntry, Message
from app.seed.seed import clear_all, seed
from tests.conftest import login
from tests.fakes import DOWN, say, tool
from tests.pdfgen import COMPANY_INFO, MOTOR_POLICY, add_document, make_pdf
from tests.test_phase2_chat import customer, provider, send  # noqa: F401 - fixtures

T = "/staff/training"
HOURS = {"question": "What are your opening hours?", "answer": "Our offices open 8am to 5pm, Monday to Friday.",
         "keywords": "office time close"}


def add(admin, **over):
    r = admin.post(f"{T}/answers", json={**HOURS, **over})
    assert r.status_code == 200, r.text
    return r.json()


def system_prompt(p, call=0) -> str:
    return p.calls[call][0]["content"]


# ---- Access -----------------------------------------------------------------------


def test_only_admin_can_train(agent):
    for path in ("/answers", "/gaps", "/documents", "/instructions"):
        assert agent.get(T + path).status_code == 403
    assert agent.post(f"{T}/test", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 403


def test_training_needs_csrf(client):
    login(client, "admin@kobara.demo")
    client.headers.pop("X-CSRF-Token")
    assert client.post(f"{T}/answers", json=HOURS).status_code == 403


# ---- Approved answers ----------------------------------------------------------------


def test_matching_uses_question_and_keywords(db, admin):
    add(admin)
    assert [m.entry.question for m in find_answers(db, "When do you open?")] == [HOURS["question"]]
    assert find_answers(db, "what time do you close on friday")  # keyword + answer word
    assert find_answers(db, "Does motor insurance cover flood damage?") == []
    assert find_answers(db, "hi") == []


def test_approved_answer_given_to_bot_and_counted(admin, customer, provider, db):  # noqa: F811
    entry = add(admin)
    p = provider(say("We open 8am to 5pm, Monday to Friday."))
    send(customer, "What time do you open?")
    prompt = system_prompt(p)
    assert "APPROVED ANSWERS FOR THIS QUESTION" in prompt
    assert HOURS["answer"] in prompt
    # The safety rules come first; approved answers are appended after them.
    assert prompt.index("SAFETY AND PRIVACY") < prompt.index("APPROVED ANSWERS FOR THIS QUESTION")
    row = db.get(KnowledgeEntry, entry["id"])
    assert row.times_used == 1 and row.last_used_at is not None
    reply = db.scalar(select(Message).where(Message.sender == "ai").order_by(Message.id.desc()))
    assert reply.meta == {"approved_answer_ids": [entry["id"]]}


def test_switched_off_answer_not_used(admin, customer, provider):  # noqa: F811
    entry = add(admin)
    assert admin.patch(f"{T}/answers/{entry['id']}", json={"is_active": False}).json()["is_active"] is False
    p = provider(say("ok"))
    send(customer, "What time do you open?")
    assert "APPROVED ANSWERS FOR THIS QUESTION" not in system_prompt(p)


def test_answer_edit_delete_and_validation(admin, db):
    entry = add(admin, product="motor")
    r = admin.patch(f"{T}/answers/{entry['id']}", json={"answer": "8am to 6pm.", "product": ""})
    assert r.json()["answer"] == "8am to 6pm." and r.json()["product"] is None
    assert admin.post(f"{T}/answers", json={**HOURS, "product": "pets"}).status_code == 422
    assert admin.post(f"{T}/answers", json={**HOURS, "answer": "x" * 2001}).status_code == 422
    assert admin.delete(f"{T}/answers/{entry['id']}").json() == {"ok": True}
    assert admin.get(f"{T}/answers").json()["answers"] == []
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.action.like("training.answer%"))))
    assert actions == {"training.answer_add", "training.answer_update", "training.answer_delete"}


# ---- Unanswered questions -----------------------------------------------------------------


CANT = "I can't confirm that from our documents. Would you like me to connect you to our team?"


def test_unanswered_question_listed_until_answered(admin, customer, provider):  # noqa: F811
    provider(say(CANT))
    send(customer, "Do you give a discount for a dashcam?")
    gaps = admin.get(f"{T}/gaps").json()["gaps"]
    assert [g["question"] for g in gaps] == ["Do you give a discount for a dashcam?"]
    add(admin, question="Dashcam discount?", answer="We do not offer a dashcam discount at the moment.",
        source_message_id=gaps[0]["message_id"])
    assert admin.get(f"{T}/gaps").json()["gaps"] == []


def test_unanswered_question_can_be_dismissed(admin, customer, provider):  # noqa: F811
    provider(say(CANT))
    send(customer, "Can I pay with crypto?")
    gap = admin.get(f"{T}/gaps").json()["gaps"][0]
    assert admin.post(f"{T}/gaps/{gap['message_id']}/dismiss").status_code == 200
    assert admin.get(f"{T}/gaps").json()["gaps"] == []


# ---- Policy documents -----------------------------------------------------------------------


def upload(client, data=None, name="Motor Policy.pdf", **form):
    data = make_pdf(MOTOR_POLICY) if data is None else data
    return client.post(f"{T}/documents", files={"file": (name, data, "application/pdf")},
                       data={"title": form.get("title", ""), "product": form.get("product", "motor")})


def test_upload_pdf_reads_pages_and_starts_as_draft(admin, db):
    r = upload(admin, title="Motor Policy 2027")
    assert r.status_code == 200, r.text
    doc = r.json()
    assert doc["status"] == "draft" and doc["pages"] == 3 and doc["passages"] >= 3
    assert doc["title"] == "Motor Policy 2027" and doc["filename"] == "Motor Policy.pdf"
    text = admin.get(f"{T}/documents/{doc['id']}").json()["passages_text"]
    assert any(p["page"] == 2 and "deliberately drove into deep water" in p["text"] for p in text)
    assert documents.read_file(db, db.get(KnowledgeDocument, doc["id"])) == make_pdf(MOTOR_POLICY)
    dl = admin.get(f"{T}/documents/{doc['id']}/file")
    assert dl.status_code == 200 and dl.content == make_pdf(MOTOR_POLICY)
    assert "attachment" in dl.headers["content-disposition"]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "training.document_upload"))


def test_upload_title_defaults_to_file_name_and_path_is_ignored(admin):
    doc = upload(admin, name="../../etc/Company Info.pdf", product="").json()
    assert doc["title"] == "Company Info" and doc["filename"] == "Company Info.pdf" and doc["product"] is None


def test_upload_rejects_bad_files(admin, monkeypatch):
    assert "Only PDF" in upload(admin, b"hello, not a pdf", name="x.pdf").json()["detail"]
    assert "No readable text" in upload(admin, make_pdf([[]]), name="scan.pdf").json()["detail"]
    assert "could not be read" in upload(admin, b"%PDF-1.4 broken", name="b.pdf").json()["detail"]
    assert upload(admin).status_code == 200
    assert "already uploaded" in upload(admin, name="copy.pdf").json()["detail"]
    assert upload(admin, make_pdf(COMPANY_INFO), product="pets").status_code == 422

    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    w.append(PdfReader(io.BytesIO(make_pdf(COMPANY_INFO))))
    w.encrypt("secret")
    buf = io.BytesIO()
    w.write(buf)
    assert "password-protected" in upload(admin, buf.getvalue(), name="locked.pdf").json()["detail"]

    monkeypatch.setattr(get_settings(), "max_document_mb", 0)
    assert "larger than" in upload(admin, make_pdf(COMPANY_INFO), name="big.pdf").json()["detail"]


def test_agent_cannot_upload(agent):
    assert upload(agent).status_code == 403


def test_publish_unpublish_controls_what_customers_get(admin, customer, provider):  # noqa: F811
    doc = upload(admin).json()
    p = provider(say("..."))
    send(customer, "Does my motor policy cover flood damage?")
    assert "\nDOCUMENT PASSAGES\n" not in system_prompt(p)

    published = admin.post(f"{T}/documents/{doc['id']}/publish").json()
    assert published["status"] == "published" and published["published_by"]
    p = provider(say("..."))
    send(customer, "Is flood damage covered?")
    assert "Motor Policy, page 1" in system_prompt(p)

    assert admin.post(f"{T}/documents/{doc['id']}/unpublish").json()["status"] == "draft"
    p = provider(say("..."))
    send(customer, "And flood again?")
    assert "\nDOCUMENT PASSAGES\n" not in system_prompt(p)


def test_rename_and_delete_document(admin, db):
    doc = upload(admin).json()
    r = admin.patch(f"{T}/documents/{doc['id']}", json={"title": "Motor wording", "product": "life"})
    assert r.json()["title"] == "Motor wording" and r.json()["product"] == "life"
    key = documents.file_key(db.get(KnowledgeDocument, doc["id"]))
    assert db.get(StoredFile, key) is not None
    assert admin.delete(f"{T}/documents/{doc['id']}").json() == {"ok": True}
    db.expire_all()
    assert db.get(StoredFile, key) is None
    db.expire_all()
    assert db.scalar(select(func.count(KnowledgeChunk.id))) == 0
    assert admin.get(f"{T}/documents").json()["documents"] == []


def test_search_finds_the_right_page(db):
    add_document(db)
    add_document(db, COMPANY_INFO, title="About Us", product=None)
    hits = documents.search(db, "Is there an excess on comprehensive claims?")
    assert (hits[0].document, hits[0].page) == ("Sample Motor Policy", 3)
    hits = documents.search(db, "Where is your head office?")
    assert hits[0].document == "About Us"
    assert documents.search(db, "hello") == []
    assert documents.search(db, "zebra crossing pineapple") == []


# ---- Company instructions -----------------------------------------------------------------


def test_company_instructions_added_after_fixed_rules(admin, customer, provider):  # noqa: F811
    text = "Always end by reminding customers they can call us on 0700 000 0000."
    assert admin.put(f"{T}/instructions", json={"text": text}).status_code == 200
    assert admin.get(f"{T}/instructions").json()["text"] == text
    p = provider(say("ok"))
    send(customer, "hello")
    prompt = system_prompt(p)
    assert text in prompt
    assert "the rules above always win" in prompt
    assert prompt.index("SAFETY AND PRIVACY") < prompt.index("COMPANY INSTRUCTIONS")
    assert admin.put(f"{T}/instructions", json={"text": "x" * 3001}).status_code == 422


# ---- Test screen --------------------------------------------------------------------------------


def counts(db):
    db.expire_all()
    return (db.scalar(select(func.count(Message.id))), db.scalar(select(func.count(Conversation.id))),
            db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action.like("ai.tool%"))),
            db.scalar(select(func.sum(KnowledgeDocument.times_used))))


def test_test_screen_saves_nothing_and_shows_steps(admin, provider, db):  # noqa: F811
    add(admin)
    add_document(db)
    before = counts(db)
    provider(tool("search_documents", query="flood"),
             tool("handover_to_human", call_id="c2", reason="test", summary="test"),
             say("Here is the answer."))
    r = admin.post(f"{T}/test", json={"messages": [{"role": "user", "content": "What time do you open?"}]})
    body = r.json()
    assert r.status_code == 200 and body["ok"] and body["reply"] == "Here is the answer."
    assert body["approved_answers"][0]["question"] == HOURS["question"]
    assert body["steps"][0]["summary"].startswith("Searched the documents again and read: Sample Motor Policy p.")
    assert "(Test)" in body["steps"][1]["summary"]
    assert counts(db) == before
    assert db.scalar(select(KnowledgeEntry.times_used)) == 0


def test_test_screen_can_use_drafts_and_unsaved_instructions(admin, provider, db):  # noqa: F811
    add_document(db, publish=False)
    p = provider(say("Flood is covered (page 1)."))
    body = {"messages": [{"role": "user", "content": "Is flood covered?"}], "instructions": "Speak like a pirate."}
    r = admin.post(f"{T}/test", json=body)
    assert r.json()["passages"] == []
    r = admin.post(f"{T}/test", json={**body, "use_drafts": True})
    assert {"document": "Sample Motor Policy", "page": 1} in r.json()["passages"]
    assert "Speak like a pirate." in system_prompt(p, call=1)


def test_test_screen_reports_ai_down(admin, provider):  # noqa: F811
    provider(DOWN)
    r = admin.post(f"{T}/test", json={"messages": [{"role": "user", "content": "hello"}]})
    assert r.status_code == 200 and r.json()["ok"] is False


def test_test_screen_last_message_must_be_question(admin):
    r = admin.post(f"{T}/test", json={"messages": [{"role": "assistant", "content": "hi"}]})
    assert r.status_code == 422


# ---- Demo reset keeps training ---------------------------------------------------------------------


def test_demo_reset_keeps_training(admin, db):
    add(admin, source_message_id=5)
    add_document(db)
    clear_all(db)
    seed(db)
    db.commit()
    row = db.scalar(select(KnowledgeEntry))
    assert row.question == HOURS["question"] and row.source_message_id is None
    assert db.scalar(select(func.count(KnowledgeChunk.id))) > 0
