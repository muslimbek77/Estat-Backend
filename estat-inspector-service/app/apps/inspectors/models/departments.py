__all__ = (
    'Department',
)

from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from estat_common.i18n import localized

from config.db import BaseModel

if TYPE_CHECKING:
    from .inspectors import Inspector


class Department(BaseModel):
    """
    Statistika boshqarmasi (markaziy apparat, viloyat yoki tuman bo'limi).

    Eski tizimda inspektorning boshqarmasi oddiy `app.Organization` qatori edi: inspektor `Staff` orqali
    unga bog'lanardi, hududi `organization.soato[0:4]` dan, markaziy apparatmi - `central_aparat` dan olinardi.
    Bu hisobot topshiruvchi tashkilotlar bilan aralashib ketgan edi; endi alohida jadval.

    - `region_code` - boshqarma qamrab oladigan hudud SOATO prefiksi ('1726' - Toshkent sh.).
      Inspektor faqat soato'si shu prefiks bilan boshlanadigan tashkilotlarni ko'radi.
    - `is_central` - markaziy apparat: butun respublikani ko'radi (`region_code` hisobga olinmaydi).
    - `organization_id` - estat-core dagi eski tashkilot yozuvi (ko'chirish va moslashtirish uchun), ixtiyoriy.
    """
    __tablename__ = 'departments'
    __table_args__ = (
        sa.Index(
            'ix_departments_region_code_pattern', 'region_code',
            postgresql_ops={'region_code': 'varchar_pattern_ops'},
        ),
    )

    parent_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('departments.id', ondelete='RESTRICT'), nullable=True, index=True,
    )
    # Nomi: uz (lotin, majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en
    name_uz: Mapped[str] = mapped_column(sa.String(255))
    name_cyr: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    name_ru: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    name_kr: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    name_en: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    region_code: Mapped[Optional[str]] = mapped_column(sa.String(16), nullable=True)
    is_central: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    organization_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True, unique=True)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    parent: Mapped[Optional['Department']] = relationship(remote_side='Department.id', back_populates='children')
    children: Mapped[list['Department']] = relationship(back_populates='parent')
    inspectors: Mapped[list['Inspector']] = relationship(back_populates='department')

    def covers(self, soato: Optional[str]) -> bool:
        """Tashkilot (soato bo'yicha) shu boshqarma hududidami."""
        if self.is_central:
            return True
        if not self.region_code or not soato:
            return False
        return soato.startswith(self.region_code)

    def get_name(self, lang: str = 'uz') -> str:
        return localized(self, 'name', lang)

    def __str__(self):
        return self.name_uz
