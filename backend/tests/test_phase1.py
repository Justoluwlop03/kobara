from datetime import date, timedelta

from sqlalchemy import func, select

from app.models import (AuditLog, Claim, Conversation, Customer, KnowledgeDocument, KnowledgeEntry, Policy,
                        Product, QuoteRequest, Rate, StaffUser)
from app.quotes import estimate, parse_details
from tests.conftest import login

# ---- Sample data -------------------------------------------------------------


def test_sample_data_counts(db):
    assert db.scalar(select(func.count(KnowledgeDocument.id))) == 0  # no made-up policy wording, even in demo
    assert db.scalar(select(func.count(Customer.id))) == 12
    assert db.scalar(select(func.count(Policy.id))) == 18
    assert db.scalar(select(func.count(Claim.id))) == 8
    assert db.scalar(select(func.count(QuoteRequest.id))) == 10
    assert db.scalar(select(func.count(Rate.id))) > 0


def test_policies_expire_on_reminder_days(db):
    today = date.today()
    expiries = {p.expiry_date for p in db.scalars(select(Policy).where(Policy.status == "active"))}
    for days in (1, 7, 14, 30):
        assert today + timedelta(days=days) in expiries


def test_claims_cover_every_status(db):
    statuses = set(db.scalars(select(Claim.status)))
    assert statuses == {"submitted", "under_review", "more_info_needed", "approved", "rejected", "paid"}


def test_setup_only_seed_has_no_business_data(db):
    from app.seed.seed import clear_sample_data

    db.add(KnowledgeEntry(question="Opening hours?", answer="8 to 5."))
    db.commit()
    clear_sample_data(db)
    for model in (Customer, Policy, Claim, QuoteRequest, Rate, Conversation, KnowledgeDocument):
        assert db.scalar(select(func.count()).select_from(model)) == 0, model.__name__
    assert db.scalar(select(func.count(Product.id))) == 5
    assert db.scalar(select(func.count(StaffUser.id))) == 4
    assert db.scalar(select(func.count(KnowledgeEntry.id))) == 1  # training is kept


def test_seeded_estimates_equal_backend_calculation(db):
    for q in db.scalars(select(QuoteRequest)):
        expected = estimate(db, q.product, parse_details(q.product.code, q.details)).amount
        assert expected is not None and q.estimate == expected


# ---- Staff login ---------------------------------------------------------------


def test_login_sets_httponly_session_cookie(client):
    r = login(client, "admin@kobara.demo")
    assert r.status_code == 200
    assert r.json()["role"] == "admin"
    cookies = r.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("kobara_staff="))
    csrf = next(c for c in cookies if c.startswith("kobara_csrf="))
    assert "httponly" in session.lower()
    assert "samesite=lax" in session.lower()
    assert "httponly" not in csrf.lower()  # frontend must be able to read it
    assert client.get("/staff/me").json()["email"] == "admin@kobara.demo"


def test_wrong_password_rejected(client):
    r = login(client, "admin@kobara.demo", "wrong")
    assert r.status_code == 401
    assert client.get("/staff/me").status_code == 401


def test_unknown_email_gives_same_error(client):
    r = login(client, "nobody@kobara.demo", "whatever")
    assert r.status_code == 401
    assert r.json()["detail"] == "Email or password is incorrect"


def test_login_is_rate_limited(client):
    for _ in range(5):
        assert login(client, "agent@kobara.demo", "wrong").status_code == 401
    assert login(client, "agent@kobara.demo", "wrong").status_code == 429


def test_passwords_hashed_with_argon2(db):
    for u in db.scalars(select(StaffUser)):
        assert u.password_hash.startswith("$argon2")


def test_password_never_in_audit_log(client, db):
    login(client, "admin@kobara.demo", "SuperSecretGuess")
    login(client, "admin@kobara.demo")
    for entry in db.scalars(select(AuditLog)):
        assert "SuperSecretGuess" not in str(entry.details)
        assert "TestPass#123" not in str(entry.details)


def test_csrf_required_for_state_changes(admin):
    token = admin.headers.pop("X-CSRF-Token")
    assert admin.post("/staff/demo/reset").status_code == 403
    admin.headers["X-CSRF-Token"] = "forged"
    assert admin.post("/staff/demo/reset").status_code == 403
    admin.headers["X-CSRF-Token"] = token
    assert admin.post("/staff/demo/reset").status_code == 200


def test_logout_invalidates_old_cookie(client):
    login(client, "admin@kobara.demo")
    old = client.cookies.get("kobara_staff")
    assert client.post("/staff/logout").status_code == 204
    client.cookies.set("kobara_staff", old)
    assert client.get("/staff/me").status_code == 401


def test_tampered_cookie_rejected(client):
    client.cookies.set("kobara_staff", "eyJ1aWQiOjF9.forged.sig")
    assert client.get("/staff/me").status_code == 401


# ---- Roles ---------------------------------------------------------------------


def test_agent_cannot_view_audit_log_or_reset(agent):
    assert agent.get("/staff/audit-log").status_code == 403
    assert agent.post("/staff/demo/reset").status_code == 403


def test_admin_can_view_audit_log(admin):
    r = admin.get("/staff/audit-log")
    assert r.status_code == 200
    assert any(e["action"] == "staff.login" for e in r.json())


def test_overview_requires_login(client):
    assert client.get("/staff/overview").status_code == 401


def test_overview_counts(agent):
    data = agent.get("/staff/overview").json()
    assert data["open_claims"] == 5
    assert data["expiring_30_days"] >= 5


# ---- Demo reset ----------------------------------------------------------------


def test_reset_keeps_admin_signed_in_and_restores_data(admin, db):
    db.query(QuoteRequest).delete()
    db.commit()
    assert admin.post("/staff/demo/reset").status_code == 200
    assert admin.get("/staff/me").status_code == 200
    db.expire_all()
    assert db.scalar(select(func.count(QuoteRequest.id))) == 10
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "demo.reset")) == 1


# ---- Public ----------------------------------------------------------------------


def test_public_settings_and_products(client):
    s = client.get("/public/settings").json()
    assert s["company_name"] == "Kobara Insurance"
    assert s["demo_mode"] is True
    codes = [p["code"] for p in client.get("/public/products").json()]
    assert codes == ["motor", "health", "life", "home_business", "general_asset"]


def test_timestamps_are_returned_as_utc(admin):
    entry = admin.get("/staff/audit-log").json()[0]
    assert entry["created_at"].endswith("+00:00")
