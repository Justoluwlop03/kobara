"""quote requests become requests: quotes and call-backs (leads)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('quote_requests', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.String(length=16), nullable=False, server_default='quote'))
        batch_op.add_column(sa.Column('consent_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('topic', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('visitor_type', sa.String(length=16), nullable=True))
        batch_op.alter_column('product_id', existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column('email', existing_type=sa.String(length=255), nullable=True)
        batch_op.create_index(batch_op.f('ix_quote_requests_kind'), ['kind'], unique=False)
        batch_op.create_foreign_key('fk_quote_requests_consent_id_consents', 'consents', ['consent_id'], ['id'],
                                    ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('quote_requests', schema=None) as batch_op:
        batch_op.drop_constraint('fk_quote_requests_consent_id_consents', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_quote_requests_kind'))
        batch_op.alter_column('email', existing_type=sa.String(length=255), nullable=False)
        batch_op.alter_column('product_id', existing_type=sa.Integer(), nullable=False)
        batch_op.drop_column('visitor_type')
        batch_op.drop_column('topic')
        batch_op.drop_column('consent_id')
        batch_op.drop_column('kind')
