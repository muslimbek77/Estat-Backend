__all__ = (
    'FormColumn',
    'FormRow',
)

from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from estat_common.i18n import localized

from config.db import BaseModel
from apps.forms.constants import CellMode, ColumnRole, ColumnScope, RowKind, ValueType

if TYPE_CHECKING:
    from apps.references.models import CodeGroup
    from .sections import FormSection


class FormColumn(BaseModel):
    """
    Bo'lim jadvalining ustuni - `g1`, `g2` ... nimani bildirishining ta'rifi.

    Eski tizimda `g1` ... `g45` bazadagi 45 ta `varchar(255)` ustun edi va ularning ma'nosi faqat
    frontend JSON'ida yashardi: server "g3 - son, ming so'mda" ekanini bilmasdi, shuning uchun hech narsani
    tekshira olmasdi (harf kiritilsa ham saqlanardi), eksportda ustun nomi yo'q edi.

    `key` o'zgarmadi (`g<N>` = rasmiy formadagi N-ustun, "графа N"): frontend, 6000 ta forma fayli va
    nazorat skriptlari shu nom bilan ishlaydi. O'zgargani - endi har bir kalitning ta'rifi bor:
    - `value_type` + `precision` + `code_group_id` - saqlashdan oldin qiymat shu bo'yicha tekshiriladi va
      to'g'ri JSON turiga keltiriladi ("1 250,5" -> 1250.5),
    - `title_*`, `unit` - eksport va analitikada "g3" emas, "Mahsulot hajmi, ming so'm" chiqadi,
    - `role=row_code` - satr kodi turadigan ustun (eski `store_type: unique_id`).

    Ichki satr ustunlari (eski `sub_g1`) alohida `scope=child` bilan; kalitda `sub_` prefiksi yo'q.
    Importda ustun turi bo'limdagi kataklarning ko'pchiligi bo'yicha olinadi (35 688 ustundan faqat
    278 tasida satrlar orasida tur farq qiladi - ular `FormRow.cells` da).
    """
    __tablename__ = 'form_columns'
    __table_args__ = (
        sa.UniqueConstraint('section_id', 'scope', 'key', name='uq_form_columns_section_scope_key'),
        sa.CheckConstraint('number > 0', name='ck_form_columns_number'),
    )

    section_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_sections.id', ondelete='CASCADE'),
    )
    scope: Mapped[str] = mapped_column(
        sa.String(8), default=ColumnScope.ROW.value, server_default=ColumnScope.ROW.value,
    )
    key: Mapped[str] = mapped_column(sa.String(16))        # 'g3'
    number: Mapped[int] = mapped_column(sa.SmallInteger)   # 3 (tartib va ReportFact.column_no)

    title_uz: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_cyr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_ru: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_kr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_en: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)

    role: Mapped[str] = mapped_column(
        sa.String(16), default=ColumnRole.VALUE.value, server_default=ColumnRole.VALUE.value,
    )
    value_type: Mapped[str] = mapped_column(
        sa.String(16), default=ValueType.NUMBER.value, server_default=ValueType.NUMBER.value,
    )
    precision: Mapped[Optional[int]] = mapped_column(sa.SmallInteger, nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(sa.String(64), nullable=True)    # "ming so'm", "dona", "%"
    code_group_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('code_groups.id', ondelete='RESTRICT'), nullable=True, index=True,
    )
    mode: Mapped[str] = mapped_column(
        sa.String(16), default=CellMode.EDITABLE.value, server_default=CellMode.EDITABLE.value,
    )
    is_required: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())

    section: Mapped['FormSection'] = relationship(back_populates='columns')
    code_group: Mapped[Optional['CodeGroup']] = relationship()

    @property
    def is_numeric(self) -> bool:
        """Yig'iladigan ko'rsatkichmi (analitikaga - `ReportFact` ga - faqat shular tushadi)."""
        return self.role == ColumnRole.VALUE.value and self.value_type == ValueType.NUMBER.value

    def get_title(self, lang: str = 'uz') -> str:
        return localized(self, 'title', lang) or self.key

    def __str__(self):
        return self.key


class FormRow(BaseModel):
    """
    Bo'lim jadvalining satri - `101`, `102` ... satr kodlarining ta'rifi.

    - `kind=fixed`: aniq satr. Hisobotda shu `code` bilan bitta `ReportRow` bo'ladi.
    - `kind=template`: qolip (dinamik bo'lim). Tashkilot undan istalgancha satr qo'shadi; har bir satrning
      kodi `role=row_code` ustunidagi klassifikatordan tanlanadi (mahsulot, mamlakat ...), shuning uchun
      qolipning `code` i shartli ('t1') va hisobot satri kodiga teng emas.
    - `has_children`: satr ichida ichki satrlar ochiladi (eski `nested.enabled`), ustunlari `scope=child`.

    `cells` - shu satrda ustun ta'rifidan farq qiladigan kataklar (faqat farqlar):
        {"g3": {"mode": "closed"}, "g5": {"value_type": "code", "code_group": "country"}}
    Yopiq katak ("x") shu yerda: unga qiymat kelsa server rad etadi.
    """
    __tablename__ = 'form_rows'
    __table_args__ = (
        sa.UniqueConstraint('section_id', 'code', name='uq_form_rows_section_code'),
        sa.Index('ix_form_rows_section_order', 'section_id', 'order'),
        sa.CheckConstraint('level >= 0 AND level <= 10', name='ck_form_rows_level'),
    )

    section_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_sections.id', ondelete='CASCADE'),
    )
    code: Mapped[str] = mapped_column(sa.String(64))
    order: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    kind: Mapped[str] = mapped_column(
        sa.String(16), default=RowKind.FIXED.value, server_default=RowKind.FIXED.value,
    )
    # Satr nomi (eski JSON'da birinchi statik katakning HTML'i; teglar olib tashlanadi)
    title_uz: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    title_cyr: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    title_ru: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    title_kr: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    title_en: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    # Chekinish: 0 - asosiy satr, 1 - "shu jumladan" ... (faqat ko'rsatish uchun)
    level: Mapped[int] = mapped_column(sa.SmallInteger, default=0, server_default='0')
    has_children: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    cells: Mapped[dict] = mapped_column(pg.JSONB, default=dict, server_default=sa.text("'{}'::jsonb"))

    section: Mapped['FormSection'] = relationship(back_populates='rows')

    @property
    def is_template(self) -> bool:
        return self.kind == RowKind.TEMPLATE.value

    def cell_mode(self, column: FormColumn) -> str:
        return (self.cells or {}).get(column.key, {}).get('mode', column.mode)

    def is_closed(self, column: FormColumn) -> bool:
        return self.cell_mode(column) == CellMode.CLOSED.value

    def get_title(self, lang: str = 'uz') -> str:
        return localized(self, 'title', lang) or self.code

    def __str__(self):
        return self.code
