__all__ = (
    'BASE_DIR',
    'EnvReader',
    'DB_SETTINGS',
    'APP_SETTINGS',
    'JWT_SETTINGS',
)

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
    PROJECT_NAME: str = "estat-inspector"
    TIME_ZONE: str = 'Asia/Tashkent'
    DEBUG: bool = False
    GRPC_PORT: int = 50051
    GRPC_API_KEYS: t.Annotated[list[str], NoDecode] = []
    GRPC_TLS_CERT_FILE: t.Optional[str] = None
    GRPC_TLS_KEY_FILE: t.Optional[str] = None

    CORS_ORIGINS: t.Annotated[list[str], NoDecode] = []
    ALLOWED_HOSTS: t.Annotated[list[str], NoDecode] = ['*']
    DOCS_ENABLED: t.Optional[bool] = None
    METRICS_PORT: int = 9100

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
        # pgbouncer yo'q: alembic ham ilova bilan bir xil manzilga ulanadi
        return self.URL


class JWTSettings(EnvReader):
    """Access tokenni estat-auth chiqaradi (EdDSA). Bu servis faqat public key bilan tekshiradi."""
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


JWT_SETTINGS = JWTSettings()
DB_SETTINGS = DBSettings()
APP_SETTINGS = APPSettings()
