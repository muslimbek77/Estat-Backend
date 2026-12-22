"""report soato/oked lengths match organizations

Revision ID: c4e8a1d2b7f3
Revises: a10869486798
Create Date: 2026-11-13 08:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4e8a1d2b7f3'
down_revision: Union[str, None] = 'a10869486798'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = ('beaf42bf98e2',)

# (jadval, ustun, eski uzunlik, yangi uzunlik) - organizations dagi kodlar bilan bir xil
COLUMNS = (
    ('reports', 'soato', 10, 14),
    ('reports', 'oked', 10, 5),
    ('oked_changes', 'old_oked', 10, 5),
    ('oked_changes', 'new_oked', 10, 5),
)


def upgrade() -> None:
    """Upgrade schema."""
    for table, column, old, new in COLUMNS:
        op.alter_column(table, column, existing_type=sa.String(length=old),
                        type_=sa.String(length=new), existing_nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    for table, column, old, new in reversed(COLUMNS):
        op.alter_column(table, column, existing_type=sa.String(length=new),
                        type_=sa.String(length=old), existing_nullable=True)
