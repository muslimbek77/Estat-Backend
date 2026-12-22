"""references: name_cyr / name_kr / name_en

Revision ID: a2c6e8f1d3b4
Revises: babf5117adfb
Create Date: 2026-11-16 14:00:00.000000

Nomlar 5 tilda: uz (majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en. Yangilari ixtiyoriy:
bo'sh bo'lsa `uz` ko'rsatiladi (estat_common.i18n.localized).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2c6e8f1d3b4'
down_revision: Union[str, None] = 'babf5117adfb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_LANGUAGES = ('cyr', 'kr', 'en')
# (jadval, ustun uzunligi - name_uz bilan bir xil)
TABLES = (
    ('regions', 150),
    ('spheres', 150),
    ('periods', 100),
)


def upgrade() -> None:
    """Upgrade schema."""
    for table, length in TABLES:
        for lang in NEW_LANGUAGES:
            op.add_column(table, sa.Column(f'name_{lang}', sa.String(length=length), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for table, _ in TABLES:
        for lang in NEW_LANGUAGES:
            op.drop_column(table, f'name_{lang}')
