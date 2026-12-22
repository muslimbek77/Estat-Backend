import base64
import hmac
from hashlib import sha256, sha1, pbkdf2_hmac
from typing import Literal

import argon2


_password_hasher = argon2.PasswordHasher()


def make_pass(password: str) -> str:
    return _password_hasher.hash(password)


def is_hashed(value: str) -> bool:
    return value.startswith('$argon2')


# Eski stat_backend (Django) dan ko'chirilgan hash: pbkdf2_sha256$<iter>$<salt>$<b64 hash>
_DJANGO_PBKDF2_PREFIX = 'pbkdf2_sha256$'


def _check_django_pbkdf2(password: str, encoded: str) -> bool:
    try:
        _, iterations, salt, expected = encoded.split('$', 3)
        digest = pbkdf2_hmac('sha256', password.encode(), salt.encode(), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(base64.b64encode(digest).decode('ascii'), expected)


def check_pass(password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    if hashed_password.startswith(_DJANGO_PBKDF2_PREFIX):
        return _check_django_pbkdf2(password, hashed_password)
    try:
        return _password_hasher.verify(hashed_password, password)
    except (argon2.exceptions.VerificationError, argon2.exceptions.InvalidHashError):
        # VerificationError: parol mos emas; InvalidHashError: bazadagi qiymat argon2 hash emas
        return False


def needs_rehash(hashed_password: str) -> bool:
    """
    Login muvaffaqiyatli bo'lgach True bo'lsa parolni `make_pass` bilan qayta saqlash kerak:
    eski Django pbkdf2 hash yoki argon2 parametrlari kuchaytirilgan bo'lsa.
    """
    if not is_hashed(hashed_password):
        return True
    return _password_hasher.check_needs_rehash(hashed_password)


def fnv1a_hash(text, bits: Literal[32, 64] = 32) -> str:
    if bits == 32:
        fnv_prime = 0x01000193
        offset_basis = 0x811c9dc5
        mask = 0xFFFFFFFF
    elif bits == 64:
        fnv_prime = 0x100000001b3
        offset_basis = 0xcbf29ce484222325
        mask = 0xFFFFFFFFFFFFFFFF
    else:
        raise ValueError("bits must be 32 or 64")

    hash_value = offset_basis
    for char in text:
        hash_value ^= ord(char)
        hash_value = (hash_value * fnv_prime) & mask

    return f"{hash_value:0{bits // 4}x}"


def sha256hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def sha1hash(text: str) -> str:
    return sha1(text.encode("utf-8")).hexdigest()
