"""Staff accounts: admin management, forced password change, two-step login, the admin CLI."""

import pyotp
import pytest
from sqlalchemy import select

from app import crypto
from app.models import AuditLog, StaffUser
from app.seed import create_admin
from tests.conftest import PASSWORD, login

NEW_PASSWORD = "Brown-Tiger-River-42"


def _csrf(client):
    client.headers["X-CSRF-Token"] = client.cookies.get("kobara_csrf")


def _code(db, email, pending=False, offset=0):
    db.expire_all()
    u = db.scalar(select(StaffUser).where(StaffUser.email == email))
    secret = crypto.decrypt(u.totp_pending_secret if pending else u.totp_secret)
    totp = pyotp.TOTP(secret)
    import time
    return totp.generate_otp(int(time.time()) // 30 + offset)


# ---- Admin manages staff ---------------------------------------------------------------------


def test_admin_adds_staff_who_must_choose_a_password(admin, client, db):
    r = admin.post("/staff/users", json={"name": "Ngozi Okafor", "email": "Ngozi@Example.com", "role": "agent"})
    assert r.status_code == 201
    temp = r.json()["temporary_password"]
    assert r.json()["staff"]["must_change_password"] is True
    assert admin.post("/staff/users", json={"name": "X Y", "email": "ngozi@example.com",
                                            "role": "agent"}).status_code == 409
    assert db.scalar(select(AuditLog).where(AuditLog.action == "staff.created")) is not None
    assert temp not in str(db.scalars(select(AuditLog.details)).all())

    admin.post("/staff/logout")
    admin.headers.pop("X-CSRF-Token", None)
    r = login(client, "ngozi@example.com", temp)
    assert r.status_code == 200 and r.json()["setup_required"] == "password"
    # Nothing but My account until the password is changed.
    assert client.get("/staff/conversations").status_code == 403
    assert client.get("/staff/account").status_code == 200

    bad = client.post("/staff/account/password", json={"current_password": temp, "new_password": "short"})
    assert bad.status_code == 422 and "10 characters" in bad.json()["detail"]
    bad = client.post("/staff/account/password", json={"current_password": temp, "new_password": "ngozi-1234567"})
    assert "email" in bad.json()["detail"]
    r = client.post("/staff/account/password", json={"current_password": temp, "new_password": NEW_PASSWORD})
    assert r.status_code == 200 and r.json()["setup_required"] is None
    _csrf(client)
    assert client.get("/staff/conversations").status_code == 200
    assert login(client, "ngozi@example.com", temp).status_code == 401


def test_password_change_signs_out_other_browsers(client, db):
    from fastapi.testclient import TestClient

    from app.main import app

    assert login(client, "agent@kobara.demo").status_code == 200
    with TestClient(app) as other:
        assert login(other, "agent@kobara.demo").status_code == 200
        r = client.post("/staff/account/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})
        assert r.status_code == 200
        assert other.get("/staff/me").status_code == 401
    _csrf(client)
    assert client.get("/staff/me").status_code == 200
    assert client.post("/staff/account/password", json={"current_password": "wrong",
                                                       "new_password": "Another-Long-Pass-9"}).status_code == 400


def test_last_admin_and_self_are_protected(admin, db):
    me = admin.get("/staff/me").json()["id"]
    assert admin.patch(f"/staff/users/{me}", json={"role": "agent"}).status_code == 409
    assert admin.patch(f"/staff/users/{me}", json={"is_active": False}).status_code == 409
    assert admin.post(f"/staff/users/{me}/reset-password").status_code == 409

    staff = {u["email"]: u for u in admin.get("/staff/users").json()["staff"]}
    agent_id = staff["agent@kobara.demo"]["id"]
    assert staff["agent@kobara.demo"]["demo"] is True
    assert admin.get("/staff/users").json()["active_demo_accounts"] >= 3

    r = admin.patch(f"/staff/users/{agent_id}", json={"role": "admin"})
    assert r.json()["role"] == "admin"
    # Now there are two admins, so the other one could be demoted, but not yourself still.
    assert admin.patch(f"/staff/users/{agent_id}", json={"role": "agent"}).status_code == 200
    assert admin.patch(f"/staff/users/{agent_id}", json={"role": "boss"}).status_code == 422


def test_switched_off_account_is_signed_out(client, db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as agent:
        assert login(agent, "agent@kobara.demo").status_code == 200
        assert login(client, "admin@kobara.demo").status_code == 200
        agent_id = agent.get("/staff/me").json()["id"]
        assert client.patch(f"/staff/users/{agent_id}", json={"is_active": False}).status_code == 200
        assert agent.get("/staff/me").status_code == 401
        assert login(agent, "agent@kobara.demo").status_code == 401


def test_only_admins_manage_staff(agent):
    assert agent.get("/staff/users").status_code == 403
    assert agent.post("/staff/users", json={"name": "A B", "email": "a@b.com", "role": "admin"}).status_code == 403


def test_reset_password_gives_new_temporary_password(admin, client):
    agent_id = next(u["id"] for u in admin.get("/staff/users").json()["staff"] if u["email"] == "agent@kobara.demo")
    temp = admin.post(f"/staff/users/{agent_id}/reset-password").json()["temporary_password"]
    admin.post("/staff/logout")
    assert login(client, "agent@kobara.demo").status_code == 401
    assert login(client, "agent@kobara.demo", temp).json()["setup_required"] == "password"


# ---- Two-step login --------------------------------------------------------------------------


def _turn_on(client, db, email):
    r = client.post("/staff/account/two-factor/start", json={"password": PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["qr_svg"].lstrip().startswith("<svg") and body["uri"].startswith("otpauth://totp/")
    assert client.post("/staff/account/two-factor/confirm", json={"code": "000000"}).status_code == 422
    r = client.post("/staff/account/two-factor/confirm", json={"code": _code(db, email, pending=True)})
    assert r.status_code == 200 and r.json()["two_factor_enabled"] is True


def test_two_step_login(client, db):
    assert login(client, "agent@kobara.demo").status_code == 200
    assert client.post("/staff/account/two-factor/start", json={"password": "nope"}).status_code == 400
    _turn_on(client, db, "agent@kobara.demo")
    client.post("/staff/logout")
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)

    r = client.post("/staff/login", json={"email": "agent@kobara.demo", "password": PASSWORD})
    assert r.json()["two_factor_required"] is True and "kobara_staff" not in client.cookies
    challenge = r.json()["challenge"]
    assert client.get("/staff/me").status_code == 401

    bad = client.post("/staff/login/two-factor", json={"challenge": challenge, "code": "123456"})
    assert bad.status_code == 401
    assert client.post("/staff/login/two-factor", json={"challenge": challenge + "x",
                                                         "code": _code(db, "agent@kobara.demo")}).status_code == 401
    code = _code(db, "agent@kobara.demo", offset=1)
    r = client.post("/staff/login/two-factor", json={"challenge": challenge, "code": code})
    assert r.status_code == 200 and r.json()["email"] == "agent@kobara.demo"
    _csrf(client)
    assert client.get("/staff/me").status_code == 200
    # The same code can't be used again (or an older one).
    assert client.post("/staff/login/two-factor", json={"challenge": challenge, "code": code}).status_code == 401
    assert db.scalar(select(AuditLog).where(AuditLog.action == "staff.two_factor_enabled")) is not None


def test_turn_off_and_admin_reset(client, db):
    assert login(client, "agent@kobara.demo").status_code == 200
    _turn_on(client, db, "agent@kobara.demo")
    r = client.post("/staff/account/two-factor/disable",
                    json={"password": PASSWORD, "code": _code(db, "agent@kobara.demo", offset=1)})
    assert r.status_code == 200 and r.json()["two_factor_enabled"] is False

    _turn_on(client, db, "agent@kobara.demo")
    client.post("/staff/logout")
    assert login(client, "admin@kobara.demo").status_code == 200
    agent_id = next(u["id"] for u in client.get("/staff/users").json()["staff"] if u["email"] == "agent@kobara.demo")
    r = client.post(f"/staff/users/{agent_id}/reset-two-factor")
    assert r.status_code == 200 and r.json()["two_factor_enabled"] is False
    client.post("/staff/logout")
    assert login(client, "agent@kobara.demo").json().get("two_factor_required") is None


def test_admin_can_require_two_step_login(client, db):
    assert login(client, "admin@kobara.demo").status_code == 200
    # The admin must have it on first, so they can't lock themselves out.
    assert client.put("/staff/users/policy", json={"two_factor_required": True}).status_code == 409
    _turn_on(client, db, "admin@kobara.demo")
    assert client.put("/staff/users/policy", json={"two_factor_required": True}).status_code == 200
    client.post("/staff/logout")

    r = login(client, "agent@kobara.demo")
    assert r.json()["setup_required"] == "two_factor"
    assert client.get("/staff/requests").status_code == 403
    assert "two-step" in client.get("/staff/requests").json()["detail"]
    _turn_on(client, db, "agent@kobara.demo")
    assert client.get("/staff/requests").status_code == 200
    r = client.post("/staff/account/two-factor/disable",
                    json={"password": PASSWORD, "code": _code(db, "agent@kobara.demo", offset=1)})
    assert r.status_code == 409


# ---- Command line ----------------------------------------------------------------------------


def test_create_admin_cli(db, capsys, client):
    assert create_admin.main(["--email", "boss@company.ng", "--name", "Ada Boss", "--switch-off-demo"]) == 0
    out = capsys.readouterr().out
    temp = out.split("Temporary password (shown once): ")[1].split()[0]
    assert "Switched off 4 demo account(s)" in out
    assert login(client, "admin@kobara.demo").status_code == 401
    r = login(client, "boss@company.ng", temp)
    assert r.status_code == 200 and r.json()["role"] == "admin" and r.json()["setup_required"] == "password"
    assert create_admin.main(["--email", "new@company.ng"]) == 2


@pytest.mark.parametrize("pw,ok", [("Correct-Horse-9", True), ("aaaaaaaaaaaa", False), ("password123", False)])
def test_password_rules(pw, ok):
    from app.security import password_problem

    assert (password_problem(pw, "agent@kobara.demo", "Tunde Bakare") is None) is ok


# ---- Visitor IP behind proxies ---------------------------------------------------------------


def test_client_ip_ignores_forged_headers(monkeypatch):
    from starlette.requests import Request

    from app import ratelimit
    from app.config import get_settings

    def req(headers):
        return Request({"type": "http", "client": ("10.0.0.9", 1234),
                        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()]})

    settings = get_settings()
    monkeypatch.setattr(settings, "proxy_secret", "s3cret")
    monkeypatch.setattr(settings, "trust_true_client_ip", False)
    assert ratelimit.client_ip(req({"X-Forwarded-For": "1.2.3.4"})) == "10.0.0.9"
    assert ratelimit.client_ip(req({"X-Kobara-Client-IP": "1.2.3.4"})) == "10.0.0.9"
    assert ratelimit.client_ip(req({"X-Kobara-Client-IP": "1.2.3.4", "X-Kobara-Proxy-Secret": "nope"})) == "10.0.0.9"
    assert ratelimit.client_ip(req({"X-Kobara-Client-IP": "1.2.3.4", "X-Kobara-Proxy-Secret": "s3cret"})) == "1.2.3.4"
    assert ratelimit.client_ip(req({"X-Kobara-Client-IP": "<script>", "X-Kobara-Proxy-Secret": "s3cret"})) == "10.0.0.9"
    assert ratelimit.client_ip(req({"True-Client-IP": "5.6.7.8"})) == "10.0.0.9"
    monkeypatch.setattr(settings, "trust_true_client_ip", True)
    assert ratelimit.client_ip(req({"True-Client-IP": "5.6.7.8"})) == "5.6.7.8"
