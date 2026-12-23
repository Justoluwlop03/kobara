"""Copy every row from one database to another, for example from the local SQLite file to Supabase.

The target must already have the tables (run `alembic upgrade head` against it first) and be empty.

    python -m app.seed.copy_db --source sqlite:///./kobara_dev.db
    python -m app.seed.copy_db --source sqlite:///./kobara_dev.db --target postgresql://...   (default: DATABASE_URL)

Nothing is written unless every table copies: it runs in one transaction.
"""

import argparse
import sys

from sqlalchemy import func, inspect, select, text

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.config import get_settings
from app.db import Base, lock_down_public_api, make_engine

BATCH = 500


def _safe(url: str) -> str:
    """The URL without its password, for printing."""
    if "@" in url and "://" in url:
        scheme, rest = url.split("://", 1)
        creds, host = rest.rsplit("@", 1)
        return f"{scheme}://{creds.split(':', 1)[0]}:***@{host}"
    return url


def copy(source_url: str, target_url: str) -> dict[str, int]:
    src, dst = make_engine(source_url), make_engine(target_url)
    tables = Base.metadata.sorted_tables  # parents before children
    missing = [t.name for t in tables if not inspect(dst).has_table(t.name)]
    if missing:
        raise SystemExit(f"The target has no tables {missing}. Run `alembic upgrade head` against it first.")

    counts: dict[str, int] = {}
    with src.connect() as s, dst.begin() as d:
        busy = [t.name for t in tables if d.execute(select(func.count()).select_from(t)).scalar()]
        if busy:
            raise SystemExit(f"The target already has data in {busy}. Copy only into an empty database.")
        for t in tables:
            rows = [dict(r) for r in s.execute(select(t)).mappings()]
            for i in range(0, len(rows), BATCH):
                d.execute(t.insert(), rows[i : i + BATCH])
            counts[t.name] = len(rows)
        if d.dialect.name == "postgresql":
            # Rows were inserted with their ids, so move each id counter past the highest id.
            for t in tables:
                pk = list(t.primary_key.columns)
                if len(pk) == 1 and pk[0].autoincrement in (True, "auto") and pk[0].type.python_type is int:
                    d.execute(
                        text(
                            f"SELECT setval(pg_get_serial_sequence('\"{t.name}\"', '{pk[0].name}'), "
                            f"COALESCE((SELECT MAX(\"{pk[0].name}\") FROM \"{t.name}\"), 1), "
                            f"(SELECT MAX(\"{pk[0].name}\") FROM \"{t.name}\") IS NOT NULL)"
                        )
                    )
            lock_down_public_api(d)
    return counts


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", required=True, help="database to copy from")
    p.add_argument("--target", default=None, help="database to copy into (default: DATABASE_URL)")
    a = p.parse_args()
    target = a.target or get_settings().database_url
    if target == a.source:
        sys.exit("Source and target are the same database.")
    print(f"Copying {_safe(a.source)} -> {_safe(target)}")
    counts = copy(a.source, target)
    for name, n in counts.items():
        if n:
            print(f"  {name}: {n}")
    print(f"Done: {sum(counts.values())} rows.")


if __name__ == "__main__":
    main()
