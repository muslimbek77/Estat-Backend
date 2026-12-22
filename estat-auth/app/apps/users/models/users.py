__all__ = (
    'User',
)

from datetime import datetime
from typing import Optional, TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import BaseModel, UUIDMixin
from apps.users.constants import UserRole

if TYPE_CHECKING:
    from .identities import UserIdentity
    from .security import TOTPDevice


class User(UUIDMixin, BaseModel):
    """
    Tizimdagi har qanday odam yoki servis hisobi.

    Eski `accounts.User` dan farqlari:
    - `user_type` -> `role` (UserRole), `is_staff`/`PermissionsMixin` olib tashlandi: ruxsatlar rolga qarab.
    - `auth_key` (pkcs7 imzo matni userda saqlanardi) olib tashlandi: ERI/OneID bog'lanishi `UserIdentity` da.
    - Eski `Staff.pinfl` / `Staff.phone_number` shaxsga tegishli bo'lgani uchun shu yerga ko'chdi
      (tashkilotdagi lavozim esa estat-core `OrganizationMember` da).
    - `password` bo'sh bo'lishi mumkin: faqat ERI/OneID bilan kiradigan foydalanuvchida parol yo'q.

    estat-admin dagi `AuthUser` (managed=False) shu jadvalni o'qiydi: ustun nomini o'zgartirsangiz u yerni ham moslang.
    Boshqa servislar foydalanuvchiga `users.id` (token ichidagi `user_id`) orqali ForeignKey'siz murojaat qiladi.
    """
    __tablename__ = 'users'
    # Admin / qidiruv uchun trigram (pg_trgm) indekslar: `UPPER(col) LIKE '%so'z%'` (Django icontains)
    # 4 mln+ qatorda seq scan qilmasin. Ifoda Django generatsiya qiladigan SQL bilan bir xil bo'lishi shart.
    TRGM_SEARCH_COLUMNS = ('username', 'full_name', 'email')
    __table_args__ = (
        sa.Index('ix_users_role_is_active', 'role', 'is_active'),
        *(
            sa.Index(
                f'ix_users_{col}_trgm', sa.literal_column(f'upper({col}::text)').label(f'{col}_upper'),
                postgresql_using='gin', postgresql_ops={f'{col}_upper': 'gin_trgm_ops'},
            )
            for col in TRGM_SEARCH_COLUMNS
        ),
    )

    username: Mapped[str] = mapped_column(sa.String(150), unique=True, index=True)
    # argon2 hash ($argon2id$...). NULL - parol bilan kira olmaydi (faqat ERI/OneID).
    password: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)

    # F.I.Sh. bitta matn: "Familiya Ism Otasining ismi" (ERI/OneID dan kelgan ko'rinishda).
    # Ilgari last_name / first_name / middle_name alohida edi (5b7e2c9d4a31 migratsiyasi birlashtirgan)
    full_name: Mapped[Optional[str]] = mapped_column(sa.String(300), nullable=True)

    # JShShIR (PINFL) - 14 raqam. ERI/OneID orqali kirganda foydalanuvchi shu bo'yicha topiladi.
    pinfl: Mapped[Optional[str]] = mapped_column(sa.String(14), unique=True, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(sa.String(20), unique=True, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(sa.String(255), unique=True, nullable=True)
    # MinIO dagi obyekt kaliti (fayl o'zi emas)
    avatar: Mapped[Optional[str]] = mapped_column(sa.String(255), nullable=True)
    language: Mapped[str] = mapped_column(sa.String(5), default='uz', server_default='uz')

    role: Mapped[str] = mapped_column(
        sa.String(32), default=UserRole.USER.value, server_default=UserRole.USER.value, index=True,
    )
    # Core token ichidagi `schema_name` (tenant)
    schema_name: Mapped[str] = mapped_column(sa.String(63), default='public', server_default='public')

    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    # Admin yaratgan vaqtinchalik parol: birinchi kirishda almashtirish majburiy
    must_change_password: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    # Shu vaqtdan oldin berilgan tokenlar yaroqsiz (parol/rol o'zgarganda yangilanadi)
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    identities: Mapped[list['UserIdentity']] = relationship(
        back_populates='user', cascade='all, delete-orphan', passive_deletes=True,
    )
    totp_device: Mapped[Optional['TOTPDevice']] = relationship(
        back_populates='user', cascade='all, delete-orphan', passive_deletes=True, uselist=False,
    )

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN.value

    @property
    def is_inspector(self) -> bool:
        return self.role == UserRole.INSPECTOR.value

    @property
    def has_password(self) -> bool:
        return bool(self.password)

    @property
    def display_name(self) -> str:
        return self.full_name or self.username

    def __str__(self):
        return self.display_name
