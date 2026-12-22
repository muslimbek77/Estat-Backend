"""form versions and structure

Revision ID: 977f75907459
Revises: 77872b4b7524
Create Date: 2026-11-13 05:24:40.902027

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '977f75907459'
down_revision: Union[str, None] = '77872b4b7524'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

IDENTITY = dict(always=False, start=1, increment=1, minvalue=1, maxvalue=9223372036854775807, cycle=False, cache=1)


def upgrade() -> None:
    """
    `forms` (har yil alohida qator) -> `forms` (barqaror) + `form_versions` (yil versiyasi),
    bo'lim tuzilmasi uchun `form_columns` / `form_rows`.

    Eski qatorlarni avtomatik ko'chirmaydi: (code, year) qatorlarni bitta formaga birlashtirish
    `reports` / `organization_forms` dagi havolalarni ham o'zgartiradi. Bu jadvallar hali bo'sh
    (eski tizim ma'lumoti to'g'ridan-to'g'ri yangi ko'rinishga import qilinadi); bo'sh bo'lmasa to'xtaydi.
    """
    if op.get_bind().execute(sa.text('SELECT EXISTS (SELECT 1 FROM forms)')).scalar():
        raise RuntimeError("forms jadvali bo'sh emas: bu migratsiya mavjud formalarni versiyalarga ajratmaydi")

    op.create_table('form_versions',
    sa.Column('form_id', sa.BigInteger(), nullable=False),
    sa.Column('year', sa.SmallInteger(), nullable=False),
    sa.Column('status', sa.String(length=16), server_default='draft', nullable=False),
    sa.Column('title_uz', sa.String(length=500), nullable=True),
    sa.Column('title_ru', sa.String(length=500), nullable=True),
    sa.Column('deadline_note_uz', sa.String(length=255), nullable=True),
    sa.Column('deadline_note_ru', sa.String(length=255), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.BigInteger(), sa.Identity(**IDENTITY), autoincrement=True, nullable=False),
    sa.ForeignKeyConstraint(['form_id'], ['forms.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('form_id', 'year', name='uq_form_versions_form_id_year'),
    info={'app': 'forms'}
    )
    op.create_index(op.f('ix_form_versions_created_at'), 'form_versions', ['created_at'], unique=False)
    op.create_index(op.f('ix_form_versions_id'), 'form_versions', ['id'], unique=False)
    op.create_table('form_columns',
    sa.Column('section_id', sa.BigInteger(), nullable=False),
    sa.Column('scope', sa.String(length=8), server_default='row', nullable=False),
    sa.Column('key', sa.String(length=16), nullable=False),
    sa.Column('number', sa.SmallInteger(), nullable=False),
    sa.Column('title_uz', sa.String(length=500), nullable=True),
    sa.Column('title_ru', sa.String(length=500), nullable=True),
    sa.Column('role', sa.String(length=16), server_default='value', nullable=False),
    sa.Column('value_type', sa.String(length=16), server_default='number', nullable=False),
    sa.Column('precision', sa.SmallInteger(), nullable=True),
    sa.Column('unit', sa.String(length=64), nullable=True),
    sa.Column('code_group_id', sa.BigInteger(), nullable=True),
    sa.Column('mode', sa.String(length=16), server_default='editable', nullable=False),
    sa.Column('is_required', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.BigInteger(), sa.Identity(**IDENTITY), autoincrement=True, nullable=False),
    sa.CheckConstraint('number > 0', name='ck_form_columns_number'),
    sa.ForeignKeyConstraint(['code_group_id'], ['code_groups.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['section_id'], ['form_sections.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('section_id', 'scope', 'key', name='uq_form_columns_section_scope_key'),
    info={'app': 'forms'}
    )
    op.create_index(op.f('ix_form_columns_code_group_id'), 'form_columns', ['code_group_id'], unique=False)
    op.create_index(op.f('ix_form_columns_created_at'), 'form_columns', ['created_at'], unique=False)
    op.create_index(op.f('ix_form_columns_id'), 'form_columns', ['id'], unique=False)
    op.create_table('form_rows',
    sa.Column('section_id', sa.BigInteger(), nullable=False),
    sa.Column('code', sa.String(length=64), nullable=False),
    sa.Column('order', sa.Integer(), server_default='0', nullable=False),
    sa.Column('kind', sa.String(length=16), server_default='fixed', nullable=False),
    sa.Column('title_uz', sa.Text(), nullable=True),
    sa.Column('title_ru', sa.Text(), nullable=True),
    sa.Column('has_children', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('cells', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.BigInteger(), sa.Identity(**IDENTITY), autoincrement=True, nullable=False),
    sa.ForeignKeyConstraint(['section_id'], ['form_sections.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('section_id', 'code', name='uq_form_rows_section_code'),
    info={'app': 'forms'}
    )
    op.create_index(op.f('ix_form_rows_created_at'), 'form_rows', ['created_at'], unique=False)
    op.create_index(op.f('ix_form_rows_id'), 'form_rows', ['id'], unique=False)
    op.create_index('ix_form_rows_section_order', 'form_rows', ['section_id', 'order'], unique=False)

    # form_codes: forma -> forma versiyasi
    op.drop_constraint('uq_form_codes_form_id_code_id', 'form_codes', type_='unique')
    op.drop_constraint('form_codes_form_id_fkey', 'form_codes', type_='foreignkey')
    op.drop_column('form_codes', 'form_id')
    op.add_column('form_codes', sa.Column('form_version_id', sa.BigInteger(), nullable=False))
    op.create_unique_constraint('uq_form_codes_version_code', 'form_codes', ['form_version_id', 'code_id'])
    op.create_foreign_key(
        'form_codes_form_version_id_fkey', 'form_codes', 'form_versions', ['form_version_id'], ['id'],
        ondelete='CASCADE',
    )

    # form_sections: forma -> forma versiyasi, schema -> layout
    op.drop_constraint('uq_form_sections_form_id_code', 'form_sections', type_='unique')
    op.drop_index('ix_form_sections_form_id_order', table_name='form_sections')
    op.drop_constraint('form_sections_form_id_fkey', 'form_sections', type_='foreignkey')
    op.drop_column('form_sections', 'form_id')
    op.drop_column('form_sections', 'schema')
    op.add_column('form_sections', sa.Column('form_version_id', sa.BigInteger(), nullable=False))
    op.add_column('form_sections', sa.Column('kind', sa.String(length=16), server_default='fixed', nullable=False))
    op.add_column('form_sections', sa.Column('layout', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False))
    op.create_index('ix_form_sections_version_order', 'form_sections', ['form_version_id', 'order'], unique=False)
    op.create_unique_constraint('uq_form_sections_version_code', 'form_sections', ['form_version_id', 'code'])
    op.create_foreign_key(
        'form_sections_form_version_id_fkey', 'form_sections', 'form_versions', ['form_version_id'], ['id'],
        ondelete='CASCADE',
    )

    # form_schedules: (form_id, year, period_id) unique indeksi form_id bo'yicha qidiruvni ham yopadi
    op.drop_index('ix_form_schedules_form_id', table_name='form_schedules')

    # forms: yil versiyasiga tegishli ustunlar form_versions ga o'tdi
    op.drop_constraint('uq_forms_code_year', 'forms', type_='unique')
    op.drop_index('ix_forms_sphere_id_year', table_name='forms')
    op.drop_index('ix_forms_is_actual', table_name='forms')
    op.drop_index('ix_forms_year', table_name='forms')
    op.drop_index('ix_forms_code', table_name='forms')
    op.drop_column('forms', 'year')
    op.drop_column('forms', 'is_actual')
    op.drop_column('forms', 'deadline_note_uz')
    op.drop_column('forms', 'deadline_note_ru')
    op.add_column('forms', sa.Column('order', sa.Integer(), server_default='0', nullable=False))
    op.create_index('ix_forms_sphere_id_order', 'forms', ['sphere_id', 'order'], unique=False)
    op.create_unique_constraint('uq_forms_code', 'forms', ['code'])


def downgrade() -> None:
    """Eski ko'rinishga qaytaradi (jadvallar bo'sh bo'lishi kerak: NOT NULL ustunlar qaytadan qo'shiladi)."""
    op.drop_constraint('uq_forms_code', 'forms', type_='unique')
    op.drop_index('ix_forms_sphere_id_order', table_name='forms')
    op.drop_column('forms', 'order')
    op.add_column('forms', sa.Column('deadline_note_ru', sa.String(length=255), nullable=True))
    op.add_column('forms', sa.Column('deadline_note_uz', sa.String(length=255), nullable=True))
    op.add_column('forms', sa.Column('is_actual', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.add_column('forms', sa.Column('year', sa.SmallInteger(), nullable=False))
    op.create_index('ix_forms_code', 'forms', ['code'], unique=False)
    op.create_index('ix_forms_year', 'forms', ['year'], unique=False)
    op.create_index('ix_forms_is_actual', 'forms', ['is_actual'], unique=False)
    op.create_index('ix_forms_sphere_id_year', 'forms', ['sphere_id', 'year'], unique=False)
    op.create_unique_constraint('uq_forms_code_year', 'forms', ['code', 'year'])

    op.create_index('ix_form_schedules_form_id', 'form_schedules', ['form_id'], unique=False)

    op.drop_constraint('form_sections_form_version_id_fkey', 'form_sections', type_='foreignkey')
    op.drop_constraint('uq_form_sections_version_code', 'form_sections', type_='unique')
    op.drop_index('ix_form_sections_version_order', table_name='form_sections')
    op.drop_column('form_sections', 'layout')
    op.drop_column('form_sections', 'kind')
    op.drop_column('form_sections', 'form_version_id')
    op.add_column('form_sections', sa.Column('schema', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('form_sections', sa.Column('form_id', sa.BigInteger(), nullable=False))
    op.create_foreign_key(
        'form_sections_form_id_fkey', 'form_sections', 'forms', ['form_id'], ['id'], ondelete='CASCADE',
    )
    op.create_index('ix_form_sections_form_id_order', 'form_sections', ['form_id', 'order'], unique=False)
    op.create_unique_constraint('uq_form_sections_form_id_code', 'form_sections', ['form_id', 'code'])

    op.drop_constraint('form_codes_form_version_id_fkey', 'form_codes', type_='foreignkey')
    op.drop_constraint('uq_form_codes_version_code', 'form_codes', type_='unique')
    op.drop_column('form_codes', 'form_version_id')
    op.add_column('form_codes', sa.Column('form_id', sa.BigInteger(), nullable=False))
    op.create_foreign_key('form_codes_form_id_fkey', 'form_codes', 'forms', ['form_id'], ['id'], ondelete='CASCADE')
    op.create_unique_constraint('uq_form_codes_form_id_code_id', 'form_codes', ['form_id', 'code_id'])

    op.drop_index('ix_form_rows_section_order', table_name='form_rows')
    op.drop_index(op.f('ix_form_rows_id'), table_name='form_rows')
    op.drop_index(op.f('ix_form_rows_created_at'), table_name='form_rows')
    op.drop_table('form_rows')
    op.drop_index(op.f('ix_form_columns_id'), table_name='form_columns')
    op.drop_index(op.f('ix_form_columns_created_at'), table_name='form_columns')
    op.drop_index(op.f('ix_form_columns_code_group_id'), table_name='form_columns')
    op.drop_table('form_columns')
    op.drop_index(op.f('ix_form_versions_id'), table_name='form_versions')
    op.drop_index(op.f('ix_form_versions_created_at'), table_name='form_versions')
    op.drop_table('form_versions')
