__all__ = (
    'UserIdentity',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel

if TYPE_CHECKING:
    from .users import User


class UserIdentity(BaseModel):
    """
    Foydalanuvchining tashqi kirish usuli (ERI kaliti yoki OneID hisobi).

    Eski tizimda bu ma'lumot tarqoq edi: pkcs7 `User.auth_key` da, kalit seriya raqami va muddati
    `Organization.serial_number` / `valid_to` (matn ko'rinishida) da saqlanardi.
    Endi bitta foydalanuvchida bir nechta kalit/hisob bo'lishi mumkin, har biri alohida qator.

    - provider=eri:   subject = kalit seriya raqami, expires_at = kalit muddati, organization_tin = kalitdagi STIR
    - provider=oneid: subject = OneID `user_id` (yoki pin), organization_tin = OneID legal_info dagi STIR
    """
    __tablename__ = 'user_identities'
    __table_args__ = (
        sa.UniqueConstraint('provider', 'subject', name='uq_user_identities_provider_subject'),
    )

    user_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('users.id', ondelete='CASCADE'), index=True,
    )
    provider: Mapped[str] = mapped_column(sa.String(16), index=True)
    subject: Mapped[str] = mapped_column(sa.String(255))

    # Kalit/hisob qaysi tashkilot nomidan (yuridik shaxs kaliti bo'lsa). Jismoniy shaxs kalitida NULL.
    organization_tin: Mapped[Optional[str]] = mapped_column(sa.String(9), nullable=True, index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    # Provayder qaytargan qo'shimcha ma'lumot (sertifikat egasi, OneID profil maydonlari).
    # Imzo matni (pkcs7) va tokenlar bu yerga YOZILMAYDI.
    extra: Mapped[dict] = mapped_column(pg.JSONB, default=dict, server_default=sa.text("'{}'::jsonb"))
    last_used_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    user: Mapped['User'] = relationship(back_populates='identities')
