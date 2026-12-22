__all__ = (
    'LoginIn',
    'RefreshIn',
    'TokenOut',
    'RegisterIn',
    'UserOut',
    'MeUpdate',
    'ChangePasswordIn',
    'UserCreate',
    'UserUpdate',
    'SetPasswordIn',
)

from datetime import datetime
from typing import Annotated, Literal, Optional
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from apps.users.constants import UserRole
from utils.validators import PASSWORD_MAX, PASSWORD_MIN, PHONE_PATTERN, USERNAME_PATTERN

Username = Annotated[str, StringConstraints(strip_whitespace=True, pattern=USERNAME_PATTERN)]
Password = Annotated[str, StringConstraints(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=PHONE_PATTERN)]
Pinfl = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r'^\d{14}$')]
# F.I.Sh. bitta matn; so'zlar orasidagi ortiqcha bo'shliqlar bittaga keltiriladi
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
                     AfterValidator(lambda value: ' '.join(value.split()))]
Language = Literal['uz', 'ru', 'en']


class LoginIn(BaseModel):
    # Eski foydalanuvchilar username'lari turlicha, shuning uchun bu yerda pattern tekshirilmaydi
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=PASSWORD_MAX)]
    # Foydalanuvchida TOTP yoqilgan bo'lsa majburiy
    totp_code: Optional[Annotated[str, StringConstraints(pattern=r'^\d{6}$')]] = None


class RefreshIn(BaseModel):
    refresh: Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class TokenOut(BaseModel):
    access: str
    refresh: str
    token_type: str = 'bearer'
    # access token necha soniyadan keyin eskiradi
    expires_in: int
    # True bo'lsa frontend avval parolni almashtirishni talab qilishi kerak
    must_change_password: bool = False


class RegisterIn(BaseModel):
    username: Username
    password: Password
    full_name: FullName
    email: Optional[EmailStr] = None
    phone: Optional[Phone] = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    uuid: Optional[UUID] = None
    username: str
    full_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    language: str
    role: str
    is_active: bool
    must_change_password: bool
    has_password: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class MeUpdate(BaseModel):
    """F.I.Sh., JShShIR va telefon ERI/OneID yoki admin orqali o'zgaradi, foydalanuvchi o'zi o'zgartirmaydi."""
    email: Optional[EmailStr] = None
    language: Optional[Language] = None


class ChangePasswordIn(BaseModel):
    # Parolsiz (faqat ERI/OneID) foydalanuvchi birinchi parolini o'rnatganda bo'sh
    old_password: Optional[Annotated[str, StringConstraints(max_length=PASSWORD_MAX)]] = None
    new_password: Password


class UserCreate(BaseModel):
    username: Username
    # Berilmasa foydalanuvchi faqat ERI/OneID bilan kiradi (unda pinfl majburiy)
    password: Optional[Password] = None
    full_name: Optional[FullName] = None
    pinfl: Optional[Pinfl] = None
    phone: Optional[Phone] = None
    email: Optional[EmailStr] = None
    language: Language = 'uz'
    role: UserRole = UserRole.USER
    is_active: bool = True
    must_change_password: bool = True


class UserUpdate(BaseModel):
    full_name: Optional[FullName] = None
    pinfl: Optional[Pinfl] = None
    phone: Optional[Phone] = None
    email: Optional[EmailStr] = None
    language: Optional[Language] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    must_change_password: Optional[bool] = None


class SetPasswordIn(BaseModel):
    new_password: Password
    must_change_password: bool = Field(True, description="Keyingi kirishda parolni almashtirish majburiy")
