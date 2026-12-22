from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi_pagination.ext.sqlalchemy import apaginate

from estat_common.jwt import AccessPayload
from estat_common.pagination import Page
from estat_common.security import HasRole, Permissions, token_payload

from apps.users.constants import UserRole
from apps.users.schemas import ChangePasswordIn, MeUpdate, SetPasswordIn, UserCreate, UserOut, UserUpdate
from apps.users.services import users as service
from resources.depends import DB

router = APIRouter(prefix='/users', tags=['users'])

IsAdmin = Annotated[AccessPayload, Depends(Permissions(HasRole(UserRole.ADMIN.value)))]


# ============================ O'zi ============================

@router.get('/me/', response_model=UserOut)
async def me(payload: token_payload, session: DB):
    return await service.get_active_user(session, payload)


@router.patch('/me/', response_model=UserOut)
async def update_me(data: MeUpdate, payload: token_payload, session: DB):
    user = await service.get_active_user(session, payload)
    for field, value in data.model_dump(exclude_unset=True, mode='json').items():
        if field == 'language' and value is None:
            continue
        setattr(user, field, value)
    await service.commit(session)
    await session.refresh(user)
    return user


@router.post('/me/change-password/', status_code=status.HTTP_204_NO_CONTENT)
async def change_password(data: ChangePasswordIn, payload: token_payload, session: DB):
    """Boshqa qurilmalardagi sessiyalar yopiladi, joriy sessiya qoladi."""
    user = await service.get_active_user(session, payload)
    await service.change_own_password(session, user, data, current_sid=payload.sid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ============================ Admin ============================

@router.get('/', response_model=Page[UserOut])
async def list_users(
        _: IsAdmin,
        session: DB,
        search: Annotated[Optional[str], Query(max_length=100, description="username, F.I.Sh., email yoki JShShIR")] = None,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
):
    query = service.search_users(search, role.value if role else None, is_active)
    return await apaginate(session, query)


@router.post('/', response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(data: UserCreate, _: IsAdmin, session: DB):
    return await service.create_user(session, data)


@router.get('/{user_id}/', response_model=UserOut)
async def get_user(user_id: int, _: IsAdmin, session: DB):
    return await service.get_user_or_404(session, user_id)


@router.patch('/{user_id}/', response_model=UserOut)
async def update_user(user_id: int, data: UserUpdate, _: IsAdmin, session: DB):
    """Rol yoki faollik o'zgarsa foydalanuvchining sessiyalari yopiladi."""
    user = await service.get_user_or_404(session, user_id)
    return await service.update_user(session, user, data)


@router.post('/{user_id}/set-password/', status_code=status.HTTP_204_NO_CONTENT)
async def set_password(user_id: int, data: SetPasswordIn, _: IsAdmin, session: DB):
    user = await service.get_user_or_404(session, user_id)
    await service.set_password(session, user, data.new_password, data.must_change_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
