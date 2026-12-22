__all__ = (
    'BASE_DIR',
    'EnvReader',
    'DB_SETTINGS',
    'APP_SETTINGS',
    'JWT_SETTINGS',
    'STORAGE_SETTINGS',
)

import os
import typing as t
from pathlib import Path

from dotenv import load_dotenv
from pydantic import PostgresDsn, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from estat_common.jwt import load_pem

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent.parent


class EnvReader(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')


class APPSettings(EnvReader):
    VERSION: str = '1.0.0'
    API_V1_PREFIX: str = "/api/v1"
    WS_PREFIX: str = "/ws"
    PROJECT_NAME: str = "estat"
    MEDIA_URL: str = 'media/'
    STATIC_URL: str = 'static/'
    MEDIA_DIR: t.ClassVar[str] = os.path.join(BASE_DIR, 'media')
    STATIC_DIR: t.ClassVar[str] = os.path.join(BASE_DIR, 'static')
    TIME_ZONE: str = 'Asia/Tashkent'
    SERVER_HOST: str = 'localhost'
    DEBUG: bool = False
    GRPC_PORT: int = 50051
    GRPC_API_KEYS: t.Annotated[list[str], NoDecode] = []
    GRPC_TLS_CERT_FILE: t.Optional[str] = None
    GRPC_TLS_KEY_FILE: t.Optional[str] = None

    CORS_ORIGINS: t.Annotated[list[str], NoDecode] = []
    ALLOWED_HOSTS: t.Annotated[list[str], NoDecode] = ['*']
    DOCS_ENABLED: t.Optional[bool] = None
    METRICS_PORT: int = 9100

    # Boshqa servislar gRPC'si (mijoz). Kalit - o'sha servis GRPC_API_KEYS ro'yxatidagi core kaliti
    AUTH_GRPC_TARGET: str = 'estat_auth_app:50051'
    AUTH_GRPC_API_KEY: str = ''
    INSPECTOR_GRPC_TARGET: str = 'estat_inspector_app:50051'
    INSPECTOR_GRPC_API_KEY: str = ''
    GRPC_CLIENT_TIMEOUT: float = 5.0

    REDIS_URL: t.Optional[str] = None
    THROTTLE_ENABLED: bool = True
    THROTTLE_FAIL_OPEN: bool = True

    @field_validator('CORS_ORIGINS', 'ALLOWED_HOSTS', 'GRPC_API_KEYS', mode='before')
    @classmethod
    def split_comma(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(',') if item.strip()]
        return value

    @property
    def SHOW_DOCS(self) -> bool:
        return self.DEBUG if self.DOCS_ENABLED is None else self.DOCS_ENABLED


class DBSettings(EnvReader):
    DB_HOST: str
    DB_PORT: int
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: str
    ECHO: bool = False
    # DB_HOST pgbouncer (transaction mode) bo'lsa 1: asyncpg prepared statement keshi o'chiriladi
    DB_PGBOUNCER: bool = False
    # Alembic pgbouncer'ni chetlab to'g'ridan-to'g'ri Postgres'ga ulanadi (DDL, advisory lock)
    MIGRATION_DB_HOST: t.Optional[str] = None
    MIGRATION_DB_PORT: t.Optional[int] = None

    @property
    def URL(self) -> str:
        return str(PostgresDsn.build(
            scheme='postgresql+asyncpg',
            host=self.DB_HOST,
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            port=self.DB_PORT,
            path=self.DB_NAME,
        ))

    @property
    def MIGRATION_URL(self) -> str:
        return str(PostgresDsn.build(
            scheme='postgresql+asyncpg',
            host=self.MIGRATION_DB_HOST or self.DB_HOST,
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            port=self.MIGRATION_DB_PORT or self.DB_PORT,
            path=self.DB_NAME,
        ))


class JWTSettings(EnvReader):
    """
    Access tokenni faqat estat-auth chiqaradi (EdDSA). Core faqat public key bilan tekshiradi va token yasay olmaydi.
    """
    JWT_PUBLIC_KEY: t.Optional[str] = None
    JWT_PUBLIC_KEY_FILE: t.Optional[str] = None
    # Kalit almashtirilganda eski public key(lar), `|` bilan
    JWT_PREVIOUS_PUBLIC_KEYS: t.Annotated[list[str], NoDecode] = []

    @field_validator('JWT_PREVIOUS_PUBLIC_KEYS', mode='before')
    @classmethod
    def split_pipe(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split('|') if item.strip()]
        return value

    @property
    def public_pems(self) -> list[bytes]:
        current = load_pem(self.JWT_PUBLIC_KEY, self.JWT_PUBLIC_KEY_FILE)
        if not current:
            raise RuntimeError("JWT_PUBLIC_KEY yoki JWT_PUBLIC_KEY_FILE berilishi shart (estat-auth: inv jwt-keys)")
        return [current, *(load_pem(key) for key in self.JWT_PREVIOUS_PUBLIC_KEYS)]


class StorageSettings(EnvReader):
    MINIO_ENDPOINT: str = 'http://localhost:9000'
    MINIO_PUBLIC_URL: t.Optional[str] = None
    MINIO_ACCESS_KEY: str = ''
    MINIO_SECRET_KEY: str = ''
    MINIO_REGION: str = 'us-east-1'
    MINIO_BUCKET: str = 'estat'
    MINIO_PRESIGNED_EXPIRE: int = 3600
    MAX_FILE_SIZE_MB: int = 20
    MAX_IMAGE_SIZE_MB: int = 10

    @property
    def ENABLED(self) -> bool:
        return bool(self.MINIO_ACCESS_KEY and self.MINIO_SECRET_KEY)


JWT_SETTINGS = JWTSettings()
STORAGE_SETTINGS = StorageSettings()
DB_SETTINGS = DBSettings()
APP_SETTINGS = APPSettings()
