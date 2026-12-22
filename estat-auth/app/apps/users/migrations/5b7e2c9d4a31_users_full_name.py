"""users: last_name / first_name / middle_name -> bitta full_name

Revision ID: 5b7e2c9d4a31
Revises: 3c1f9a7d2b10
Create Date: 2026-11-09 12:00:00

Mavjud qiymatlar "Familiya Ism Otasining ismi" tartibida (avvalgi `User.full_name` property bilan bir xil)
bitta ustunga yig'iladi, keyin eski ustunlar (va ularning trigram indekslari) o'chiriladi.
Qidiruv uchun full_name ga trigram indeks CONCURRENTLY quriladi (jadvalga yozish bloklanmaydi).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '5b7e2c9d4a31'
down_revision: Union[str, None] = '3c1f9a7d2b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_COLUMNS = ('last_name', 'first_name', 'middle_name')


def upgrade() -> None:
    op.add_column('users', sa.Column('full_name', sa.String(length=300), nullable=True))
    op.execute("""
        UPDATE users
        SET full_name = NULLIF(concat_ws(' ',
            NULLIF(btrim(last_name), ''), NULLIF(btrim(first_name), ''), NULLIF(btrim(middle_name), '')
        ), '')
        WHERE last_name IS NOT NULL OR first_name IS NOT NULL OR middle_name IS NOT NULL
    """)
    # Ustun o'chirilganda uning ix_users_<col>_trgm indeksi ham o'chadi
    for col in OLD_COLUMNS:
        op.drop_column('users', col)

    with op.get_context().autocommit_block():
        op.execute("SET maintenance_work_mem = '256MB'")
        op.execute(
            'CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_users_full_name_trgm '
            'ON users USING gin (upper((full_name)::text) gin_trgm_ops)'
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute('DROP INDEX CONCURRENTLY IF EXISTS ix_users_full_name_trgm')

    for col in OLD_COLUMNS:
        op.add_column('users', sa.Column(col, sa.String(length=100), nullable=True))
    # Aniq ajratib bo'lmaydi: birinchi so'z familiya, ikkinchisi ism, qolgani otasining ismi
    op.execute("""
        UPDATE users SET
            last_name = NULLIF(split_part(full_name, ' ', 1), ''),
            first_name = NULLIF(split_part(full_name, ' ', 2), ''),
            middle_name = NULLIF(btrim(substr(full_name,
                length(split_part(full_name, ' ', 1)) + length(split_part(full_name, ' ', 2)) + 3)), '')
        WHERE full_name IS NOT NULL
    """)
    op.drop_column('users', 'full_name')

    with op.get_context().autocommit_block():
        for col in OLD_COLUMNS:
            op.execute(
                f'CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_users_{col}_trgm '
                f'ON users USING gin (upper(({col})::text) gin_trgm_ops)'
            )
