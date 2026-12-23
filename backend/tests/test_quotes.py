"""Phase 3: estimates from the insurer's rates, quote and call-back requests, the agents' queue, the price list."""

import json
from decimal import Decimal

import pytest
from sqlalchemy import delete, select

from app.models import AuditLog, Consent, Conversation, Message, Product, QuoteRequest, Rate
from app.quotes import QuoteError, estimate, missing_rates, parse_details
from tests.conftest import login
from tests.fakes import say, tool
from tests.test_phase2_chat import customer, provider, send  # noqa: F401 - fixtures


def _product(db, code):
    return db.scalar(select(Product).where(Product.code == code))


def _est(db, code, details):
    return estimate(db, _product(db, code), parse_details(code, details))


# ---- The calculator (demo rates: see app/seed/seed.py RATES) ---------------------------------


def test_motor_comprehensive_and_commercial(db):
    e = _est(db, "motor", {"cover_type": "comprehensive", "vehicle": "Toyota Camry 2020", "vehicle_value": 15_000_000})
    assert e.amount == Decimal(600_000)  # 4% of 15m
    e = _est(db, "motor", {"cover_type": "comprehensive", "vehicle": "Kia Rio 2012", "vehicle_value": 800_000})
    assert e.amount == Decimal(45_000)  # raised to the minimum
    assert any("minimum" in line for line in e.lines)
    e = _est(db, "motor", {"cover_type": "third_party", "vehicle": "Hiace 2015", "use": "commercial"})
    assert e.amount == Decimal(18_750)  # 15,000 + 25%


def test_health_life_home_assets(db):
    assert _est(db, "health", {"plan": "plan_2", "ages": [40, 10]}).amount == Decimal(180_000 * 1.4 + 180_000 * 0.6)
    assert _est(db, "life", {"age": 30, "sum_assured": 10_000_000, "term_years": 10}).amount == Decimal(18_000)
    assert _est(db, "life", {"age": 70, "sum_assured": 10_000_000, "term_years": 5}).amount is None
    e = _est(db, "home_business", {"property_type": "business", "location": "Abuja", "contents_value": 12_000_000})
    assert e.amount == Decimal(57_600)  # 0.4% of 12m = 48,000 + 20%
    e = _est(db, "general_asset", {"items": [{"item": "Generator", "value": 1_000_000, "age_years": 5}]})
    assert e.amount == Decimal(40_250)  # 3.5% = 35,000 + 15%


def test_no_estimate_when_a_rate_is_missing(db):
    motor = _product(db, "motor")
    db.execute(delete(Rate).where(Rate.product_id == motor.id, Rate.key == "comprehensive_rate"))
    db.commit()
    e = _est(db, "motor", {"cover_type": "comprehensive", "vehicle": "Camry", "vehicle_value": 5_000_000})
    assert e.amount is None and e.missing == ["Comprehensive rate (% of vehicle value)"]
    assert missing_rates(db, motor) == ["Comprehensive rate (% of vehicle value)"]


@pytest.mark.parametrize("code,details,msg", [
    ("motor", {"cover_type": "comprehensive", "vehicle": "Camry"}, "vehicle_value"),
    ("motor", {"cover_type": "boat", "vehicle": "Camry"}, "cover_type"),
    ("health", {"plan": "plan_1", "ages": [130]}, "age"),
    ("home_business", {"property_type": "home", "location": "Lagos"}, "building value"),
    ("life", {"age": 30, "sum_assured": 10, "term_years": 10}, "sum_assured"),
    ("motor", {"cover_type": "third_party", "vehicle": "Camry", "secret": 1}, "secret"),
])
def test_bad_details_are_refused(code, details, msg):
    with pytest.raises(QuoteError, match=msg):
        parse_details(code, details)


# ---- The assistant's quote flow --------------------------------------------------------------

MOTOR = {"cover_type": "comprehensive", "vehicle": "Toyota Camry 2020", "use": "private", "vehicle_value": 15_000_000}


def _tool_results(db):
    return [json.loads(m.content) for m in db.scalars(select(Message).where(Message.sender == "tool").order_by(Message.id))]


def test_quote_saved_only_with_consent(customer, provider, db):  # noqa: F811
    before = db.scalar(select(QuoteRequest.id).order_by(QuoteRequest.id.desc()).limit(1))
    provider(
        tool("get_quote_form", product="motor"),
        tool("save_quote_request", call_id="c2", product="motor", full_name="Ada Obi", phone="0803 123 4567",
             details=MOTOR, consent_given=False),
        say("May we save your details?"),
    )
    send(customer, "I want a quote for my car")
    form, refused = _tool_results(db)
    assert form["automatic_estimate"] is True and "consent_wording" in form
    assert "not agreed" in refused["error"]
    assert db.scalar(select(QuoteRequest.id).order_by(QuoteRequest.id.desc()).limit(1)) == before

    provider(
        tool("save_quote_request", call_id="c3", product="motor", full_name="Ada Obi", phone="0803 123 4567",
             email="ada@example.com", details=MOTOR, consent_given=True),
        say("Your estimate is NGN 600,000. This is an estimate. Our team will confirm the final price."),
    )
    send(customer, "Yes, that's all correct and you can save my details")
    saved = _tool_results(db)[-1]
    assert saved["estimate"] == "NGN 600,000" and saved["reference"].startswith("Q-")
    req = db.scalar(select(QuoteRequest).where(QuoteRequest.reference == saved["reference"]))
    assert (req.kind, req.status, req.full_name, req.estimate) == ("quote", "new", "Ada Obi", Decimal(600_000))
    assert req.visitor_type == "prospect"
    consent = db.get(Consent, req.consent_id)
    assert consent.granted and "privacy notice" in consent.wording
    assert db.scalar(select(Conversation.visitor_type)) == "prospect"
    assert db.scalar(select(AuditLog).where(AuditLog.action == "quote.requested")) is not None


