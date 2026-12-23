"""Two-step login with an authenticator app (TOTP, RFC 6238: Google Authenticator, Microsoft Authenticator, ...).

The secret is stored encrypted. A code is accepted for the current 30-second step and one step either side
(phone clocks drift), and never twice: the last accepted step is remembered.
"""

import hmac
import io
import time

import pyotp
import segno
from sqlalchemy.orm import Session

from app import crypto
from app.models import AppSetting, StaffUser

REQUIRE_KEY = "staff_require_2fa"
ISSUER = "Kobara staff"


def required(db: Session) -> bool:
    row = db.get(AppSetting, REQUIRE_KEY)
    return bool(row and row.value == "true")


def set_required(db: Session, value: bool) -> None:
    row = db.get(AppSetting, REQUIRE_KEY)
    if row is None:
        db.add(AppSetting(key=REQUIRE_KEY, value="true" if value else "false"))
    else:
        row.value = "true" if value else "false"


def enabled(user: StaffUser) -> bool:
    return bool(user.totp_secret)


def start_setup(user: StaffUser, issuer: str = ISSUER) -> dict:
    """New secret, kept as pending until the person proves their app works by entering a code."""
    secret = pyotp.random_base32()
    user.totp_pending_secret = crypto.encrypt(secret)
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=issuer)
    buf = io.BytesIO()
    segno.make(uri, error="m").save(buf, kind="svg", scale=5, border=2, xmldecl=False, svgns=True)
    # Spaced in fours so it can be typed into the app by hand.
    return {"secret": " ".join(secret[i:i + 4] for i in range(0, len(secret), 4)), "uri": uri,
            "qr_svg": buf.getvalue().decode()}


def _clean(code: str) -> str:
    return "".join(ch for ch in code if ch.isdigit())


def _match(secret: str, code: str, last_step: int | None) -> int | None:
    code = _clean(code)
    if len(code) != 6:
        return None
    totp = pyotp.TOTP(secret)
    now = int(time.time()) // totp.interval
    for step in (now - 1, now, now + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(totp.generate_otp(step), code):
            return step
    return None


def confirm_setup(user: StaffUser, code: str) -> bool:
    if not user.totp_pending_secret:
        return False
    secret = crypto.decrypt(user.totp_pending_secret)
    step = _match(secret, code, None)
    if step is None:
        return False
    user.totp_secret, user.totp_pending_secret, user.totp_last_step = user.totp_pending_secret, None, step
    return True


def verify(user: StaffUser, code: str) -> bool:
    if not user.totp_secret:
        return False
    try:
        secret = crypto.decrypt(user.totp_secret)
    except crypto.DecryptError:
        return False
    step = _match(secret, code, user.totp_last_step)
    if step is None:
        return False
    user.totp_last_step = step
    return True


def clear(user: StaffUser) -> None:
    user.totp_secret = user.totp_pending_secret = user.totp_last_step = None
