"""departments: name_cyr / name_kr / name_en

Revision ID: c3e9a5b7d1f2
Revises: 6745fecd6eb1
Create Date: 2026-11-16 14:00:00.000000

Nomlar 5 tilda: uz (majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en. Yangilari ixtiyoriy:
bo'sh bo'lsa `uz` ko'rsatiladi (estat_common.i18n.localized).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3e9a5b7d1f2'
down_revision: Union[str, None] = '6745fecd6eb1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_LANGUAGES = ('cyr', 'kr', 'en')


def upgrade() -> None:
    """Upgrade schema."""
    for lang in NEW_LANGUAGES:
        op.add_column('departments', sa.Column(f'name_{lang}', sa.String(length=255), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for lang in NEW_LANGUAGES:
        op.drop_column('departments', f'name_{lang}')
