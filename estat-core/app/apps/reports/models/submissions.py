__all__ = (
    'ReportSubmission',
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


class ReportSubmission(Base):
    """
    Hisobot har safar yuborilganda uning to'liq nusxasi. Faqat yoziladi, o'zgartirilmaydi.

    Eski tizimda `app.RequestLog` har bir saqlash so'rovining xom JSON'ini yozardi (juda ko'p va tartibsiz),
    lekin "1-urinishda aynan nima yuborilgan edi" degan savolga javob yo'q edi: qaytarilgan hisobot
    tuzatilganda eski qiymatlar ustidan yozilardi. Endi har yuborishda (`Report.attempts` oshganda) bitta qator:
    - tashkilot aynan nimani topshirgani isbot sifatida qoladi,
    - inspektor qayta yuborilganda nima o'zgarganini ko'radi (ikki nusxa farqi).

    `snapshot` - bo'limlar kesimida satrlar, `ReportRow` bilan bir xil ko'rinishda:
        {"<bo'lim kodi>": [{"code": "101", "index": 0, "values": {"g2": 1250.5}, "children": [...]}]}
    """
    __tablename__ = 'report_submissions'
    __table_args__ = (
        sa.UniqueConstraint('report_id', 'attempt', name='uq_report_submissions_report_attempt'),
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=utcnow, server_default=sa.func.now(),
    )
    report_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('reports.id', ondelete='CASCADE'))
    attempt: Mapped[int] = mapped_column(sa.Integer)
    # estat-auth users.id
    submitted_by_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(pg.INET, nullable=True)
    snapshot: Mapped[dict] = mapped_column(pg.JSONB)

    report: Mapped['Report'] = relationship(back_populates='submissions')
