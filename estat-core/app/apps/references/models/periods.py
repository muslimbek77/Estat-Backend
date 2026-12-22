__all__ = (
    'Period',
)

from typing import Optional

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from estat_common.i18n import localized

from config.db import BaseModel


class Period(BaseModel):
    """
    Hisobot davri (yanvar, I chorak, yillik ...). Eski `app.Period`.

    - `prev` / `next` ForeignKey'lari olib tashlandi (kodda ishlatilmagan edi): qo'shni davr
      `period_type` + `number` bo'yicha topiladi.
    - `number` qo'shildi: davr turidagi tartib raqami (oy 1..12, chorak 1..4, yillik 1).
      Shu bilan davrning boshlanish/tugash sanasini hisoblash mumkin.
    """
    __tablename__ = 'periods'
    __table_args__ = (
        sa.UniqueConstraint('period_type', 'number', name='uq_periods_period_type_number'),
    )

    period_type: Mapped[str] = mapped_column(sa.String(16), index=True)
    number: Mapped[int] = mapped_column(sa.SmallInteger, default=1, server_default='1')
    # Nomi: uz (lotin, majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en
    name_uz: Mapped[str] = mapped_column(sa.String(100))
    name_cyr: Mapped[Optional[str]] = mapped_column(sa.String(100), nullable=True)
    name_ru: Mapped[Optional[str]] = mapped_column(sa.String(100), nullable=True)
    name_kr: Mapped[Optional[str]] = mapped_column(sa.String(100), nullable=True)
    name_en: Mapped[Optional[str]] = mapped_column(sa.String(100), nullable=True)
    order: Mapped[int] = mapped_column(sa.SmallInteger, default=0, server_default='0')

    def get_name(self, lang: str = 'uz') -> str:
        return localized(self, 'name', lang)

    def __str__(self):
        return self.name_uz
