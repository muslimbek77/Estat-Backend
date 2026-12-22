"""
TOTP (RFC 6238) tekshiruvi: SHA1, 6 raqam, 30 soniya, ±1 qadam (soat farqi uchun).
Sir `totp_devices.secret` da Fernet (TOTP_ENCRYPTION_KEY) bilan shifrlangan base32 matn.
"""

__all__ = (
    'TOTPUnavailable',
    'verify_totp',
)

import base64
import hashlib
import hmac
import struct
import time
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from config.settings import SECURITY_SETTINGS

STEP_SECONDS = 30
DIGITS = 6
WINDOW = 1


class TOTPUnavailable(Exception):
    """TOTP_ENCRYPTION_KEY berilmagan yoki sirni ochib bo'lmadi."""


def _decrypt(secret: str) -> bytes:
    if not SECURITY_SETTINGS.TOTP_ENCRYPTION_KEY:
        raise TOTPUnavailable("TOTP_ENCRYPTION_KEY berilmagan")
    try:
        plain = Fernet(SECURITY_SETTINGS.TOTP_ENCRYPTION_KEY.encode()).decrypt(secret.encode()).decode()
    except (InvalidToken, ValueError) as exc:
        raise TOTPUnavailable("TOTP sirini ochib bo'lmadi") from exc
    plain = plain.replace(' ', '').upper()
    return base64.b32decode(plain + '=' * (-len(plain) % 8))


def _code(key: bytes, step: int) -> str:
    digest = hmac.new(key, struct.pack('>Q', step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** DIGITS).zfill(DIGITS)


def verify_totp(encrypted_secret: str, code: str, last_used_step: Optional[int],
                now: Optional[float] = None) -> Optional[int]:
    """To'g'ri bo'lsa ishlatilgan qadamni qaytaradi (keyingi safar shundan kattasi talab qilinadi), aks holda None."""
    if not code or not code.isdigit() or len(code) != DIGITS:
        return None
    key = _decrypt(encrypted_secret)
    current = int((time.time() if now is None else now) // STEP_SECONDS)
    for step in range(current - WINDOW, current + WINDOW + 1):
        if last_used_step is not None and step <= last_used_step:
            # Bitta kodni ikki marta ishlatib bo'lmaydi
            continue
        if hmac.compare_digest(_code(key, step), code):
            return step
    return None
