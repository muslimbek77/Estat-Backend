"""report facts, submissions, lean rows

Revision ID: a10869486798
Revises: 72c019a6a783
Create Date: 2026-11-13 05:26:10.467464

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a10869486798'
down_revision: Union[str, None] = '72c019a6a783'
branch_labels: Union[str, Sequence[str], None] = None
# reports.form_version_id -> form_versions (forms app)
depends_on: Union[str, Sequence[str], None] = ('977f75907459',)

# report_facts partitsiyalari: shu yillar uchun alohida bo'lak, qolgani DEFAULT bo'lakka tushadi.
# Yangi yil uchun bo'lak keyingi migratsiyada (yoki yil boshida qo'lda) qo'shiladi:
#   CREATE TABLE report_facts_y2031 PARTITION OF report_facts FOR VALUES FROM (2031) TO (2032);
FACT_YEARS = range(2019, 2031)


def upgrade() -> None:
    """
    - `reports`: `form_version_id`, `soato` / `oked` nusxasi, hudud kesimi indekslari.
    - `report_rows`: vaqt ustunlari va ortiqcha indekslar olib tashlandi (8 ta indeks -> 3 ta).
    - yangi: `report_submissions` (yuborilgan nusxa), `report_facts` (analitika, yil bo'yicha partitsiya).

    `reports.form_version_id` NOT NULL bo'lib qo'shiladi, shuning uchun jadval bo'sh bo'lishi kerak
    (forms migratsiyasidagi bilan bir xil sabab).
    """
    if op.get_bind().execute(sa.text('SELECT EXISTS (SELECT 1 FROM reports)')).scalar():
        raise RuntimeError("reports jadvali bo'sh emas: form_version_id ni to'ldirish uchun alohida ko'chirish kerak")

    # ---- report_facts (partitsiyalangan) ----
    # PostgreSQL 15 da partitsiyalangan jadvalda IDENTITY yo'q: id alohida sequence'dan
    op.execute(sa.schema.CreateSequence(sa.Sequence('report_facts_id_seq')))
    op.create_table('report_facts',
    sa.Column('id', sa.BigInteger(), server_default=sa.text("nextval('report_facts_id_seq')"), nullable=False),
    sa.Column('year', sa.SmallInteger(), nullable=False),
    sa.Column('period_id', sa.BigInteger(), nullable=False),
    sa.Column('report_id', sa.BigInteger(), nullable=False),
    sa.Column('organization_id', sa.BigInteger(), nullable=False),
    sa.Column('form_id', sa.BigInteger(), nullable=False),
    sa.Column('form_section_id', sa.BigInteger(), nullable=False),
    sa.Column('row_code', sa.String(length=64), nullable=False),
    sa.Column('row_index', sa.Integer(), server_default='0', nullable=False),
    sa.Column('sub_index', sa.Integer(), server_default='0', nullable=False),
    sa.Column('column_no', sa.SmallInteger(), nullable=False),
    sa.Column('value', sa.Numeric(), nullable=False),
    sa.PrimaryKeyConstraint('id', 'year'),
    info={'app': 'reports'},
    postgresql_partition_by='RANGE (year)'
    )
    op.execute('ALTER SEQUENCE report_facts_id_seq OWNED BY report_facts.id')
    # Indekslar ota jadvalda: har bir bo'lakda (keyin qo'shiladiganlarida ham) avtomatik yaratiladi
    op.create_index('ix_report_facts_indicator', 'report_facts', ['form_section_id', 'row_code', 'column_no', 'period_id'], unique=False)
    op.create_index('ix_report_facts_report_id', 'report_facts', ['report_id'], unique=False)
    for year in FACT_YEARS:
        op.execute(
            f'CREATE TABLE report_facts_y{year} PARTITION OF report_facts FOR VALUES FROM ({year}) TO ({year + 1})'
        )
    op.execute('CREATE TABLE report_facts_default PARTITION OF report_facts DEFAULT')

    # ---- report_submissions ----
    op.create_table('report_submissions',
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('report_id', sa.BigInteger(), nullable=False),
    sa.Column('attempt', sa.Integer(), nullable=False),
    sa.Column('submitted_by_user_id', sa.BigInteger(), nullable=True),
    sa.Column('ip_address', postgresql.INET(), nullable=True),
    sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False, start=1, increment=1, minvalue=1, maxvalue=9223372036854775807, cycle=False, cache=1), autoincrement=True, nullable=False),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('report_id', 'attempt', name='uq_report_submissions_report_attempt'),
    info={'app': 'reports'}
    )
    op.create_index(op.f('ix_report_submissions_id'), 'report_submissions', ['id'], unique=False)

    op.alter_column('report_cell_comments', 'column',
               existing_type=sa.VARCHAR(length=32),
               type_=sa.String(length=16),
               existing_nullable=False)

    # ---- report_rows: yengillashtirish ----
    op.drop_index('uq_report_rows_root', table_name='report_rows')
    op.drop_index('uq_report_rows_child', table_name='report_rows')
    op.drop_index('ix_report_rows_row_code', table_name='report_rows')
    op.drop_index('ix_report_rows_report_section_id', table_name='report_rows')
    op.drop_index('ix_report_rows_parent_id', table_name='report_rows')
    op.drop_index('ix_report_rows_created_at', table_name='report_rows')
    op.drop_index('ix_report_rows_id', table_name='report_rows')
    op.drop_column('report_rows', 'created_at')
    op.drop_column('report_rows', 'updated_at')
    op.create_unique_constraint('uq_report_rows_section_code_index_parent', 'report_rows', ['report_section_id', 'row_code', 'row_index', 'parent_id'], postgresql_nulls_not_distinct=True)
    op.create_index(
        'ix_report_rows_parent_id', 'report_rows', ['parent_id'], unique=False,
        postgresql_where=sa.text('parent_id IS NOT NULL'),
    )

    # ---- reports ----
    # organization_id: unique (organization_id, form_id, year, period_id) indeksi yopadi
    op.drop_index('ix_reports_organization_id', table_name='reports')
    op.drop_index('ix_reports_status', table_name='reports')
    op.add_column('reports', sa.Column('form_version_id', sa.BigInteger(), nullable=False))
    op.add_column('reports', sa.Column('soato', sa.String(length=10), nullable=True))
    op.add_column('reports', sa.Column('oked', sa.String(length=10), nullable=True))
    op.create_index(op.f('ix_reports_form_version_id'), 'reports', ['form_version_id'], unique=False)
    op.create_index('ix_reports_form_year_period_soato', 'reports', ['form_id', 'year', 'period_id', 'soato'], unique=False, postgresql_ops={'soato': 'varchar_pattern_ops'})
    op.create_index('ix_reports_status_soato', 'reports', ['status', 'soato'], unique=False, postgresql_ops={'soato': 'varchar_pattern_ops'})
    op.create_foreign_key(
        'reports_form_version_id_fkey', 'reports', 'form_versions', ['form_version_id'], ['id'],
        ondelete='RESTRICT',
    )


def downgrade() -> None:
    """Eski ko'rinishga qaytaradi. `report_facts` va `report_submissions` ma'lumoti o'chadi."""
    op.drop_constraint('reports_form_version_id_fkey', 'reports', type_='foreignkey')
    op.drop_index('ix_reports_status_soato', table_name='reports', postgresql_ops={'soato': 'varchar_pattern_ops'})
    op.drop_index('ix_reports_form_year_period_soato', table_name='reports', postgresql_ops={'soato': 'varchar_pattern_ops'})
    op.drop_index(op.f('ix_reports_form_version_id'), table_name='reports')
    op.drop_column('reports', 'oked')
    op.drop_column('reports', 'soato')
    op.drop_column('reports', 'form_version_id')
    op.create_index('ix_reports_status', 'reports', ['status'], unique=False)
    op.create_index('ix_reports_organization_id', 'reports', ['organization_id'], unique=False)

    op.drop_index('ix_report_rows_parent_id', table_name='report_rows')
    op.drop_constraint('uq_report_rows_section_code_index_parent', 'report_rows', type_='unique')
    op.add_column('report_rows', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.add_column('report_rows', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.alter_column('report_rows', 'updated_at', server_default=None)
    op.create_index('ix_report_rows_id', 'report_rows', ['id'], unique=False)
    op.create_index('ix_report_rows_created_at', 'report_rows', ['created_at'], unique=False)
    op.create_index('ix_report_rows_parent_id', 'report_rows', ['parent_id'], unique=False)
    op.create_index('ix_report_rows_report_section_id', 'report_rows', ['report_section_id'], unique=False)
    op.create_index('ix_report_rows_row_code', 'report_rows', ['row_code'], unique=False)
    op.create_index(
        'uq_report_rows_child', 'report_rows', ['parent_id', 'row_code', 'row_index'], unique=True,
        postgresql_where=sa.text('parent_id IS NOT NULL'),
    )
    op.create_index(
        'uq_report_rows_root', 'report_rows', ['report_section_id', 'row_code', 'row_index'], unique=True,
        postgresql_where=sa.text('parent_id IS NULL'),
    )

    op.alter_column('report_cell_comments', 'column',
               existing_type=sa.String(length=16),
               type_=sa.VARCHAR(length=32),
               existing_nullable=False)

    op.drop_index(op.f('ix_report_submissions_id'), table_name='report_submissions')
    op.drop_table('report_submissions')

    # Bo'laklar ota jadval bilan birga o'chadi
    op.drop_index('ix_report_facts_report_id', table_name='report_facts')
    op.drop_index('ix_report_facts_indicator', table_name='report_facts')
    op.drop_table('report_facts')
    op.execute('DROP SEQUENCE IF EXISTS report_facts_id_seq')
