import logging

from estat_common.jwt import TokenVerifier
from estat_common.security import configure_verifier

from config.db import db_helper
from utils.jwt import access_signer
from utils.redis import redis_client

logger = logging.getLogger(__name__)


def init_security() -> None:
    """Access tokenni tekshiruvchi: o'z public key + almashtirilgan eski kalitlar."""
    from config.settings import JWT_SETTINGS

    configure_verifier(TokenVerifier([access_signer().public_pem, *JWT_SETTINGS.previous_public_pems]))


async def on_startup():
    init_security()
    # Redis ishlamasa ham ilova ishga tushadi, login/refresh esa 503 qaytaradi
    try:
        await redis_client.ping()
    except Exception as e:
        logger.error("Redis'ga ulanib bo'lmadi: %s", e)


async def on_shutdown():
    await redis_client.aclose()
    await db_helper.dispose()
