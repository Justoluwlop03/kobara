"""Admin: staff accounts. Add people, change roles, switch accounts off, reset passwords and two-step login.

Accounts are switched off, never deleted, so the audit log keeps saying who did what.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, twofactor
from app.db import get_db
from app.models import StaffUser
from app.ratelimit import client_ip
from app.security import ADMIN_ONLY, hash_password, temporary_password

router = APIRouter(prefix="/staff/users", tags=["staff-users"])

ROLES = ("admin", "agent", "claims_officer")
DEMO_DOMAIN = "@kobara.demo"


def _out(u: StaffUser) -> dict:
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "role": u.role,
        "is_active": u.is_active,
        "two_factor_enabled": twofactor.enabled(u),
        "must_change_password": u.must_change_password,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat(),
        "demo": u.email.lower().endswith(DEMO_DOMAIN),
    }


def _get(db: Session, user_id: int) -> StaffUser:
    u = db.get(StaffUser, user_id)
    if not u:
        raise HTTPException(404, "Staff member not found")
    return u


def _other_active_admins(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count(StaffUser.id)).where(
        StaffUser.role == "admin", StaffUser.is_active.is_(True), StaffUser.id != user_id)) or 0


@router.get("")
def list_staff(admin: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    users = db.scalars(select(StaffUser).order_by(StaffUser.is_active.desc(), StaffUser.name)).all()
    return {"staff": [_out(u) for u in users], "two_factor_required": twofactor.required(db),
            "active_demo_accounts": sum(1 for u in users if u.is_active and _out(u)["demo"])}


class StaffIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    role: str = Field(pattern="^(admin|agent|claims_officer)$")


@router.post("", status_code=201)
def add_staff(body: StaffIn, request: Request, admin: StaffUser = Depends(ADMIN_ONLY), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(StaffUser.id).where(func.lower(StaffUser.email) == email)):
        raise HTTPException(409, "Someone already has an account with this email.")
    temp = temporary_password()
    u = StaffUser(name=body.name, email=email, role=body.role, password_hash=hash_password(temp),
                  must_change_password=True)
    db.add(u)
    db.flush()
    audit.record(db, actor_type="staff", actor_id=admin.id, action="staff.created", entity_type="staff_user",
                 entity_id=u.id, details={"role": u.role}, ip_address=client_ip(request))
    db.commit()
    # Shown once to the admin, who passes it on. They must choose their own password at first sign-in.
    return {"staff": _out(u), "temporary_password": temp}


class StaffUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: str | None = Field(default=None, pattern="^(admin|agent|claims_officer)$")
    is_active: bool | None = None


@router.patch("/{user_id}")
def update_staff(user_id: int, body: StaffUpdate, request: Request, admin: StaffUser = Depends(ADMIN_ONLY),
                 db: Session = Depends(get_db)):
    u = _get(db, user_id)
    changes: dict = {}
    losing_admin = (body.role not in (None, "admin") and u.role == "admin") or (body.is_active is False and u.role == "admin")
    if losing_admin and u.is_active and _other_active_admins(db, u.id) == 0:
        raise HTTPException(409, "This is the last admin. Make someone else an admin first.")
    if u.id == admin.id and (body.is_active is False or body.role not in (None, "admin")):
        raise HTTPException(409, "You can't switch off or demote your own account. Ask another admin.")
    if body.name and body.name != u.name:
        changes["name"] = body.name
        u.name = body.name
    if body.role and body.role != u.role:
        changes["role"] = [u.role, body.role]
        u.role = body.role
        u.session_version += 1
    if body.is_active is not None and body.is_active != u.is_active:
        changes["is_active"] = body.is_active
        u.is_active = body.is_active
        u.session_version += 1  # switched off: signed out everywhere at once
    if changes:
        audit.record(db, actor_type="staff", actor_id=admin.id, action="staff.updated", entity_type="staff_user",
                     entity_id=u.id, details=changes, ip_address=client_ip(request))
        db.commit()
    return _out(u)


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, request: Request, admin: StaffUser = Depends(ADMIN_ONLY),
                   db: Session = Depends(get_db)):
    u = _get(db, user_id)
    if u.id == admin.id:
        raise HTTPException(409, "Change your own password in My account.")
    temp = temporary_password()
    u.password_hash = hash_password(temp)
    u.must_change_password = True
    u.session_version += 1
    audit.record(db, actor_type="staff", actor_id=admin.id, action="staff.password_reset", entity_type="staff_user",
                 entity_id=u.id, ip_address=client_ip(request))
    db.commit()
    return {"staff": _out(u), "temporary_password": temp}


@router.post("/{user_id}/reset-two-factor")
def reset_two_factor(user_id: int, request: Request, admin: StaffUser = Depends(ADMIN_ONLY),
                     db: Session = Depends(get_db)):
    """For someone who lost their phone: they set it up again at next sign-in."""
    u = _get(db, user_id)
    if u.id == admin.id:
        raise HTTPException(409, "Ask another admin to reset your two-step login.")
    twofactor.clear(u)
    u.session_version += 1
    audit.record(db, actor_type="staff", actor_id=admin.id, action="staff.two_factor_reset", entity_type="staff_user",
                 entity_id=u.id, ip_address=client_ip(request))
    db.commit()
    return _out(u)


class PolicyIn(BaseModel):
    two_factor_required: bool


@router.put("/policy")
def set_policy(body: PolicyIn, request: Request, admin: StaffUser = Depends(ADMIN_ONLY),
               db: Session = Depends(get_db)):
    if body.two_factor_required and not twofactor.enabled(admin):
        raise HTTPException(409, "Turn on two-step login for your own account first (My account).")
    twofactor.set_required(db, body.two_factor_required)
    audit.record(db, actor_type="staff", actor_id=admin.id, action="staff.policy_updated",
                 details={"two_factor_required": body.two_factor_required}, ip_address=client_ip(request))
    db.commit()
    return {"two_factor_required": body.two_factor_required}
