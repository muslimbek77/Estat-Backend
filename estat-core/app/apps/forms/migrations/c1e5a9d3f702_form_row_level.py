"""form_rows.level: satr chekinishi ("shu jumladan" satrlari)

Revision ID: c1e5a9d3f702
Revises: b8d4f0a6c2e7
Create Date: 2026-11-17 12:00:00.000000

Frontend jadvalni chizishda "shu jumladan" satrlarini ichkariga suradi. Eski JSON'da bu faqat HTML
(`&nbsp;`, `padding-left`) bilan berilgan edi, endi alohida son: 0 - asosiy satr, 1 - uning tarkibi ...
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1e5a9d3f702'
down_revision: Union[str, None] = 'b8d4f0a6c2e7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('form_rows', sa.Column('level', sa.SmallInteger(), server_default='0', nullable=False))
    op.create_check_constraint('ck_form_rows_level', 'form_rows', 'level >= 0 AND level <= 10')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_form_rows_level', 'form_rows', type_='check')
    op.drop_column('form_rows', 'level')
