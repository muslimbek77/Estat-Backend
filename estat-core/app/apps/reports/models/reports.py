__all__ = (
    'Report',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel, UUIDMixin
from apps.reports.constants import ReportStatus

if TYPE_CHECKING:
    from apps.forms.models import Form, FormVersion
    from apps.organizations.models import Organization
    from apps.references.models import Period
    from .sections import ReportSection
    from .events import ReportEvent
    from .submissions import ReportSubmission


class Report(UUIDMixin, BaseModel):
    """
    Tashkilotning bitta forma bo'yicha ma'lum yil va davr uchun hisoboti. Eski `app.ReportRoot`.

    - (organization, form, year, period) unique. Eski tizimda bu `pre_save` signalida tekshirilardi
      (parallel so'rovlarda ikki nusxa paydo bo'lishi mumkin edi), endi baza darajasida.
      `form_id` - barqaror `Form`; qaysi tuzilma bilan to'ldirilgani alohida `form_version_id` da.
    - `soato` / `oked` - tashkilotning hisobot yaratilgan paytdagi hududi va faoliyat turi (nusxa).
      Ataylab takrorlangan: (1) tashkilot keyin boshqa tumanga ko'chsa ham o'tgan davr hisoboti o'sha
      hudud statistikasida qoladi; (2) inspektor ro'yxati va hudud kesimidagi monitoring
      (`soato LIKE '1726%'`) `organizations` ga JOIN qilmasdan shu jadval indeksidan ishlaydi.
    - `status` butun son -> `ReportStatus` (string).
    - `author` / `inspector` ForeignKey -> `author_user_id` / `inspector_user_id` (estat-auth `users.id`).
    - `inspector_review` -> `review_comment` (oxirgi xulosa); izohlar tarixi `ReportEvent` da.
    - `last_updated` -> `updated_at` (BaseModel), qo'shimcha: `submitted_at`, `assigned_at`, `reviewed_at`.
    - `attempts`: necha marta yuborilgan; har bir yuborishning nusxasi `ReportSubmission` da.
    """
    __tablename__ = 'reports'
    __table_args__ = (
        # Tashkilot hisobotlari ro'yxati ham shu indeksdan (organization_id - birinchi ustun)
        sa.UniqueConstraint(
            'organization_id', 'form_id', 'year', 'period_id', name='uq_reports_org_form_year_period',
        ),
        # Forma + davr bo'yicha holatlar soni (monitoring)
        sa.Index('ix_reports_form_year_period_status', 'form_id', 'year', 'period_id', 'status'),
        # Forma + davr ichida hudud kesimi: soato LIKE '1726%'
        sa.Index(
            'ix_reports_form_year_period_soato', 'form_id', 'year', 'period_id', 'soato',
            postgresql_ops={'soato': 'varchar_pattern_ops'},
        ),
        # Inspektor navbati: o'z hududidagi "yuborilgan" hisobotlar (barcha formalar bo'yicha)
        sa.Index(
            'ix_reports_status_soato', 'status', 'soato',
            postgresql_ops={'soato': 'varchar_pattern_ops'},
        ),
        # "Mening hisobotlarim" (inspektor)
        sa.Index('ix_reports_inspector_user_id_status', 'inspector_user_id', 'status'),
    )

    organization_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('organizations.id', ondelete='RESTRICT'),
    )
    form_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('forms.id', ondelete='RESTRICT'))
    form_version_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('form_versions.id', ondelete='RESTRICT'), index=True,
    )
    year: Mapped[int] = mapped_column(sa.SmallInteger)
    period_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('periods.id', ondelete='RESTRICT'))

    soato: Mapped[Optional[str]] = mapped_column(sa.String(14), nullable=True)
    oked: Mapped[Optional[str]] = mapped_column(sa.String(5), nullable=True)

    status: Mapped[str] = mapped_column(
        sa.String(16), default=ReportStatus.DRAFT.value, server_default=ReportStatus.DRAFT.value,
    )
    author_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True, index=True)
    inspector_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)
    review_comment: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    attempts: Mapped[int] = mapped_column(sa.Integer, default=0, server_default='0')

    submitted_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    assigned_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    organization: Mapped['Organization'] = relationship()
    form: Mapped['Form'] = relationship()
    form_version: Mapped['FormVersion'] = relationship()
    period: Mapped['Period'] = relationship()
    sections: Mapped[list['ReportSection']] = relationship(
        back_populates='report', cascade='all, delete-orphan', passive_deletes=True,
    )
    events: Mapped[list['ReportEvent']] = relationship(
        back_populates='report', order_by='ReportEvent.created_at',
        cascade='all, delete-orphan', passive_deletes=True,
    )
    submissions: Mapped[list['ReportSubmission']] = relationship(
        back_populates='report', order_by='ReportSubmission.attempt',
        cascade='all, delete-orphan', passive_deletes=True,
    )

    @property
    def is_editable(self) -> bool:
        """Tashkilot ma'lumotni o'zgartira oladimi."""
        return self.status in (ReportStatus.DRAFT.value, ReportStatus.REJECTED.value)

    @property
    def is_final(self) -> bool:
        return self.status == ReportStatus.ACCEPTED.value

    def __str__(self):
        return f'Report #{self.id}'
