"""Staff → Website: branding, contact details, home page text, product cards and logo."""

import json

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import AppSetting, AuditLog
from app.seed.seed import clear_all, seed
from app.site_content import CONTENT_KEY, DEFAULT_CONTENT

W = "/staff/website"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

SETTINGS = {
    "company_name": "Acme Assurance", "assistant_name": "Ada", "primary_color": "#123456",
    "accent_color": "#0B6E4F", "phone_number": "+234 701 234 5678", "email": "help@acme.ng",
    "address": "1 Marina, Lagos", "working_hours": "Mon-Fri 9-5", "emergency_number": "112",
    "welcome_message": "Welcome to Acme! How can Ada help?",
}


def public(path="/public/settings"):
    with TestClient(app) as c:
        return c.get(path).json()


def test_only_admin(agent):
    assert agent.get(W).status_code == 403
    assert agent.put(f"{W}/settings", json=SETTINGS).status_code == 403
    assert agent.post(f"{W}/logo", files={"file": ("l.png", PNG, "image/png")}).status_code == 403


def test_defaults_returned(admin):
    body = admin.get(W).json()
    assert body["content"] == DEFAULT_CONTENT
    assert [p["code"] for p in body["products"]][0] == "motor"
    assert len(body["products"][0]["points"]) == 3


def test_settings_change_the_public_site_and_chat(admin, db):
    r = admin.put(f"{W}/settings", json=SETTINGS)
    assert r.status_code == 200, r.text
    pub = public()
    assert pub["company_name"] == "Acme Assurance" and pub["email"] == "help@acme.ng"
    assert pub["primary_color"] == "#123456" and pub["address"] == "1 Marina, Lagos"
    with TestClient(app) as c:
        first = c.post("/chat/conversations", json={}).json()["messages"][0]["content"]
    assert first == "Welcome to Acme! How can Ada help?"
    log = db.scalar(select(AuditLog).where(AuditLog.action == "website.settings_save"))
    assert "company_name" in log.details["changed"]


def test_settings_validation(admin):
    for field, bad in [("primary_color", "#FFD700"), ("accent_color", "red"), ("email", "nope"),
                       ("phone_number", "call me"), ("company_name", "")]:
        r = admin.put(f"{W}/settings", json={**SETTINGS, field: bad})
        assert r.status_code == 422, field
    assert "too light" in admin.put(f"{W}/settings", json={**SETTINGS, "primary_color": "#FFD700"}).text
    assert admin.put(f"{W}/settings", json={**SETTINGS, "extra": "x"}).status_code == 422


def test_page_text_saved_and_shown(admin):
    content = json.loads(json.dumps(DEFAULT_CONTENT))
    content["hero"]["title"] = "Cover you can count on"
    content["faq"]["items"] = [{"q": "Where are you?", "a": "1 Marina, Lagos."}]
    content["claims"]["show"] = False
    r = admin.put(f"{W}/content", json=content)
    assert r.status_code == 200, r.text
    pub = public()["content"]
    assert pub["hero"]["title"] == "Cover you can count on"
    assert pub["faq"]["items"] == [{"q": "Where are you?", "a": "1 Marina, Lagos."}]
    assert pub["claims"]["show"] is False


def test_page_text_validation(admin):
    content = json.loads(json.dumps(DEFAULT_CONTENT))
    content["hero"]["title"] = "x" * 201
    assert admin.put(f"{W}/content", json=content).status_code == 422
    content = json.loads(json.dumps(DEFAULT_CONTENT))
    content["hero"]["script"] = "<script>"
    assert admin.put(f"{W}/content", json=content).status_code == 422
    content = json.loads(json.dumps(DEFAULT_CONTENT))
    content["faq"]["items"] = [{"q": "q", "a": "a"}] * 21
    assert admin.put(f"{W}/content", json=content).status_code == 422


def test_missing_or_broken_saved_text_falls_back_to_defaults(db):
    db.add(AppSetting(key=CONTENT_KEY, value=json.dumps({"hero": {"title": "Only this changed"}})))
    db.commit()
    pub = public()["content"]
    assert pub["hero"]["title"] == "Only this changed"
    assert pub["hero"]["subtitle"] == DEFAULT_CONTENT["hero"]["subtitle"]
    assert pub["faq"] == DEFAULT_CONTENT["faq"]
    db.get(AppSetting, CONTENT_KEY).value = "{not json"
    db.commit()
    assert public()["content"] == DEFAULT_CONTENT


def test_products_edit_hide_and_order(admin, db):
    products = admin.get(W).json()["products"]
    products[0].update(name="Car Insurance", points=["Third-party and comprehensive", " ", "Fast claims"])
    products[1]["is_active"] = False
    order = [products[2], products[0], *products[3:], products[1]]
    r = admin.put(f"{W}/products", json={"products": order})
    assert r.status_code == 200, r.text
    shown = public("/public/products")
    assert [p["code"] for p in shown][:2] == [products[2]["code"], "motor"]
    assert "health" not in [p["code"] for p in shown]
    car = next(p for p in shown if p["code"] == "motor")
    assert car["name"] == "Car Insurance" and car["points"] == ["Third-party and comprehensive", "Fast claims"]
    # A demo reset or sample-data clear keeps the admin's product cards.
    clear_all(db)
    seed(db)
    db.commit()
    assert next(p for p in public("/public/products") if p["code"] == "motor")["name"] == "Car Insurance"


def test_products_validation(admin):
    products = admin.get(W).json()["products"]
    assert admin.put(f"{W}/products", json={"products": [{**products[0], "code": "pets"}]}).status_code == 422
    assert admin.put(f"{W}/products", json={"products": [products[0], products[0]]}).status_code == 422
    bad = {**products[0], "points": ["x" * 61]}
    assert admin.put(f"{W}/products", json={"products": [bad]}).status_code == 422


def test_logo_upload_served_and_removed(admin):
    r = admin.post(f"{W}/logo", files={"file": ("logo.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    url = r.json()["logo_url"]
    assert url.startswith("/api/public/logo?v=") and public()["logo_url"] == url
    with TestClient(app) as c:
        img = c.get("/public/logo")
    assert img.status_code == 200 and img.content == PNG
    assert img.headers["content-type"] == "image/png" and img.headers["x-content-type-options"] == "nosniff"
    assert admin.delete(f"{W}/logo").json() == {"logo_url": ""}
    with TestClient(app) as c:
        assert c.get("/public/logo").status_code == 404
    assert public()["logo_url"] == ""


def test_logo_rejects_svg_fakes_and_big_files(admin):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    for name, data in [("logo.svg", svg), ("logo.png", b"GIF89a fake"), ("big.png", PNG + b"\x00" * 1024 * 1024)]:
        r = admin.post(f"{W}/logo", files={"file": (name, data, "image/png")})
        assert r.status_code == 400, name


def test_contact_details_reach_the_bot():
    """The bot may only state facts it is given: contact details from settings must be in its prompt."""
    from app.ai.prompt import build_system_prompt
    from app.db import SessionLocal
    from app.models import AppSetting

    with SessionLocal() as db:
        for key, value in (("working_hours", "Mon-Fri 9am-4pm"), ("phone_number", "+234 1 234 5678"), ("email", "")):
            row = db.get(AppSetting, key)
            if row is None:
                db.add(AppSetting(key=key, value=value))
            else:
                row.value = value
        db.commit()
        prompt = build_system_prompt(db)
    assert "OUR CONTACT DETAILS" in prompt
    assert "Working hours: Mon-Fri 9am-4pm" in prompt
    assert "Phone: +234 1 234 5678" in prompt
    assert "Email:" not in prompt  # empty fields are left out
