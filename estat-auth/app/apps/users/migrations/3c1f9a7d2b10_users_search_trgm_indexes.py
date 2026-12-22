"""users: qidiruv uchun pg_trgm indekslar

Revision ID: 3c1f9a7d2b10
Revises: ee87ff98ee40
Create Date: 2026-11-06 12:00:00

Admin'dagi `icontains` qidiruv (`UPPER(col::text) LIKE UPPER('%...%')`) 4 mln+ qatorda seq scan qilardi.
Indekslar CONCURRENTLY yaratiladi: jadvalga yozish bloklanmaydi (shuning uchun autocommit_block).
"""
from typing import Sequence, Union

from alembic import op

revision: str = '3c1f9a7d2b10'
down_revision: Union[str, None] = 'ee87ff98ee40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = ('username', 'last_name', 'first_name', 'middle_name', 'email')


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    with op.get_context().autocommit_block():
        op.execute("SET maintenance_work_mem = '256MB'")
        for col in COLUMNS:
            op.execute(
                f'CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_users_{col}_trgm '
                f'ON users USING gin (upper(({col})::text) gin_trgm_ops)'
            )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for col in COLUMNS:
            op.execute(f'DROP INDEX CONCURRENTLY IF EXISTS ix_users_{col}_trgm')
