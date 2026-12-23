from logging.config import fileConfig

from alembic import context

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.config import get_settings
from app.db import Base, lock_down_public_api, make_engine, normalize_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def render_item(type_, obj, autogen_context):
    """Render our UTCDateTime decorator as a plain timezone-aware DateTime column."""
    if type_ == "type" and isinstance(obj, models.UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def _url() -> str:
    return normalize_url(config.attributes.get("database_url") or get_settings().database_url)


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True,
                      render_as_batch=_url().startswith("sqlite"))
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata,
                          render_as_batch=_url().startswith("sqlite"), compare_type=True,
                          render_item=render_item)
        with context.begin_transaction():
            context.run_migrations()
            # Supabase: keep every table, including new ones, away from its public web API.
            locked = lock_down_public_api(connection)
            if locked:
                print(f"Row level security turned on for: {', '.join(locked)}")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
