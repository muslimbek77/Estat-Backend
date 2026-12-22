__all__ = (
    'FormSection',
    'FormCode',
)

from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from estat_common.i18n import localized

from config.db import BaseModel
from apps.forms.constants import SectionKind

if TYPE_CHECKING:
    from apps.references.models import Code
    from .forms import FormVersion
    from .structure import FormColumn, FormRow


class FormSection(BaseModel):
    """
    Forma bo'limi (jadval/sahifa). Eski `app.ReportType` + `forms/<form_id>/<n>.json` fayli.

    Eski tizimda bo'lim tuzilmasi faqat JSON faylda edi va unda ikki xil narsa aralash turardi:
    ko'rinish (HTML sarlavhalar, colspan) va ma'no (qaysi satr, qaysi ustun, qanday tur). Endi ajratildi:
    - ma'no  -> `FormRow` / `FormColumn` jadvallari: server shular bo'yicha tekshiradi, eksport va
      analitika shulardan ustun nomini oladi;
    - ko'rinish -> `layout` JSONB: frontend jadvalni chizishi uchun (statik matnlar, birlashtirilgan kataklar).
      Unda qiymat turi yoki qoidalar saqlanmaydi, faqat satr kodi va ustun kalitiga havola.

    - `json_form_id` -> `code`; (form_version_id, code) unique.
    - `clarification` (Django FileField) -> `instruction_file_uz/ru`: MinIO obyekt kaliti.
    """
    __tablename__ = 'form_sections'
    __table_args__ = (
        sa.UniqueConstraint('form_version_id', 'code', name='uq_form_sections_version_code'),
        sa.Index('ix_form_sections_version_order', 'form_version_id', 'order'),
    )

    form_version_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_versions.id', ondelete='CASCADE'),
    )
    code: Mapped[str] = mapped_column(sa.String(64))
    order: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    kind: Mapped[str] = mapped_column(
        sa.String(16), default=SectionKind.FIXED.value, server_default=SectionKind.FIXED.value,
    )

    title_uz: Mapped[str] = mapped_column(sa.String(500), default='', server_default='')
    title_cyr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_ru: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_kr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_en: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    chapter_uz: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    chapter_ru: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    paragraph_uz: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    paragraph_ru: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    instruction_file_uz: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    instruction_file_ru: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)

    # Bo'lim tugagach butun hisobotni topshirish tugmasi chiqadimi (oxirgi bo'lim)
    is_submittable: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    layout: Mapped[dict] = mapped_column(pg.JSONB, default=dict, server_default=sa.text("'{}'::jsonb"))

    form_version: Mapped['FormVersion'] = relationship(back_populates='sections')
    columns: Mapped[list['FormColumn']] = relationship(
        back_populates='section', order_by='FormColumn.number', passive_deletes=True,
    )
    rows: Mapped[list['FormRow']] = relationship(
        back_populates='section', order_by='FormRow.order', passive_deletes=True,
    )

    @property
    def is_dynamic(self) -> bool:
        return self.kind == SectionKind.DYNAMIC.value

    def get_title(self, lang: str = 'uz') -> str:
        return localized(self, 'title', lang)

    def get_chapter(self, lang: str = 'uz') -> Optional[str]:
        if lang == 'ru' and self.chapter_ru:
            return self.chapter_ru
        return self.chapter_uz

    def get_paragraph(self, lang: str = 'uz') -> Optional[str]:
        if lang == 'ru' and self.paragraph_ru:
            return self.paragraph_ru
        return self.paragraph_uz

    def get_instruction_file(self, lang: str = 'uz') -> Optional[str]:
        if lang == 'ru' and self.instruction_file_ru:
            return self.instruction_file_ru
        return self.instruction_file_uz

    def __str__(self):
        return f'{self.code}: {self.title_uz}'


class FormCode(BaseModel):
    """
    Forma versiyasida ishlatiladigan klassifikator elementlari. Eski `app.FormTypeAndCode` (unique qo'shildi).
    Versiyaga bog'lanadi: klassifikator tarkibi yildan-yilga o'zgaradi.
    """
    __tablename__ = 'form_codes'
    __table_args__ = (
        sa.UniqueConstraint('form_version_id', 'code_id', name='uq_form_codes_version_code'),
    )

    form_version_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_versions.id', ondelete='CASCADE'),
    )
    code_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('codes.id', ondelete='CASCADE'), index=True,
    )

    form_version: Mapped['FormVersion'] = relationship()
    code: Mapped['Code'] = relationship()
