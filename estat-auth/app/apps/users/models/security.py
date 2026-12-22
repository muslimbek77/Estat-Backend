__all__ = (
    'TOTPDevice',
    'LoginAttempt',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base, BaseModel
from utils.utility import utcnow

if TYPE_CHECKING:
    from .users import User


class TOTPDevice(BaseModel):
    """
    Ikki bosqichli tasdiqlash (Google Authenticator va h.k.). Eski `AdminTOTPDevice` o'rniga.
    Endi faqat admin emas, istalgan rol uchun yoqilishi mumkin (inspektorlar uchun ham tavsiya etiladi).
    """
    __tablename__ = 'totp_devices'

    user_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('users.id', ondelete='CASCADE'), unique=True,
    )
    # Shifrlangan holda saqlanadi (ilova kaliti bilan), ochiq base32 emas
    secret: Mapped[str] = mapped_column(sa.String(255))
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    # NULL - qurilma qo'shilgan, lekin birinchi kod hali kiritilmagan (eski is_verified=False)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    # Oxirgi ishlatilgan TOTP qadami: bitta kodni ikki marta ishlatishning oldini oladi
    last_used_step: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)

    user: Mapped['User'] = relationship(back_populates='totp_device')

    @property
    def is_confirmed(self) -> bool:
        return self.confirmed_at is not None


class LoginAttempt(Base):
    """
    Kirish urinishlari jurnali (audit). Faqat yoziladi, o'zgartirilmaydi, shuning uchun `updated_at` yo'q.
    Bloklash hisoblagichlari Redis'da (utils/security/login_guard.py); bu jadval tekshiruv va hisobot uchun.
    Eski jadvalda bunday jurnal yo'q edi.
    """
    __tablename__ = 'login_attempts'
    __table_args__ = (
        sa.Index('ix_login_attempts_user_id_created_at', 'user_id', 'created_at'),
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=utcnow, server_default=sa.func.now(), index=True,
    )
    # Foydalanuvchi topilmagan bo'lsa NULL (masalan noto'g'ri username)
    user_id: Mapped[Optional[int]] = mapped_column(
        sa.BigInteger, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True,
    )
    # Kiritilgan login (username / pinfl / kalit seriyasi)
    login: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(sa.String(16))
    result: Mapped[str] = mapped_column(sa.String(32), index=True)
    ip_address: Mapped[Optional[str]] = mapped_column(pg.INET, nullable=True, index=True)
    user_agent: Mapped[Optional[str]] = mapped_column(sa.String(512), nullable=True)

    @property
    def is_success(self) -> bool:
        return self.result == 'success'
