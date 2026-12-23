"""Staff authentication: Argon2 passwords, signed HTTP-only session cookie,
double-submit CSRF token, and role checks."""

import hmac
import secrets
from collections.abc import Callable

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app import twofactor
from app.config import get_settings
from app.db import get_db
from app.models import StaffUser

SESSION_COOKIE = "kobara_staff"
CSRF_COOKIE = "kobara_csrf"
CSRF_HEADER = "x-csrf-token"

_hasher = PasswordHasher()
# A real hash used to equalise timing when the email doesn't exist.
_DUMMY_HASH = _hasher.hash("timing-equaliser")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        ok = _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    return ok and password_hash is not None


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt="kobara-staff-session")


def set_session_cookies(response: Response, user: StaffUser) -> str:
    settings = get_settings()
    token = _serializer().dumps({"uid": user.id, "sv": user.session_version})
    max_age = settings.staff_session_hours * 3600
    csrf = secrets.token_urlsafe(32)
    common = {"max_age": max_age, "secure": settings.is_production, "samesite": "lax", "path": "/"}
    response.set_cookie(SESSION_COOKIE, token, httponly=True, **common)
    # Readable by the frontend JS so it can echo it in the X-CSRF-Token header.
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, **common)
    return csrf


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def load_staff(request: Request, db: Session) -> StaffUser | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=get_settings().staff_session_hours * 3600)
    except (BadSignature, SignatureExpired):
        return None
    user = db.get(StaffUser, data.get("uid"))
    if not user or not user.is_active or user.session_version != data.get("sv"):
        return None
    return user


def check_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get(CSRF_HEADER, "")
    if not cookie or not header or not hmac.compare_digest(cookie, header):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF check failed")


# Pages a person may use while their account still needs a new password or two-step login set up.
SETUP_PATHS = ("/staff/me", "/staff/logout", "/staff/account")


def setup_needed(user: StaffUser, db: Session) -> str | None:
    if user.must_change_password:
        return "password"
    if not twofactor.enabled(user) and twofactor.required(db):
        return "two_factor"
    return None


def current_staff(request: Request, db: Session = Depends(get_db)) -> StaffUser:
    user = load_staff(request, db)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    check_csrf(request)
    if not request.url.path.startswith(SETUP_PATHS):
        need = setup_needed(user, db)
        if need == "password":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Choose a new password first (My account).")
        if need == "two_factor":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Set up two-step login first (My account).")
    return user


# ---- Passwords -------------------------------------------------------------------------------

MIN_PASSWORD = 10
_COMMON = {"password", "password1", "password123", "1234567890", "qwertyuiop", "letmein123", "welcome123",
           "kobara123", "insurance1", "admin12345", "iloveyou12", "abcdefghij", "0123456789"}


def password_problem(password: str, email: str, name: str = "") -> str | None:
    """Why a new password is not good enough, or None."""
    if len(password) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    if len(password) > 128:
        return "Use at most 128 characters."
    low = password.lower()
    if low in _COMMON or len(set(low)) < 4:
        return "That password is too easy to guess."
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in low:
        return "Don't use your email address in your password."
    first = (name.split() or [""])[0].lower()
    if len(first) >= 4 and first in low and len(password) < 16:
        return "Don't build your password around your name."
    return None


def temporary_password() -> str:
    """Easy to read out over the phone: 3 groups of 4, no look-alike characters."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3))


def require_roles(*roles: str) -> Callable[..., StaffUser]:
    """Dependency factory. Admin is always allowed."""

    def dep(user: StaffUser = Depends(current_staff)) -> StaffUser:
        if user.role != "admin" and user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot do this")
        return user

    return dep


# Permission groups from the spec:
#   admin: everything | agent: chats, quotes, renewals | claims officer: chats, claims
CAN_CHATS = require_roles("agent", "claims_officer")
CAN_QUOTES = require_roles("agent")
CAN_RENEWALS = require_roles("agent")
CAN_CLAIMS = require_roles("claims_officer")
ADMIN_ONLY = require_roles()
