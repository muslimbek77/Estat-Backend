"""report_sections.version, report_rows.row_uid

Revision ID: d2f6b8a4c913
Revises: e5b9c3a1f708
Create Date: 2026-11-17 18:00:00.000000

- `report_sections.version`: bo'lim darajasidagi optimistik lock (ARCHITECTURE.md 10.2). Har saqlashda,
  foydalanuvchi kiritgan qiymat o'zgargan bo'lsa +1. API'da `ETag` / `If-Match`.
- `report_rows.row_uid`: satrning barqaror ID'si (ARCHITECTURE.md 6-bo'lim). Dinamik va ichki satrga frontend
  beradi (UUIDv7), belgilangan satrga server. Xatolar, izohlar va 412 dagi birlashtirish shu bo'yicha.
  (report_section_id, row_uid) unique: bitta indeks ham unique'lik, ham bo'lim ichida qidirish uchun.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2f6b8a4c913'
down_revision: Union[str, None] = 'e5b9c3a1f708'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('report_sections', sa.Column('version', sa.Integer(), server_default='0', nullable=False))
    op.add_column(
        'report_rows',
        sa.Column('row_uid', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    )
    op.create_unique_constraint('uq_report_rows_section_row_uid', 'report_rows', ['report_section_id', 'row_uid'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('uq_report_rows_section_row_uid', 'report_rows', type_='unique')
    op.drop_column('report_rows', 'row_uid')
    op.drop_column('report_sections', 'version')
