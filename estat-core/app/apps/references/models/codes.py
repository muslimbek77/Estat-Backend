__all__ = (
    'CodeGroup',
    'Code',
)

from typing import Optional

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel


class CodeGroup(BaseModel):
    """
    Klassifikator (spravochnik) guruhi: OKED, TN VED, SOATO, mamlakatlar, mahsulotlar ...

    Eski `app.CodeGroup.code_type` 150 dan ortiq qiymatli `choices` edi (empty_one ... empty_twenty kabi
    zaxira qiymatlar bilan): har yangi guruh uchun kodni o'zgartirish kerak bo'lardi.
    Endi `slug` - erkin unique satr, yangi guruh admin panel orqali qo'shiladi, kod o'zgarmaydi.
    Eski `code_type` qiymatlari `slug` ga o'zgarishsiz ko'chiriladi (forma JSON'lari shu nom bilan murojaat qiladi).
    """
    __tablename__ = 'code_groups'

    slug: Mapped[str] = mapped_column(sa.String(100), unique=True)
    name: Mapped[str] = mapped_column(sa.String(255))
    description: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    codes: Mapped[list['Code']] = relationship(back_populates='group', passive_deletes=True)

    def __str__(self):
        return self.name


class Code(BaseModel):
    """
    Klassifikator elementi. Eski `app.Code` + `app.CodeContent` birlashtirildi.

    - `code_name` / `code_name_ru` -> `code` / `code_ru` (kod yoki qisqa yorliq: '0101', 'Erkak').
    - `CodeContent` (har bir kodga bir nechta matn qatori, alohida jadval, har so'rovda prefetch) ->
      `contents` JSONB massiv: `[{"uz": "...", "ru": "..."}, ...]`. Tartib saqlanadi, JOIN kerak emas.
    - `related` -> `parent_id` (masalan TN VED kodi mahsulot kodiga bog'langan).
    """
    __tablename__ = 'codes'
    __table_args__ = (
        sa.Index('ix_codes_group_id_code', 'group_id', 'code'),
        sa.Index('ix_codes_group_id_order', 'group_id', 'order'),
    )

    group_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('code_groups.id', ondelete='CASCADE'), index=True,
    )
    parent_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('codes.id', ondelete='SET NULL'), nullable=True, index=True,
    )
    code: Mapped[str] = mapped_column(sa.String(255))
    code_ru: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    contents: Mapped[list] = mapped_column(pg.JSONB, default=list, server_default=sa.text("'[]'::jsonb"))
    order: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    group: Mapped['CodeGroup'] = relationship(back_populates='codes')
    parent: Mapped[Optional['Code']] = relationship(remote_side='Code.id')

    def get_code(self, lang: str = 'uz') -> str:
        if lang == 'ru' and self.code_ru:
            return self.code_ru
        return self.code

    def get_contents(self, lang: str = 'uz') -> list[str]:
        key = 'ru' if lang == 'ru' else 'uz'
        return [item.get(key) or item.get('uz') or '' for item in self.contents or []]

    def __str__(self):
        return self.code
