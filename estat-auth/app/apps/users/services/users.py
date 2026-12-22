"""Foydalanuvchilarni boshqarish (o'zi va admin)."""

__all__ = (
    'commit',
    'get_active_user',
    'get_user_or_404',
    'search_users',
    'create_user',
    'update_user',
    'set_password',
    'change_own_password',
)

import asyncio
from typing import Optional

import sqlalchemy as sa
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from estat_common.jwt import AccessPayload
from estat_common.security import AUTH_HEADERS
from estat_common.utils import utcnow

from apps.users.models import User
from apps.users.schemas import ChangePasswordIn, UserCreate, UserUpdate
from utils.security import check_pass, make_pass
from utils.sessions import sessions

# Qaysi maydon qaysi unique constraint'ga tegishli: 409 xabarida ko'rsatiladi
UNIQUE_FIELDS = ('username', 'pinfl', 'phone', 'email')
# O'zgarsa foydalanuvchining barcha sessiyalari yopiladi (yangi token yangi rol bilan chiqishi uchun)
SESSION_SENSITIVE_FIELDS = {'role', 'is_active'}


async def get_active_user(session: AsyncSession, payload: AccessPayload) -> User:
    user = await session.get(User, payload.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail='Foydalanuvchi topilmadi yoki bloklangan', headers=AUTH_HEADERS)
    return user


async def get_user_or_404(session: AsyncSession, user_id: int) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Foydalanuvchi topilmadi')
    return user


def _like(term: str) -> str:
    escaped = term.upper().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f'%{escaped}%'


def search_users(search: Optional[str] = None, role: Optional[str] = None,
                 is_active: Optional[bool] = None) -> sa.Select:
    """
    Ro'yxat so'rovi. Qidiruv `UPPER(col) LIKE '%...%'` ko'rinishida: users jadvalidagi trigram indekslar
    (3c1f9a7d2b10, 5b7e2c9d4a31 migratsiyalari) aynan shu ifodaga qurilgan, 4 mln qatorda seq scan bo'lmaydi.

    F.I.Sh. bo'yicha har bir so'z alohida: "Vali Aliyev" ham "Aliyev Vali Valiyevich" ni topadi.
    """
    query = sa.select(User).order_by(User.id.desc())
    if search := ' '.join((search or '').split()):
        if search.isdigit() and len(search) == 14:
            query = query.where(User.pinfl == search)
        else:
            def like(column, term):
                return sa.func.upper(column).like(_like(term), escape='\\')

            query = query.where(sa.or_(
                like(User.username, search),
                like(User.email, search),
                sa.and_(*(like(User.full_name, word) for word in search.split())),
            ))
    if role:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active.is_(is_active))
    return query


def _conflict(exc: IntegrityError) -> HTTPException:
    message = str(exc.orig)
    field = next((f for f in UNIQUE_FIELDS if f'({f})' in message or f'_{f}_' in message), None)
    detail = f"Bu {field} allaqachon band" if field else "Bunday foydalanuvchi allaqachon mavjud"
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


async def commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise _conflict(exc) from None


async def _hash(password: str) -> str:
    return await asyncio.to_thread(make_pass, password)


async def create_user(session: AsyncSession, data: UserCreate) -> User:
    if not data.password and not data.pinfl:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Parol yoki JShShIR (ERI/OneID bilan kirish uchun) berilishi kerak")
    values = data.model_dump(exclude={'password'}, mode='json')
    user = User(**values, password=await _hash(data.password) if data.password else None)
    if data.password:
        user.password_changed_at = utcnow()
    session.add(user)
    await commit(session)
    await session.refresh(user)
    return user


async def update_user(session: AsyncSession, user: User, data: UserUpdate) -> User:
    changes = data.model_dump(exclude_unset=True, mode='json')
    # NULL qilib bo'lmaydigan maydonlar: null kelsa e'tiborsiz qoldiriladi
    for field in ('language', 'role', 'is_active', 'must_change_password'):
        if changes.get(field, '') is None:
            changes.pop(field)
    changed = {field for field, value in changes.items() if getattr(user, field) != value}
    for field in changed:
        setattr(user, field, changes[field])
    await commit(session)
    if changed & SESSION_SENSITIVE_FIELDS:
        await sessions.revoke_all(user.id)
    await session.refresh(user)
    return user


async def set_password(session: AsyncSession, user: User, password: str, must_change: bool) -> None:
    """Admin yangi parol beradi: barcha sessiyalar yopiladi."""
    user.password = await _hash(password)
    user.password_changed_at = utcnow()
    user.must_change_password = must_change
    await session.commit()
    await sessions.revoke_all(user.id)


async def change_own_password(session: AsyncSession, user: User, data: ChangePasswordIn, current_sid: str) -> None:
    """Foydalanuvchi o'z parolini almashtiradi: joriy sessiyadan boshqa hammasi yopiladi."""
    if user.password:
        valid = await asyncio.to_thread(check_pass, data.old_password or '', user.password)
        if not valid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Joriy parol noto'g'ri")
        if data.old_password == data.new_password:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Yangi parol eskisidan farq qilishi kerak")
    user.password = await _hash(data.new_password)
    user.password_changed_at = utcnow()
    user.must_change_password = False
    await session.commit()
    await sessions.revoke_all(user.id, except_sid=current_sid)
