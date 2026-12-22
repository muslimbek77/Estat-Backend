"""
Access token: EdDSA (Ed25519) imzosi.

- Faqat estat-auth private key'ni biladi va token chiqaradi (`TokenSigner`).
- Boshqa servislar faqat public key bilan tekshiradi (`TokenVerifier`): ular token yasay olmaydi,
  shuning uchun bitta servis buzilsa ham boshqa foydalanuvchi nomidan token chiqarib bo'lmaydi.
- `kid` header - public key izi. Kalit almashtirilganda verifier'ga eski va yangi public key birga beriladi,
  eski tokenlar muddati tugaguncha ishlaydi.

Payload: {iss, aud, sub, user_id, role, sid, jti, type=access, iat, exp}
"""

__all__ = (
    'ACCESS',
    'AccessPayload',
    'TokenSigner',
    'TokenVerifier',
    'load_pem',
    'key_id',
    'generate_keypair',
)

import hashlib
import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Iterable, Optional

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .utils import utcnow

ACCESS = 'access'
ALGORITHM = 'EdDSA'
DEFAULT_ISSUER = 'estat-auth'
DEFAULT_AUDIENCE = 'estat'
LEEWAY_SECONDS = 10


@dataclass(frozen=True, slots=True)
class AccessPayload:
    user_id: int
    role: str
    sid: str
    jti: str
    iat: int
    exp: int

    @classmethod
    def from_claims(cls, data: dict) -> 'AccessPayload':
        return cls(
            user_id=int(data['sub']),
            role=str(data['role']),
            sid=str(data.get('sid') or ''),
            jti=str(data.get('jti') or ''),
            iat=int(data['iat']),
            exp=int(data['exp']),
        )


def load_pem(value: Optional[str] = None, file: Optional[str] = None) -> Optional[bytes]:
    """
    PEM kalitni env qiymatidan yoki fayldan o'qiydi.
    `.env` da bir qatorda yozish uchun qator oxirlari `\\n` ko'rinishida berilishi mumkin.
    """
    if file:
        return Path(file).read_bytes()
    if value:
        return value.strip().strip('"').replace('\\n', '\n').encode()
    return None


def key_id(public_key: Ed25519PublicKey) -> str:
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def generate_keypair() -> tuple[str, str]:
    """(private_pem, public_pem) - `inv jwt-keys` shu orqali yangi kalit yaratadi."""
    private = Ed25519PrivateKey.generate()
    private_pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ).decode()
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private_pem, public_pem


def _load_public(pem: bytes) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(pem)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("JWT public key Ed25519 bo'lishi kerak")
    return key


class TokenSigner:
    def __init__(self, private_pem: bytes, ttl: timedelta,
                 issuer: str = DEFAULT_ISSUER, audience: str = DEFAULT_AUDIENCE):
        key = serialization.load_pem_private_key(private_pem, password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("JWT private key Ed25519 bo'lishi kerak")
        self._key = key
        self.kid = key_id(key.public_key())
        self.ttl = ttl
        self.issuer = issuer
        self.audience = audience

    @property
    def public_pem(self) -> bytes:
        return self._key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def sign(self, user_id: int, role: str, sid: str) -> tuple[str, AccessPayload]:
        issued = utcnow()
        expires = issued + self.ttl
        jti = uuid.uuid4().hex
        claims = {
            'iss': self.issuer,
            'aud': self.audience,
            'sub': str(user_id),
            # Eski mijozlar uchun: `sub` bilan bir xil
            'user_id': user_id,
            'role': role,
            'sid': sid,
            'jti': jti,
            'type': ACCESS,
            'iat': issued,
            'exp': expires,
        }
        token = jwt.encode(claims, self._key, algorithm=ALGORITHM, headers={'kid': self.kid})
        payload = AccessPayload(user_id=user_id, role=role, sid=sid, jti=jti,
                                iat=int(issued.timestamp()), exp=int(expires.timestamp()))
        return token, payload


class TokenVerifier:
    def __init__(self, public_pems: Iterable[bytes],
                 issuer: str = DEFAULT_ISSUER, audience: str = DEFAULT_AUDIENCE, leeway: int = LEEWAY_SECONDS):
        self._keys = {}
        for pem in public_pems:
            key = _load_public(pem)
            self._keys[key_id(key)] = key
        if not self._keys:
            raise ValueError("Kamida bitta JWT public key berilishi kerak")
        self.issuer = issuer
        self.audience = audience
        self.leeway = leeway

    def _key_for(self, token: str) -> Ed25519PublicKey:
        header = jwt.get_unverified_header(token)
        if header.get('alg') != ALGORITHM:
            raise jwt.InvalidAlgorithmError('Algoritm noto\'g\'ri')
        kid = header.get('kid')
        if kid is None and len(self._keys) == 1:
            return next(iter(self._keys.values()))
        try:
            return self._keys[kid]
        except KeyError:
            raise jwt.InvalidTokenError('Noma\'lum kid') from None

    def decode(self, token: str) -> AccessPayload:
        """jwt.ExpiredSignatureError yoki jwt.InvalidTokenError ko'taradi."""
        claims = jwt.decode(
            token,
            self._key_for(token),
            algorithms=[ALGORITHM],
            audience=self.audience,
            issuer=self.issuer,
            leeway=self.leeway,
            options={'require': ['exp', 'iat', 'sub', 'iss', 'aud', 'type', 'role']},
        )
        if claims.get('type') != ACCESS:
            raise jwt.InvalidTokenError('Token turi noto\'g\'ri')
        try:
            return AccessPayload.from_claims(claims)
        except (KeyError, TypeError, ValueError) as exc:
            raise jwt.InvalidTokenError('Payload tuzilishi noto\'g\'ri') from exc
