"""My account: change my password, set up or turn off two-step login."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import audit, twofactor
from app.db import get_db
from app.models import AppSetting, StaffUser
from app.ratelimit import client_ip, hit
from app.routers.auth import staff_out
from app.security import current_staff, hash_password, password_problem, set_session_cookies, verify_password

router = APIRouter(prefix="/staff/account", tags=["staff-account"])


@router.get("")
def my_account(user: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    return {
        **staff_out(user, db).model_dump(),
        "must_change_password": user.must_change_password,
        "two_factor_required": twofactor.required(db),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "password_changed_at": user.password_changed_at.isoformat() if user.password_changed_at else None,
    }


def _check_password(user: StaffUser, password: str) -> None:
    hit("account-password", str(user.id), limit=5, window_seconds=300)
    if not verify_password(user.password_hash, password):
        raise HTTPException(400, "Your current password is not right.")


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


@router.post("/password")
def change_password(body: PasswordIn, request: Request, response: Response,
                    user: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    _check_password(user, body.current_password)
    if body.new_password == body.current_password:
        raise HTTPException(422, "Choose a password different from the current one.")
    problem = password_problem(body.new_password, user.email, user.name)
    if problem:
        raise HTTPException(422, problem)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.password_changed_at = datetime.now(timezone.utc)
    user.session_version += 1  # signs out every other browser; this one gets a fresh cookie below
    audit.record(db, actor_type="staff", actor_id=user.id, action="staff.password_changed",
                 ip_address=client_ip(request))
    db.commit()
    set_session_cookies(response, user)
    return staff_out(user, db)


class PasswordOnly(BaseModel):
    password: str = Field(max_length=256)


def _company_name(db: Session) -> str:
    row = db.get(AppSetting, "company_name")
    return f"{row.value} staff" if row and row.value else twofactor.ISSUER


@router.post("/two-factor/start")
def two_factor_start(body: PasswordOnly, user: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    _check_password(user, body.password)
    if twofactor.enabled(user):
        raise HTTPException(409, "Two-step login is already on. Turn it off first to move it to a new phone.")
    out = twofactor.start_setup(user, issuer=_company_name(db))
    db.commit()
    return out


class CodeIn(BaseModel):
    code: str = Field(max_length=12)


@router.post("/two-factor/confirm")
def two_factor_confirm(body: CodeIn, request: Request, user: StaffUser = Depends(current_staff),
                       db: Session = Depends(get_db)):
    hit("account-2fa", str(user.id), limit=8, window_seconds=300)
    if not user.totp_pending_secret:
        raise HTTPException(409, "Start the set-up again.")
    if not twofactor.confirm_setup(user, body.code):
        raise HTTPException(422, "That code is not right. Check the time on your phone and try the newest code.")
    audit.record(db, actor_type="staff", actor_id=user.id, action="staff.two_factor_enabled",
                 ip_address=client_ip(request))
    db.commit()
    return staff_out(user, db)


class DisableIn(BaseModel):
    password: str = Field(max_length=256)
    code: str = Field(max_length=12)


@router.post("/two-factor/disable")
def two_factor_disable(body: DisableIn, request: Request, user: StaffUser = Depends(current_staff),
                       db: Session = Depends(get_db)):
    if twofactor.required(db):
        raise HTTPException(409, "Two-step login is required for all staff. Ask an admin if you lost your phone.")
    _check_password(user, body.password)
    if not twofactor.verify(user, body.code):
        raise HTTPException(422, "That code is not right.")
    twofactor.clear(user)
    audit.record(db, actor_type="staff", actor_id=user.id, action="staff.two_factor_disabled",
                 ip_address=client_ip(request))
    db.commit()
    return staff_out(user, db)
