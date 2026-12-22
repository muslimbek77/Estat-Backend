__all__ = (
    'Inspector',
    'InspectorScope',
)

from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel
from apps.inspectors.constants import InspectorPosition

if TYPE_CHECKING:
    from .departments import Department


class Inspector(BaseModel):
    """
    Inspektor profili: foydalanuvchining qaysi boshqarmada, qaysi lavozimda ishlashi.
    Eski `accounts.Staff` (position=inspector) + `User.user_type=inspector` o'rniga.

    - `user_id` - estat-auth `users.id` (role=inspector), ForeignKey'siz; bitta foydalanuvchi - bitta profil.
    - Shaxsga oid ma'lumot (F.I.Sh., JShShIR, telefon) bu yerda saqlanmaydi: u faqat estat-auth
      `users` jadvalida. Ko'rsatish uchun estat-auth gRPC `GetUsers(user_ids)` orqali olinadi.
    """
    __tablename__ = 'inspectors'

    user_id: Mapped[int] = mapped_column(sa.BigInteger, unique=True)
    department_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('departments.id', ondelete='RESTRICT'), index=True,
    )
    position: Mapped[str] = mapped_column(
        sa.String(32), default=InspectorPosition.INSPECTOR.value, server_default=InspectorPosition.INSPECTOR.value,
    )
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())

    department: Mapped['Department'] = relationship(back_populates='inspectors')
    scopes: Mapped[list['InspectorScope']] = relationship(
        back_populates='inspector', cascade='all, delete-orphan', passive_deletes=True,
    )

    def __str__(self):
        return f'Inspector #{self.user_id}'


class InspectorScope(BaseModel):
    """
    Inspektorga biriktirilgan ish doirasi: qaysi soha / forma / hudud hisobotlarini tekshiradi.

    Eski tizimda bunday cheklov yo'q edi: inspektor boshqarmasi hududidagi barcha hisobotlarni ko'rardi
    (backlog: "inspektor faqat biriktirilganlarini ko'radi").

    Har bir maydon NULL bo'lsa - shu bo'yicha cheklov yo'q. Masalan:
      sphere_id=3, form_code=NULL, region_code=NULL  -> 3-sohaning barcha formalari, boshqarma hududi bo'yicha
      sphere_id=NULL, form_code='1-korxona', region_code='172603' -> faqat shu forma, faqat shu tuman
    Inspektorda birorta scope bo'lmasa - boshqarmasining butun hududi (eski xatti-harakat).

    `sphere_id` va `form_code` estat-core dagi qiymatlar (boshqa baza, ForeignKey'siz).
    `form_code` (id emas) - forma har yil yangi versiya (yangi id) bo'lsa ham biriktirish saqlanadi.
    """
    __tablename__ = 'inspector_scopes'
    __table_args__ = (
        sa.CheckConstraint(
            'sphere_id IS NOT NULL OR form_code IS NOT NULL OR region_code IS NOT NULL',
            name='ck_inspector_scopes_not_empty',
        ),
    )

    inspector_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('inspectors.id', ondelete='CASCADE'), index=True,
    )
    sphere_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True, index=True)
    form_code: Mapped[Optional[str]] = mapped_column(sa.String(32), nullable=True, index=True)
    region_code: Mapped[Optional[str]] = mapped_column(sa.String(16), nullable=True)

    inspector: Mapped['Inspector'] = relationship(back_populates='scopes')
