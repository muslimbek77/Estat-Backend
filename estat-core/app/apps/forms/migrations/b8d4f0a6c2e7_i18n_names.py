"""forms: name_* / title_* in cyr, kr, en

Revision ID: b8d4f0a6c2e7
Revises: f3a7d2c8b915
Create Date: 2026-11-16 14:00:00.000000

Nomlar 5 tilda: uz (majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en. Yangilari ixtiyoriy:
bo'sh bo'lsa `uz` ko'rsatiladi (estat_common.i18n.localized).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8d4f0a6c2e7'
down_revision: Union[str, None] = 'f3a7d2c8b915'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_LANGUAGES = ('cyr', 'kr', 'en')
# (jadval, maydon, tur - `<maydon>_uz` bilan bir xil)
FIELDS = (
    ('forms', 'name', sa.String(length=500)),
    ('form_versions', 'title', sa.String(length=500)),
    ('form_sections', 'title', sa.String(length=500)),
    ('form_columns', 'title', sa.String(length=500)),
    ('form_rows', 'title', sa.Text()),
)


def upgrade() -> None:
    """Upgrade schema."""
    for table, field, type_ in FIELDS:
        for lang in NEW_LANGUAGES:
            op.add_column(table, sa.Column(f'{field}_{lang}', type_, nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for table, field, _ in FIELDS:
        for lang in NEW_LANGUAGES:
            op.drop_column(table, f'{field}_{lang}')
