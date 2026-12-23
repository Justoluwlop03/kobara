"""Kobi serves customers, prospects and investors: role, investor rules, visitor type, investor contacts."""

from sqlalchemy import select

from app.ai.prompt import build_system_prompt
from app.ai.tools import TOOLS
from app.models import AppSetting, AuditLog, Conversation, Message
from tests.conftest import login
from tests.fakes import say, tool
from tests.test_phase2_chat import customer, provider, send  # noqa: F401 - fixtures

CANT = "I can't confirm that from our documents. Would you like me to connect you to our team?"


def _set(db, **values):
    for key, value in values.items():
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=value))
        else:
            row.value = value
    db.commit()


# ---- Prompt ----------------------------------------------------------------------------------


def test_prompt_serves_all_audiences_with_investor_rules(db):
    prompt = build_system_prompt(db)
    assert "prospects" in prompt and "investors and shareholders" in prompt
    assert "\nINVESTORS\n" in prompt and "\nPROSPECTS\n" in prompt
    assert "Never give investment advice" in prompt
    assert "Never predict or estimate future results" in prompt
    assert "Never collect money, bank details or share orders" in prompt
    assert CANT in prompt
    assert "policy documents. Would you like" not in prompt


def test_investor_relations_contacts_reach_the_bot(db):
    _set(db, investor_relations_email="ir@example.com", investor_relations_phone="")
    prompt = build_system_prompt(db)
    assert "Investor relations email: ir@example.com" in prompt
    assert "Investor relations phone" not in prompt


def test_tools_offered():
    assert {"search_documents", "handover_to_human", "note_visitor_type"} <= set(TOOLS)
    schema = TOOLS["handover_to_human"].parameters["properties"]["visitor_type"]
    assert schema["enum"] == ["customer", "prospect", "investor", "other"]


# ---- Visitor type ----------------------------------------------------------------------------


def test_assistant_records_visitor_type(customer, provider, db):  # noqa: F811
    provider(tool("note_visitor_type", visitor_type="investor"), say("Our 2025 annual report says ..."))
    send(customer, "I hold shares in your company. What was your profit last year?")
    assert db.scalar(select(Conversation.visitor_type)) == "investor"
    # The tool call is never shown to the visitor.
    shown = customer.get("/chat/messages").json()
    contents = [m["content"] for m in (shown if isinstance(shown, list) else shown["messages"])]
    assert not any("note_visitor_type" in c for c in contents)


def test_bad_visitor_type_is_refused_and_not_saved(customer, provider, db):  # noqa: F811
    provider(tool("note_visitor_type", visitor_type="vip"), say("How can I help?"))
    send(customer, "Hello")
    assert db.scalar(select(Conversation.visitor_type)) is None
    result = db.scalar(select(Message).where(Message.sender == "tool"))
    assert "visitor_type must be one of" in result.content


def test_investor_handover_is_tagged(customer, provider, db):  # noqa: F811
    provider(
        tool("handover_to_human", reason="dividend payment question", summary="Shareholder asks when the "
             "dividend will be paid", visitor_type="investor"),
        say("I've asked our team to join."),
    )
    r = send(customer, "When will my dividend be paid?")
    assert r.json()["mode"] == "staff"
    conv = db.scalar(select(Conversation))
    assert (conv.visitor_type, conv.handover_reason) == ("investor", "dividend payment question")


def test_staff_filter_and_correct_visitor_type(client, customer, provider, db):  # noqa: F811
    provider(tool("note_visitor_type", visitor_type="prospect"), say("Happy to help."))
    send(customer, "I'm thinking of getting car insurance")
    conv_id = db.scalar(select(Conversation.id))

    assert login(client, "agent@kobara.demo").status_code == 200
    assert [c["id"] for c in client.get("/staff/conversations?filter=all&visitor=prospect").json()] == [conv_id]
    assert client.get("/staff/conversations?filter=all&visitor=investor").json() == []
    assert client.get("/staff/conversations?filter=all&visitor=boss").status_code == 422

    r = client.put(f"/staff/conversations/{conv_id}/visitor-type", json={"visitor_type": "customer"})
    assert r.status_code == 200 and r.json()["visitor_type"] == "customer"
    assert client.put(f"/staff/conversations/{conv_id}/visitor-type", json={"visitor_type": "vip"}).status_code == 422
    r = client.put(f"/staff/conversations/{conv_id}/visitor-type", json={"visitor_type": None})
    assert r.json()["visitor_type"] is None
    assert [c["id"] for c in client.get("/staff/conversations?filter=all&visitor=unknown").json()] == [conv_id]
    db.expire_all()
    assert db.scalar(select(AuditLog).where(AuditLog.action == "chat.visitor_type_set")) is not None


def test_customers_cannot_set_visitor_type(customer, db):  # noqa: F811
    send_id = db.scalar(select(Conversation.id))
    assert customer.put(f"/staff/conversations/{send_id}/visitor-type",
                        json={"visitor_type": "investor"}).status_code in (401, 403)


# ---- Old chats still show up as unanswered ---------------------------------------------------


def test_gaps_match_old_and_new_sentence(admin, customer, provider, db):  # noqa: F811
    provider(say("I can't confirm that from our policy documents. Would you like me to connect you to our team?"))
    send(customer, "Old wording question?")
    provider(say(CANT))
    send(customer, "New wording question?")
    gaps = admin.get("/staff/training/gaps").json()["gaps"]
    assert {g["question"] for g in gaps} == {"Old wording question?", "New wording question?"}


# ---- Investor relations contacts in the website editor ---------------------------------------


def test_investor_relations_settings(admin):
    base = admin.get("/staff/website").json()["settings"]
    body = {k: base[k] for k in ("company_name", "assistant_name", "primary_color", "accent_color", "phone_number",
                                 "email", "address", "working_hours", "emergency_number", "welcome_message")}
    r = admin.put("/staff/website/settings", json={**body, "investor_relations_email": "ir@example.com",
                                                   "investor_relations_phone": "+234 1 700 0000"})
    assert r.status_code == 200
    public = admin.get("/public/settings").json()
    assert public["investor_relations_email"] == "ir@example.com"
    assert admin.put("/staff/website/settings",
                     json={**body, "investor_relations_email": "not-an-email"}).status_code == 422
    assert admin.put("/staff/website/settings",
                     json={**body, "investor_relations_phone": "call me"}).status_code == 422
