__all__ = (
    'BASE_DIR',
    'EnvReader',
    'DB_SETTINGS',
    'APP_SETTINGS',
    'JWT_SETTINGS',
    'SECURITY_SETTINGS',
)

import typing as t
from datetime import timedelta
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
    PROJECT_NAME: str = "estat-auth"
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

    REDIS_URL: str
    # Ochiq ro'yxatdan o'tish. O'chiq bo'lsa foydalanuvchini faqat admin yaratadi
    REGISTRATION_ENABLED: bool = False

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
        # auth to'g'ridan-to'g'ri Postgres'ga ulanadi (pgbouncer yo'q), alembic ham shu manzilni ishlatadi
        return self.URL


class JWTSettings(EnvReader):
    """
    Access token: EdDSA (Ed25519). Private key faqat shu servisda; core va inspector'ga faqat public key beriladi.
    Kalit yaratish: `inv jwt-keys` (natijani .env larga yozing).
    """
    JWT_PRIVATE_KEY: t.Optional[str] = None
    JWT_PRIVATE_KEY_FILE: t.Optional[str] = None
    # Kalit almashtirilganda eski public key(lar), `|` bilan: eski tokenlar muddati tugaguncha qabul qilinadi
    JWT_PREVIOUS_PUBLIC_KEYS: t.Annotated[list[str], NoDecode] = []

    # Refresh token faqat shu servisda tekshiriladi, shuning uchun simmetrik kalit yetarli
    JWT_REFRESH_SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    @field_validator('JWT_PREVIOUS_PUBLIC_KEYS', mode='before')
    @classmethod
    def split_pipe(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split('|') if item.strip()]
        return value

    @field_validator('JWT_REFRESH_SECRET_KEY')
    @classmethod
    def check_secret_length(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("JWT_REFRESH_SECRET_KEY kamida 32 belgidan iborat bo'lishi kerak")
        return value

    @property
    def private_pem(self) -> bytes:
        pem = load_pem(self.JWT_PRIVATE_KEY, self.JWT_PRIVATE_KEY_FILE)
        if not pem:
            raise RuntimeError("JWT_PRIVATE_KEY yoki JWT_PRIVATE_KEY_FILE berilishi shart (inv jwt-keys)")
        return pem

    @property
    def previous_public_pems(self) -> list[bytes]:
        return [load_pem(key) for key in self.JWT_PREVIOUS_PUBLIC_KEYS]

    @property
    def ACCESS_TOKEN_EXPIRE(self) -> timedelta:
        return timedelta(minutes=self.ACCESS_TOKEN_EXPIRE_MINUTES)

    @property
    def REFRESH_TOKEN_EXPIRE(self) -> timedelta:
        return timedelta(days=self.REFRESH_TOKEN_EXPIRE_DAYS)


class SecuritySettings(EnvReader):
    # Shu sondan ko'p noto'g'ri urinishdan keyin login vaqtincha bloklanadi
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_BLOCK_SECONDS: int = 900
    # TOTP sirlari shu Fernet kaliti bilan shifrlangan. Berilmasa TOTP yoqilgan foydalanuvchi kira olmaydi
    TOTP_ENCRYPTION_KEY: t.Optional[str] = None
    # Bitta foydalanuvchida bir vaqtda ochiq sessiyalar chegarasi (eng eskisi yopiladi)
    MAX_SESSIONS_PER_USER: int = 20


JWT_SETTINGS = JWTSettings()
DB_SETTINGS = DBSettings()
APP_SETTINGS = APPSettings()
SECURITY_SETTINGS = SecuritySettings()
