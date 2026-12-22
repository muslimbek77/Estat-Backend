"""drop organization_forms

Revision ID: d7a3f0c9e215
Revises: beaf42bf98e2
Create Date: 2026-11-13 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7a3f0c9e215'
down_revision: Union[str, None] = 'beaf42bf98e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Tashkilot <-> forma biriktirish kerak emas
    op.drop_table('organization_forms')


def downgrade() -> None:
    """Downgrade schema."""
    op.create_table('organization_forms',
    sa.Column('organization_id', sa.BigInteger(), nullable=False),
    sa.Column('form_id', sa.BigInteger(), nullable=False),
    sa.Column('year_from', sa.SmallInteger(), nullable=True),
    sa.Column('year_to', sa.SmallInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False, start=1, increment=1, minvalue=1, maxvalue=9223372036854775807, cycle=False, cache=1), autoincrement=True, nullable=False),
    sa.ForeignKeyConstraint(['form_id'], ['forms.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('organization_id', 'form_id', name='uq_organization_forms_org_form'),
    info={'app': 'organizations'}
    )
    op.create_index(op.f('ix_organization_forms_created_at'), 'organization_forms', ['created_at'], unique=False)
    op.create_index(op.f('ix_organization_forms_form_id'), 'organization_forms', ['form_id'], unique=False)
    op.create_index(op.f('ix_organization_forms_id'), 'organization_forms', ['id'], unique=False)
    op.create_index(op.f('ix_organization_forms_organization_id'), 'organization_forms', ['organization_id'], unique=False)
