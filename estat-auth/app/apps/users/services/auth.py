"""Login, refresh, logout: token va sessiyalar bilan ishlash."""

__all__ = (
    'ClientInfo',
    'login',
    'refresh',
    'logout',
    'issue_tokens',
)

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

import jwt
import sqlalchemy as sa
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from estat_common.security import AUTH_HEADERS
from estat_common.utils import utcnow

from apps.users.constants import AuthProvider, LoginResult
from apps.users.models import LoginAttempt, TOTPDevice, User
from apps.users.schemas import LoginIn, TokenOut
from utils.jwt import access_signer, create_refresh_token, decode_refresh_token
from utils.security import check_pass, make_pass, needs_rehash
from utils.security.login_guard import LoginGuard
from utils.sessions import RotateResult, sessions
from .totp import TOTPUnavailable, verify_totp

logger = logging.getLogger(__name__)

# Foydalanuvchi topilmaganda ham parol tekshiruvi bir xil vaqt olsin (username'ni vaqt bo'yicha bilib bo'lmasin)
_DUMMY_HASH = make_pass('estat-dummy-password')

INVALID_CREDENTIALS = "Login yoki parol noto'g'ri"


@dataclass(frozen=True, slots=True)
class ClientInfo:
    ip: Optional[str]
    user_agent: Optional[str]


def _unauthorized(detail) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, headers=AUTH_HEADERS)


async def _attempt(session: AsyncSession, client: ClientInfo, login_value: str, result: LoginResult,
                   user: Optional[User] = None) -> None:
    session.add(LoginAttempt(
        user_id=user.id if user else None,
        login=login_value[:255],
        provider=AuthProvider.PASSWORD.value,
        result=result.value,
        ip_address=client.ip,
        user_agent=(client.user_agent or '')[:512] or None,
    ))


async def _reject(session: AsyncSession, client: ClientInfo, login_value: str, result: LoginResult,
                  exc: HTTPException, user: Optional[User] = None) -> HTTPException:
    await _attempt(session, client, login_value, result, user)
    await session.commit()
    return exc


async def issue_tokens(user: User, client: ClientInfo, sid: Optional[str] = None) -> TokenOut:
    """Yangi sessiya (sid berilmasa) va token juftligi."""
    sid = sid or sessions.new_sid()
    refresh_token, jti = create_refresh_token(user.id, sid)
    await sessions.create(user.id, sid, jti, client.ip, client.user_agent)
    access, _ = access_signer().sign(user.id, user.role, sid)
    return TokenOut(
        access=access,
        refresh=refresh_token,
        expires_in=int(access_signer().ttl.total_seconds()),
        must_change_password=user.must_change_password,
    )


async def _check_totp(session: AsyncSession, user: User, data: LoginIn, client: ClientInfo,
                      guard: LoginGuard) -> None:
    device = await session.scalar(
        sa.select(TOTPDevice).where(
            TOTPDevice.user_id == user.id,
            TOTPDevice.is_active.is_(True),
            TOTPDevice.confirmed_at.is_not(None),
        )
    )
    if device is None:
        return
    if not data.totp_code:
        raise await _reject(session, client, data.username, LoginResult.TOTP_REQUIRED, _unauthorized(
            {'code': 'totp_required', 'message': 'Ikki bosqichli tasdiqlash kodi kiritilishi kerak'}
        ), user)
    try:
        step = verify_totp(device.secret, data.totp_code, device.last_used_step)
    except TOTPUnavailable:
        logger.error("TOTP tekshirib bo'lmadi (user_id=%s): TOTP_ENCRYPTION_KEY ni tekshiring", user.id)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail='Ikki bosqichli tasdiqlash vaqtincha ishlamayapti')
    if step is None:
        await guard.fail()
        raise await _reject(session, client, data.username, LoginResult.TOTP_INVALID, _unauthorized(
            {'code': 'totp_invalid', 'message': "Tasdiqlash kodi noto'g'ri"}
        ), user)
    device.last_used_step = step


async def login(session: AsyncSession, data: LoginIn, client: ClientInfo) -> TokenOut:
    guard = LoginGuard(data.username, client.ip or 'unknown')
    await guard.check()

    user = await session.scalar(sa.select(User).where(User.username == data.username))
    # argon2 CPU'ni band qiladi: event loop to'xtab qolmasligi uchun alohida thread'da
    stored = user.password if user is not None and user.password else _DUMMY_HASH
    valid = await asyncio.to_thread(check_pass, data.password, stored)
    if user is None or not user.password or not valid:
        await guard.fail()
        raise await _reject(session, client, data.username, LoginResult.INVALID_CREDENTIALS,
                            _unauthorized(INVALID_CREDENTIALS), user)

    if not user.is_active:
        raise await _reject(session, client, data.username, LoginResult.INACTIVE, HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail='Foydalanuvchi bloklangan',
        ), user)

    await _check_totp(session, user, data, client, guard)
    await guard.success()

    if needs_rehash(user.password):
        # Eski Django pbkdf2 hash yoki zaif argon2 parametrlari: shu yerda yangilanadi
        user.password = await asyncio.to_thread(make_pass, data.password)
    user.last_login_at = utcnow()
    await _attempt(session, client, data.username, LoginResult.SUCCESS, user)

    tokens = await issue_tokens(user, client)
    await session.commit()
    return tokens


async def refresh(session: AsyncSession, token: str, client: ClientInfo) -> TokenOut:
    try:
        claims = decode_refresh_token(token)
    except jwt.ExpiredSignatureError:
        raise _unauthorized('Refresh token expired')
    except jwt.InvalidTokenError:
        raise _unauthorized('Could not validate credentials')

    user = await session.get(User, claims.user_id)
    if user is None or not user.is_active:
        await sessions.revoke(claims.user_id, claims.sid)
        raise _unauthorized('Foydalanuvchi topilmadi yoki bloklangan')

    new_refresh, new_jti = create_refresh_token(user.id, claims.sid)
    result = await sessions.rotate(user.id, claims.sid, claims.jti, new_jti)
    if result is RotateResult.REUSED:
        # Ishlatilgan token qayta keldi: kimdadir nusxasi bor. Hamma sessiyalar yopiladi
        revoked = await sessions.revoke_all(user.id)
        logger.warning("Refresh token qayta ishlatildi: user_id=%s sid=%s ip=%s, %s sessiya yopildi",
                       user.id, claims.sid, client.ip, revoked)
        raise _unauthorized('Refresh token allaqachon ishlatilgan, qayta kiring')
    if result is RotateResult.MISSING:
        raise _unauthorized('Sessiya yopilgan, qayta kiring')

    access, _ = access_signer().sign(user.id, user.role, claims.sid)
    return TokenOut(
        access=access,
        refresh=new_refresh,
        expires_in=int(access_signer().ttl.total_seconds()),
        must_change_password=user.must_change_password,
    )


async def logout(token: str) -> None:
    """Muddati o'tgan yoki noto'g'ri token bo'lsa ham xato qaytarmaydi: natija baribir bir xil."""
    try:
        claims = decode_refresh_token(token)
    except jwt.InvalidTokenError:
        return
    await sessions.revoke(claims.user_id, claims.sid)
