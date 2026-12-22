"""forms: period_type -> period_id (FK periods)

Revision ID: f3a7d2c8b915
Revises: 977f75907459
Create Date: 2026-11-16 13:00:00.000000

Forma davri `Period` ga to'g'ridan-to'g'ri bog'lanadi (eski `FormType.period`); davriylik
`periods.period_type` dan olinadi. Mavjud formalar o'z davriyligidagi birinchi davrga bog'lanadi
(`order`, keyin `number` bo'yicha).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3a7d2c8b915'
down_revision: Union[str, None] = '977f75907459'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('forms', sa.Column('period_id', sa.BigInteger(), nullable=True))
    op.execute(
        """
        UPDATE forms f SET period_id = (
            SELECT p.id FROM periods p WHERE p.period_type = f.period_type
            ORDER BY p."order", p.number, p.id LIMIT 1
        )
        """
    )
    # Davriyligiga mos davr topilmagan forma bo'lsa - aniq xabar bilan to'xtash (NOT NULL xatosi o'rniga)
    op.execute(
        """
        DO $$
        DECLARE missing text;
        BEGIN
            SELECT string_agg(code || ' (' || period_type || ')', ', ') INTO missing
            FROM forms WHERE period_id IS NULL;
            IF missing IS NOT NULL THEN
                RAISE EXCEPTION 'periods jadvalida davr yo''q, formalar: %', missing;
            END IF;
        END $$;
        """
    )
    op.alter_column('forms', 'period_id', existing_type=sa.BigInteger(), nullable=False)
    op.create_foreign_key(
        'forms_period_id_fkey', 'forms', 'periods', ['period_id'], ['id'], ondelete='RESTRICT',
    )
    op.create_index(op.f('ix_forms_period_id'), 'forms', ['period_id'], unique=False)
    op.drop_index(op.f('ix_forms_period_type'), table_name='forms')
    op.drop_column('forms', 'period_type')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('forms', sa.Column('period_type', sa.String(length=16), nullable=True))
    op.execute('UPDATE forms f SET period_type = p.period_type FROM periods p WHERE p.id = f.period_id')
    op.alter_column('forms', 'period_type', existing_type=sa.String(length=16), nullable=False)
    op.create_index(op.f('ix_forms_period_type'), 'forms', ['period_type'], unique=False)
    op.drop_index(op.f('ix_forms_period_id'), table_name='forms')
    op.drop_constraint('forms_period_id_fkey', 'forms', type_='foreignkey')
    op.drop_column('forms', 'period_id')
