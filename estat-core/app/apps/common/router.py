from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status

from config.settings import STORAGE_SETTINGS
from resources.depends import token_payload
from resources.throttling import Throttle
from utils.storages import storage
from utils.uploads import KEY_PATTERN, UploadKind, save_upload
from .schemas import FileUploadOut, FileUrlOut
from .services import check_db

router = APIRouter(
    prefix='/common',
    tags=['common'],
)


def _check_storage_enabled():
    if not STORAGE_SETTINGS.ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Fayl saqlash sozlanmagan")


@router.get('/health/')
async def health(response: Response):
    """Docker healthcheck va gateway uchun: ilova va baza (pgbouncer orqali) holati."""
    db = await check_db()
    if not db:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {'status': 'ok' if db else 'degraded', 'db': db}


@router.post('/files/', response_model=FileUploadOut, status_code=status.HTTP_201_CREATED, dependencies=[
    Depends(Throttle.upload('10/minute')),
    Depends(Throttle.upload('200/day', scope='upload-daily')),
])
async def upload_file(
        payload: token_payload,
        file: Annotated[UploadFile, File()],
        kind: Annotated[UploadKind, Query()] = UploadKind.FILE,
):
    """Fayl yoki rasm yuklash. Javobdagi `key` ni saqlang, havola esa vaqtinchalik."""
    _check_storage_enabled()
    stored = await save_upload(file, kind)
    url = await storage.presigned_url(
        stored.key, download_name=stored.name, inline=kind is UploadKind.IMAGE,
    )
    return FileUploadOut(
        key=stored.key,
        name=stored.name,
        content_type=stored.content_type,
        size=stored.size,
        url=url,
        expires_in=STORAGE_SETTINGS.MINIO_PRESIGNED_EXPIRE,
    )


@router.get('/files/url/', response_model=FileUrlOut, dependencies=[Depends(Throttle.per_user('120/minute'))])
async def file_url(
        payload: token_payload,
        key: Annotated[str, Query(max_length=128)],
):
    """Saqlangan `key` bo'yicha yangi vaqtinchalik havola."""
    _check_storage_enabled()
    if not KEY_PATTERN.match(key) or not await storage.exists(key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fayl topilmadi")
    url = await storage.presigned_url(key, inline=key.startswith(UploadKind.IMAGE.value))
    return FileUrlOut(url=url, expires_in=STORAGE_SETTINGS.MINIO_PRESIGNED_EXPIRE)
