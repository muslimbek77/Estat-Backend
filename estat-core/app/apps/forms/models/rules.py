__all__ = (
    'FormRule',
)

from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel
from apps.forms.constants import RuleSeverity

if TYPE_CHECKING:
    from .forms import FormVersion
    from .sections import FormSection


class FormRule(BaseModel):
    """
    Forma qoidasi: tekshiruv, hisoblash, bloklash ... (ARCHITECTURE.md 10.1).

    Eski tizimda qoidalar har forma / yil / bo'lim uchun alohida `static/js/<forma>/<yil>/logic_*.js` edi va faqat
    brauzerda ishlardi (server ularni bilmasdi, tekshiruvni chetlab o'tish mumkin edi). Endi qoida - ma'lumot:
    `spec` - eski `estat_logic.js` (EL v1.2) spec'ining o'zi JSON ko'rinishida. Bitta spec frontendda (EL dvijoki)
    va serverda (`apps.forms.rules.engine`) bir xil natija beradi.

    - `section_id` - qoida qaysi bo'limda ishlaydi (spec'dagi `cur` manba va `{r, c}` shu bo'limga tegishli).
      NULL - "yakuniy" qoida: faqat yuborishda / validate'da, butun hisobot bo'yicha (eski `EL.submit`).
    - `no` - qoidaning hujjatdagi raqami ("3.6"), xabarda ko'rsatiladi.
    - `severity` - faqat `check` / `required` / `unique` / `oneOf` uchun.
    - `needs_comment` - warning tasdiqlanganda izoh majburiy.
    - `note` - qayerdan o'girilgani (eski fayl va funksiya), tekshiruvchi uchun.
    """
    __tablename__ = 'form_rules'
    __table_args__ = (
        sa.Index('ix_form_rules_version_section_order', 'form_version_id', 'section_id', 'order'),
    )

    form_version_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_versions.id', ondelete='CASCADE'),
    )
    section_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_sections.id', ondelete='CASCADE'), nullable=True, index=True,
    )
    order: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')
    no: Mapped[Optional[str]] = mapped_column(sa.String(32), nullable=True)
    kind: Mapped[str] = mapped_column(sa.String(16))
    severity: Mapped[str] = mapped_column(
        sa.String(8), default=RuleSeverity.ERROR.value, server_default=RuleSeverity.ERROR.value,
    )
    needs_comment: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    spec: Mapped[dict] = mapped_column(pg.JSONB)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    note: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)

    form_version: Mapped['FormVersion'] = relationship(back_populates='rules')
    section: Mapped[Optional['FormSection']] = relationship()

    def __str__(self):
        return f'{self.kind} {self.no or self.id}'
