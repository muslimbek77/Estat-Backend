"""form_rules, form_versions.rules_status / rule_sources

Revision ID: e7b2c5f9a841
Revises: c1e5a9d3f702
Create Date: 2026-11-18 09:00:00.000000

Forma qoidalari ma'lumot sifatida (ARCHITECTURE.md 10.1): eski logic_*.js o'rniga EL spec JSON'i.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'e7b2c5f9a841'
down_revision: Union[str, None] = 'c1e5a9d3f702'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('form_versions', sa.Column('rules_status', sa.String(length=16), server_default='none', nullable=False))
    op.add_column('form_versions', sa.Column(
        'rule_sources', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False,
    ))
    op.create_table(
        'form_rules',
        sa.Column('form_version_id', sa.BigInteger(), nullable=False),
        sa.Column('section_id', sa.BigInteger(), nullable=True),
        sa.Column('order', sa.Integer(), server_default='0', nullable=False),
        sa.Column('no', sa.String(length=32), nullable=True),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('severity', sa.String(length=8), server_default='error', nullable=False),
        sa.Column('needs_comment', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('spec', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(['form_version_id'], ['form_versions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['form_sections.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        info={'app': 'forms'},
    )
    op.create_index('ix_form_rules_version_section_order', 'form_rules', ['form_version_id', 'section_id', 'order'])
    op.create_index(op.f('ix_form_rules_section_id'), 'form_rules', ['section_id'])
    op.create_index(op.f('ix_form_rules_created_at'), 'form_rules', ['created_at'])
    op.create_index(op.f('ix_form_rules_id'), 'form_rules', ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('form_rules')
    op.drop_column('form_versions', 'rule_sources')
    op.drop_column('form_versions', 'rules_status')
