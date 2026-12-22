__all__ = (
    'Organization',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel, UUIDMixin

if TYPE_CHECKING:
    from apps.references.models import Region
    from .members import OrganizationMember


class Organization(UUIDMixin, BaseModel):
    """
    Hisobot topshiruvchi tashkilot (yuridik shaxs yoki uning alohida bo'linmasi). Eski `app.Organization`.

    (inn, okpo) unique - bitta STIR ostida bir nechta OKPO (filial) bo'lishi mumkin.

    Eski modeldan farqlar:
    - `serial_number`, `valid_to` (ERI kaliti ma'lumoti, matn) olib tashlandi -> estat-auth `UserIdentity`.
    - `central_aparat` olib tashlandi: u statistika boshqarmasining belgisi edi
      -> estat-inspector-service `Department.is_central`.
    - `fake_organization` -> `is_test`, `contact_info_is_verified` -> `contact_verified_at` (qachon tasdiqlangan).
    - `mail` -> `email`, nomlar 250 dan 500 gacha (to'liq rasmiy nomlar uzun).
    - `full_name` olib tashlandi: rasmiy nom `name` da (tashkiliy-huquqiy shakl `opf` kodidan kelib chiqadi).
    - Klassifikator kodlari uzunligi davlat klassifikatorlariga mos: SOATO 7-14, OKED 5, SKFS/OPF 3, PTP 1.
    - `soato` bo'yicha prefiks qidiruv (inspektor o'z hududini ko'radi: `soato LIKE '1726%'`) uchun indeks.
    """
    __tablename__ = 'organizations'
    __table_args__ = (
        sa.UniqueConstraint('inn', 'okpo', name='uq_organizations_inn_okpo'),
        sa.CheckConstraint('char_length(soato) BETWEEN 7 AND 14', name='ck_organizations_soato_length'),
        sa.Index(
            'ix_organizations_soato_pattern', 'soato',
            postgresql_ops={'soato': 'varchar_pattern_ops'},
        ),
    )

    inn: Mapped[str] = mapped_column(sa.String(14), index=True)
    okpo: Mapped[Optional[str]] = mapped_column(sa.String(10), nullable=True, index=True)

    name: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)

    region_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('regions.id', ondelete='SET NULL'), nullable=True, index=True,
    )
    address: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(sa.String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)

    # Davlat klassifikatorlari bo'yicha kodlar (Yagona davlat registridan keladi)
    soato: Mapped[Optional[str]] = mapped_column(sa.String(14), nullable=True)   # hudud, 7-14 belgi
    oked: Mapped[Optional[str]] = mapped_column(sa.String(5), nullable=True, index=True)  # faoliyat turi
    soogu: Mapped[Optional[str]] = mapped_column(sa.String(10), nullable=True)   # davlat boshqaruv organi
    skfs: Mapped[Optional[str]] = mapped_column(sa.String(3), nullable=True)     # mulkchilik shakli
    opf: Mapped[Optional[str]] = mapped_column(sa.String(3), nullable=True)      # tashkiliy-huquqiy shakl
    ptp: Mapped[Optional[str]] = mapped_column(sa.String(1), nullable=True)      # tadbirkorlik subyekti turi

    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    is_test: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    contact_verified_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    # Registr bilan oxirgi sinxronlash vaqti
    synced_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    region: Mapped[Optional['Region']] = relationship()
    members: Mapped[list['OrganizationMember']] = relationship(
        back_populates='organization', passive_deletes=True,
    )

    @property
    def is_contact_verified(self) -> bool:
        return self.contact_verified_at is not None

    def __str__(self):
        return self.name or self.inn
