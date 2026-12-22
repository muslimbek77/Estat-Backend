__all__ = (
    'Form',
    'FormVersion',
    'FormSchedule',
)

from datetime import date, datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from estat_common.i18n import localized

from config.db import BaseModel
from apps.forms.constants import FormVersionStatus, RulesStatus

if TYPE_CHECKING:
    from apps.references.models import Sphere, Period
    from .rules import FormRule
    from .sections import FormSection


class Form(BaseModel):
    """
    Statistik hisobot formasi (1-korxona, 4-invest ...) - yillar davomida o'zgarmaydigan "o'zi".

    Eski `app.FormType` har yil uchun alohida qator edi ((form_id, year) unique) va formaning o'zi faqat
    `form_id` matni orqali tanilardi. Shu sababli:
    - tashkilotga forma biriktirish (`OrganizationAndFormType`) har yili qaytadan qilinardi,
    - hisobotning unique'ligi yil versiyasiga bog'liq edi (ikki versiya - bitta davrga ikki hisobot).
    Endi ikki jadval: `Form` (barqaror) va `FormVersion` (tuzilmaning yil versiyasi).
    Biriktirish, topshirish jadvali, inspektor scope'i va hisobot unique'ligi `Form` ga bog'lanadi.

    - `form_id` -> `code` (unique).
    - `title`/`title_ru` -> `name_uz`/`name_ru` (hozirgi nom; eski versiyadagi nom `FormVersion.title_*` da).
    - `exist_of_form` -> `is_active`; `actual_version_of_the_form` olib tashlandi: amaldagi versiya - yil
      bo'yicha topiladi (`version_for`).
    - Davriylik `period_type` matni emas, `period_id` - `Period` ga to'g'ridan-to'g'ri FK (eski
      `FormType.period`). Davriylik shu davrdan olinadi: `form.period.period_type`.
    """
    __tablename__ = 'forms'
    __table_args__ = (
        sa.UniqueConstraint('code', name='uq_forms_code'),
        sa.Index('ix_forms_sphere_id_order', 'sphere_id', 'order'),
    )

    code: Mapped[str] = mapped_column(sa.String(32))
    sphere_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('spheres.id', ondelete='RESTRICT'))
    period_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('periods.id', ondelete='RESTRICT'), index=True,
    )

    # Nomi: uz (lotin, majburiy), cyr (o'zbek kirill), ru, kr (qoraqalpoq), en
    name_uz: Mapped[str] = mapped_column(sa.String(500))
    name_cyr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    name_ru: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    name_kr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    name_en: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    order: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')

    # Forma umuman ishlatiladimi (o'chirilgan formalar tarix uchun qoladi)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    # Topshirish ochiqmi (umumiy kalit; aniq davr uchun FormSchedule.is_open)
    is_open: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    sphere: Mapped['Sphere'] = relationship()
    period: Mapped['Period'] = relationship()
    versions: Mapped[list['FormVersion']] = relationship(
        back_populates='form', order_by='FormVersion.year', passive_deletes=True,
    )
    schedules: Mapped[list['FormSchedule']] = relationship(back_populates='form', passive_deletes=True)

    def get_name(self, lang: str = 'uz') -> str:
        return localized(self, 'name', lang)

    @property
    def period_type(self) -> str:
        """Davriylik (`period` yuklangan bo'lishi kerak)."""
        return self.period.period_type

    def version_for(self, year: int) -> Optional['FormVersion']:
        """Berilgan hisobot yili uchun amaldagi versiya (`versions` yuklangan bo'lishi kerak)."""
        return max(
            (
                version for version in self.versions
                if version.year <= year and version.status != FormVersionStatus.DRAFT.value
            ),
            key=lambda version: version.year,
            default=None,
        )

    def __str__(self):
        return self.code


