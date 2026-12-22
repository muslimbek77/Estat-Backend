"""
Users app konstantalari.

Bazada PG ENUM emas, oddiy string saqlanadi: yangi qiymat qo'shilganda migratsiya kerak bo'lmaydi.
Ruxsat etilgan qiymatlarni CHECK constraint emas, shu enum'lar (sxema validatsiyasi) nazorat qiladi.
"""

__all__ = (
    'UserRole',
    'AuthProvider',
    'LoginResult',
)

import enum


class UserRole(str, enum.Enum):
    """
    Eski tizimdagi `User.user_type` (super_admin / staff / inspector) o'rniga.

    - ADMIN     - tizim administratori (eski super_admin)
    - INSPECTOR - statistika boshqarmasi xodimi, hisobotlarni tekshiradi (eski inspector)
    - USER      - tashkilot xodimi: rahbar/hisobchi, hisobot topshiradi (eski staff)
    - ANALYST   - faqat o'qish: analitika/dashboard (eski ANALYTICS_VIEWER_USERNAME o'rniga)
    - SERVICE   - tashqi tizim (integratsiya) hisobi, faqat API orqali
    """
    ADMIN = 'admin'
    INSPECTOR = 'inspector'
    USER = 'user'
    ANALYST = 'analyst'
    SERVICE = 'service'


class AuthProvider(str, enum.Enum):
    """Foydalanuvchi qaysi usul bilan kiradi (UserIdentity.provider, LoginAttempt.provider)."""
    PASSWORD = 'password'  # username + parol
    ERI = 'eri'            # E-IMZO (ERI kaliti, pkcs7) - eski /tin-auth/, /auth/
    ONEID = 'oneid'        # OneID (id.egov.uz) - eski /oneid/


class LoginResult(str, enum.Enum):
    SUCCESS = 'success'
    INVALID_CREDENTIALS = 'invalid_credentials'
    INACTIVE = 'inactive'
    BLOCKED = 'blocked'            # login_guard bloklagan (ko'p noto'g'ri urinish)
    TOTP_REQUIRED = 'totp_required'
    TOTP_INVALID = 'totp_invalid'
    CERTIFICATE_EXPIRED = 'certificate_expired'
    NOT_LINKED = 'not_linked'      # ERI/OneID to'g'ri, lekin tizimda bog'langan foydalanuvchi yo'q