def test_bad_quote_details_go_back_to_the_assistant(customer, provider, db):  # noqa: F811
    provider(
        tool("save_quote_request", product="motor", full_name="Ada Obi", phone="call me",
             details=MOTOR, consent_given=True),
        say("Could you give me your phone number?"),
    )
    send(customer, "Save it")
    assert "phone" in _tool_results(db)[-1]["error"]


def test_callback_request(customer, provider, db):  # noqa: F811
    provider(
        tool("save_callback_request", full_name="Bola Ade", phone="+234 803 000 1111",
             topic="Wants to discuss buying shares", consent_given=True),
        say("Done. Your reference is ..."),
    )
    send(customer, "Please ask someone to call me about investing")
    ref = _tool_results(db)[-1]["reference"]
    req = db.scalar(select(QuoteRequest).where(QuoteRequest.reference == ref))
    assert (req.kind, req.product_id, req.topic) == ("callback", None, "Wants to discuss buying shares")
    assert ref.startswith("CB-")


def test_requests_per_chat_are_limited(customer, provider, db):  # noqa: F811
    def saves(start):
        return [tool("save_callback_request", call_id=f"c{i}", full_name="Bola Ade", phone="08030001111",
                     topic="Call me", consent_given=True) for i in range(start, start + 3)]

    provider(*saves(0), say("ok"))
    send(customer, "Call me")
    provider(*saves(3), say("ok"))
    send(customer, "Call me again")
    results = _tool_results(db)
    assert sum(1 for r in results if r.get("ok")) == 5
    assert "several requests" in results[-1]["error"]


def test_quote_form_for_health_names_the_plans(customer, provider, db):  # noqa: F811
    provider(tool("get_quote_form", product="health"), say("Which plan?"))
    send(customer, "health quote please")
    form = _tool_results(db)[-1]
    assert form["plans"] == {"plan_1": "Essential", "plan_2": "Standard", "plan_3": "Premium"}


# ---- Agents' queue ---------------------------------------------------------------------------


def test_agent_works_the_queue(client, db):
    assert login(client, "agent@kobara.demo").status_code == 200
    data = client.get("/staff/requests").json()
    assert all(r["status"] in ("new", "contacted", "quoted") for r in data["requests"])
    rid = next(r["id"] for r in data["requests"] if r["status"] == "new")

    r = client.patch(f"/staff/requests/{rid}", json={"assign_to_me": True, "status": "contacted",
                                                      "notes": "Called, will send docs"})
    assert r.status_code == 200
    body = r.json()
    assert (body["status"], body["notes"], body["assigned_agent"]) == ("contacted", "Called, will send docs",
                                                                      "Tunde Bakare")
    mine = client.get("/staff/requests?mine=true").json()["requests"]
    assert rid in [x["id"] for x in mine] and all(x["assigned_agent"] == "Tunde Bakare" for x in mine)
    assert client.patch(f"/staff/requests/{rid}", json={"status": "approved"}).status_code == 422
    assert client.patch(f"/staff/requests/{rid}", json={"estimate": 1}).status_code == 422
    found = client.get(f"/staff/requests?status=all&q={body['phone'][-4:]}").json()["requests"]
    assert rid in [x["id"] for x in found]
    assert db.scalar(select(AuditLog).where(AuditLog.action.like("request.%"))) is not None


def test_claims_officer_cannot_see_requests(client):
    assert login(client, "claims@kobara.demo").status_code == 200
    assert client.get("/staff/requests").status_code == 403
    assert client.get("/staff/rates").status_code == 403


# ---- Price list ------------------------------------------------------------------------------


def test_admin_edits_prices_agent_cannot(client, db):
    assert login(client, "agent@kobara.demo").status_code == 200
    motor = next(p for p in client.get("/staff/rates").json()["products"] if p["product"] == "motor")
    assert motor["missing"] == []
    assert client.put("/staff/rates", json={"rates": [{"product": "motor", "key": "third_party_flat",
                                                       "value": "20000"}]}).status_code == 403

    client.post("/staff/logout")
    assert login(client, "admin@kobara.demo").status_code == 200
    r = client.put("/staff/rates", json={"rates": [
        {"product": "motor", "key": "third_party_flat", "value": "20,000"},
        {"product": "health", "key": "plan_1", "value": "90000", "label": "Basic Care"},
        {"product": "motor", "key": "commercial_loading", "value": ""},
    ]})
    assert r.status_code == 200
    products = {p["product"]: p for p in r.json()["products"]}
    rates = {x["key"]: x for x in products["motor"]["rates"]}
    assert rates["third_party_flat"]["value"] == "20000" and rates["commercial_loading"]["value"] is None
    assert products["motor"]["missing"] == ["Extra for commercial use (%)"]
    assert {x["key"]: x for x in products["health"]["rates"]}["plan_1"]["label"] == "Basic Care"

    for bad in ({"product": "motor", "key": "comprehensive_rate", "value": "150"},
                {"product": "motor", "key": "nope", "value": "1"},
                {"product": "motor", "key": "third_party_flat", "value": "abc"}):
        assert client.put("/staff/rates", json={"rates": [bad]}).status_code == 422, bad

    r = client.post("/staff/rates/preview", json={"product": "motor", "details": {
        "cover_type": "third_party", "vehicle": "Corolla 2010"}})
    assert r.json()["estimate"] == 20_000
    assert db.scalar(select(AuditLog).where(AuditLog.action == "rates.updated")) is not None
