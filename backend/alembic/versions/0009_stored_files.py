"""uploaded files live in the database (stored_files), not on the server's disk

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-23

Copies any files already in UPLOAD_DIR (documents/*.pdf, branding/logo-*) into the table, so a database that was
used with disk storage keeps its PDFs and logo. The files on disk are left alone.
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


def _upload_dir() -> Path:
    from app.config import get_settings

    base = Path(get_settings().upload_dir)
    return base if base.is_absolute() else Path(__file__).resolve().parents[2] / base


def upgrade() -> None:
    table = op.create_table(
        'stored_files',
        sa.Column('key', sa.String(length=160), nullable=False),
        sa.Column('content_type', sa.String(length=64), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('key', name=op.f('pk_stored_files')),
    )
    conn = op.get_bind()
    base = _upload_dir()
    wanted = {f"documents/{n}" for (n,) in conn.execute(sa.text("SELECT storage_name FROM knowledge_documents"))}
    logo = conn.execute(sa.text("SELECT value FROM app_settings WHERE key = 'logo_file'")).scalar()
    if logo:
        wanted.add(f"branding/{Path(logo).name}")
    rows = []
    for key in sorted(wanted):
        path = base / key
        if path.suffix in _TYPES and path.is_file():
            data = path.read_bytes()
            rows.append({"key": key, "content_type": _TYPES[path.suffix], "size": len(data), "data": data,
                         "created_at": sa.func.now()})
    for row in rows:
        conn.execute(table.insert().values(**row))
    if rows:
        print(f"  copied {len(rows)} uploaded file(s) into stored_files")


def downgrade() -> None:
    op.drop_table('stored_files')
