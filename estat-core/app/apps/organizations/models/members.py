__all__ = (
    'OrganizationMember',
    'OrganizationMemberLog',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base, BaseModel
from apps.organizations.constants import MemberPosition
from utils.utility import utcnow

if TYPE_CHECKING:
    from .organizations import Organization


class OrganizationMember(BaseModel):
    """
    Foydalanuvchi va tashkilot o'rtasidagi bog'lanish: kim, qaysi tashkilot nomidan, qaysi lavozimda
    hisobot topshira oladi. Eski `accounts.Staff` (manager/accountant qismi).

    Bu yerda faqat bog'lanish saqlanadi. Shaxsga oid ma'lumot (F.I.Sh., JShShIR, telefon) faqat
    estat-auth `users` jadvalida: uni ikki joyda saqlash nomuvofiqlikka olib keladi.
    Ko'rsatish uchun ism-familiya estat-auth gRPC `GetUsers(user_ids)` orqali olinadi.

    - `user_id` - estat-auth `users.id`, boshqa bazada bo'lgani uchun ForeignKey'siz.
      Xodim oldindan (PINFL bo'yicha) qo'shilganda estat-auth da parolsiz foydalanuvchi yaratiladi,
      u birinchi marta ERI/OneID bilan kirganda ism-familiyasi o'sha yerda to'ldiriladi.
    - Bitta foydalanuvchi bir nechta tashkilotda bo'lishi mumkin (bir hisobchi - bir nechta korxona),
      lekin bitta tashkilotda bir marta: (organization_id, user_id) unique.
    - Eski `Staff` inspektorlarni ham saqlardi - ular estat-inspector-service `Inspector` da.
    - `is_active` yo'q: xodim tashkilotdan chiqarilsa qator o'chiriladi, kim/qachon qo'shgani va
      o'chirgani `OrganizationMemberLog` da qoladi.
    """
    __tablename__ = 'organization_members'
    __table_args__ = (
        sa.UniqueConstraint('organization_id', 'user_id', name='uq_organization_members_org_user'),
    )

    organization_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('organizations.id', ondelete='CASCADE'), index=True,
    )
    user_id: Mapped[int] = mapped_column(sa.BigInteger, index=True)
    position: Mapped[str] = mapped_column(
        sa.String(32), default=MemberPosition.ACCOUNTANT.value, server_default=MemberPosition.ACCOUNTANT.value,
    )
    added_by_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)
    organization: Mapped['Organization'] = relationship(back_populates='members')

    def __str__(self):
        return f'{self.organization_id}:{self.user_id} ({self.position})'


class OrganizationMemberLog(Base):
    """
    Xodim qo'shilgani / o'chirilgani tarixi. Faqat yoziladi.

    Ilova kodi yozmaydi: `organization_members` dagi AFTER INSERT / AFTER DELETE trigger
    (`organization_member_log()`, migratsiyada) yozadi. Shunda estat-core API, admin panel va
    qo'lda yozilgan SQL - hammasi bir xil logga tushadi, hech biri "unutib" qo'ymaydi.

    - `actor_user_id`: qo'shishda - `added_by_user_id`; o'chirishda - tranzaksiyadagi
      `estat.actor_user_id` sozlamasi (`set_actor()` bilan beriladi), berilmasa NULL (tizim).
    - `organization_id` ForeignKey'siz: tashkilot o'chirilganda ham tarix qolishi kerak
      (tashkilot o'chirilganda xodimlar CASCADE bilan o'chadi va ular ham logga yoziladi).
    """
    __tablename__ = 'organization_member_logs'
    __table_args__ = (
        sa.Index('ix_organization_member_logs_org_created_at', 'organization_id', 'created_at'),
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=utcnow, server_default=sa.func.now(),
    )
    organization_id: Mapped[int] = mapped_column(sa.BigInteger)
    user_id: Mapped[int] = mapped_column(sa.BigInteger, index=True)
    action: Mapped[str] = mapped_column(sa.String(16))
    position: Mapped[Optional[str]] = mapped_column(sa.String(32), nullable=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(sa.BigInteger, nullable=True)

    def __str__(self):
        return f'{self.organization_id}:{self.user_id} {self.action}'
