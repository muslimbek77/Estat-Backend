__all__ = (
    'UploadKind',
    'StoredObject',
    'save_upload',
    'KEY_PATTERN',
)

import os
import re
import warnings
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from PIL import Image

from config.settings import STORAGE_SETTINGS
from .storages import storage, get_content_type


class UploadKind(str, Enum):
    FILE = 'files'
    IMAGE = 'images'


IMAGE_FORMATS = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp', 'GIF': '.gif'}
FILE_EXTENSIONS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.csv', '.txt', '.zip'}
MAX_IMAGE_PIXELS = 50_000_000
CHUNK_SIZE = 1024 * 1024

KEY_PATTERN = re.compile(r'^(files|images)/\d{4}/\d{2}/[0-9a-f]{32}\.[a-z0-9]{1,5}$')

SIGNATURES = {
    '.pdf': (b'%PDF-',),
    '.zip': (b'PK\x03\x04', b'PK\x05\x06'),
    '.docx': (b'PK\x03\x04',),
    '.xlsx': (b'PK\x03\x04',),
    '.doc': (b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1',),
    '.xls': (b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1',),
}


@dataclass
class StoredObject:
    key: str
    name: str
    content_type: str
    size: int


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


async def _read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    buffer = bytearray()
    while chunk := await upload.read(CHUNK_SIZE):
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Fayl hajmi {max_bytes // (1024 * 1024)} MB dan oshmasligi kerak",
            )
    if not buffer:
        raise _bad_request("Fayl bo'sh")
    return bytes(buffer)


def _check_image(data: bytes) -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                image_format = image.format
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise _bad_request("Rasm o'lchami juda katta")
                image.verify()
    except HTTPException:
        raise
    except Exception:
        raise _bad_request("Fayl rasm emas yoki buzilgan")

    if image_format not in IMAGE_FORMATS:
        raise _bad_request(f"Ruxsat etilgan rasm turlari: {', '.join(IMAGE_FORMATS)}")
    return IMAGE_FORMATS[image_format]


def _check_file(data: bytes, ext: str) -> None:
    if ext not in FILE_EXTENSIONS:
        raise _bad_request(f"Ruxsat etilgan fayl turlari: {', '.join(sorted(FILE_EXTENSIONS))}")
    signatures = SIGNATURES.get(ext)
    if signatures and not data.startswith(signatures):
        raise _bad_request("Fayl mazmuni kengaytmasiga mos emas")
    if ext in ('.csv', '.txt'):
        try:
            data.decode('utf-8')
        except UnicodeDecodeError:
            raise _bad_request("Matnli fayl UTF-8 kodlashda bo'lishi kerak")


def _build_key(kind: UploadKind, ext: str) -> str:
    return f'{kind.value}/{datetime.now():%Y/%m}/{uuid4().hex}{ext}'


async def save_upload(upload: UploadFile, kind: UploadKind) -> StoredObject:
    name = os.path.basename(upload.filename or '').strip() or 'file'
    ext = os.path.splitext(name)[1].lower()

    if kind is UploadKind.IMAGE:
        data = await _read_limited(upload, STORAGE_SETTINGS.MAX_IMAGE_SIZE_MB * 1024 * 1024)
        ext = _check_image(data)
    else:
        data = await _read_limited(upload, STORAGE_SETTINGS.MAX_FILE_SIZE_MB * 1024 * 1024)
        _check_file(data, ext)

    key = _build_key(kind, ext)
    content_type = get_content_type(key)
    await storage.upload(
        BytesIO(data), key, content_type,
        download_name=None if kind is UploadKind.IMAGE else name,
    )
    return StoredObject(key=key, name=name, content_type=content_type, size=len(data))
