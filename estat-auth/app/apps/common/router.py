from fastapi import APIRouter, Response, status

from .schemas import HealthOut
from .services import check_db, check_redis

router = APIRouter(
    prefix='/common',
    tags=['common'],
)


@router.get('/health/', response_model=HealthOut)
async def health(response: Response):
    """Docker healthcheck va gateway uchun: DB va Redis holati."""
    db, redis = await check_db(), await check_redis()
    if not (db and redis):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthOut(status='ok' if db and redis else 'degraded', db=db, redis=redis)
