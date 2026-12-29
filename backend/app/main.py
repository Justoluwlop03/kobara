import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request

from app.config import get_settings
from app.db import engine, lock_down_public_api
from app.routers import (
    auth,
    chat,
    public,
    staff,
    staff_account,
    staff_ai,
    staff_chats,
    staff_quotes,
    staff_claims,
    staff_renewals,
    staff_payment,
    staff_training,
    staff_users,
    staff_website,
)

settings = get_settings()
log = logging.getLogger("kobara")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # On Supabase (Postgres), make sure no table can be read through Supabase's public web API.
    if engine.dialect.name == "postgresql":
        try:
            with engine.begin() as conn:
                locked = lock_down_public_api(conn)
            if locked:
                log.warning("Row level security was off and has been turned on for: %s", ", ".join(locked))
        except Exception:  # noqa: BLE001 - never stop the app over this, but say so loudly
            log.exception("Could not check row level security on the database tables")
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Kobara Insurance Assistant API",
    version="0.1.0",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/staff"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/health")
def health():
    return {"status": "ok", "demo_mode": settings.demo_mode}


app.include_router(public.router)
app.include_router(auth.router)
app.include_router(staff_account.router)
app.include_router(staff_users.router)
app.include_router(staff.router)
app.include_router(staff_chats.router)
app.include_router(staff_ai.router)
app.include_router(staff_training.router)
app.include_router(staff_website.router)
app.include_router(staff_quotes.router)
app.include_router(staff_quotes.rates_router)
app.include_router(staff_claims.router)
app.include_router(staff_renewals.router)
app.include_router(staff_payment.router)
app.include_router(chat.router)
