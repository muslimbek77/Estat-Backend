"""
Tokenlar:
- access: EdDSA (estat_common.jwt), payload {iss, aud, sub, user_id, role, sid, jti, type=access, iat, exp}.
  Core va inspector faqat public key bilan tekshiradi.
- refresh: HS256, JWT_REFRESH_SECRET_KEY (faqat auth biladi), payload {sub, sid, jti, type=refresh, iat, exp}.
  `sid` - Redis'dagi sessiya, `jti` - shu sessiyaning joriy refresh tokeni (har refresh'da almashadi).
"""

__all__ = (
    'RefreshClaims',
    'access_signer',
    'create_refresh_token',
    'decode_refresh_token',
)

import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt

from estat_common.jwt import TokenSigner
from estat_common.utils import utcnow

from config import JWT_SETTINGS

REFRESH = 'refresh'
REFRESH_ALGORITHM = 'HS256'


@lru_cache(maxsize=1)
def access_signer() -> TokenSigner:
    return TokenSigner(JWT_SETTINGS.private_pem, JWT_SETTINGS.ACCESS_TOKEN_EXPIRE)


@dataclass(frozen=True, slots=True)
class RefreshClaims:
    user_id: int
    sid: str
    jti: str
    exp: int


def create_refresh_token(user_id: int, sid: str) -> tuple[str, str]:
    """(token, jti) qaytaradi."""
    issued = utcnow()
    jti = uuid.uuid4().hex
    token = jwt.encode(
        {
            'sub': str(user_id),
            'sid': sid,
            'jti': jti,
            'type': REFRESH,
            'iat': issued,
            'exp': issued + JWT_SETTINGS.REFRESH_TOKEN_EXPIRE,
        },
        JWT_SETTINGS.JWT_REFRESH_SECRET_KEY,
        algorithm=REFRESH_ALGORITHM,
    )
    return token, jti


def decode_refresh_token(token: str) -> RefreshClaims:
    """jwt.InvalidTokenError (jumladan ExpiredSignatureError) ko'taradi."""
    data = jwt.decode(
        token,
        JWT_SETTINGS.JWT_REFRESH_SECRET_KEY,
        algorithms=[REFRESH_ALGORITHM],
        options={'require': ['exp', 'iat', 'sub', 'sid', 'jti', 'type']},
    )
    if data.get('type') != REFRESH:
        raise jwt.InvalidTokenError("Token turi noto'g'ri")
    try:
        return RefreshClaims(user_id=int(data['sub']), sid=str(data['sid']), jti=str(data['jti']),
                             exp=int(data['exp']))
    except (KeyError, TypeError, ValueError) as exc:
        raise jwt.InvalidTokenError("Payload tuzilishi noto'g'ri") from exc
