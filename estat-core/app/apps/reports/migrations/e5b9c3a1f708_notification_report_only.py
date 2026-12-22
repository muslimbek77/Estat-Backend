"""notifications: link to report (old root) only, drop form_id / year

Revision ID: e5b9c3a1f708
Revises: c4e8a1d2b7f3
Create Date: 2026-11-16 12:00:00.000000

Hisobotga oid bildirishnoma `report_id` (eski `root_id`) orqali bog'lanadi; forma va yil hisobotdan
olinadi. `form_id` / `year` takror edi va hisobot bilan zid bo'lib qolishi mumkin edi.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5b9c3a1f708'
down_revision: Union[str, None] = 'c4e8a1d2b7f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Ustun bilan birga uning FK (notifications_form_id_fkey) ham o'chadi
    op.drop_column('notifications', 'form_id')
    op.drop_column('notifications', 'year')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('notifications', sa.Column('year', sa.SmallInteger(), nullable=True))
    op.add_column('notifications', sa.Column('form_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        'notifications_form_id_fkey', 'notifications', 'forms', ['form_id'], ['id'], ondelete='SET NULL',
    )
    # Hisobotga bog'langan xabarlarda qiymatni hisobotdan tiklash mumkin
    op.execute(
        'UPDATE notifications n SET form_id = r.form_id, year = r.year '
        'FROM reports r WHERE r.id = n.report_id'
    )
