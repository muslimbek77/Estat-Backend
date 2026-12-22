__all__ = (
    'OrganizationCode',
)

from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel

if TYPE_CHECKING:
    from apps.references.models import Code
    from .organizations import Organization


class OrganizationCode(BaseModel):
    """
    Tashkilotga ruxsat etilgan klassifikator elementlari (masalan sanoat lokalizatsiya mahsulotlari,
    515/521 formalar). Eski `app.CodeAndOrganization` (unique qo'shildi).
    """
    __tablename__ = 'organization_codes'
    __table_args__ = (
        sa.UniqueConstraint('organization_id', 'code_id', name='uq_organization_codes_org_code'),
    )

    organization_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('organizations.id', ondelete='CASCADE'), index=True,
    )
    code_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('codes.id', ondelete='CASCADE'), index=True,
    )

    organization: Mapped['Organization'] = relationship()
    code: Mapped['Code'] = relationship()
