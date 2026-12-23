from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, twofactor
from app.config import get_settings
from app.db import get_db
from app.models import StaffUser
from app.ratelimit import client_ip, hit
from app.security import (
    clear_session_cookies,
    current_staff,
    load_staff,
    set_session_cookies,
    setup_needed,
    verify_password,
)

router = APIRouter(prefix="/staff", tags=["staff-auth"])

CHALLENGE_MINUTES = 5


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)


class TwoFactorIn(BaseModel):
    challenge: str = Field(max_length=512)
    code: str = Field(max_length=12)


class StaffOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    two_factor_enabled: bool = False
    # "password" or "two_factor" while the account must finish setting up before using the dashboard.
    setup_required: str | None = None


def staff_out(u: StaffUser, db: Session) -> StaffOut:
    return StaffOut(id=u.id, name=u.name, email=u.email, role=u.role, two_factor_enabled=twofactor.enabled(u),
                    setup_required=setup_needed(u, db))


def _challenges() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt="kobara-staff-2fa-challenge")


def _finish_login(user: StaffUser, request: Request, response: Response, db: Session) -> StaffOut:
    user.last_login_at = datetime.now(timezone.utc)
    audit.record(db, actor_type="staff", actor_id=user.id, action="staff.login", ip_address=client_ip(request))
    db.commit()
    set_session_cookies(response, user)
    return staff_out(user, db)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    # Per-IP and per-account limits slow down password guessing.
    hit("login-ip", ip, limit=10, window_seconds=300)
    hit("login-email", body.email.lower(), limit=5, window_seconds=300)

    user = db.scalar(select(StaffUser).where(func.lower(StaffUser.email) == body.email.lower()))
    ok = verify_password(user.password_hash if user else None, body.password)
    if not ok or not user or not user.is_active:
        audit.record(db, actor_type="system", action="staff.login_failed",
                     details={"email": body.email.lower()}, ip_address=ip)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")

    if twofactor.enabled(user):
        # Password was right; no session until the code from the authenticator app is entered too.
        token = _challenges().dumps({"uid": user.id, "sv": user.session_version})
        return {"two_factor_required": True, "challenge": token}
    return _finish_login(user, request, response, db)


@router.post("/login/two-factor", response_model=StaffOut)
def login_two_factor(body: TwoFactorIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    hit("2fa-ip", ip, limit=10, window_seconds=300)
    try:
        data = _challenges().loads(body.challenge, max_age=CHALLENGE_MINUTES * 60)
    except (BadSignature, SignatureExpired):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This sign-in has expired. Enter your password again.")
    user = db.get(StaffUser, data.get("uid"))
    if not user or not user.is_active or user.session_version != data.get("sv"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This sign-in has expired. Enter your password again.")
    hit("2fa-user", str(user.id), limit=5, window_seconds=300)
    if not twofactor.verify(user, body.code):
        audit.record(db, actor_type="staff", actor_id=user.id, action="staff.two_factor_failed", ip_address=ip)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That code is not right. Check the app and try again.")
    return _finish_login(user, request, response, db)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    user = load_staff(request, db)
    if user:
        user.session_version += 1  # invalidates every existing cookie for this user
        audit.record(db, actor_type="staff", actor_id=user.id, action="staff.logout", ip_address=client_ip(request))
        db.commit()
    clear_session_cookies(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=StaffOut)
def me(user: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    return staff_out(user, db)
