"""visitor type on conversations (customer, prospect, investor, other)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('conversations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('visitor_type', sa.String(length=16), nullable=True))
        batch_op.create_index(batch_op.f('ix_conversations_visitor_type'), ['visitor_type'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('conversations', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_conversations_visitor_type'))
        batch_op.drop_column('visitor_type')
