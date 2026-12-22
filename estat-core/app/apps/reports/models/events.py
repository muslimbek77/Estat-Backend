__all__ = (
    'ReportEvent',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base
from utils.utility import utcnow

if TYPE_CHECKING:
    from .reports import Report


class ReportEvent(Base):
    """
    Hisobot tarixi: kim, qachon, nima qildi. Faqat yoziladi (o'zgartirilmaydi), shuning uchun `updated_at` yo'q.

    Quyidagilar o'rniga:
    - `app.ReportReview` (inspektor izohlari; `inn`, `form_id`, `year`, `period` takrorlanardi) -> action=commented/rejected
    - `app.RequestLog` (har so'rovning xom JSON'i) -> yuborilgan nusxa `ReportSubmission` da, qisqa tafsilot `payload` da
    - holat o'zgarishi tarixi eski tizimda umuman saqlanmasdi (faqat oxirgi holat) -> from_status / to_status
    """
    __tablename__ = 'report_events'
    __table_args__ = (
        sa.Index('ix_report_events_report_id_created_at', 'report_id', 'created_at'),
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=utcnow, server_default=sa.func.now(),
    )
    report_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('reports.id', ondelete='CASCADE'))
    action: Mapped[str] = mapped_column(sa.String(32), index=True)
    from_status: Mapped[Optional[str]] = mapped_column(sa.String(16), nullable=True)
    to_status: Mapped[Optional[str]] = mapped_column(sa.String(16), nullable=True)
    # estat-auth users.id; NULL - tizim (avtomatik) hodisasi
    actor_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True, index=True)
    actor_role: Mapped[Optional[str]] = mapped_column(sa.String(32), nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    payload: Mapped[dict] = mapped_column(pg.JSONB, default=dict, server_default=sa.text("'{}'::jsonb"))
    ip_address: Mapped[Optional[str]] = mapped_column(pg.INET, nullable=True)

    report: Mapped['Report'] = relationship(back_populates='events')
