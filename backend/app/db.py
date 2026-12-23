from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_url(url: str) -> str:
    """Use the psycopg 3 driver for Postgres URLs copied straight from Supabase (postgresql://...)."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str):
    url = normalize_url(url)
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif url.startswith("postgresql"):
        # Supabase's pooler (Supavisor) in transaction mode cannot keep prepared statements,
        # so turn them off; it is harmless on a direct or session-mode connection.
        # Keep the pool small: the free plan allows only a few dozen connections in total.
        kwargs.update(
            connect_args={"prepare_threshold": None, "connect_timeout": 10},
            pool_size=5,
            max_overflow=5,
            pool_recycle=300,
        )
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # enforce foreign keys in SQLite
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return engine


# On Supabase, every table in the "public" schema is also reachable through Supabase's own
# web API (PostgREST) with the publishable key, which is meant to be public. This app never
# uses that API: only the backend reads the database, through its own connection. So every
# table gets row level security with no policies (the web API roles see nothing), and those
# roles lose their table privileges. The backend connects as the database owner, which
# row level security does not restrict.
API_ROLES = ("anon", "authenticated")


def lock_down_public_api(conn: Connection) -> list[str]:
    """Enable RLS on every table in the public schema and revoke the web API roles. Postgres only.
    Returns the tables that were changed."""
    if conn.dialect.name != "postgresql":
        return []
    tables = conn.execute(
        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity")
    ).scalars().all()
    for t in tables:
        conn.execute(text(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY'))
    roles = conn.execute(
        text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:r)"), {"r": list(API_ROLES)}
    ).scalars().all()
    for role in roles:
        conn.execute(text(f'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM "{role}"'))
        conn.execute(text(f'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM "{role}"'))
    return list(tables)


def exposed_tables(conn: Connection) -> list[str]:
    """Public tables the Supabase web API could read: no RLS. Empty on SQLite."""
    if conn.dialect.name != "postgresql":
        return []
    return list(
        conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity")
        ).scalars().all()
    )


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
