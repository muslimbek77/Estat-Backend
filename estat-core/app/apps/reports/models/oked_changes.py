__all__ = (
    'OkedChange',
    'RegistrySyncLog',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base, BaseModel
from apps.reports.constants import SyncStatus
from utils.utility import utcnow

if TYPE_CHECKING:
    from apps.organizations.models import Organization
    from .reports import Report


class OkedChange(BaseModel):
    """
    Hisobot topshirishda tashkilot ko'rsatgan faoliyat turi (OKED) o'zgarishi va uni
    Yagona davlat registriga yuborish navbati.

    Eski uchta jadval birlashtirildi:
    - `app.SkfSave`              - (inn, okpo, year) bo'yicha oxirgi qiymat     -> `is_latest = true` qator
    - `app.SkfSaveSentToRegister` - har o'zgarish tarixi + registrga yuborish   -> barcha qatorlar + `sync_*`
    - `inn`, `okpo` (matn) va `root_id` (ForeignKey'siz son) -> `organization_id`, `report_id` ForeignKey.
    `skps_old/skps_new` va `skfs_old/skfs_new` (ikki jadvalda ikki xil nom) -> `old_oked` / `new_oked`.

    Bitta hisobot uchun faqat bitta `is_latest` qator (partial unique index).
    """
    __tablename__ = 'oked_changes'
    __table_args__ = (
        sa.Index(
            'uq_oked_changes_report_latest', 'report_id',
            unique=True, postgresql_where=sa.text('is_latest'),
        ),
        # Registrga yuborish navbati: yuborilmaganlar, eskisidan boshlab
        sa.Index('ix_oked_changes_sync_status_created', 'sync_status', 'created_at'),
    )

    organization_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('organizations.id', ondelete='CASCADE'), index=True,
    )
    report_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('reports.id', ondelete='CASCADE'))
    year: Mapped[int] = mapped_column(sa.SmallInteger)

    old_oked: Mapped[Optional[str]] = mapped_column(sa.String(5), nullable=True)
    new_oked: Mapped[Optional[str]] = mapped_column(sa.String(5), nullable=True)
    employees: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    # Tashkilot ko'rsatilgan OKED ga tegishli ekanini tasdiqladimi
    belongs: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    ptp: Mapped[Optional[int]] = mapped_column(sa.SmallInteger, nullable=True)
    is_latest: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    # Yuborish paytidagi hisobot holati (eski root_status / root_last_updated)
    report_status: Mapped[Optional[str]] = mapped_column(sa.String(16), nullable=True)

    sync_status: Mapped[str] = mapped_column(
        sa.String(16), default=SyncStatus.PENDING.value, server_default=SyncStatus.PENDING.value,
    )
    sync_attempts: Mapped[int] = mapped_column(sa.SmallInteger, default=0, server_default='0')
    synced_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    # Registr javobi (eski response_status / response_message / note_id)
    response_code: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    response_message: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    registry_note_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)

    organization: Mapped['Organization'] = relationship()
    report: Mapped['Report'] = relationship()
    logs: Mapped[list['RegistrySyncLog']] = relationship(
        back_populates='oked_change', cascade='all, delete-orphan', passive_deletes=True,
    )


class RegistrySyncLog(Base):
    """Registrga har bir so'rov va javob. Eski `app.SkfLog` (inn takrori olib tashlandi)."""
    __tablename__ = 'registry_sync_logs'

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=utcnow, server_default=sa.func.now(), index=True,
    )
    oked_change_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('oked_changes.id', ondelete='CASCADE'), index=True,
    )
    request_body: Mapped[Optional[dict]] = mapped_column(pg.JSONB, nullable=True)
    response_code: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    response_body: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)

    oked_change: Mapped['OkedChange'] = relationship(back_populates='logs')
