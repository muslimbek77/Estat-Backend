__all__ = (
    'Storage',
    'storage',
    'get_content_type',
    'content_disposition',
)

import logging
import mimetypes
import os
from typing import BinaryIO, Optional
from urllib.parse import quote

import aioboto3
from botocore.config import Config
from botocore.exceptions import ClientError

from config.settings import STORAGE_SETTINGS

logger = logging.getLogger(__name__)

EXT_TO_MIME = {
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.pdf': 'application/pdf',
    '.txt': 'text/plain',
    '.csv': 'text/csv',
    '.zip': 'application/zip',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
}


def get_content_type(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    return EXT_TO_MIME.get(ext, mimetypes.guess_type(filename)[0] or 'application/octet-stream')


def content_disposition(filename: str, inline: bool = False) -> str:
    ascii_name = filename.encode('ascii', 'ignore').decode().replace('"', '').replace('\\', '') or 'file'
    kind = 'inline' if inline else 'attachment'
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


class Storage:
    def __init__(self, endpoint: str, public_url: Optional[str], access_key: str, secret_key: str,
                 region: str, bucket: str, presigned_expire: int):
        self.endpoint = endpoint
        self.public_url = public_url or endpoint
        self.bucket = bucket
        self.presigned_expire = presigned_expire
        self.session = aioboto3.Session(
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )
        self.config = Config(
            signature_version='s3v4',
            s3={'addressing_style': 'path'},
            retries={'max_attempts': 3, 'mode': 'standard'},
            connect_timeout=5,
            read_timeout=60,
        )

    def _client(self, endpoint: Optional[str] = None):
        return self.session.client('s3', endpoint_url=endpoint or self.endpoint, config=self.config)

    async def ensure_bucket(self) -> None:
        async with self._client() as s3:
            try:
                await s3.head_bucket(Bucket=self.bucket)
            except ClientError as e:
                if e.response['Error']['Code'] not in ('404', 'NoSuchBucket'):
                    raise
                await s3.create_bucket(Bucket=self.bucket)
                logger.info("MinIO bucket yaratildi: %s", self.bucket)

    async def upload(self, fileobj: BinaryIO, key: str, content_type: str,
                     download_name: Optional[str] = None) -> str:
        extra = {'ContentType': content_type}
        if download_name:
            extra['ContentDisposition'] = content_disposition(download_name)
        fileobj.seek(0)
        async with self._client() as s3:
            await s3.upload_fileobj(fileobj, self.bucket, key, ExtraArgs=extra)
        return key

    async def download(self, key: str) -> bytes:
        async with self._client() as s3:
            response = await s3.get_object(Bucket=self.bucket, Key=key)
            async with response['Body'] as body:
                return await body.read()

    async def exists(self, key: str) -> bool:
        async with self._client() as s3:
            try:
                await s3.head_object(Bucket=self.bucket, Key=key)
                return True
            except ClientError as e:
                if e.response['Error']['Code'] in ('404', 'NoSuchKey', 'NotFound'):
                    return False
                raise

    async def delete(self, key: str) -> None:
        async with self._client() as s3:
            await s3.delete_object(Bucket=self.bucket, Key=key)

    async def presigned_url(self, key: str, expires: Optional[int] = None,
                            download_name: Optional[str] = None, inline: bool = False) -> str:
        params = {'Bucket': self.bucket, 'Key': key}
        if download_name:
            params['ResponseContentDisposition'] = content_disposition(download_name, inline=inline)
        async with self._client(self.public_url) as s3:
            return await s3.generate_presigned_url(
                'get_object', Params=params, ExpiresIn=expires or self.presigned_expire,
            )


storage = Storage(
    endpoint=STORAGE_SETTINGS.MINIO_ENDPOINT,
    public_url=STORAGE_SETTINGS.MINIO_PUBLIC_URL,
    access_key=STORAGE_SETTINGS.MINIO_ACCESS_KEY,
    secret_key=STORAGE_SETTINGS.MINIO_SECRET_KEY,
    region=STORAGE_SETTINGS.MINIO_REGION,
    bucket=STORAGE_SETTINGS.MINIO_BUCKET,
    presigned_expire=STORAGE_SETTINGS.MINIO_PRESIGNED_EXPIRE,
)
