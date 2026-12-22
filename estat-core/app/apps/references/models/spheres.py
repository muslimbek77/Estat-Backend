__all__ = (
    'Sphere',
)

from typing import Optional

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from estat_common.i18n import localized

from config.db import BaseModel


class Sphere(BaseModel):
    """
    Statistika sohasi (sanoat, qurilish, savdo, narx ...). Eski `app.Sphere`.
    `title`/`title_ru` -> `name_uz`/`name_ru`; `description` 50 belgidan Text ga kengaytirildi.
    """
    __tablename__ = 'spheres'

    # URL va integratsiyalar uchun barqaror kalit (id o'rniga): 'sanoat', 'qurilish' ...
    slug: Mapped[Optional[str]] = mapped_column(sa.String(64), unique=True, nullable=True)
    # Nomi: uz (lotin, majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en
    name_uz: Mapped[str] = mapped_column(sa.String(150))
    name_cyr: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    name_ru: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    name_kr: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    name_en: Mapped[Optional[str]] = mapped_column(sa.String(150), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    order: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    def get_name(self, lang: str = 'uz') -> str:
        return localized(self, 'name', lang)

    def __str__(self):
        return self.name_uz

