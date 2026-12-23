"""Admin: customise the public website (Staff → Website).

Everything here is shown to customers as plain text, never as HTML. Every save is audited.
"""

import re

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, branding
from app.db import get_db
from app.models import PRODUCT_CODES, AppSetting, Product, StaffUser
from app.ratelimit import client_ip, hit
from app.routers.public import PUBLIC_SETTING_KEYS, load_settings
from app.security import ADMIN_ONLY
from app.site_content import DEFAULT_CONTENT, DEFAULT_PRODUCT_POINTS, SiteContent, load_content, save_content

router = APIRouter(prefix="/staff/website", tags=["staff-website"])

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _log(db: Session, request: Request, user: StaffUser, action: str, details: dict | None = None) -> None:
    audit.record(db, actor_type="staff", actor_id=user.id, action=action, entity_type="website",
                 details=details, ip_address=client_ip(request))


def _products(db: Session) -> list[dict]:
    rows = db.scalars(select(Product).order_by(Product.sort_order, Product.id))
    return [{"code": p.code, "name": p.name, "description": p.description, "is_active": p.is_active,
             "points": p.points if p.points is not None else DEFAULT_PRODUCT_POINTS.get(p.code, [])}
            for p in rows]


def _settings(db: Session) -> dict:
    values = load_settings(db)
    out = {k: values.get(k, "") for k in PUBLIC_SETTING_KEYS}
    out["contrast"] = {k: branding.contrast_with_white(out[k]) for k in ("primary_color", "accent_color")
                       if HEX.match(out[k] or "")}
    return out


@router.get("")
def get_website(user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    return {"settings": _settings(db), "content": load_content(db), "products": _products(db),
            "default_content": DEFAULT_CONTENT, "min_contrast": branding.MIN_CONTRAST}


# ---- Brand, contact and chat --------------------------------------------------------------


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    company_name: str = Field(min_length=2, max_length=80)
    assistant_name: str = Field(min_length=2, max_length=30)
    primary_color: str
    accent_color: str
    phone_number: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=120)
    address: str = Field(default="", max_length=200)
    working_hours: str = Field(default="", max_length=120)
    emergency_number: str = Field(min_length=2, max_length=20)
    investor_relations_email: str = Field(default="", max_length=120)
    investor_relations_phone: str = Field(default="", max_length=40)
    welcome_message: str = Field(min_length=5, max_length=500)

    @field_validator("primary_color", "accent_color")
    @classmethod
    def _colour(cls, v: str) -> str:
        if not HEX.match(v):
            raise ValueError("Use a colour like #0F2A4A")
        if branding.contrast_with_white(v) < branding.MIN_CONTRAST:
            raise ValueError("This colour is too light: white text on it would be hard to read. Pick a darker shade.")
        return v.upper()

    @field_validator("phone_number", "emergency_number", "investor_relations_phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        if v and not re.fullmatch(r"[0-9+()\- ]+", v):
            raise ValueError("Use only digits, spaces, +, - and brackets")
        return v

    @field_validator("email", "investor_relations_email")
    @classmethod
    def _email(cls, v: str) -> str:
        if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Enter a valid email address")
        return v


@router.put("/settings")
def save_settings(body: SettingsIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                  db: Session = Depends(get_db)):
    data = body.model_dump()
    changed = []
    for key, value in data.items():
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=value))
            changed.append(key)
        elif row.value != value:
            row.value = value
            changed.append(key)
    _log(db, request, user, "website.settings_save", {"changed": changed})
    db.commit()
    return _settings(db)


# ---- Home page text --------------------------------------------------------------------


@router.put("/content")
def save_page_content(body: SiteContent, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                      db: Session = Depends(get_db)):
    save_content(db, body)
    _log(db, request, user, "website.content_save")
    db.commit()
    return load_content(db)


# ---- Products on the website -----------------------------------------------------------------


class ProductIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str
    name: str = Field(min_length=2, max_length=60)
    description: str = Field(max_length=300)
    is_active: bool
    points: list[str] = Field(max_length=4)

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        if v not in PRODUCT_CODES:
            raise ValueError("Unknown product")
        return v

    @field_validator("points")
    @classmethod
    def _points(cls, v: list[str]) -> list[str]:
        out = [p.strip() for p in v if p.strip()]
        if any(len(p) > 60 for p in out):
            raise ValueError("Keep each point under 60 characters")
        return out


class ProductsIn(BaseModel):
    products: list[ProductIn] = Field(min_length=1, max_length=len(PRODUCT_CODES))


@router.put("/products")
def save_products(body: ProductsIn, request: Request, user: StaffUser = Depends(ADMIN_ONLY),
                  db: Session = Depends(get_db)):
    codes = [p.code for p in body.products]
    if len(codes) != len(set(codes)):
        raise HTTPException(422, "Each product once")
    rows = {p.code: p for p in db.scalars(select(Product))}
    for order, item in enumerate(body.products):
        p = rows.get(item.code)
        if p is None:
            raise HTTPException(404, f"Product {item.code} not found")
        p.name, p.description, p.is_active, p.points, p.sort_order = (
            item.name, item.description, item.is_active, item.points, order)
    _log(db, request, user, "website.products_save",
         {"shown": [p.code for p in body.products if p.is_active]})
    db.commit()
    return _products(db)


# ---- Logo ----------------------------------------------------------------------------------------


@router.post("/logo")
def upload_logo(request: Request, file: UploadFile = File(...), user: StaffUser = Depends(ADMIN_ONLY),
                db: Session = Depends(get_db)):
    hit("website-logo", str(user.id), limit=20, window_seconds=3600)
    data = file.file.read(branding.MAX_LOGO_BYTES + 1)
    try:
        url = branding.save_logo(db, data)
    except branding.BrandingError as e:
        db.rollback()
        raise HTTPException(400, str(e)) from e
    _log(db, request, user, "website.logo_upload", {"size": len(data)})
    db.commit()
    return {"logo_url": url}


@router.delete("/logo")
def delete_logo(request: Request, user: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    branding.remove_logo(db)
    _log(db, request, user, "website.logo_remove")
    db.commit()
    return {"logo_url": ""}
