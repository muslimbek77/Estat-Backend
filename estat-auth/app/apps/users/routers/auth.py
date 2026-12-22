import asyncio

from fastapi import APIRouter, HTTPException, Request, Response, status

from estat_common.security import token_payload

from apps.users.constants import UserRole
from apps.users.models import User
from apps.users.schemas import LoginIn, RefreshIn, RegisterIn, TokenOut, UserOut
from apps.users.services import auth as auth_service, client_info
from apps.users.services.users import commit
from config import APP_SETTINGS
from resources.depends import DB
from utils.security import make_pass
from utils.sessions import sessions

router = APIRouter(prefix='/auth', tags=['auth'])


@router.post('/login/', response_model=TokenOut)
async def login(data: LoginIn, request: Request, session: DB):
    """
    Username + parol. TOTP yoqilgan bo'lsa `totp_code` ham kerak
    (bo'lmasa 401 `{"code": "totp_required"}` qaytadi).
    """
    return await auth_service.login(session, data, client_info(request))


@router.post('/refresh/', response_model=TokenOut)
async def refresh(data: RefreshIn, request: Request, session: DB):
    """Refresh token bir martalik: javobdagi yangi `refresh` ni saqlang, eskisi endi ishlamaydi."""
    return await auth_service.refresh(session, data.refresh, client_info(request))


@router.post('/logout/', status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshIn):
    """Joriy sessiyani yopadi."""
    await auth_service.logout(data.refresh)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post('/logout-all/', status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(payload: token_payload):
    """Foydalanuvchining barcha qurilmalardagi sessiyalarini yopadi."""
    await sessions.revoke_all(payload.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post('/register/', response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterIn, session: DB):
    """Faqat `REGISTRATION_ENABLED=1` bo'lsa ishlaydi."""
    if not APP_SETTINGS.REGISTRATION_ENABLED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Not Found')
    user = User(
        **data.model_dump(exclude={'password'}, mode='json'),
        password=await asyncio.to_thread(make_pass, data.password),
        role=UserRole.USER.value,
    )
    session.add(user)
    await commit(session)
    await session.refresh(user)
    return user
