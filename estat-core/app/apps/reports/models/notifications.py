__all__ = (
    'Notification',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel
from apps.reports.constants import NotificationKind, NotificationLevel

if TYPE_CHECKING:
    from apps.organizations.models import Organization
    from .reports import Report


class Notification(BaseModel):
    """
    Tashkilotga xabar. Eski `app.Notification` + `app.Warning` birlashtirildi.

    - Eski `root` (`ReportRoot`) -> `report_id` (`Report` = eski ReportRoot). Hisobotga oid xabar
      formaga emas, hisobotga bog'lanadi: forma, yil va davr `report` dan olinadi (takrorlanmaydi).
      Hisobotga oid bo'lmagan xabar (e'lon, ogohlantirish) - faqat `organization_id`, `report_id` NULL.
    - Eski `Notification.status` (hisobot holatining nusxasi) olib tashlandi: holat `report.status` va
      `ReportEvent` da; bu yerda faqat xabar turi (`kind`) va ko'rinishi (`level`).
    - `type` ('alert-info' kabi CSS klass) -> `level` ('info').
    - `app.Warning` (inn + form_id + year + is_read) -> kind=warning, `organization_id` (forma va yil matnda).
    - `is_read` / `read_at` qo'shildi: eski Notification'da o'qilganlik belgisi yo'q edi.
    """
    __tablename__ = 'notifications'
    __table_args__ = (
        sa.Index('ix_notifications_org_is_read_created', 'organization_id', 'is_read', 'created_at'),
    )

    organization_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('organizations.id', ondelete='CASCADE'),
    )
    # Eski `root_id`: qaysi hisobot haqida (forma / yil / davr shu hisobotdan)
    report_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('reports.id', ondelete='CASCADE'), nullable=True, index=True,
    )

    kind: Mapped[str] = mapped_column(
        sa.String(32), default=NotificationKind.REPORT_STATUS.value, server_default=NotificationKind.REPORT_STATUS.value,
    )
    level: Mapped[str] = mapped_column(
        sa.String(16), default=NotificationLevel.INFO.value, server_default=NotificationLevel.INFO.value,
    )
    title: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    message: Mapped[str] = mapped_column(sa.Text)
    # Kim yubordi (inspektor/admin), NULL - tizim
    sender_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)

    is_read: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    read_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    organization: Mapped['Organization'] = relationship()
    report: Mapped[Optional['Report']] = relationship()
