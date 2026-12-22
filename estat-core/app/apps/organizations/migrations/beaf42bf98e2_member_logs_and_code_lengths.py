"""member logs, code lengths, drop full_name / member is_active

Revision ID: beaf42bf98e2
Revises: e5dab3f15455
Create Date: 2026-11-13 08:41:37.953609

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'beaf42bf98e2'
down_revision: Union[str, None] = 'e5dab3f15455'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Klassifikator kodlari: (ustun, eski uzunlik, yangi uzunlik)
CODE_LENGTHS = (('soato', 10, 14), ('oked', 10, 5), ('skfs', 10, 3), ('opf', 10, 3), ('ptp', 10, 1))

# Xodim qo'shilganda / o'chirilganda log. Trigger bo'lgani uchun API, admin va qo'lda yozilgan SQL -
# hammasi logga tushadi. O'chirgan odam: tranzaksiyadagi `estat.actor_user_id` (set_actor()).
MEMBER_LOG_FUNCTION = """
CREATE OR REPLACE FUNCTION organization_member_log() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO organization_member_logs (created_at, organization_id, user_id, action, position, actor_user_id)
        VALUES (now(), NEW.organization_id, NEW.user_id, 'added', NEW.position, NEW.added_by_user_id);
        RETURN NEW;
    END IF;
    INSERT INTO organization_member_logs (created_at, organization_id, user_id, action, position, actor_user_id)
    VALUES (now(), OLD.organization_id, OLD.user_id, 'removed', OLD.position,
            NULLIF(current_setting('estat.actor_user_id', true), '')::bigint);
    RETURN OLD;
END;
$$;
"""


def upgrade() -> None:
    """Upgrade schema."""
    bad = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM organizations WHERE char_length(soato) NOT BETWEEN 7 AND 14 "
        "OR char_length(oked) > 5 OR char_length(skfs) > 3 OR char_length(opf) > 3 OR char_length(ptp) > 1"
    )).scalar()
    if bad:
        raise RuntimeError(f'organizations: {bad} ta qatorda klassifikator kodi uzunligi mos emas, avval tuzating')

    op.create_table('organization_member_logs',
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('organization_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('position', sa.String(length=32), nullable=True),
    sa.Column('actor_user_id', sa.BigInteger(), nullable=True),
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False, start=1, increment=1, minvalue=1, maxvalue=9223372036854775807, cycle=False, cache=1), autoincrement=True, nullable=False),
    sa.PrimaryKeyConstraint('id'),
    info={'app': 'organizations'}
    )
    op.create_index(op.f('ix_organization_member_logs_id'), 'organization_member_logs', ['id'], unique=False)
    op.create_index('ix_organization_member_logs_org_created_at', 'organization_member_logs', ['organization_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_organization_member_logs_user_id'), 'organization_member_logs', ['user_id'], unique=False)

    op.execute(MEMBER_LOG_FUNCTION)
    op.execute(
        'CREATE TRIGGER trg_organization_members_log AFTER INSERT OR DELETE ON organization_members '
        'FOR EACH ROW EXECUTE FUNCTION organization_member_log()'
    )

    # Xodim chiqarilsa qator o'chiriladi (tarix logda), `is_active` kerak emas
    op.drop_index('ix_organization_members_user_id_is_active', table_name='organization_members')
    op.drop_column('organization_members', 'is_active')
    op.create_index(op.f('ix_organization_members_user_id'), 'organization_members', ['user_id'], unique=False)

    op.drop_column('organizations', 'full_name')
    for column, old, new in CODE_LENGTHS:
        op.alter_column('organizations', column, existing_type=sa.String(length=old),
                        type_=sa.String(length=new), existing_nullable=True)
    op.create_check_constraint('ck_organizations_soato_length', 'organizations', 'char_length(soato) BETWEEN 7 AND 14')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_organizations_soato_length', 'organizations', type_='check')
    for column, old, new in CODE_LENGTHS:
        op.alter_column('organizations', column, existing_type=sa.String(length=new),
                        type_=sa.String(length=old), existing_nullable=True)
    op.add_column('organizations', sa.Column('full_name', sa.String(length=1000), nullable=True))

    op.drop_index(op.f('ix_organization_members_user_id'), table_name='organization_members')
    op.add_column('organization_members', sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.create_index('ix_organization_members_user_id_is_active', 'organization_members', ['user_id', 'is_active'], unique=False)

    op.execute('DROP TRIGGER trg_organization_members_log ON organization_members')
    op.execute('DROP FUNCTION organization_member_log()')
    op.drop_index(op.f('ix_organization_member_logs_user_id'), table_name='organization_member_logs')
    op.drop_index('ix_organization_member_logs_org_created_at', table_name='organization_member_logs')
    op.drop_index(op.f('ix_organization_member_logs_id'), table_name='organization_member_logs')
    op.drop_table('organization_member_logs')
