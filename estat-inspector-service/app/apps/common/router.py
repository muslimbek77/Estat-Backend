from fastapi import APIRouter, Response, status

from resources.depends import token_payload
from .schemas import HealthOut, WhoAmIOut
from .services import check_db

router = APIRouter(
    prefix='/common',
    tags=['common'],
)


@router.get('/health/', response_model=HealthOut)
async def health(response: Response):
    """Docker healthcheck va gateway uchun."""
    db = await check_db()
    if not db:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthOut(status='ok' if db else 'degraded', db=db)


@router.get('/whoami/', response_model=WhoAmIOut)
async def whoami(payload: token_payload):
    """estat-auth bergan access token shu servisda ham ishlashini tekshirish uchun."""
    return WhoAmIOut(user_id=payload.user_id, role=payload.role, schema_name=payload.tenant)