class FormVersion(BaseModel):
    """
    Forma tuzilmasining versiyasi: bo'limlar, satrlar, ustunlar shunga bog'lanadi. Eski `app.FormType` qatori.

    `year` - versiya shu yildan boshlab amal qiladi va keyingi versiya chiqquncha davom etadi
    (2023 va 2026 versiyalari bo'lsa, 2024-2025 hisobotlari 2023 versiyasida). Tugash yili saqlanmaydi:
    ikki versiyaning ustma-ust tushishi mumkin emas. Eski tizimda buning uchun har yilga nusxa olinardi.

    Ma'lumot ko'chirishda `id` eski `app_formtype.id` bilan bir xil qoldiriladi
    (eski `report_type.form_type_id`, `reportroot.form_type_id` to'g'ridan-to'g'ri mos tushadi).
    """
    __tablename__ = 'form_versions'
    __table_args__ = (
        sa.UniqueConstraint('form_id', 'year', name='uq_form_versions_form_id_year'),
    )

    form_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('forms.id', ondelete='CASCADE'))
    year: Mapped[int] = mapped_column(sa.SmallInteger)
    status: Mapped[str] = mapped_column(
        sa.String(16), default=FormVersionStatus.DRAFT.value, server_default=FormVersionStatus.DRAFT.value,
    )
    # Shu versiyada rasmiy nom boshqacha bo'lgan bo'lsa (NULL - Form.name_*)
    title_uz: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_cyr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_ru: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_kr: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    title_en: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    # Faqat ko'rsatish uchun matn ("hisobot davridan keyingi oyning 25-sanasigacha").
    # Hisoblanadigan muddat - FormSchedule.deadline (sana).
    deadline_note_uz: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    deadline_note_ru: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    # Qoidalar (FormRule) eski logika fayllaridan qancha o'girilgani: none / partial / complete
    rules_status: Mapped[str] = mapped_column(
        sa.String(16), default=RulesStatus.NONE.value, server_default=RulesStatus.NONE.value,
    )
    # Qoidalar murojaat qiladigan boshqa forma / davr hisobotlari (eski `EL.load`):
    #   {"fx4": {"form": "622", "section": "form_622_4", "year": 0, "period": {"type": "quarter", "number": 4}}}
    # Shu hisobotning boshqa bo'limi va o'tgan davr uchun manba kerak emas: spec'da `s` va `src` bilan yoziladi.
    rule_sources: Mapped[dict] = mapped_column(pg.JSONB, default=dict, server_default=sa.text("'{}'::jsonb"))

    form: Mapped['Form'] = relationship(back_populates='versions')
    sections: Mapped[list['FormSection']] = relationship(
        back_populates='form_version', order_by='FormSection.order', passive_deletes=True,
    )
    rules: Mapped[list['FormRule']] = relationship(
        back_populates='form_version', order_by='FormRule.order', passive_deletes=True,
    )

    @property
    def is_editable(self) -> bool:
        """Tuzilmani o'zgartirish mumkinmi (e'lon qilingach hisobotlar unga bog'lanadi)."""
        return self.status == FormVersionStatus.DRAFT.value

    def get_title(self, lang: str = 'uz') -> Optional[str]:
        return localized(self, 'title', lang)

    def get_deadline_note(self, lang: str = 'uz') -> Optional[str]:
        if lang == 'ru' and self.deadline_note_ru:
            return self.deadline_note_ru
        return self.deadline_note_uz

    def __str__(self):
        return f'{self.form_id} ({self.year})'


class FormSchedule(BaseModel):
    """
    Formani ma'lum yil va davr uchun topshirish jadvali. Eski `app.FormSchedule` (1:1) o'rniga 1:N.

    Masalan oylik forma uchun yiliga 12 qator: har birida ochilish va oxirgi muddat sanasi.
    `Form` ga bog'lanadi (versiyaga emas): qaysi versiya ishlatilishi `year` dan kelib chiqadi.
    """
    __tablename__ = 'form_schedules'
    __table_args__ = (
        sa.UniqueConstraint('form_id', 'year', 'period_id', name='uq_form_schedules_form_year_period'),
        sa.CheckConstraint(
            'opens_on IS NULL OR deadline IS NULL OR opens_on <= deadline',
            name='ck_form_schedules_dates',
        ),
    )

    form_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('forms.id', ondelete='CASCADE'))
    year: Mapped[int] = mapped_column(sa.SmallInteger)
    period_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('periods.id', ondelete='RESTRICT'))
    opens_on: Mapped[Optional[date]] = mapped_column(sa.Date, nullable=True)
    deadline: Mapped[Optional[date]] = mapped_column(sa.Date, nullable=True, index=True)
    is_open: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    form: Mapped['Form'] = relationship(back_populates='schedules')
    period: Mapped['Period'] = relationship()

    def is_accepting(self, today: date) -> bool:
        # Topshirish muddati oxirgi kunning o'zida ham amal qiladi.
        if not self.is_open:
            return False
        if self.opens_on and today < self.opens_on:
            return False
        if self.deadline and today > self.deadline:
            return False
        return True
