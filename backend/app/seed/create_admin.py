"""Create the first real admin (or regain access), from the server's command line.

    python -m app.seed.create_admin --email you@company.com --name "Your Name"
    python -m app.seed.create_admin --email you@company.com --switch-off-demo

Prints a temporary password once; the person must choose their own at first sign-in.
If the email already has an account it is made an admin, switched on, its password reset and its
two-step login cleared (use this if the last admin lost their phone).
--switch-off-demo also switches off every @kobara.demo sample account.
"""

import argparse
import sys

from sqlalchemy import func, select

from app import audit, twofactor
from app.db import SessionLocal
from app.models import StaffUser
from app.routers.staff_users import DEMO_DOMAIN
from app.security import hash_password, temporary_password


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", help="needed when creating a new account")
    ap.add_argument("--switch-off-demo", action="store_true", help="switch off all @kobara.demo accounts")
    args = ap.parse_args(argv)
    email = args.email.strip().lower()
    if "@" not in email or email.endswith(DEMO_DOMAIN):
        print("Give a real email address.", file=sys.stderr)
        return 2

    temp = temporary_password()
    with SessionLocal() as db:
        user = db.scalar(select(StaffUser).where(func.lower(StaffUser.email) == email))
        if user is None:
            if not args.name or len(args.name.strip()) < 2:
                print("New account: give --name too.", file=sys.stderr)
                return 2
            user = StaffUser(name=args.name.strip(), email=email, role="admin", password_hash=hash_password(temp),
                             must_change_password=True)
            db.add(user)
            db.flush()
            what = "Created admin"
        else:
            user.role, user.is_active = "admin", True
            user.password_hash = hash_password(temp)
            user.must_change_password = True
            twofactor.clear(user)
            user.session_version += 1
            what = "Reset and made admin"
        audit.record(db, actor_type="system", action="staff.admin_created_from_cli", entity_type="staff_user",
                     entity_id=user.id)
        switched = 0
        if args.switch_off_demo:
            for u in db.scalars(select(StaffUser).where(StaffUser.email.ilike(f"%{DEMO_DOMAIN}"),
                                                        StaffUser.is_active.is_(True))):
                u.is_active = False
                u.session_version += 1
                switched += 1
            if switched:
                audit.record(db, actor_type="system", action="staff.demo_accounts_switched_off",
                             details={"count": switched})
        db.commit()

    print(f"{what}: {email}")
    print(f"Temporary password (shown once): {temp}")
    print("Sign in at /staff/login, then choose your own password.")
    if args.switch_off_demo:
        print(f"Switched off {switched} demo account(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
