import logging

from estat_common.jwt import TokenVerifier
from estat_common.security import configure_verifier

from config.db import db_helper
from config.settings import JWT_SETTINGS, STORAGE_SETTINGS

logger = logging.getLogger(__name__)


def init_security() -> None:
    """Access token estat-auth public key'i bilan tekshiriladi."""
    configure_verifier(TokenVerifier(JWT_SETTINGS.public_pems))


async def on_startup():
    init_security()

    from resources.integrations.grpc.clients import connect_all

    await connect_all()

    if STORAGE_SETTINGS.ENABLED:
        from utils.storages import storage

        # MinIO ishlamasa ham ilova ishga tushadi, fayl endpointlari esa xato qaytaradi
        try:
            await storage.ensure_bucket()
        except Exception as e:
            logger.error("MinIO bucket tekshirilmadi (%s): %s", STORAGE_SETTINGS.MINIO_BUCKET, e)
    else:
        logger.warning("MINIO_ACCESS_KEY / MINIO_SECRET_KEY berilmagan: fayl saqlash o'chiq")


async def on_shutdown():
    from resources.integrations.grpc.clients import close_all
    from resources.throttling import close_backend

    await close_all()
    await close_backend()
    await db_helper.dispose()
