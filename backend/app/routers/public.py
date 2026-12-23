"""Public, unauthenticated endpoints for the customer website."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import AppSetting, Product
from app.site_content import DEFAULT_PRODUCT_POINTS, load_content

router = APIRouter(prefix="/public", tags=["public"])

PUBLIC_SETTING_KEYS = (
    "company_name",
    "assistant_name",
    "logo_url",
    "primary_color",
    "accent_color",
    "phone_number",
    "emergency_number",
    "working_hours",
    "welcome_message",
    "email",
    "address",
    "investor_relations_email",
    "investor_relations_phone",
)


def load_settings(db: Session) -> dict[str, str]:
    return {s.key: s.value for s in db.scalars(select(AppSetting))}


@router.get("/settings")
def public_settings(db: Session = Depends(get_db)):
    values = load_settings(db)
    out = {k: values.get(k, "") for k in PUBLIC_SETTING_KEYS}
    out["demo_mode"] = get_settings().demo_mode
    out["content"] = load_content(db)
    return out


@router.get("/products")
def products(db: Session = Depends(get_db)):
    rows = db.scalars(select(Product).where(Product.is_active).order_by(Product.sort_order))
    return [
        {"code": p.code, "name": p.name, "tagline": p.tagline, "description": p.description,
         "points": p.points if p.points is not None else DEFAULT_PRODUCT_POINTS.get(p.code, [])}
        for p in rows
    ]


@router.get("/logo")
def logo(db: Session = Depends(get_db)):
    """The uploaded logo. Only PNG, JPEG or WebP is ever stored (checked on upload)."""
    from app import branding

    found = branding.current_logo(db)
    if not found:
        raise HTTPException(404, "No logo")
    path, media_type = found
    return FileResponse(path, media_type=media_type,
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "public, max-age=300",
                                 "Content-Security-Policy": "default-src 'none'"})
