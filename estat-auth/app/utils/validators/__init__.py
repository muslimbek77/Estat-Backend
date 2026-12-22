__all__ = (
    'USERNAME_PATTERN',
    'PHONE_PATTERN',
    'PASSWORD_MIN',
    'PASSWORD_MAX',
)

USERNAME_PATTERN = r'^[a-zA-Z0-9_.-]{3,150}$'
# O'zbekiston raqami: +998XXXXXXXXX
PHONE_PATTERN = r'^\+998\d{9}$'
PASSWORD_MIN = 8
# argon2 juda uzun parolda ham ishlaydi, lekin DoS ga qarshi cheklaymiz
PASSWORD_MAX = 128
