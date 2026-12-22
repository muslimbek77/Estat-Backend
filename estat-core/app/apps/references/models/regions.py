__all__ = (
    'Region',
)

from typing import Optional

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from estat_common.i18n import localized

from config.db import BaseModel


class Region(BaseModel):
    """
    Ma'muriy-hududiy birlik (SOATO). Eski `app.Region` (mptt) o'rniga.

    - Eski jadvalda `code` primary key edi; endi oddiy `id` (BigInteger) PK, `code` esa unique.
      Shunda kod o'zgarsa bog'langan jadvallar buzilmaydi.
    - mptt (lft/rght/tree_id) olib tashlandi: daraxt `parent_id` + `level` bilan, chuqurligi 4 dan oshmaydi,
      kerak bo'lsa recursive CTE bilan olinadi. Kod prefiksi bo'yicha qidirish (`code LIKE '1726%'`) uchun
      indeks `varchar_pattern_ops` bilan.
    """
    __tablename__ = 'regions'
    __table_args__ = (
        sa.Index(
            'ix_regions_code_pattern', 'code',
            postgresql_ops={'code': 'varchar_pattern_ops'},
        ),
        sa.Index('ix_regions_parent_id_order', 'parent_id', 'order'),
    )

    code: Mapped[str] = mapped_column(sa.String(16), unique=True)
    parent_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('regions.id', ondelete='RESTRICT'), nullable=True,
    )
    level: Mapped[str] = mapped_column(sa.String(16), index=True)
    # Nomi: uz (lotin, majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en
    name_uz: Mapped[str] = mapped_column(sa.String(150))
    name_cyr: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    name_ru: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    name_kr: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    name_en: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    order: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    parent: Mapped[Optional['Region']] = relationship(remote_side='Region.id', back_populates='children')
    children: Mapped[list['Region']] = relationship(back_populates='parent', order_by='Region.order')

    def get_name(self, lang: str = 'uz') -> str:
        return localized(self, 'name', lang)

    def __str__(self):
        return self.name_uz
